from __future__ import annotations

import re
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, Protocol
from uuid import uuid4

from backend.academic.coordinator import AcademicCoordinator, CoordinatorDecision
from backend.agent_runtime.handoff import HandoffSnapshot, HandoffWriter
from backend.agent_runtime.harness import (
    RetryPolicy,
    RoleRunFailure,
    role_failure_to_dict,
    run_role_json_completion,
)
from backend.agent_runtime.llm import ProviderRoleModelClient
from backend.agent_runtime.memory import FileMemoryStore, MemoryQuery, SQLiteMemoryService
from backend.agent_runtime.memory_context import MemoryContextBuilder
from backend.agent_runtime.prompts import PromptSection, build_prompt
from backend.agent_runtime.task import AgentResult, AgentRole, AgentTask
from backend.agent_runtime.tool_execution import ToolCall, ToolExecutionRecord, ToolExecutor, build_project_tool_registry
from backend.agent_runtime.tool_provider import LocalToolProvider
from backend.agent_runtime.trace import TraceRecorder
from backend.config import settings
from backend.runtime.resource_gates import heavy_stage_slot


ACADEMIC_TEXT_WORKFLOWS = frozenset({"paper_summary", "literature_review", "paper_qa"})
ACADEMIC_FUTURE_WORK = (
    "Role-level resume/rerun from a failed agent step. Worth introducing when users need "
    "to continue failed runs instead of restarting the whole workflow.",
    "Planner-backed step-level recovery/replan after structured role or tool failures. "
    "Worth introducing when traces show recoverable failures that need a retry/review/abort decision.",
    "LLM-assisted hybrid intent router constrained to registered workflows. Worth introducing when "
    "users often omit explicit workflow selection and deterministic routing is low-confidence or ambiguous.",
    "Controlled parallel slide build/review with concurrency limits. Worth introducing when real "
    "Paper-PPT runs spend most wall time on independent per-slide generation or review.",
    "Evaluator-optimizer loop for one-pass academic revision or slide repair. Worth introducing when "
    "reviewer/eval issues are frequent enough that a bounded revise pass improves output quality.",
    "Real MCP tool provider integration for paper search, citation, and file tools. Worth introducing "
    "when local tools are insufficient and permission boundaries are stable.",
    "Stronger citation checks that validate generated claims against retrieved source spans. Worth "
    "introducing when source-level grounding becomes an acceptance criterion beyond demos.",
    "Optional vector/embedding memory. Worth introducing when cross-run retrieval shows useful reuse "
    "that deterministic token overlap cannot find.",
    "Dedicated run history/manager UI. Worth introducing when users need to browse, compare, or resume "
    "many saved runs rather than inspect one result at a time.",
)


@dataclass(frozen=True)
class AcademicProgressEvent:
    stage: str
    status: Literal["started", "progress", "complete", "error"]
    message: str = ""
    progress: float = 0.0
    data: dict[str, Any] | None = None


class AcademicRoleRunner(Protocol):
    async def run(self, task: AgentTask) -> AgentResult:
        ...


class FakeAcademicRoleRunner:
    async def run(self, task: AgentTask) -> AgentResult:
        return AgentResult(
            task.task_id,
            task.role,
            True,
            data={"markdown": _default_markdown(task)},
        )


