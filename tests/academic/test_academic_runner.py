from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from backend.academic.runner import (
    ExternalApiAcademicRoleRunner,
    FakeAcademicRoleRunner,
    run_academic_workflow,
)
from backend.agent_runtime.eval import EvalRunner
from backend.agent_runtime.harness import RetryPolicy
from backend.agent_runtime.task import AgentRole, AgentTask
from backend.agent_runtime.trace import read_trace_events


class FakeAcademicClient:
    def __init__(self, payloads):
        self.payloads = list(payloads)
        self.calls = []

    async def complete_json(self, *, role, prompt, model, temperature=0.2, max_tokens=None):
        self.calls.append({"role": role, "prompt": prompt, "model": model})
        return self.payloads.pop(0)


def _request(workflow_id: str, instruction: str) -> SimpleNamespace:
    return SimpleNamespace(
        job_id=f"job-{workflow_id}",
        instruction=instruction,
        agent_config={"workflow": workflow_id},
        file_path=None,
        source_type=None,
        provider="openai",
        model="fake-model",
        api_key="",
        base_url=None,
    )


def _task(tmp_path: Path) -> AgentTask:
    return AgentTask(
        "writing",
        AgentRole.WRITER,
        tmp_path,
        "Write academic markdown.",
        ["agent_artifacts/outputs/paper_summary.md"],
    )


@pytest.mark.asyncio
async def test_external_academic_runner_retries_missing_markdown_once(tmp_path: Path) -> None:
    client = FakeAcademicClient([{"summary": "wrong"}, {"markdown": "# OK"}])
    runner = ExternalApiAcademicRoleRunner(client=client, model="gpt-test")

    result = await runner.run(_task(tmp_path))

    assert result.ok is True
    assert result.data["markdown"] == "# OK"
    assert result.data["attempts"] == 2
    assert len(client.calls) == 2
    assert "## output_correction" in client.calls[1]["prompt"]


@pytest.mark.asyncio
async def test_external_academic_runner_emits_harness_attempt_events(tmp_path: Path) -> None:
    attempts = []
    client = FakeAcademicClient([{"markdown": "# OK"}])
    runner = ExternalApiAcademicRoleRunner(
        client=client,
        model="gpt-test",
        on_attempt=attempts.append,
    )

    result = await runner.run(_task(tmp_path))

    assert result.ok is True
    assert attempts[0]["task_id"] == "writing"
    assert attempts[0]["status"] == "complete"


@pytest.mark.asyncio
async def test_external_academic_runner_returns_structured_failure_for_missing_markdown(
    tmp_path: Path,
) -> None:
    client = FakeAcademicClient([{"summary": "wrong"}])
    runner = ExternalApiAcademicRoleRunner(
        client=client,
        model="gpt-test",
        retry_policy=RetryPolicy(max_attempts=1),
    )

    result = await runner.run(_task(tmp_path))

    assert result.ok is False
    assert result.data["failure"]["stage"] == "payload_validation"
    assert result.data["failure"]["raw_payload"] == {"summary": "wrong"}
    assert result.data["failure"]["metadata"]["missing_fields"] == ["markdown"]


@pytest.mark.asyncio
async def test_summary_workflow_runs_through_academic_runtime(tmp_path: Path) -> None:
    request = _request("paper_summary", "Summarize the paper's method and contribution.")

    events = [
        event
        async for event in run_academic_workflow(
            request,
            project_dir=tmp_path,
            runner=FakeAcademicRoleRunner(),
        )
    ]

    output_path = tmp_path / "agent_artifacts" / "outputs" / "paper_summary.md"
    memory_path = tmp_path / "agent_artifacts" / "memory" / "run.json"
    handoff_path = tmp_path / "agent_artifacts" / "HANDOFF.md"

    assert events[-1].stage == "export"
    assert events[-1].status == "complete"
    assert events[-1].data["output_path"] == str(output_path)
    assert output_path.read_text(encoding="utf-8").startswith("# Paper Summary")
    assert json.loads(memory_path.read_text(encoding="utf-8"))["workflow_id"] == "paper_summary"
    assert "paper_summary" in handoff_path.read_text(encoding="utf-8")


@pytest.mark.asyncio
async def test_academic_workflow_handoff_records_future_work(tmp_path: Path) -> None:
    request = _request("paper_summary", "Summarize this paper.")

    events = [
        event
        async for event in run_academic_workflow(
            request,
            project_dir=tmp_path,
            runner=FakeAcademicRoleRunner(),
        )
    ]

    handoff_text = (tmp_path / "agent_artifacts" / "HANDOFF.md").read_text(encoding="utf-8")

    assert events[-1].status == "complete"
    assert "## Future Work" in handoff_text
    assert "Role-level resume" in handoff_text
    assert "step-level recovery/replan" in handoff_text
    assert "LLM-assisted hybrid intent router" in handoff_text
    assert "Controlled parallel slide build/review" in handoff_text
    assert "Evaluator-optimizer loop" in handoff_text
    assert handoff_text.count("Worth introducing when") >= 9


