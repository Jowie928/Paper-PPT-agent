from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from backend.academic.coordinator import AcademicCoordinator, CoordinatorDecision
from backend.agent_runtime.handoff import HandoffSnapshot, HandoffWriter
from backend.agent_runtime.llm import ProviderRoleModelClient
from backend.agent_runtime.memory import FileMemoryStore, SQLiteMemoryService
from backend.agent_runtime.prompts import PromptSection, build_prompt
from backend.agent_runtime.task import AgentRole, AgentTask
from backend.agent_runtime.tool_provider import LocalToolProvider
from backend.agent_runtime.trace import TraceRecorder
from backend.config import settings
from backend.generator.project_manager import get_notes, get_svg_files, init_project
from backend.generator.svg_finalize import finalize_project
from backend.generator.svg_to_pptx import create_pptx
from backend.runtime import aoffload
from backend.runtime.resource_gates import heavy_stage_slot
from backend.workflows.paper_ppt.artifacts import PaperPPTArtifactStore
from backend.workflows.paper_ppt.runner import ExternalApiRoleRunner


@dataclass(frozen=True)
class PaperPPTProgressEvent:
    stage: str
    status: str
    message: str = ""
    progress: float = 0.0
    data: dict[str, Any] | None = None


class RoleRunner(Protocol):
    async def run(self, task: AgentTask):
        ...


RunnerFactory = Callable[[PaperPPTArtifactStore], RoleRunner]


