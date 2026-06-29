from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from fastapi import APIRouter, HTTPException, status

from backend.academic.runner import (
    ACADEMIC_TEXT_WORKFLOWS,
    AcademicRoleRunner,
    FakeAcademicRoleRunner,
    run_academic_workflow,
)
from backend.agent_runtime.eval import EvalRunner
from backend.api.schemas import AcademicAgentRunRequest, AcademicAgentRunResponse
from backend.orchestrator.pipeline import ProgressEvent
from backend.runtime.scheduler import QueueFull, SchedulerDraining, get_scheduler
from backend.session.manager import session_manager
from backend.session.progress import describe_exception, payloads_from_progress_event

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/academic-agent-runs", response_model=AcademicAgentRunResponse)
async def start_academic_agent_run(request: AcademicAgentRunRequest) -> AcademicAgentRunResponse:
    return await _start_academic_agent_run(request)


async def _start_academic_agent_run(
    request: AcademicAgentRunRequest,
    *,
    runner: AcademicRoleRunner | None = None,
    run_inline: bool = False,
    project_dir: str | Path | None = None,
) -> AcademicAgentRunResponse:
    workflow_id = request.workflow_id.strip()
    if workflow_id not in ACADEMIC_TEXT_WORKFLOWS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported academic workflow: {workflow_id}",
        )
    if request.runtime == "external_api" and request.model_settings is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="External API academic runs require model_config.",
        )

    source_session = None
    if request.session_id:
        source_session = session_manager.get_session(request.session_id)
        if source_session is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Session not found.",
            )

    job = session_manager.create_job(request.session_id or f"academic-agent:{workflow_id}")
    model_settings = request.model_settings
    session_manager.update_job(
        job.id,
        status="pending",
        message="Queued academic agent run",
        provider="agent:academic",
        model_name=model_settings.model if model_settings is not None else "local-demo",
        base_url=model_settings.base_url if model_settings is not None else None,
        instruction=request.instruction,
    )

    run_request = _build_runner_request(
        request,
        job_id=job.id,
        workflow_id=workflow_id,
        source_session=source_session,
    )
    role_runner = runner or (FakeAcademicRoleRunner() if request.runtime == "local_demo" else None)

    async def _runner() -> None:
        await _run_academic_agent_job(
            job.id,
            run_request,
            runner=role_runner,
            project_dir=project_dir,
        )

    if run_inline:
        await _runner()
    else:
        scheduler = get_scheduler()
        try:
            await scheduler.submit(job.id, _runner)
        except QueueFull as exc:
            _mark_enqueue_error(job.id, "Server is busy: too many jobs queued.")
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=str(exc),
            ) from exc
        except SchedulerDraining as exc:
            _mark_enqueue_error(job.id, "Server is shutting down.")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=str(exc),
            ) from exc

    current_job = session_manager.get_job(job.id)
    return AcademicAgentRunResponse(
        job_id=job.id,
        status=current_job.status if current_job is not None else "queued",
        project_dir=current_job.project_dir if current_job is not None else None,
    )


async def _run_academic_agent_job(
    job_id: str,
    request: Any,
    *,
    runner: AcademicRoleRunner | None,
    project_dir: str | Path | None = None,
) -> None:
    try:
        async for event in run_academic_workflow(
            request,
            project_dir=project_dir,
            runner=runner,
        ):
            current_job = session_manager.get_job(job_id)
            if current_job is None:
                return
            for payload, updates in payloads_from_progress_event(job_id, current_job, event):
                session_manager.record_event(job_id, payload, **updates)
        _write_eval_report(job_id)
    except asyncio.CancelledError:
        session_manager.mark_job_cancelled(job_id, "Academic agent task cancelled")
        raise
    except Exception as exc:
        current_job = session_manager.get_job(job_id)
        if current_job is None:
            return
        error_event = ProgressEvent(
            "error",
            "error",
            describe_exception(exc, "Academic agent run failed"),
            current_job.progress,
        )
        for payload, updates in payloads_from_progress_event(job_id, current_job, error_event):
            session_manager.record_event(job_id, payload, **updates)


def _build_runner_request(
    request: AcademicAgentRunRequest,
    *,
    job_id: str,
    workflow_id: str,
    source_session: Any | None,
) -> SimpleNamespace:
    model_settings = request.model_settings
    deepseek_settings = (
        model_settings.deepseek_settings.model_dump()
        if model_settings is not None
        and model_settings.provider == "deepseek"
        and model_settings.deepseek_settings
        else None
    )
    openai_settings = (
        model_settings.openai_settings.model_dump()
        if model_settings is not None
        and model_settings.provider == "openai"
        and model_settings.openai_settings
        else None
    )
    return SimpleNamespace(
        job_id=job_id,
        instruction=request.instruction,
        agent_config={"runtime": request.runtime, "workflow": workflow_id},
        file_path=source_session.file_path if source_session is not None else None,
        source_type=source_session.source_type if source_session is not None else None,
        provider=model_settings.provider if model_settings is not None else "local_demo",
        model=model_settings.model if model_settings is not None else "local-demo",
        api_key=model_settings.api_key if model_settings is not None else "",
        base_url=model_settings.base_url if model_settings is not None else None,
        deepseek_settings=deepseek_settings,
        openai_settings=openai_settings,
    )


def _write_eval_report(job_id: str) -> None:
    job = session_manager.get_job(job_id)
    if job is None or not job.project_dir:
        return
    try:
        eval_runner = EvalRunner(job.project_dir)
        report = eval_runner.evaluate()
        eval_runner.write_report(report)
    except Exception:
        logger.exception("failed to write academic agent eval report for job %s", job_id)


def _mark_enqueue_error(job_id: str, message: str) -> None:
    session_manager.update_job(
        job_id,
        status="error",
        error=message,
        message=message,
    )
