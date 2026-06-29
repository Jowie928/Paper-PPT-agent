from __future__ import annotations

import json
import logging
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from pathlib import Path
from time import perf_counter
from typing import Any
from uuid import uuid4

from backend.agent_runtime.events import now_iso
from backend.agent_runtime.task import AgentRole


logger = logging.getLogger("agent_runtime.trace")


@dataclass(frozen=True)
class TraceEvent:
    run_id: str
    workflow_id: str
    event_type: str
    status: str
    span_id: str
    parent_id: str | None = None
    task_id: str | None = None
    role: AgentRole | None = None
    stage: str | None = None
    message: str = ""
    started_at: str | None = None
    ended_at: str | None = None
    duration_ms: int | None = None
    artifact_paths: tuple[str, ...] = ()
    failure: dict[str, Any] | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=now_iso)

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "workflow_id": self.workflow_id,
            "event_type": self.event_type,
            "status": self.status,
            "span_id": self.span_id,
            "parent_id": self.parent_id,
            "task_id": self.task_id,
            "role": self.role.value if self.role else None,
            "stage": self.stage,
            "message": self.message,
            "started_at": self.started_at,
            "ended_at": self.ended_at,
            "duration_ms": self.duration_ms,
            "artifact_paths": list(self.artifact_paths),
            "failure": self.failure,
            "metadata": dict(self.metadata),
            "created_at": self.created_at,
        }