async def run_paper_ppt_agent_mvp(
    request: Any,
    *,
    project_dir: str | Path | None = None,
    runner_factory: RunnerFactory | None = None,
    export: bool = True,
) -> AsyncIterator[PaperPPTProgressEvent]:
    run_id = str(getattr(request, "job_id", None) or "paper-ppt-agent")
    total_slides = max(1, int(getattr(request, "num_pages", None) or 2))
    project_path = _prepare_project_dir(request, project_dir)
    store = PaperPPTArtifactStore(project_path, run_id=run_id)
    store.initialize(total_slides=total_slides)
    coordinator_decision = _select_workflow(request)
    trace = TraceRecorder(
        project_path,
        run_id=run_id,
        workflow_id=coordinator_decision.workflow.workflow_id,
    )
    planner_metadata = (
        coordinator_decision.planner.trace_metadata()
        if coordinator_decision.planner is not None
        else {}
    )
    trace.record_workflow_started(
        metadata={
            "workflow_name": coordinator_decision.workflow.display_name,
            "agent_team": list(coordinator_decision.agent_team),
            "coordinator_reason": coordinator_decision.reason,
            "project_dir": str(project_path),
            "source_type": getattr(request, "source_type", None),
            "total_slides": total_slides,
            **planner_metadata,
        }
    )
    memory = FileMemoryStore(project_path)
    typed_memory = SQLiteMemoryService(project_path)
    tool_provider = LocalToolProvider()
    memory.write(
        "run",
        {
            "run_id": run_id,
            "workflow_id": coordinator_decision.workflow.workflow_id,
            "workflow_name": coordinator_decision.workflow.display_name,
            "agent_team": list(coordinator_decision.agent_team),
            "coordinator_reason": coordinator_decision.reason,
        },
    )
    memory.write(
        "project",
        {
            "canvas_format": getattr(request, "canvas_format", "ppt169"),
            "target_slides": total_slides,
        },
    )
    runner = runner_factory(store) if runner_factory else _build_external_runner(request, store, trace)

    yield PaperPPTProgressEvent(
        "agent",
        "started",
        "Preparing Paper-PPT agent workspace.",
        0.02,
        data={
            "phase": "prepare",
            "project_dir": str(project_path),
            "workflow_id": coordinator_decision.workflow.workflow_id,
            "agent_team": coordinator_decision.agent_team,
        },
    )
    source_context = await _build_source_context(request, project_path)
    yield PaperPPTProgressEvent(
        "agent",
        "complete",
        "Paper-PPT agent workspace ready.",
        0.08,
        data={"phase": "prepare"},
    )

    yield PaperPPTProgressEvent(
        "agent",
        "started",
        "Running Researcher.",
        0.10,
        data={"phase": "research"},
    )
    research_task = AgentTask(
        "research",
        AgentRole.RESEARCHER,
        project_path,
        _research_prompt(request, source_context),
        ["agent_artifacts/research/findings.json"],
        metadata={"tools": _tool_names(tool_provider, AgentRole.RESEARCHER)},
    )
    trace.record_role_started(
        research_task.task_id,
        research_task.role,
        expected_outputs=research_task.expected_outputs,
        metadata=research_task.metadata,
    )
    result = await runner.run(research_task)
    _raise_if_failed(result, trace=trace, task=research_task)
    trace.record_role_complete(
        research_task.task_id,
        research_task.role,
        artifact_paths=research_task.expected_outputs,
        attempts=_result_attempts(result),
    )
    findings = store.validate_research()
    trace.record_artifact(
        "agent_artifacts/research/findings.json",
        kind="json",
        message="Research artifact validated.",
    )
    yield PaperPPTProgressEvent(
        "agent",
        "complete",
        "Research artifacts validated.",
        0.25,
        data={"phase": "research", "findings": len(findings)},
    )
    memory.merge("run", {"completed_steps": ["research"]})
    handoff_path = _write_handoff(
        project_path,
        coordinator_decision,
        completed_steps=("research",),
        artifact_paths=("agent_artifacts/research/findings.json",),
        next_step="Run planning agent.",
    )
    trace.record_handoff(
        _relative_path(project_path, handoff_path),
        completed_steps=("research",),
        artifact_paths=("agent_artifacts/research/findings.json",),
        next_step="Run planning agent.",
    )

    yield PaperPPTProgressEvent(
        "agent",
        "started",
        "Running Storyboarder.",
        0.28,
        data={"phase": "storyboard"},
    )
    storyboard_task = AgentTask(
        "storyboard",
        AgentRole.STORYBOARDER,
        project_path,
        _storyboard_prompt(request, source_context, findings, total_slides),
        [
            "agent_artifacts/storyboard/deck_plan.json",
            "agent_artifacts/storyboard/slide_specs.json",
        ],
        metadata={
            "total_slides": total_slides,
            "tools": _tool_names(tool_provider, AgentRole.STORYBOARDER),
        },
    )
    trace.record_role_started(
        storyboard_task.task_id,
        storyboard_task.role,
        expected_outputs=storyboard_task.expected_outputs,
        metadata=storyboard_task.metadata,
    )
    result = await runner.run(storyboard_task)
    _raise_if_failed(result, trace=trace, task=storyboard_task)
    trace.record_role_complete(
        storyboard_task.task_id,
        storyboard_task.role,
        artifact_paths=storyboard_task.expected_outputs,
        attempts=_result_attempts(result),
    )
    slides = store.validate_storyboard(expected_slides=total_slides)
    trace.record_artifact(
        "agent_artifacts/storyboard/deck_plan.json",
        kind="json",
        message="Storyboard deck plan validated.",
    )
    trace.record_artifact(
        "agent_artifacts/storyboard/slide_specs.json",
        kind="json",
        message="Storyboard slide specs validated.",
    )
    yield PaperPPTProgressEvent(
        "agent",
        "complete",
        "Storyboard artifacts validated.",
        0.38,
        data={"phase": "storyboard", "total_slides": len(slides)},
    )
    memory.merge("run", {"completed_steps": ["research", "planning"]})
    handoff_path = _write_handoff(
        project_path,
        coordinator_decision,
        completed_steps=("research", "planning"),
        artifact_paths=(
            "agent_artifacts/research/findings.json",
            "agent_artifacts/storyboard/deck_plan.json",
            "agent_artifacts/storyboard/slide_specs.json",
        ),
        next_step="Build slide SVGs.",
    )
    trace.record_handoff(
        _relative_path(project_path, handoff_path),
        completed_steps=("research", "planning"),
        artifact_paths=(
            "agent_artifacts/research/findings.json",
            "agent_artifacts/storyboard/deck_plan.json",
            "agent_artifacts/storyboard/slide_specs.json",
        ),
        next_step="Build slide SVGs.",
    )

    yield PaperPPTProgressEvent(
        "agent",
        "started",
        "Building slide SVGs.",
        0.40,
        data={"phase": "build", "total_slides": total_slides},
    )
    for index, slide in enumerate(slides, start=1):
        slide_id = int(slide["slide_id"])
        task = AgentTask(
            f"slide-{slide_id}",
            AgentRole.SLIDE_BUILDER,
            project_path,
            _slide_prompt(request, source_context, slide),
            [f"svg_output/slide_{slide_id:03d}.svg"],
            metadata={**slide, "tools": _tool_names(tool_provider, AgentRole.SLIDE_BUILDER)},
        )
        trace.record_role_started(
            task.task_id,
            task.role,
            expected_outputs=task.expected_outputs,
            metadata=task.metadata,
        )
        result = await runner.run(task)
        _raise_if_failed(result, trace=trace, task=task)
        trace.record_role_complete(
            task.task_id,
            task.role,
            artifact_paths=task.expected_outputs,
            attempts=_result_attempts(result),
        )
        store.validate_slide_svg(slide_id)
        trace.record_artifact(
            f"svg_output/slide_{slide_id:03d}.svg",
            kind="svg",
            message=f"Slide {slide_id} SVG validated.",
        )
        yield PaperPPTProgressEvent(
            "agent",
            "progress",
            f"Built slide {index}/{total_slides}.",
            0.40 + (index / total_slides) * 0.25,
            data={"phase": "build", "page": slide_id},
        )
    yield PaperPPTProgressEvent(
        "agent",
        "complete",
        "Slide SVGs validated.",
        0.66,
        data={"phase": "build"},
    )
    memory.merge("run", {"completed_steps": ["research", "planning", "slide_build"]})

    yield PaperPPTProgressEvent(
        "agent",
        "started",
        "Reviewing slide SVGs.",
        0.68,
        data={"phase": "review"},
    )
    for index, slide in enumerate(slides, start=1):
        slide_id = int(slide["slide_id"])
        task = AgentTask(
            f"review-{slide_id}",
            AgentRole.REVIEWER,
            project_path,
            _review_prompt(slide_id),
            [f"agent_artifacts/reviews/slide_{slide_id:03d}_round_0.json"],
            metadata={
                "slide_id": slide_id,
                "tools": _tool_names(tool_provider, AgentRole.REVIEWER),
            },
        )
        trace.record_role_started(
            task.task_id,
            task.role,
            expected_outputs=task.expected_outputs,
            metadata=task.metadata,
        )
        result = await runner.run(task)
        _raise_if_failed(result, trace=trace, task=task)
        trace.record_role_complete(
            task.task_id,
            task.role,
            artifact_paths=task.expected_outputs,
            attempts=_result_attempts(result),
        )
        store.validate_review(slide_id)
        trace.record_artifact(
            f"agent_artifacts/reviews/slide_{slide_id:03d}_round_0.json",
            kind="json",
            message=f"Slide {slide_id} review validated.",
        )
        yield PaperPPTProgressEvent(
            "agent",
            "progress",
            f"Reviewed slide {index}/{total_slides}.",
            0.68 + (index / total_slides) * 0.08,
            data={"phase": "review", "page": slide_id},
        )
    yield PaperPPTProgressEvent(
        "agent",
        "complete",
        "Review passed.",
        0.78,
        data={"phase": "review"},
    )
    memory.merge(
        "run",
        {"completed_steps": ["research", "planning", "slide_build", "review"]},
    )
    handoff_path = _write_handoff(
        project_path,
        coordinator_decision,
        completed_steps=("research", "planning", "slide_build", "review"),
        artifact_paths=(
            "agent_artifacts/research/findings.json",
            "agent_artifacts/storyboard/deck_plan.json",
            "agent_artifacts/storyboard/slide_specs.json",
            "svg_output",
            "agent_artifacts/reviews",
        ),
        next_step="Export the deck.",
    )
    trace.record_handoff(
        _relative_path(project_path, handoff_path),
        completed_steps=("research", "planning", "slide_build", "review"),
        artifact_paths=(
            "agent_artifacts/research/findings.json",
            "agent_artifacts/storyboard/deck_plan.json",
            "agent_artifacts/storyboard/slide_specs.json",
            "svg_output",
            "agent_artifacts/reviews",
        ),
        next_step="Export the deck.",
    )

    if not export:
        trace.record_workflow_complete(
            message="Paper-PPT agent workflow completed without PPTX export.",
            metadata={"export": False},
        )
        trace.write_summary(status="complete", metadata={"export": False})
        yield PaperPPTProgressEvent(
            "export",
            "complete",
            "Paper-PPT agent workflow completed without PPTX export.",
            1.0,
            data={"project_dir": str(project_path)},
        )
        return

    trace.record_export("started", message="Finalizing SVGs.", metadata={"phase": "postprocess"})
    yield PaperPPTProgressEvent("postprocess", "started", "Finalizing SVGs.", 0.82)
    async with heavy_stage_slot():
        stats = await aoffload(finalize_project, project_path)
    trace.record_export(
        "complete",
        message="SVG finalization completed.",
        metadata={"phase": "postprocess", "stats": stats},
    )
    yield PaperPPTProgressEvent(
        "postprocess",
        "complete",
        f"Processed {stats.get('total_files', 0)} files.",
        0.90,
    )

    trace.record_export("started", message="Exporting PowerPoint.", metadata={"phase": "export"})
    yield PaperPPTProgressEvent("export", "started", "Exporting PowerPoint.", 0.92)
    svg_files = get_svg_files(project_path, source="final")
    notes = get_notes(project_path, svg_files)
    output_path = project_path / "exports" / "presentation_agent_mvp.pptx"
    async with heavy_stage_slot():
        await aoffload(
            create_pptx,
            svg_files,
            output_path,
            getattr(request, "canvas_format", "ppt169"),
            notes,
        )
    output_relative = _relative_path(project_path, output_path)
    trace.record_export(
        "complete",
        output_path=output_relative,
        message="PowerPoint export completed.",
        metadata={"phase": "export"},
    )
    trace.record_artifact(output_relative, kind="pptx", message="PPTX export exists.")
    yield PaperPPTProgressEvent(
        "export",
        "complete",
        "Paper-PPT agent deck generated.",
        1.0,
        data={"output_path": str(output_path), "project_dir": str(project_path)},
    )
    typed_memory.add(
        kind="artifact",
        text=(
            "Completed paper_to_ppt workflow and wrote "
            f"{output_path}."
        ),
        scope="project",
        metadata={
            "workflow_id": coordinator_decision.workflow.workflow_id,
            "output_path": str(output_path),
            "agent_team": list(coordinator_decision.agent_team),
        },
        run_id=run_id,
        workflow_id=coordinator_decision.workflow.workflow_id,
        source_ref=str(output_path),
    )
    memory.merge(
        "run",
        {
            "completed_steps": [
                "research",
                "planning",
                "slide_build",
                "review",
                "export",
            ],
            "output_path": str(output_path),
        },
    )
    handoff_path = _write_handoff(
        project_path,
        coordinator_decision,
        completed_steps=("research", "planning", "slide_build", "review", "export"),
        artifact_paths=(
            "agent_artifacts/research/findings.json",
            "agent_artifacts/storyboard/deck_plan.json",
            "agent_artifacts/storyboard/slide_specs.json",
            "svg_output",
            "agent_artifacts/reviews",
            str(output_path),
        ),
        next_step="Review the generated PPTX or start another academic workflow.",
    )
    trace.record_handoff(
        _relative_path(project_path, handoff_path),
        completed_steps=("research", "planning", "slide_build", "review", "export"),
        artifact_paths=(
            "agent_artifacts/research/findings.json",
            "agent_artifacts/storyboard/deck_plan.json",
            "agent_artifacts/storyboard/slide_specs.json",
            "svg_output",
            "agent_artifacts/reviews",
            output_relative,
        ),
        next_step="Review the generated PPTX or start another academic workflow.",
    )
    trace.record_workflow_complete(output_path=output_relative, metadata={"export": True})
    trace.write_summary(status="complete", output_path=output_relative, metadata={"export": True})