@pytest.mark.asyncio
async def test_academic_workflow_writes_trace_summary(tmp_path: Path) -> None:
    request = _request("paper_summary", "Summarize this paper.")

    events = [
        event
        async for event in run_academic_workflow(
            request,
            project_dir=tmp_path,
            runner=FakeAcademicRoleRunner(),
        )
    ]

    summary = json.loads(
        (tmp_path / "agent_artifacts" / "trace" / "summary.json").read_text(encoding="utf-8")
    )

    assert events[-1].status == "complete"
    assert summary["workflow_id"] == "paper_summary"
    assert summary["status"] == "complete"
    assert "researcher" in summary["roles_run"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("workflow_id", "instruction", "heading"),
    [
        ("literature_review", "Find related work for this research topic.", "# Literature Review"),
        ("paper_qa", "Answer the experimental setup question.", "# Paper Q&A"),
    ],
)
async def test_other_academic_workflows_write_markdown_artifacts(
    tmp_path: Path,
    workflow_id: str,
    instruction: str,
    heading: str,
) -> None:
    request = _request(workflow_id, instruction)

    events = [
        event
        async for event in run_academic_workflow(
            request,
            project_dir=tmp_path / workflow_id,
            runner=FakeAcademicRoleRunner(),
        )
    ]

    output_path = tmp_path / workflow_id / "agent_artifacts" / "outputs" / f"{workflow_id}.md"

    assert events[-1].status == "complete"
    assert events[-1].data["workflow_id"] == workflow_id
    assert output_path.read_text(encoding="utf-8").startswith(heading)


@pytest.mark.asyncio
async def test_academic_workflow_trace_includes_planner_metadata(tmp_path: Path) -> None:
    request = _request("paper_summary", "Summarize this paper.")

    events = [
        event
        async for event in run_academic_workflow(
            request,
            project_dir=tmp_path,
            runner=FakeAcademicRoleRunner(),
        )
    ]

    rows = [
        json.loads(line)
        for line in (tmp_path / "agent_artifacts" / "trace" / "events.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
    ]
    workflow_start = next(
        row for row in rows if row["event_type"] == "workflow" and row["status"] == "started"
    )

    assert events[-1].status == "complete"
    assert workflow_start["metadata"]["planner_confidence"] == 1.0
    assert workflow_start["metadata"]["planner_reason"] == "Selected explicit workflow 'paper_summary'."
    assert workflow_start["metadata"]["planner_candidate_scores"]


@pytest.mark.asyncio
async def test_academic_workflow_records_tool_events_for_artifact_writes(tmp_path: Path) -> None:
    request = _request("paper_summary", "Summarize this paper.")

    events = [
        event
        async for event in run_academic_workflow(
            request,
            project_dir=tmp_path,
            runner=FakeAcademicRoleRunner(),
        )
    ]

    tool_events = [
        event
        for event in read_trace_events(tmp_path)
        if event.event_type == "tool" and event.status == "complete"
    ]

    assert events[-1].status == "complete"
    assert any(event.metadata["tool_name"] == "write_markdown" for event in tool_events)


@pytest.mark.asyncio
async def test_academic_workflow_default_output_passes_evidence_check(tmp_path: Path) -> None:
    request = _request("paper_summary", "Summarize this paper.")

    events = [
        event
        async for event in run_academic_workflow(
            request,
            project_dir=tmp_path,
            runner=FakeAcademicRoleRunner(),
        )
    ]

    report = EvalRunner(tmp_path).evaluate()
    evidence_check = next(
        check for check in report.checks if check.name == "evidence.grounding_markers"
    )

    assert events[-1].status == "complete"
    assert evidence_check.passed is True


@pytest.mark.asyncio
async def test_paper_qa_answer_step_uses_answerer_tool(tmp_path: Path) -> None:
    request = _request("paper_qa", "What was the experimental setup?")

    events = [
        event
        async for event in run_academic_workflow(
            request,
            project_dir=tmp_path,
            runner=FakeAcademicRoleRunner(),
        )
    ]

    trace_events = read_trace_events(tmp_path)
    role_events = [
        event
        for event in trace_events
        if event.event_type == "role" and event.task_id == "answer"
    ]
    tool_events = [
        event
        for event in trace_events
        if event.event_type == "tool" and event.task_id == "answer"
    ]

    assert events[-1].status == "complete"
    assert any(event.role == AgentRole.ANSWERER for event in role_events)
    assert any(event.metadata["tool_name"] == "write_answer" for event in tool_events)
