from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from backend.academic.runner import FakeAcademicRoleRunner, run_academic_workflow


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