def _prepare_project_dir(request: Any, project_dir: str | Path | None) -> Path:
    if project_dir is None:
        return init_project(
            name="paper_ppt_agent_mvp",
            canvas_format=getattr(request, "canvas_format", "ppt169"),
            base_dir=settings.workspaces_dir,
        )
    project_path = Path(project_dir).resolve()
    project_path.mkdir(parents=True, exist_ok=True)
    for subdir in ("svg_output", "svg_final", "notes", "exports", "sources"):
        (project_path / subdir).mkdir(exist_ok=True)
    return project_path


def _select_workflow(request: Any) -> CoordinatorDecision:
    config = getattr(request, "agent_config", None) or {}
    workflow_id = "paper_to_ppt"
    if isinstance(config, dict):
        configured = config.get("workflow")
        if configured == "paper_ppt_mvp":
            workflow_id = "paper_to_ppt"
        elif configured:
            workflow_id = str(configured)
    intent = str(getattr(request, "instruction", None) or "paper to ppt")
    return AcademicCoordinator().select_workflow(intent, workflow_id=workflow_id)


def _tool_names(provider: LocalToolProvider, role: AgentRole) -> tuple[str, ...]:
    return tuple(tool.name for tool in provider.tools_for_role(role))


def _write_handoff(
    project_dir: Path,
    decision: CoordinatorDecision,
    *,
    completed_steps: tuple[str, ...],
    artifact_paths: tuple[str, ...],
    next_step: str,
) -> Path:
    return HandoffWriter(project_dir).write(
        HandoffSnapshot(
            workflow_id=decision.workflow.workflow_id,
            workflow_name=decision.workflow.display_name,
            agent_team=decision.agent_team,
            completed_steps=completed_steps,
            artifact_paths=artifact_paths,
            next_step=next_step,
        )
    )


