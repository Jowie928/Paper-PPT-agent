from pathlib import Path

import pytest
from fastapi import HTTPException

from backend.academic.runner import FakeAcademicRoleRunner
from backend.api.schemas import AcademicAgentRunRequest
from backend.session.manager import session_manager


@pytest.fixture(autouse=True)
def clear_jobs() -> None:
    session_manager.clear()
    yield
    session_manager.clear()


@pytest.mark.asyncio
async def test_start_academic_agent_run_completes_and_records_report(tmp_path: Path) -> None:
    from backend.api.endpoints.academic_agent_runs import _start_academic_agent_run
    from backend.api.endpoints.agent_runs import get_agent_run_report_for_job

    response = await _start_academic_agent_run(
        AcademicAgentRunRequest(
            workflow_id="paper_summary",
            instruction="Summarize the paper's method and contribution.",
            runtime="local_demo",
        ),
        runner=FakeAcademicRoleRunner(),
        run_inline=True,
        project_dir=tmp_path,
    )

    job = session_manager.get_job(response.job_id)
    assert job is not None
    assert response.status == "complete"
    assert job.status == "complete"
    assert job.provider == "agent:academic"
    assert job.project_dir == str(tmp_path.resolve())
    assert job.output_path == str(tmp_path / "agent_artifacts" / "outputs" / "paper_summary.md")
    assert (tmp_path / "agent_artifacts" / "outputs" / "paper_summary.md").exists()
    assert any(event["type"] == "complete" for event in job.events)

    report = await get_agent_run_report_for_job(response.job_id)
    assert report["workflow_id"] == "paper_summary"
    assert report["eval"]["available"] is True
    assert report["eval"]["errors"] == 0


@pytest.mark.asyncio
async def test_start_academic_agent_run_rejects_unknown_workflow() -> None:
    from backend.api.endpoints.academic_agent_runs import _start_academic_agent_run

    with pytest.raises(HTTPException) as exc:
        await _start_academic_agent_run(
            AcademicAgentRunRequest(
                workflow_id="paper_to_ppt",
                instruction="Make slides.",
                runtime="local_demo",
            ),
            runner=FakeAcademicRoleRunner(),
            run_inline=True,
        )

    assert exc.value.status_code == 400
    assert "Unsupported academic workflow" in exc.value.detail


@pytest.mark.asyncio
async def test_external_api_academic_run_requires_model_config() -> None:
    from backend.api.endpoints.academic_agent_runs import _start_academic_agent_run

    with pytest.raises(HTTPException) as exc:
        await _start_academic_agent_run(
            AcademicAgentRunRequest(
                workflow_id="paper_summary",
                instruction="Summarize this paper.",
                runtime="external_api",
            ),
            run_inline=True,
        )

    assert exc.value.status_code == 400
    assert exc.value.detail == "External API academic runs require model_config."


@pytest.mark.asyncio
async def test_academic_agent_run_rejects_missing_source_session() -> None:
    from backend.api.endpoints.academic_agent_runs import _start_academic_agent_run

    with pytest.raises(HTTPException) as exc:
        await _start_academic_agent_run(
            AcademicAgentRunRequest(
                workflow_id="paper_summary",
                instruction="Summarize this paper.",
                runtime="local_demo",
                session_id="missing-session",
            ),
            runner=FakeAcademicRoleRunner(),
            run_inline=True,
        )

    assert exc.value.status_code == 404
    assert exc.value.detail == "Session not found."
