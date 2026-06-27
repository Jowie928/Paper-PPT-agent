from pathlib import Path
from types import SimpleNamespace

import pytest

from backend.academic.runner import FakeAcademicRoleRunner, run_academic_workflow
from backend.agent_runtime.memory import MemoryQuery, SQLiteMemoryService
from backend.agent_runtime.task import AgentResult, AgentTask


def _request(workflow_id: str) -> SimpleNamespace:
    return SimpleNamespace(
        job_id=f"job-{workflow_id}",
        instruction="Summarize this paper concisely.",
        agent_config={"workflow": workflow_id},
        file_path=None,
        source_type=None,
        provider="openai",
        model="fake",
        api_key="",
        base_url=None,
    )


class CapturingAcademicRoleRunner:
    def __init__(self) -> None:
        self.prompts: list[str] = []

    async def run(self, task: AgentTask) -> AgentResult:
        self.prompts.append(task.prompt)
        return AgentResult(
            task.task_id,
            task.role,
            True,
            data={"markdown": f"# {task.task_id}\n\nCaptured output."},
        )


@pytest.mark.asyncio
async def test_academic_runner_writes_workflow_memory_items(tmp_path: Path) -> None:
    request = _request("paper_summary")

    events = [
        event
        async for event in run_academic_workflow(
            request,
            project_dir=tmp_path,
            runner=FakeAcademicRoleRunner(),
        )
    ]

    service = SQLiteMemoryService(tmp_path)
    hits = service.search(
        MemoryQuery(
            text="paper summary workflow completed",
            workflow_id="paper_summary",
        )
    )

    assert events[-1].status == "complete"
    assert any(hit.item.kind == "artifact" for hit in hits)
    assert any(hit.item.workflow_id == "paper_summary" for hit in hits)


@pytest.mark.asyncio
async def test_academic_runner_injects_bounded_memory_context(tmp_path: Path) -> None:
    service = SQLiteMemoryService(tmp_path)
    service.add(
        kind="procedure",
        text=("Summarize this paper concisely with citation grounding. " * 80),
        scope="project",
        workflow_id="paper_summary",
    )
    runner = CapturingAcademicRoleRunner()

    events = [
        event
        async for event in run_academic_workflow(
            _request("paper_summary"),
            project_dir=tmp_path,
            runner=runner,
        )
    ]

    assert events[-1].status == "complete"
    assert runner.prompts
    prompt = runner.prompts[0]
    memory_context = prompt.split("## memory_context\n\n", 1)[1].split(
        "\n\n## previous_agent_outputs",
        1,
    )[0]
    assert "## Memory Context" in memory_context
    assert "procedure" in memory_context
    assert len(memory_context) <= 1200
