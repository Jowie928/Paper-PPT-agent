import json
from dataclasses import dataclass
from pathlib import Path

import pytest

from backend.agent_runtime.memory import MemoryQuery, SQLiteMemoryService
from backend.workflows.paper_ppt.orchestrator import run_paper_ppt_agent_mvp
from backend.workflows.paper_ppt.runner import FakeRoleRunner


@dataclass
class DummyRequest:
    job_id: str = "job-1"
    canvas_format: str = "ppt169"
    num_pages: int = 2
    instruction: str = "Make a concise paper summary."
    language: str = "zh"
    detail_level: str = "normal"


@pytest.mark.asyncio
async def test_mvp_orchestrator_writes_artifacts_and_completes(tmp_path: Path) -> None:
    events = []

    async for event in run_paper_ppt_agent_mvp(
        DummyRequest(),
        project_dir=tmp_path,
        runner_factory=lambda store: FakeRoleRunner(store),
        export=False,
    ):
        events.append(event)

    assert events[-1].stage == "export"
    assert events[-1].status == "complete"
    assert (tmp_path / "agent_artifacts" / "research" / "findings.json").exists()
    assert (tmp_path / "agent_artifacts" / "storyboard" / "slide_specs.json").exists()
    assert (tmp_path / "agent_artifacts" / "reviews" / "slide_001_round_0.json").exists()
    assert (tmp_path / "svg_output" / "slide_001.svg").exists()
    assert (tmp_path / "svg_output" / "slide_002.svg").exists()
    assert (tmp_path / "notes" / "slide_001.md").exists()


@pytest.mark.asyncio
async def test_mvp_orchestrator_uses_supported_progress_stages(tmp_path: Path) -> None:
    events = [
        event
        async for event in run_paper_ppt_agent_mvp(
            DummyRequest(),
            project_dir=tmp_path,
            runner_factory=lambda store: FakeRoleRunner(store),
            export=False,
        )
    ]

    assert {event.stage for event in events} <= {"agent", "export"}
    assert any(event.data and event.data.get("phase") == "research" for event in events)


@pytest.mark.asyncio
async def test_mvp_orchestrator_exports_pptx_with_fake_runner(tmp_path: Path) -> None:
    events = [
        event
        async for event in run_paper_ppt_agent_mvp(
            DummyRequest(num_pages=1),
            project_dir=tmp_path,
            runner_factory=lambda store: FakeRoleRunner(store),
            export=True,
        )
    ]

    output_path = tmp_path / "exports" / "presentation_agent_mvp.pptx"

    assert events[-1].stage == "export"
    assert events[-1].status == "complete"
    assert events[-1].data["output_path"] == str(output_path)
    assert output_path.exists()

    service = SQLiteMemoryService(tmp_path)
    hits = service.search(
        MemoryQuery(
            text="paper to ppt workflow completed",
            workflow_id="paper_to_ppt",
        )
    )
    assert any(hit.item.kind == "artifact" for hit in hits)


@pytest.mark.asyncio
async def test_mvp_orchestrator_records_runtime_memory_and_handoff(tmp_path: Path) -> None:
    events = [
        event
        async for event in run_paper_ppt_agent_mvp(
            DummyRequest(),
            project_dir=tmp_path,
            runner_factory=lambda store: FakeRoleRunner(store),
            export=False,
        )
    ]

    run_memory = tmp_path / "agent_artifacts" / "memory" / "run.json"
    handoff = tmp_path / "agent_artifacts" / "HANDOFF.md"

    assert run_memory.exists()
    assert '"workflow_id": "paper_to_ppt"' in run_memory.read_text(encoding="utf-8")
    assert handoff.exists()
    assert "paper_to_ppt" in handoff.read_text(encoding="utf-8")
    assert any(
        event.data and event.data.get("workflow_id") == "paper_to_ppt"
        for event in events
    )


@pytest.mark.asyncio
async def test_paper_ppt_workflow_writes_trace_summary(tmp_path: Path) -> None:
    events = [
        event
        async for event in run_paper_ppt_agent_mvp(
            DummyRequest(num_pages=1),
            project_dir=tmp_path,
            runner_factory=lambda store: FakeRoleRunner(store),
            export=False,
        )
    ]

    summary_path = tmp_path / "agent_artifacts" / "trace" / "summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8"))

    assert events[-1].status == "complete"
    assert summary["workflow_id"] == "paper_to_ppt"
    assert summary["status"] == "complete"
    assert {"researcher", "storyboarder", "slide_builder", "reviewer"} <= set(
        summary["roles_run"]
    )


@pytest.mark.asyncio
async def test_paper_ppt_workflow_trace_includes_planner_metadata(tmp_path: Path) -> None:
    events = [
        event
        async for event in run_paper_ppt_agent_mvp(
            DummyRequest(num_pages=1),
            project_dir=tmp_path,
            runner_factory=lambda store: FakeRoleRunner(store),
            export=False,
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
    assert workflow_start["metadata"]["planner_reason"] == "Selected explicit workflow 'paper_to_ppt'."
    assert workflow_start["metadata"]["planner_candidate_scores"]
