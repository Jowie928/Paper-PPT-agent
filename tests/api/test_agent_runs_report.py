from pathlib import Path

import pytest
from fastapi import HTTPException

from backend.agent_runtime.eval import EvalRunner
from backend.agent_runtime.memory import SQLiteMemoryService
from backend.agent_runtime.task import AgentRole
from backend.agent_runtime.trace import TraceRecorder
from backend.session.manager import session_manager


def _write_api_run(project_dir: Path) -> None:
    recorder = TraceRecorder(project_dir, run_id="run-api", workflow_id="paper_summary")
    recorder.record_workflow_started(
        metadata={
            "planner_confidence": 1.0,
            "planner_reason": "Selected explicit workflow 'paper_summary'.",
            "planner_candidate_scores": [{"workflow_id": "paper_summary", "score": 1.0}],
        }
    )
    research = project_dir / "agent_artifacts" / "research" / "findings.md"
    research.parent.mkdir(parents=True, exist_ok=True)
    research.write_text("# Findings\n", encoding="utf-8")
    recorder.record_artifact("agent_artifacts/research/findings.md", kind="research")
    output = project_dir / "agent_artifacts" / "outputs" / "paper_summary.md"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("# Summary\n", encoding="utf-8")
    recorder.record_role_started("writing", AgentRole.WRITER)
    recorder.record_tool(
        "write_markdown",
        AgentRole.WRITER,
        status="complete",
        task_id="writing",
        artifact_paths=("agent_artifacts/outputs/paper_summary.md",),
        metadata={"permission_decision": "allow", "provider": "local"},
    )
    recorder.record_role_complete("writing", AgentRole.WRITER, artifact_paths=("agent_artifacts/outputs/paper_summary.md",))
    recorder.record_workflow_complete(output_path="agent_artifacts/outputs/paper_summary.md")
    recorder.write_summary(status="complete", output_path="agent_artifacts/outputs/paper_summary.md")
    report = EvalRunner(project_dir).evaluate()
    EvalRunner(project_dir).write_report(report)


@pytest.fixture(autouse=True)
def clear_jobs() -> None:
    session_manager.clear()
    yield
    session_manager.clear()


def _job_for_project(project_dir: Path) -> str:
    job = session_manager.create_job("agent-run-report-test")
    session_manager.update_job(job.id, project_dir=str(project_dir), provider="agent:academic")
    return job.id


@pytest.mark.asyncio
async def test_agent_run_report_endpoint_reads_project_dir(tmp_path: Path) -> None:
    from backend.api.endpoints.agent_runs import get_agent_run_report

    _write_api_run(tmp_path)

    report = await get_agent_run_report(project_dir=str(tmp_path))

    assert report["run_id"] == "run-api"
    assert report["workflow_id"] == "paper_summary"
    assert report["artifacts"]


@pytest.mark.asyncio
async def test_agent_run_report_endpoint_rejects_missing_project_dir(tmp_path: Path) -> None:
    from backend.api.endpoints.agent_runs import get_agent_run_report

    with pytest.raises(HTTPException) as exc:
        await get_agent_run_report(project_dir=str(tmp_path / "missing"))

    assert exc.value.status_code == 404


@pytest.mark.asyncio
async def test_agent_run_report_endpoint_rejects_non_agent_dir(tmp_path: Path) -> None:
    from backend.api.endpoints.agent_runs import get_agent_run_report

    with pytest.raises(HTTPException) as exc:
        await get_agent_run_report(project_dir=str(tmp_path))

    assert exc.value.status_code == 404


@pytest.mark.asyncio
async def test_agent_run_artifact_endpoint_reads_final_output_markdown(tmp_path: Path) -> None:
    from backend.api.endpoints.agent_runs import get_agent_run_artifact_for_job

    _write_api_run(tmp_path)
    job_id = _job_for_project(tmp_path)

    artifact = await get_agent_run_artifact_for_job(job_id, kind="output")

    assert artifact["job_id"] == job_id
    assert artifact["kind"] == "output"
    assert artifact["path"] == "agent_artifacts/outputs/paper_summary.md"
    assert artifact["content"] == "# Summary\n"


