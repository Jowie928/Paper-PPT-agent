from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, status

from backend.agent_runtime.run_report import build_agent_run_report
from backend.session.manager import session_manager


router = APIRouter()


@router.get("/agent-runs/report")
async def get_agent_run_report(project_dir: str = Query(min_length=1)) -> dict:
    resolved = Path(project_dir).expanduser().resolve()
    if not _is_agent_run_dir(resolved):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Agent run project directory not found.",
        )
    return build_agent_run_report(resolved).to_dict()


@router.get("/agent-runs/report/{job_id}")
async def get_agent_run_report_for_job(job_id: str) -> dict:
    job = session_manager.get_job(job_id)
    if job is None or not job.project_dir:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
    return await get_agent_run_report(project_dir=job.project_dir)


def _is_agent_run_dir(path: Path) -> bool:
    if not path.exists() or not path.is_dir():
        return False
    trace_dir = path / "agent_artifacts" / "trace"
    return (trace_dir / "events.jsonl").exists() or (trace_dir / "summary.json").exists()
