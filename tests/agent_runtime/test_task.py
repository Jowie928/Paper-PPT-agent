from pathlib import Path

from backend.agent_runtime.events import AgentEvent
from backend.agent_runtime.task import AgentResult, AgentRole, AgentRunContext, AgentTask


def test_agent_task_normalizes_project_dir_and_expected_outputs(tmp_path: Path) -> None:
    task = AgentTask(
        task_id="research-1",
        role=AgentRole.RESEARCHER,
        project_dir=tmp_path,
        prompt="Read the paper.",
        expected_outputs=["agent_artifacts/research/findings.json"],
    )

    assert task.project_dir == tmp_path.resolve()
    assert task.expected_outputs == ("agent_artifacts/research/findings.json",)


def test_agent_result_derives_status_from_ok_flag() -> None:
    ok_result = AgentResult(task_id="task-1", role=AgentRole.REVIEWER, ok=True)
    error_result = AgentResult(task_id="task-2", role=AgentRole.REVIEWER, ok=False, error="bad svg")

    assert ok_result.status == "complete"
    assert error_result.status == "error"
    assert error_result.error == "bad svg"


def test_agent_run_context_holds_memory_and_permissions(tmp_path: Path) -> None:
    context = AgentRunContext(
        run_id="job-1",
        project_dir=tmp_path,
        memory={"preference": "concise"},
        permissions={"write": ["agent_artifacts"]},
    )

    assert context.project_dir == tmp_path.resolve()
    assert context.memory["preference"] == "concise"
    assert context.permissions["write"] == ["agent_artifacts"]


def test_agent_event_payload_shape() -> None:
    event = AgentEvent(
        type="agent.started",
        run_id="job-1",
        task_id="research-1",
        role=AgentRole.RESEARCHER,
        message="Researcher started.",
        data={"stage": "research"},
    )

    payload = event.to_dict()

    assert payload["type"] == "agent.started"
    assert payload["run_id"] == "job-1"
    assert payload["role"] == "researcher"
    assert payload["data"] == {"stage": "research"}
    assert payload["created_at"].endswith("Z")