class TraceRecorder:
    def __init__(self, project_dir: str | Path, *, run_id: str, workflow_id: str) -> None:
        self.project_dir = Path(project_dir).resolve()
        self.run_id = run_id
        self.workflow_id = workflow_id
        self.trace_dir = self.project_dir / "agent_artifacts" / "trace"
        self.events_path = self.trace_dir / "events.jsonl"
        self.summary_path = self.trace_dir / "summary.json"
        self._events: list[TraceEvent] = []

    def record(self, event: TraceEvent) -> None:
        self._events.append(event)
        try:
            self.trace_dir.mkdir(parents=True, exist_ok=True)
            with self.events_path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(event.to_dict(), ensure_ascii=False, default=str) + "\n")
            _log_event(event)
        except Exception as exc:  # noqa: BLE001 - tracing must not break workflows
            logger.warning("trace write failed: %s", exc, extra={"trace_error": str(exc)})

    def span(
        self,
        event_type: str,
        *,
        task_id: str | None = None,
        role: AgentRole | None = None,
        parent_id: str | None = None,
        stage: str | None = None,
        message: str = "",
        artifact_paths: tuple[str, ...] | list[str] = (),
        metadata: dict[str, Any] | None = None,
    ) -> "TraceSpan":
        return TraceSpan(
            self,
            event_type,
            task_id=task_id,
            role=role,
            parent_id=parent_id,
            stage=stage,
            message=message,
            artifact_paths=tuple(artifact_paths),
            metadata=metadata or {},
        )

    def record_workflow_started(
        self,
        *,
        message: str = "Workflow started.",
        metadata: dict[str, Any] | None = None,
    ) -> str:
        span_id = _span_id("workflow")
        self.record(
            self._event(
                "workflow",
                "started",
                span_id=span_id,
                message=message,
                started_at=now_iso(),
                metadata=metadata or {},
            )
        )
        return span_id

    def record_workflow_complete(
        self,
        *,
        message: str = "Workflow completed.",
        output_path: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> str:
        span_id = _span_id("workflow")
        event_metadata = dict(metadata or {})
        if output_path:
            event_metadata["output_path"] = output_path
        self.record(
            self._event(
                "workflow",
                "complete",
                span_id=span_id,
                message=message,
                ended_at=now_iso(),
                artifact_paths=(output_path,) if output_path else (),
                metadata=event_metadata,
            )
        )
        return span_id

    def record_workflow_error(
        self,
        *,
        message: str,
        failure: dict[str, Any] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> str:
        span_id = _span_id("workflow")
        self.record(
            self._event(
                "workflow",
                "error",
                span_id=span_id,
                message=message,
                ended_at=now_iso(),
                failure=failure,
                metadata=metadata or {},
            )
        )
        return span_id

    def record_role_started(
        self,
        task_id: str,
        role: AgentRole,
        *,
        expected_outputs: tuple[str, ...] | list[str] = (),
        metadata: dict[str, Any] | None = None,
    ) -> str:
        span_id = _span_id("role")
        event_metadata = dict(metadata or {})
        event_metadata["expected_outputs"] = list(expected_outputs)
        self.record(
            self._event(
                "role",
                "started",
                span_id=span_id,
                task_id=task_id,
                role=role,
                started_at=now_iso(),
                metadata=event_metadata,
            )
        )
        return span_id

    def record_role_complete(
        self,
        task_id: str,
        role: AgentRole,
        *,
        artifact_paths: tuple[str, ...] | list[str] = (),
        attempts: int | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> str:
        span_id = _span_id("role")
        event_metadata = dict(metadata or {})
        if attempts is not None:
            event_metadata["attempts"] = attempts
        self.record(
            self._event(
                "role",
                "complete",
                span_id=span_id,
                task_id=task_id,
                role=role,
                ended_at=now_iso(),
                artifact_paths=tuple(artifact_paths),
                metadata=event_metadata,
            )
        )
        return span_id

    def record_role_error(
        self,
        task_id: str,
        role: AgentRole,
        *,
        message: str,
        failure: dict[str, Any] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> str:
        span_id = _span_id("role")
        self.record(
            self._event(
                "role",
                "error",
                span_id=span_id,
                task_id=task_id,
                role=role,
                message=message,
                ended_at=now_iso(),
                failure=failure,
                metadata=metadata or {},
            )
        )
        return span_id

    def record_artifact(
        self,
        path: str,
        *,
        kind: str,
        status: str = "complete",
        message: str = "",
        metadata: dict[str, Any] | None = None,
    ) -> str:
        span_id = _span_id("artifact")
        event_metadata = {"kind": kind, **dict(metadata or {})}
        self.record(
            self._event(
                "artifact",
                status,
                span_id=span_id,
                message=message,
                ended_at=now_iso(),
                artifact_paths=(path,),
                metadata=event_metadata,
            )
        )
        return span_id

    def record_tool(
        self,
        tool_name: str,
        role: AgentRole,
        *,
        status: str,
        task_id: str | None = None,
        message: str = "",
        artifact_paths: tuple[str, ...] | list[str] = (),
        failure: dict[str, Any] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> str:
        span_id = _span_id("tool")
        event_metadata = dict(metadata or {})
        event_metadata["tool_name"] = tool_name
        self.record(
            self._event(
                "tool",
                status,
                span_id=span_id,
                task_id=task_id,
                role=role,
                stage=str(failure.get("stage")) if failure else None,
                message=message,
                started_at=now_iso() if status == "started" else None,
                ended_at=now_iso() if status in {"complete", "error"} else None,
                artifact_paths=tuple(artifact_paths),
                failure=failure,
                metadata=event_metadata,
            )
        )
        return span_id

    def record_harness_attempt(self, payload: dict[str, Any]) -> str:
        span_id = _span_id("harness")
        status = str(payload.get("status") or "progress")
        role_value = payload.get("role")
        role = AgentRole(role_value) if role_value else None
        stage = str(payload.get("stage") or "json_completion")
        retry_reason = payload.get("retry_reason")
        failure = None
        if status == "error":
            failure = {
                "stage": stage,
                "message": str(retry_reason or payload.get("message") or stage),
            }
        self.record(
            self._event(
                "harness_attempt",
                status,
                span_id=span_id,
                task_id=payload.get("task_id"),
                role=role,
                stage=stage,
                message=str(retry_reason or payload.get("message") or ""),
                ended_at=now_iso() if status in {"complete", "error"} else None,
                failure=failure,
                metadata=dict(payload),
            )
        )
        return span_id

    def record_handoff(
        self,
        path: str,
        *,
        completed_steps: tuple[str, ...] | list[str] = (),
        artifact_paths: tuple[str, ...] | list[str] = (),
        next_step: str = "",
    ) -> str:
        span_id = _span_id("handoff")
        self.record(
            self._event(
                "handoff",
                "complete",
                span_id=span_id,
                ended_at=now_iso(),
                artifact_paths=(path,),
                metadata={
                    "completed_steps": list(completed_steps),
                    "artifact_paths": list(artifact_paths),
                    "next_step": next_step,
                },
            )
        )
        return span_id

    def record_export(
        self,
        status: str,
        *,
        output_path: str | None = None,
        message: str = "",
        metadata: dict[str, Any] | None = None,
    ) -> str:
        span_id = _span_id("export")
        self.record(
            self._event(
                "export",
                status,
                span_id=span_id,
                message=message,
                ended_at=now_iso() if status in {"complete", "error"} else None,
                started_at=now_iso() if status == "started" else None,
                artifact_paths=(output_path,) if output_path else (),
                metadata=metadata or {},
            )
        )
        return span_id

    def write_summary(
        self,
        *,
        status: str,
        output_path: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> Path:
        events = read_trace_events(self.project_dir) or list(self._events)
        summary = _build_summary(
            events,
            run_id=self.run_id,
            workflow_id=self.workflow_id,
            status=status,
            output_path=output_path,
            metadata=metadata or {},
        )
        try:
            self.trace_dir.mkdir(parents=True, exist_ok=True)
            self.summary_path.write_text(
                json.dumps(summary, ensure_ascii=False, indent=2, default=str),
                encoding="utf-8",
            )
        except Exception as exc:  # noqa: BLE001 - tracing must not break workflows
            logger.warning("trace summary write failed: %s", exc, extra={"trace_error": str(exc)})
        return self.summary_path

    def _event(
        self,
        event_type: str,
        status: str,
        *,
        span_id: str,
        parent_id: str | None = None,
        task_id: str | None = None,
        role: AgentRole | None = None,
        stage: str | None = None,
        message: str = "",
        started_at: str | None = None,
        ended_at: str | None = None,
        duration_ms: int | None = None,
        artifact_paths: tuple[str, ...] = (),
        failure: dict[str, Any] | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> TraceEvent:
        return TraceEvent(
            self.run_id,
            self.workflow_id,
            event_type,
            status,
            span_id,
            parent_id=parent_id,
            task_id=task_id,
            role=role,
            stage=stage,
            message=message,
            started_at=started_at,
            ended_at=ended_at,
            duration_ms=duration_ms,
            artifact_paths=artifact_paths,
            failure=failure,
            metadata=metadata or {},
        )


class TraceSpan(AbstractContextManager["TraceSpan"]):
    def __init__(
        self,
        recorder: TraceRecorder,
        event_type: str,
        *,
        task_id: str | None,
        role: AgentRole | None,
        parent_id: str | None,
        stage: str | None,
        message: str,
        artifact_paths: tuple[str, ...],
        metadata: dict[str, Any],
    ) -> None:
        self.recorder = recorder
        self.event_type = event_type
        self.task_id = task_id
        self.role = role
        self.parent_id = parent_id
        self.stage = stage
        self.message = message
        self.artifact_paths = artifact_paths
        self.metadata = metadata
        self.span_id = _span_id(event_type)
        self._start = 0.0

    def __enter__(self) -> "TraceSpan":
        self._start = perf_counter()
        self.recorder.record(
            self.recorder._event(
                self.event_type,
                "started",
                span_id=self.span_id,
                parent_id=self.parent_id,
                task_id=self.task_id,
                role=self.role,
                stage=self.stage,
                message=self.message,
                started_at=now_iso(),
                artifact_paths=self.artifact_paths,
                metadata=self.metadata,
            )
        )
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> bool:
        duration_ms = int((perf_counter() - self._start) * 1000)
        failure = None
        message = self.message
        status = "complete"
        if exc_value is not None:
            status = "error"
            message = str(exc_value) or exc_value.__class__.__name__
            failure = {"stage": self.stage or self.event_type, "message": message}
        self.recorder.record(
            self.recorder._event(
                self.event_type,
                status,
                span_id=self.span_id,
                parent_id=self.parent_id,
                task_id=self.task_id,
                role=self.role,
                stage=self.stage,
                message=message,
                ended_at=now_iso(),
                duration_ms=duration_ms,
                artifact_paths=self.artifact_paths,
                failure=failure,
                metadata=self.metadata,
            )
        )
        return False


def read_trace_events(project_dir: str | Path) -> list[TraceEvent]:
    path = Path(project_dir).resolve() / "agent_artifacts" / "trace" / "events.jsonl"
    if not path.exists():
        return []
    events: list[TraceEvent] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        payload = json.loads(line)
        role = payload.get("role")
        events.append(
            TraceEvent(
                run_id=str(payload.get("run_id") or ""),
                workflow_id=str(payload.get("workflow_id") or ""),
                event_type=str(payload.get("event_type") or ""),
                status=str(payload.get("status") or ""),
                span_id=str(payload.get("span_id") or ""),
                parent_id=payload.get("parent_id"),
                task_id=payload.get("task_id"),
                role=AgentRole(role) if role else None,
                stage=payload.get("stage"),
                message=str(payload.get("message") or ""),
                started_at=payload.get("started_at"),
                ended_at=payload.get("ended_at"),
                duration_ms=payload.get("duration_ms"),
                artifact_paths=tuple(payload.get("artifact_paths") or ()),
                failure=payload.get("failure"),
                metadata=payload.get("metadata") if isinstance(payload.get("metadata"), dict) else {},
                created_at=str(payload.get("created_at") or now_iso()),
            )
        )
    return events


def _build_summary(
    events: list[TraceEvent],
    *,
    run_id: str,
    workflow_id: str,
    status: str,
    output_path: str | None,
    metadata: dict[str, Any],
) -> dict[str, Any]:
    roles_run: list[str] = []
    artifacts: list[str] = []
    failure_stages: list[str] = []
    total_retries = 0
    for event in events:
        if event.event_type == "role" and event.status == "complete" and event.role:
            if event.role.value not in roles_run:
                roles_run.append(event.role.value)
            attempts = int(event.metadata.get("attempts") or 1)
            total_retries += max(0, attempts - 1)
        for artifact_path in event.artifact_paths:
            if artifact_path and artifact_path not in artifacts:
                artifacts.append(artifact_path)
        if event.failure:
            stage = str(event.failure.get("stage") or event.stage or "")
            if stage and stage not in failure_stages:
                failure_stages.append(stage)
    if output_path and output_path not in artifacts:
        artifacts.append(output_path)
    return {
        "run_id": run_id,
        "workflow_id": workflow_id,
        "status": status,
        "started_at": events[0].created_at if events else None,
        "ended_at": now_iso(),
        "total_events": len(events),
        "total_retries": total_retries,
        "roles_run": roles_run,
        "artifacts": artifacts,
        "failure_stages": failure_stages,
        "output_path": output_path,
        "metadata": dict(metadata),
    }


def _span_id(prefix: str) -> str:
    return f"{prefix}-{uuid4().hex[:12]}"


def _log_event(event: TraceEvent) -> None:
    extra = {"trace_event": event.to_dict()}
    if event.status == "error":
        logger.error(event.message or f"{event.event_type} failed", extra=extra)
    elif event.status == "progress":
        logger.info(event.message or f"{event.event_type} progressed", extra=extra)
    else:
        logger.info(event.message or f"{event.event_type} {event.status}", extra=extra)
