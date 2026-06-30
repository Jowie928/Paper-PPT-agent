from __future__ import annotations

from pathlib import Path
from typing import Literal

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


@router.get("/agent-runs/artifact/{job_id}")
async def get_agent_run_artifact_for_job(
    job_id: str,
    kind: Literal["output", "handoff", "eval_report"] = Query(default="output"),
) -> dict:
    job = session_manager.get_job(job_id)
    if job is None or not job.project_dir:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")

    root = Path(job.project_dir).expanduser().resolve()
    if not _is_agent_run_dir(root):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Agent run project directory not found.",
        )

    artifact_path = _artifact_path(root, kind)
    if artifact_path is None or not artifact_path.exists() or not artifact_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Agent run artifact not found.",
        )

    relative_path = _relative_to_project(root, artifact_path)
    return {
        "job_id": job_id,
        "kind": kind,
        "path": relative_path,
        "content": artifact_path.read_text(encoding="utf-8"),
        "mime_type": "text/markdown",
    }


def _is_agent_run_dir(path: Path) -> bool:
    if not path.exists() or not path.is_dir():
        return False
    trace_dir = path / "agent_artifacts" / "trace"
    return (trace_dir / "events.jsonl").exists() or (trace_dir / "summary.json").exists()


def _artifact_path(
    project_dir: Path,
    kind: Literal["output", "handoff", "eval_report"],
) -> Path | None:
    if kind == "handoff":
        return project_dir / "agent_artifacts" / "HANDOFF.md"
    if kind == "eval_report":
        return project_dir / "agent_artifacts" / "eval" / "eval_report.md"

    report = build_agent_run_report(project_dir)
    if not report.output_path:
        return None
    return _resolve_under_project(project_dir, report.output_path)


def _resolve_under_project(project_dir: Path, path: str) -> Path | None:
    candidate = Path(path)
    if not candidate.is_absolute():
        candidate = project_dir / candidate
    try:
        resolved = candidate.resolve()
        resolved.relative_to(project_dir.resolve())
    except (OSError, ValueError):
        return None
    return resolved


def _relative_to_project(project_dir: Path, path: Path) -> str:
    try:
        return str(path.resolve().relative_to(project_dir.resolve())).replace("\\", "/")
    except ValueError:
        return str(path)