@pytest.mark.asyncio
async def test_agent_run_artifact_endpoint_reads_eval_report(tmp_path: Path) -> None:
    from backend.api.endpoints.agent_runs import get_agent_run_artifact_for_job

    _write_api_run(tmp_path)
    job_id = _job_for_project(tmp_path)

    artifact = await get_agent_run_artifact_for_job(job_id, kind="eval_report")

    assert artifact["kind"] == "eval_report"
    assert artifact["path"] == "agent_artifacts/eval/eval_report.md"
    assert "trace.exists" in artifact["content"]


@pytest.mark.asyncio
async def test_agent_run_artifact_endpoint_reads_manifest_artifact_by_path(tmp_path: Path) -> None:
    from backend.api.endpoints.agent_runs import get_agent_run_artifact_for_job

    _write_api_run(tmp_path)
    job_id = _job_for_project(tmp_path)

    artifact = await get_agent_run_artifact_for_job(
        job_id,
        path="agent_artifacts/research/findings.md",
    )

    assert artifact["job_id"] == job_id
    assert artifact["kind"] == "research"
    assert artifact["path"] == "agent_artifacts/research/findings.md"
    assert artifact["content"] == "# Findings\n"


@pytest.mark.asyncio
async def test_agent_run_artifact_endpoint_rejects_unmanifested_path(tmp_path: Path) -> None:
    from backend.api.endpoints.agent_runs import get_agent_run_artifact_for_job

    _write_api_run(tmp_path)
    hidden = tmp_path / "agent_artifacts" / "hidden.md"
    hidden.write_text("# Hidden\n", encoding="utf-8")
    job_id = _job_for_project(tmp_path)

    with pytest.raises(HTTPException) as exc:
        await get_agent_run_artifact_for_job(job_id, path="agent_artifacts/hidden.md")

    assert exc.value.status_code == 404


@pytest.mark.asyncio
async def test_agent_run_artifact_endpoint_rejects_binary_artifact_preview(tmp_path: Path) -> None:
    from backend.api.endpoints.agent_runs import get_agent_run_artifact_for_job

    _write_api_run(tmp_path)
    SQLiteMemoryService(tmp_path).add(kind="preference", text="Use concise summaries.", scope="user")
    job_id = _job_for_project(tmp_path)

    with pytest.raises(HTTPException) as exc:
        await get_agent_run_artifact_for_job(job_id, path="agent_artifacts/memory/memory.db")

    assert exc.value.status_code == 415


@pytest.mark.asyncio
async def test_agent_run_artifact_endpoint_rejects_missing_artifact(tmp_path: Path) -> None:
    from backend.api.endpoints.agent_runs import get_agent_run_artifact_for_job

    _write_api_run(tmp_path)
    (tmp_path / "agent_artifacts" / "outputs" / "paper_summary.md").unlink()
    job_id = _job_for_project(tmp_path)

    with pytest.raises(HTTPException) as exc:
        await get_agent_run_artifact_for_job(job_id, kind="output")

    assert exc.value.status_code == 404


@pytest.mark.asyncio
async def test_agent_run_memory_endpoint_lists_items(tmp_path: Path) -> None:
    from backend.api.endpoints.agent_runs import get_agent_run_memory_for_job

    _write_api_run(tmp_path)
    SQLiteMemoryService(tmp_path).add(
        kind="preference",
        text="Use concise academic summaries.",
        scope="user",
        workflow_id="paper_summary",
        source_ref="agent_artifacts/outputs/paper_summary.md",
    )
    job_id = _job_for_project(tmp_path)

    payload = await get_agent_run_memory_for_job(job_id)

    assert payload["job_id"] == job_id
    assert payload["count"] == 1
    assert payload["items"][0]["kind"] == "preference"
    assert payload["items"][0]["text"] == "Use concise academic summaries."
    assert payload["items"][0]["source_ref"] == "agent_artifacts/outputs/paper_summary.md"


@pytest.mark.asyncio
async def test_agent_run_memory_endpoint_deletes_item(tmp_path: Path) -> None:
    from backend.api.endpoints.agent_runs import delete_agent_run_memory_for_job

    _write_api_run(tmp_path)
    service = SQLiteMemoryService(tmp_path)
    item = service.add(
        kind="failure",
        text="Reviewer found unsupported citation.",
        scope="agent",
        agent_id="reviewer",
    )
    job_id = _job_for_project(tmp_path)

    payload = await delete_agent_run_memory_for_job(job_id, item.id)

    assert payload == {"job_id": job_id, "memory_id": item.id, "deleted": True}
    assert service.get(item.id) is None