def _build_external_runner(
    request: Any,
    store: PaperPPTArtifactStore,
    trace: TraceRecorder,
) -> ExternalApiRoleRunner:
    provider_name = str(getattr(request, "provider", None) or "openai")
    api_key = str(getattr(request, "api_key", None) or "")
    model = str(getattr(request, "model", None) or "")
    if not api_key:
        raise ValueError("External API agent workflow requires api_key.")
    if not model:
        raise ValueError("External API agent workflow requires model.")

    from backend.llm import create_provider

    provider = create_provider(
        provider_name,
        api_key,
        base_url=getattr(request, "base_url", None),
        deepseek_settings=getattr(request, "deepseek_settings", None),
        openai_settings=getattr(request, "openai_settings", None),
    )
    return ExternalApiRoleRunner(
        store,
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


def _research_prompt(request: Any, source_context: dict[str, str]) -> str:
    return build_prompt(
        [
            PromptSection(
                "system",
                "You are the Researcher in a Paper-PPT multi-agent workflow.",
                10,
            ),
            PromptSection(
                "source",
                _source_block(source_context),
                20,
            ),
            PromptSection(
                "user_request",
                str(getattr(request, "instruction", "") or ""),
                30,
            ),
            PromptSection(
                "contract",
                (
                    "Return JSON only: {\"findings\": [{\"id\": \"f1\", "
                    "\"summary\": \"...\", \"evidence\": []}]}. Include at least one finding."
                ),
                40,
            ),
        ]
    )


def _storyboard_prompt(
    request: Any,
    source_context: dict[str, str],
    findings: list[dict[str, Any]],
    total_slides: int,
) -> str:
    return build_prompt(
        [
            PromptSection("system", "You are the Storyboarder for a Paper-PPT deck.", 10),
            PromptSection("source", _source_block(source_context), 20),
            PromptSection("research_findings", str(findings), 30),
            PromptSection(
                "contract",
                (
                    f"Return JSON only with deck_plan and exactly {total_slides} slides: "
                    "{\"deck_plan\": {\"title\": \"...\", \"target_slide_count\": N}, "
                    "\"slides\": [{\"slide_id\": 1, \"title\": \"...\", "
                    "\"key_message\": \"...\"}]}."
                ),
                40,
            ),
        ]
    )


def _slide_prompt(request: Any, source_context: dict[str, str], slide: dict[str, Any]) -> str:
    return build_prompt(
        [
            PromptSection("system", "You are the SlideBuilder for a Paper-PPT deck.", 10),
            PromptSection("slide_spec", str(slide), 20),
            PromptSection("source", _source_block(source_context), 30),
            PromptSection(
                "contract",
                (
                    "Return JSON only: {\"slide_id\": <number>, \"svg\": \"<svg ...></svg>\", "
                    "\"notes\": \"speaker notes\"}. SVG must be complete and valid."
                ),
                40,
            ),
        ]
    )


def _review_prompt(slide_id: int) -> str:
    return build_prompt(
        [
            PromptSection("system", "You are the Reviewer for a Paper-PPT deck.", 10),
            PromptSection(
                "contract",
                (
                    f"Review slide {slide_id}. Return JSON only: "
                    "{\"slide_id\": <number>, \"passed\": true, \"issues\": [], "
                    "\"summary\": \"...\"}."
                ),
                20,
            ),
        ]
    )


def _source_block(source_context: dict[str, str]) -> str:
    title = source_context.get("title") or "Untitled Paper"
    abstract = source_context.get("abstract") or ""
    markdown = source_context.get("markdown") or ""
    return f"# {title}\n\n## Abstract\n{abstract}\n\n## Parsed Paper\n{markdown}"


def _raise_if_failed(
    result: Any,
    *,
    trace: TraceRecorder | None = None,
    task: AgentTask | None = None,
) -> None:
    if not getattr(result, "ok", False):
        failure = None
        data = getattr(result, "data", None)
        if isinstance(data, dict) and isinstance(data.get("failure"), dict):
            failure = data["failure"]
        if trace is not None and task is not None:
            message = str(getattr(result, "error", None) or "Agent role failed.")
            trace.record_role_error(
                task.task_id,
                task.role,
                message=message,
                failure=failure,
            )
            trace.record_workflow_error(message=message, failure=failure)
            trace.write_summary(status="error", metadata={"failed_task_id": task.task_id})
        raise RuntimeError(str(getattr(result, "error", None) or "Agent role failed."))


def _result_attempts(result: Any) -> int:
    data = getattr(result, "data", None)
    if not isinstance(data, dict):
        return 1
    return max(1, int(data.get("attempts") or 1))


def _relative_path(project_dir: Path, path: str | Path) -> str:
    candidate = Path(path)
    if not candidate.is_absolute():
        return str(candidate).replace("\\", "/")
    try:
        return str(candidate.resolve().relative_to(project_dir.resolve())).replace("\\", "/")
    except ValueError:
        return str(candidate)