class ExternalApiAcademicRoleRunner:
    def __init__(
        self,
        *,
        client: ProviderRoleModelClient,
        model: str,
        retry_policy: RetryPolicy | None = None,
        on_attempt: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        self.client = client
        self.model = model
        self.retry_policy = retry_policy or RetryPolicy()
        self.on_attempt = on_attempt

    async def run(self, task: AgentTask) -> AgentResult:
        completion = await run_role_json_completion(
            task_id=task.task_id,
            role=task.role,
            prompt=task.prompt,
            model=self.model,
            client=self.client,
            retry_policy=self.retry_policy,
            required_fields=("markdown",),
            on_attempt=self.on_attempt,
        )
        if not completion.ok:
            return _failure_result(task, completion.failure)

        payload = completion.payload or {}
        markdown = payload.get("markdown")
        if not isinstance(markdown, str) or not markdown.strip():
            return _failure_result(
                task,
                RoleRunFailure(
                    task.task_id,
                    task.role,
                    "payload_validation",
                    "Academic role payload must include non-empty markdown.",
                    raw_payload=payload,
                    metadata={"attempts": completion.attempts},
                ),
            )
        return AgentResult(
            task.task_id,
            task.role,
            True,
            data={"markdown": markdown, "payload": payload, "attempts": completion.attempts},
        )


def _failure_result(task: AgentTask, failure: RoleRunFailure | None) -> AgentResult:
    if failure is None:
        failure = RoleRunFailure(
            task.task_id,
            task.role,
            "json_completion",
            "Academic role execution failed without structured failure details.",
        )
    return AgentResult(
        task.task_id,
        task.role,
        False,
        error=failure.message,
        data={"failure": role_failure_to_dict(failure)},
    )


async def run_academic_workflow(
    request: Any,
    *,
    project_dir: str | Path | None = None,
    runner: AcademicRoleRunner | None = None,
) -> AsyncIterator[AcademicProgressEvent]:
    run_id = str(getattr(request, "job_id", None) or "academic-agent")
    project_path = _prepare_project_dir(run_id, project_dir)
    decision = _select_workflow(request)
    if decision.workflow.workflow_id not in ACADEMIC_TEXT_WORKFLOWS:
        raise ValueError(f"Academic text runner does not support workflow: {decision.workflow.workflow_id}")
    trace = TraceRecorder(project_path, run_id=run_id, workflow_id=decision.workflow.workflow_id)
    planner_metadata = decision.planner.trace_metadata() if decision.planner is not None else {}
    trace.record_workflow_started(
        metadata={
            "workflow_name": decision.workflow.display_name,
            "agent_team": list(decision.agent_team),
            "coordinator_reason": decision.reason,
            "project_dir": str(project_path),
            **planner_metadata,
        }
    )

    memory = FileMemoryStore(project_path)
    typed_memory = SQLiteMemoryService(project_path)
    tool_provider = LocalToolProvider(registry=build_project_tool_registry(project_path))
    tool_executor = ToolExecutor(provider=tool_provider, trace=trace)
    role_runner = runner or _build_external_runner(request, trace)
    memory.write(
        "run",
        {
            "run_id": run_id,
            "workflow_id": decision.workflow.workflow_id,
            "workflow_name": decision.workflow.display_name,
            "agent_team": list(decision.agent_team),
            "coordinator_reason": decision.reason,
            "completed_steps": [],
        },
    )

    yield AcademicProgressEvent(
        "agent",
        "started",
        "Preparing academic multi-agent workspace.",
        0.02,
        data={
            "project_dir": str(project_path),
            "workflow_id": decision.workflow.workflow_id,
            "agent_team": decision.agent_team,
        },
    )
    source_context = await _build_source_context(request, project_path)
    yield AcademicProgressEvent(
        "agent",
        "complete",
        "Academic workspace ready.",
        0.08,
        data={"workflow_id": decision.workflow.workflow_id},
    )

    completed_steps: list[str] = []
    artifact_paths: list[str] = []
    previous_outputs: list[tuple[str, str]] = []
    step_count = max(1, len(decision.workflow.steps))

    for index, step in enumerate(decision.workflow.steps, start=1):
        agent = decision.agents[index - 1]
        relative_output = _output_path(decision.workflow.workflow_id, step.step_id, agent.role)
        progress_start = 0.10 + ((index - 1) / step_count) * 0.75
        yield AcademicProgressEvent(
            "agent",
            "started",
            f"Running {agent.display_name}.",
            progress_start,
            data={"step_id": step.step_id, "agent_id": agent.agent_id},
        )
        task = AgentTask(
            step.step_id,
            agent.role,
            project_path,
            _role_prompt(
                request,
                decision=decision,
                step_id=step.step_id,
                agent_display_name=agent.display_name,
                source_context=source_context,
                previous_outputs=previous_outputs,
                memory_context=_memory_context(
                    typed_memory,
                    request,
                    workflow_id=decision.workflow.workflow_id,
                    agent_id=agent.agent_id,
                ),
            ),
            [relative_output],
            metadata={
                "workflow_id": decision.workflow.workflow_id,
                "workflow_name": decision.workflow.display_name,
                "step_id": step.step_id,
                "agent_id": agent.agent_id,
                "tools": _tool_names(tool_provider, agent.role),
            },
        )
        trace.record_role_started(
            task.task_id,
            task.role,
            expected_outputs=task.expected_outputs,
            metadata=task.metadata,
        )
        result = await role_runner.run(task)
        _raise_if_failed(result, trace=trace, task=task)
        markdown = _result_markdown(result)
        tool_record = tool_executor.execute(
            task.role,
            ToolCall(
                _write_tool_name(task.role),
                {
                    "path": relative_output,
                    "content": markdown.rstrip() + "\n",
                },
                metadata={
                    "workflow_id": decision.workflow.workflow_id,
                    "step_id": step.step_id,
                    "agent_id": agent.agent_id,
                },
            ),
            task_id=task.task_id,
        )
        _raise_if_tool_failed(tool_record, trace=trace, task=task)
        trace.record_role_complete(
            task.task_id,
            task.role,
            artifact_paths=task.expected_outputs,
            attempts=_result_attempts(result),
        )
        trace.record_artifact(
            relative_output,
            kind="markdown",
            message=f"{agent.display_name} Markdown artifact written.",
        )
        completed_steps.append(step.step_id)
        artifact_paths.append(relative_output)
        previous_outputs.append((step.step_id, markdown))
        memory.merge("run", {"completed_steps": completed_steps})
        handoff_path = _write_handoff(
            project_path,
            decision,
            completed_steps=tuple(completed_steps),
            artifact_paths=tuple(artifact_paths),
            next_step=(
                "Continue the selected academic workflow."
                if index < step_count
                else "Review the generated Markdown artifact or start a module optimization pass."
            ),
            future_work=ACADEMIC_FUTURE_WORK if index == step_count else (),
        )
        trace.record_handoff(
            _relative_path(project_path, handoff_path),
            completed_steps=tuple(completed_steps),
            artifact_paths=tuple(artifact_paths),
            next_step=(
                "Continue the selected academic workflow."
                if index < step_count
                else "Review the generated Markdown artifact or start a module optimization pass."
            ),
        )
        yield AcademicProgressEvent(
            "agent",
            "complete",
            f"{agent.display_name} completed.",
            0.10 + (index / step_count) * 0.75,
            data={
                "step_id": step.step_id,
                "agent_id": agent.agent_id,
                "artifact_path": relative_output,
            },
        )

    final_output = _final_output_path(decision.workflow.workflow_id)
    typed_memory.add(
        kind="artifact",
        text=(
            f"Completed {decision.workflow.workflow_id} workflow and wrote "
            f"{final_output}."
        ),
        scope="project",
        metadata={
            "workflow_id": decision.workflow.workflow_id,
            "output_path": final_output,
            "agent_team": list(decision.agent_team),
        },
        run_id=run_id,
        workflow_id=decision.workflow.workflow_id,
        source_ref=final_output,
    )
    memory.merge(
        "run",
        {
            "completed_steps": completed_steps,
            "output_path": str(project_path / final_output),
        },
    )
    trace.record_workflow_complete(output_path=final_output)
    trace.write_summary(status="complete", output_path=final_output)
    yield AcademicProgressEvent(
        "export",
        "complete",
        "Academic multi-agent workflow completed.",
        1.0,
        data={
            "workflow_id": decision.workflow.workflow_id,
            "output_path": str(project_path / final_output),
            "project_dir": str(project_path),
        },
    )


def _prepare_project_dir(run_id: str, project_dir: str | Path | None) -> Path:
    if project_dir is None:
        safe_run_id = _safe_name(run_id) or "academic-agent"
        project_path = settings.workspaces_dir / f"{safe_run_id}-{uuid4().hex[:8]}"
    else:
        project_path = Path(project_dir)
    project_path = project_path.resolve()
    for subdir in (
        "agent_artifacts/outputs",
        "agent_artifacts/research",
        "agent_artifacts/retrieval",
        "agent_artifacts/reviews",
        "sources",
    ):
        (project_path / subdir).mkdir(parents=True, exist_ok=True)
    return project_path


def _select_workflow(request: Any) -> CoordinatorDecision:
    config = getattr(request, "agent_config", None) or {}
    workflow_id = None
    if isinstance(config, dict):
        configured = config.get("workflow")
        if configured:
            workflow_id = str(configured)
    intent = str(getattr(request, "instruction", None) or "")
    source_type = getattr(request, "source_type", None)
    return AcademicCoordinator().select_workflow(
        intent,
        workflow_id=workflow_id,
        source_type=str(source_type) if source_type else None,
        has_source=bool(getattr(request, "file_path", None)),
    )


def _build_external_runner(request: Any, trace: TraceRecorder) -> ExternalApiAcademicRoleRunner:
    provider_name = str(getattr(request, "provider", None) or "openai")
    api_key = str(getattr(request, "api_key", None) or "")
    model = str(getattr(request, "model", None) or "")
    if not api_key:
        raise ValueError("External API academic workflow requires api_key.")
    if not model:
        raise ValueError("External API academic workflow requires model.")

    from backend.llm import create_provider

    provider = create_provider(
        provider_name,
        api_key,
        base_url=getattr(request, "base_url", None),
        deepseek_settings=getattr(request, "deepseek_settings", None),
        openai_settings=getattr(request, "openai_settings", None),
    )
    return ExternalApiAcademicRoleRunner(
        client=ProviderRoleModelClient(provider),
        model=model,
        on_attempt=trace.record_harness_attempt,
    )


async def _build_source_context(request: Any, project_dir: Path) -> dict[str, str]:
    file_path = getattr(request, "file_path", None)
    source_type = getattr(request, "source_type", None)
    if not file_path or source_type not in {"pdf", "latex"}:
        return {"title": "Untitled Paper", "abstract": "", "markdown": ""}

    if source_type == "pdf":
        from backend.parser.pdf_parser import PDFParser

        parser = PDFParser()
    else:
        from backend.parser.latex_parser import LaTeXParser

        parser = LaTeXParser()

    async with heavy_stage_slot():
        paper = await parser.parse(Path(file_path), project_dir / "sources")
    markdown = paper.to_markdown()
    (project_dir / "source_paper.md").write_text(markdown, encoding="utf-8")
    return {
        "title": paper.title,
        "abstract": paper.abstract,
        "markdown": markdown[:24000],
    }


def _role_prompt(
    request: Any,
    *,
    decision: CoordinatorDecision,
    step_id: str,
    agent_display_name: str,
    source_context: dict[str, str],
    previous_outputs: list[tuple[str, str]],
    memory_context: str = "",
) -> str:
    return build_prompt(
        [
            PromptSection(
                "system",
                f"You are {agent_display_name} in a controlled academic multi-agent workflow.",
                10,
            ),
            PromptSection(
                "workflow",
                f"{decision.workflow.display_name}: {decision.workflow.description}",
                20,
            ),
            PromptSection("source", _source_block(source_context), 30),
            PromptSection("memory_context", memory_context, 35),
            PromptSection("previous_agent_outputs", _previous_block(previous_outputs), 40),
            PromptSection("user_request", str(getattr(request, "instruction", "") or ""), 50),
            PromptSection("task", _step_instruction(decision.workflow.workflow_id, step_id), 60),
            PromptSection(
                "contract",
                'Return JSON only: {"markdown": "# Heading\\n\\nConcise academic content."}',
                70,
            ),
        ]
    )


def _memory_context(
    memory: SQLiteMemoryService,
    request: Any,
    *,
    workflow_id: str,
    agent_id: str,
) -> str:
    hits = memory.search(
        MemoryQuery(
            text=str(getattr(request, "instruction", "") or ""),
            workflow_id=workflow_id,
            agent_id=agent_id,
            limit=8,
        )
    )
    if not hits:
        hits = memory.search(
            MemoryQuery(
                text=str(getattr(request, "instruction", "") or ""),
                workflow_id=workflow_id,
                limit=8,
            )
        )
    return MemoryContextBuilder(max_chars=1200).build(hits)


def _step_instruction(workflow_id: str, step_id: str) -> str:
    if step_id == "retrieval":
        return "List the most relevant related concepts, papers, or citation angles to inspect."
    if step_id == "research":
        return "Extract the paper-grounded facts needed by later agents."
    if step_id in {"writing", "answer"}:
        if workflow_id == "paper_summary":
            return "Write the final paper summary with problem, method, evidence, and contribution."
        if workflow_id == "literature_review":
            return "Synthesize related work themes and position the paper against them."
        return "Answer the user's question using only the available paper-grounded context."
    if step_id == "review":
        return "Review the final Markdown artifact for grounding, clarity, and missing caveats."
    return "Complete this workflow step in concise Markdown."


def _output_path(workflow_id: str, step_id: str, role: AgentRole) -> str:
    if step_id in {"writing", "answer"}:
        return _final_output_path(workflow_id)
    if role == AgentRole.RETRIEVAL:
        return "agent_artifacts/retrieval/notes.md"
    if role == AgentRole.RESEARCHER:
        return "agent_artifacts/research/findings.md"
    if role == AgentRole.REVIEWER:
        return f"agent_artifacts/reviews/{workflow_id}.md"
    return f"agent_artifacts/{step_id}/{step_id}.md"


def _final_output_path(workflow_id: str) -> str:
    return f"agent_artifacts/outputs/{workflow_id}.md"


def _tool_names(provider: LocalToolProvider, role: AgentRole) -> tuple[str, ...]:
    return tuple(tool.name for tool in provider.tools_for_role(role))


def _write_tool_name(role: AgentRole) -> str:
    if role == AgentRole.RETRIEVAL:
        return "write_retrieval_notes"
    if role == AgentRole.RESEARCHER:
        return "write_research"
    if role == AgentRole.ANSWERER:
        return "write_answer"
    if role == AgentRole.WRITER:
        return "write_markdown"
    if role == AgentRole.REVIEWER:
        return "write_review"
    raise ValueError(f"No academic artifact write tool for role: {role.value}")


def _write_handoff(
    project_dir: Path,
    decision: CoordinatorDecision,
    *,
    completed_steps: tuple[str, ...],
    artifact_paths: tuple[str, ...],
    next_step: str,
    future_work: tuple[str, ...] = (),
) -> Path:
    return HandoffWriter(project_dir).write(
        HandoffSnapshot(
            workflow_id=decision.workflow.workflow_id,
            workflow_name=decision.workflow.display_name,
            agent_team=decision.agent_team,
            completed_steps=completed_steps,
            artifact_paths=artifact_paths,
            next_step=next_step,
            future_work=future_work,
        )
    )


def _result_markdown(result: AgentResult) -> str:
    markdown = result.data.get("markdown")
    if not isinstance(markdown, str) or not markdown.strip():
        raise ValueError(f"{result.task_id} did not return markdown.")
    return markdown


def _raise_if_failed(
    result: AgentResult,
    *,
    trace: TraceRecorder | None = None,
    task: AgentTask | None = None,
) -> None:
    if not result.ok:
        failure = result.data.get("failure") if isinstance(result.data.get("failure"), dict) else None
        if trace is not None and task is not None:
            message = result.error or "Academic role failed."
            trace.record_role_error(task.task_id, task.role, message=message, failure=failure)
            trace.record_workflow_error(message=message, failure=failure)
            trace.write_summary(status="error", metadata={"failed_task_id": task.task_id})
        raise RuntimeError(result.error or "Academic role failed.")


def _raise_if_tool_failed(
    record: ToolExecutionRecord,
    *,
    trace: TraceRecorder,
    task: AgentTask,
) -> None:
    if record.result.ok:
        return
    stage = (
        "permission_denied"
        if record.permission.decision.value == "deny"
        else "tool_execution"
    )
    message = record.result.error or "Academic tool execution failed."
    failure = {"stage": stage, "message": message, "tool_name": record.call.name}
    trace.record_role_error(task.task_id, task.role, message=message, failure=failure)
    trace.record_workflow_error(message=message, failure=failure)
    trace.write_summary(
        status="error",
        metadata={"failed_task_id": task.task_id, "failed_tool": record.call.name},
    )
    raise RuntimeError(message)


def _result_attempts(result: AgentResult) -> int:
    return max(1, int(result.data.get("attempts") or 1))


def _relative_path(project_dir: Path, path: str | Path) -> str:
    candidate = Path(path)
    if not candidate.is_absolute():
        return str(candidate).replace("\\", "/")
    try:
        return str(candidate.resolve().relative_to(project_dir.resolve())).replace("\\", "/")
    except ValueError:
        return str(candidate)


def _source_block(source_context: dict[str, str]) -> str:
    title = source_context.get("title") or "Untitled Paper"
    abstract = source_context.get("abstract") or ""
    markdown = source_context.get("markdown") or ""
    return f"# {title}\n\n## Abstract\n{abstract}\n\n## Parsed Paper\n{markdown}"


def _previous_block(previous_outputs: list[tuple[str, str]]) -> str:
    if not previous_outputs:
        return "No previous agent output yet."
    return "\n\n".join(f"### {step_id}\n\n{content}" for step_id, content in previous_outputs)


def _default_markdown(task: AgentTask) -> str:
    workflow_id = str(task.metadata.get("workflow_id") or "")
    step_id = str(task.metadata.get("step_id") or task.task_id)
    if step_id == "retrieval":
        return "# Retrieval Notes\n\n- Related work and citation angles should be checked here."
    if step_id == "research":
        return "# Research Findings\n\n- The source paper should be grounded before final writing."
    if step_id == "review":
        return "# Review\n\n- The generated academic artifact is coherent for the MVP baseline."
    if workflow_id == "paper_summary":
        return (
            "# Paper Summary\n\n"
            "## Core Idea\n\n"
            "This MVP summary is generated by the Writing Agent.\n\n"
            "## Evidence\n\n"
            "- Source: shared paper context and research findings from earlier agents."
        )
    if workflow_id == "literature_review":
        return (
            "# Literature Review\n\n"
            "## Themes\n\n"
            "This MVP review groups related work into inspectable themes.\n\n"
            "## Evidence\n\n"
            "- Source: retrieval notes and research findings produced in this run."
        )
    if workflow_id == "paper_qa":
        return (
            "# Paper Q&A\n\n"
            "## Answer\n\n"
            "This MVP answer is grounded in the shared agent context.\n\n"
            "## Evidence\n\n"
            "- Source: retrieval notes, research findings, and prior agent outputs."
        )
    return "# Academic Artifact\n\nGenerated by the academic multi-agent MVP."


def _safe_name(value: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_.-]+", "-", value).strip("-").lower()
