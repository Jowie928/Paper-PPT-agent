from __future__ import annotations

from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, status

from backend.agent_runtime.memory import MemoryItem, MemoryQuery, SQLiteMemoryService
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
    kind: Annotated[Literal["output", "handoff", "eval_report"], Query()] = "output",
    path: Annotated[str | None, Query(min_length=1)] = None,
) -> dict:
    root = _project_dir_for_job(job_id)

    artifact_kind = kind
    artifact_path = _artifact_path(root, kind)
    if path:
        resolved_path, resolved_kind = _manifest_artifact_path(root, path)
        artifact_path = resolved_path
        artifact_kind = resolved_kind

    if artifact_path is None or not artifact_path.exists() or not artifact_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Agent run artifact not found.",
        )

    relative_path = _relative_to_project(root, artifact_path)
    content, mime_type = _read_text_artifact(artifact_path)
    return {
        "job_id": job_id,
        "kind": artifact_kind,
        "path": relative_path,
        "content": content,
        "mime_type": mime_type,
    }


@router.get("/agent-runs/memory/{job_id}")
async def get_agent_run_memory_for_job(job_id: str, limit: Annotated[int, Query(ge=1, le=200)] = 50) -> dict:
    root = _project_dir_for_job(job_id)
    db_path = root / "agent_artifacts" / "memory" / "memory.db"
    items = ()
    if db_path.exists():
        items = SQLiteMemoryService(root).get_all(MemoryQuery(text="", limit=limit))
    return {
        "job_id": job_id,
        "path": _relative_to_project(root, db_path),
        "count": len(items),
        "items": [_memory_item_to_dict(item) for item in items],
    }


@router.delete("/agent-runs/memory/{job_id}/{memory_id}")
async def delete_agent_run_memory_for_job(job_id: str, memory_id: str) -> dict:
    root = _project_dir_for_job(job_id)
    db_path = root / "agent_artifacts" / "memory" / "memory.db"
    if not db_path.exists() or not SQLiteMemoryService(root).delete(memory_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Memory item not found.")
    return {"job_id": job_id, "memory_id": memory_id, "deleted": True}


def _project_dir_for_job(job_id: str) -> Path:
    job = session_manager.get_job(job_id)
    if job is None or not job.project_dir:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")

    root = Path(job.project_dir).expanduser().resolve()
    if not _is_agent_run_dir(root):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Agent run project directory not found.",
        )
    return root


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


def _manifest_artifact_path(project_dir: Path, relative_path: str) -> tuple[Path, str]:
    normalized = relative_path.replace("\\", "/").lstrip("/")
    report = build_agent_run_report(project_dir)
    artifact = next((item for item in report.artifacts if item.path == normalized and item.exists), None)
    if artifact is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Agent run artifact not found.",
        )
    resolved = _resolve_under_project(project_dir, artifact.path)
    if resolved is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Agent run artifact not found.",
        )
    return resolved, artifact.kind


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


def _read_text_artifact(path: Path) -> tuple[str, str]:
    suffix = path.suffix.lower()
    mime_type = {
        ".md": "text/markdown",
        ".txt": "text/plain",
        ".json": "application/json",
        ".jsonl": "application/x-jsonlines",
    }.get(suffix)
    if mime_type is None:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Agent run artifact is not a text preview artifact.",
        )
    try:
        return path.read_text(encoding="utf-8"), mime_type
    except UnicodeDecodeError as exc:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Agent run artifact is not a text preview artifact.",
        ) from exc


def _memory_item_to_dict(item: MemoryItem) -> dict:
    return {
        "id": item.id,
        "kind": item.kind,
        "text": item.text,
        "scope": item.scope,
        "metadata": item.metadata,
        "user_id": item.user_id,
        "agent_id": item.agent_id,
        "run_id": item.run_id,
        "workflow_id": item.workflow_id,
        "source_ref": item.source_ref,
        "reinforcement": item.reinforcement,
        "created_at": item.created_at,
        "updated_at": item.updated_at,
    }
