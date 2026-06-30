from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from backend.agent_runtime.trace import TraceEvent, read_trace_events


@dataclass(frozen=True)
class AgentRunArtifact:
    path: str
    kind: str
    exists: bool
    size_bytes: int = 0
    source: str = "computed"

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "kind": self.kind,
            "exists": self.exists,
            "size_bytes": self.size_bytes,
            "source": self.source,
        }


@dataclass(frozen=True)
class AgentRunTimelineItem:
    event_type: str
    status: str
    task_id: str | None = None
    role: str | None = None
    stage: str | None = None
    message: str = ""
    artifact_paths: tuple[str, ...] = ()
    failure: dict[str, Any] | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    created_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "event_type": self.event_type,
            "status": self.status,
            "task_id": self.task_id,
            "role": self.role,
            "stage": self.stage,
            "message": self.message,
            "artifact_paths": list(self.artifact_paths),
            "failure": self.failure,
            "metadata": dict(self.metadata),
            "created_at": self.created_at,
        }


@dataclass(frozen=True)
class AgentRunToolCall:
    tool_name: str
    status: str
    task_id: str | None = None
    role: str | None = None
    permission_decision: str = ""
    provider: str = ""
    artifact_paths: tuple[str, ...] = ()
    failure: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "tool_name": self.tool_name,
            "status": self.status,
            "task_id": self.task_id,
            "role": self.role,
            "permission_decision": self.permission_decision,
            "provider": self.provider,
            "artifact_paths": list(self.artifact_paths),
            "failure": self.failure,
        }


@dataclass(frozen=True)
class AgentRunPlannerSummary:
    intent: str = ""
    confidence: float | None = None
    reason: str = ""
    candidate_scores: tuple[dict[str, Any], ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "intent": self.intent,
            "confidence": self.confidence,
            "reason": self.reason,
            "candidate_scores": [dict(item) for item in self.candidate_scores],
        }


@dataclass(frozen=True)
class AgentRunEvalSummary:
    available: bool
    passed: bool | None = None
    total_checks: int = 0
    passed_checks: int = 0
    warnings: int = 0
    errors: int = 0
    checks: tuple[dict[str, Any], ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "available": self.available,
            "passed": self.passed,
            "total_checks": self.total_checks,
            "passed_checks": self.passed_checks,
            "warnings": self.warnings,
            "errors": self.errors,
            "checks": [dict(check) for check in self.checks],
        }


@dataclass(frozen=True)
class AgentRunHandoff:
    path: str
    exists: bool

    def to_dict(self) -> dict[str, Any]:
        return {"path": self.path, "exists": self.exists}


@dataclass(frozen=True)
class AgentRunReport:
    project_dir: str
    run_id: str
    workflow_id: str
    status: str
    passed: bool | None
    output_path: str | None
    summary: dict[str, Any]
    planner: AgentRunPlannerSummary
    timeline: tuple[AgentRunTimelineItem, ...]
    tools: tuple[AgentRunToolCall, ...]
    artifacts: tuple[AgentRunArtifact, ...]
    eval: AgentRunEvalSummary
    handoff: AgentRunHandoff
    diagnosis: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_dir": self.project_dir,
            "run_id": self.run_id,
            "workflow_id": self.workflow_id,
            "status": self.status,
            "passed": self.passed,
            "output_path": self.output_path,
            "summary": dict(self.summary),
            "planner": self.planner.to_dict(),
            "timeline": [item.to_dict() for item in self.timeline],
            "tools": [tool.to_dict() for tool in self.tools],
            "artifacts": [artifact.to_dict() for artifact in self.artifacts],
            "eval": self.eval.to_dict(),
            "handoff": self.handoff.to_dict(),
            "diagnosis": list(self.diagnosis),
        }


def build_agent_run_report(project_dir: str | Path) -> AgentRunReport:
    root = Path(project_dir).resolve()
    events = read_trace_events(root)
    summary = _read_json(root / "agent_artifacts" / "trace" / "summary.json")
    eval_payload = _read_json(root / "agent_artifacts" / "eval" / "eval_report.json")
    workflow_id = str(summary.get("workflow_id") or (events[0].workflow_id if events else "unknown"))
    run_id = str(summary.get("run_id") or (events[0].run_id if events else "unknown"))
    status = str(summary.get("status") or _status_from_events(events))
    eval_summary = _eval_summary(eval_payload)
    diagnosis = tuple(_diagnosis(events, eval_summary, summary))

    return AgentRunReport(
        project_dir=str(root),
        run_id=run_id,
        workflow_id=workflow_id,
        status=status,
        passed=eval_summary.passed,
        output_path=str(summary.get("output_path") or "") or None,
        summary=summary,
        planner=_planner_summary(events),
        timeline=tuple(_timeline(events)),
        tools=tuple(_tools(events)),
        artifacts=tuple(_artifacts(root, events, summary)),
        eval=eval_summary,
        handoff=_handoff(root),
        diagnosis=diagnosis,
    )


def _read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _status_from_events(events: list[TraceEvent]) -> str:
    if any(event.event_type == "workflow" and event.status == "error" for event in events):
        return "error"
    if any(event.event_type == "workflow" and event.status == "complete" for event in events):
        return "complete"
    return "unknown"


def _planner_summary(events: list[TraceEvent]) -> AgentRunPlannerSummary:
    workflow_start = next(
        (event for event in events if event.event_type == "workflow" and event.status == "started"),
        None,
    )
    metadata = workflow_start.metadata if workflow_start is not None else {}
    scores = metadata.get("planner_candidate_scores")
    confidence = metadata.get("planner_confidence")
    return AgentRunPlannerSummary(
        intent=str(metadata.get("planner_intent") or ""),
        confidence=confidence if isinstance(confidence, (int, float)) else None,
        reason=str(metadata.get("planner_reason") or ""),
        candidate_scores=tuple(score for score in scores if isinstance(score, dict))
        if isinstance(scores, list)
        else (),
    )


def _timeline(events: list[TraceEvent]) -> list[AgentRunTimelineItem]:
    return [
        AgentRunTimelineItem(
            event_type=event.event_type,
            status=event.status,
            task_id=event.task_id,
            role=event.role.value if event.role else None,
            stage=event.stage,
            message=event.message,
            artifact_paths=event.artifact_paths,
            failure=event.failure,
            metadata=event.metadata,
            created_at=event.created_at,
        )
        for event in events
        if event.event_type in {"workflow", "role", "handoff", "export"}
    ]


def _tools(events: list[TraceEvent]) -> list[AgentRunToolCall]:
    return [
        AgentRunToolCall(
            tool_name=str(event.metadata.get("tool_name") or ""),
            status=event.status,
            task_id=event.task_id,
            role=event.role.value if event.role else None,
            permission_decision=str(event.metadata.get("permission_decision") or ""),
            provider=str(event.metadata.get("provider") or ""),
            artifact_paths=event.artifact_paths,
            failure=event.failure,
        )
        for event in events
        if event.event_type == "tool"
    ]


def _artifacts(root: Path, events: list[TraceEvent], summary: dict[str, Any]) -> list[AgentRunArtifact]:
    paths: dict[str, str] = {}
    for relative_path in summary.get("artifacts") or []:
        if relative_path:
            paths[str(relative_path).replace("\\", "/")] = "summary"

    output_path = summary.get("output_path")
    if output_path:
        paths[str(output_path).replace("\\", "/")] = "summary"

    for event in events:
        for relative_path in event.artifact_paths:
            if relative_path:
                paths[str(relative_path).replace("\\", "/")] = event.event_type

    handoff = "agent_artifacts/HANDOFF.md"
    if (root / handoff).exists():
        paths[handoff] = "handoff"

    memory_dir = root / "agent_artifacts" / "memory"
    if memory_dir.exists():
        for memory_path in sorted(memory_dir.glob("*.json")):
            paths[_relative_path(root, memory_path)] = "memory"
        memory_db = memory_dir / "memory.db"
        if memory_db.exists():
            paths[_relative_path(root, memory_db)] = "memory"

    return [_artifact_item(root, relative_path, source) for relative_path, source in sorted(paths.items())]


def _artifact_item(root: Path, relative_path: str, source: str) -> AgentRunArtifact:
    path = root / relative_path
    exists = path.exists()
    return AgentRunArtifact(
        path=relative_path,
        kind=_artifact_kind(relative_path),
        exists=exists,
        size_bytes=path.stat().st_size if exists and path.is_file() else 0,
        source=source,
    )


def _artifact_kind(relative_path: str) -> str:
    lower = relative_path.lower()
    if "outputs/" in lower or lower.startswith("exports/"):
        return "output"
    if "research/" in lower:
        return "research"
    if "retrieval/" in lower:
        return "retrieval"
    if "reviews/" in lower:
        return "review"
    if lower.endswith("handoff.md"):
        return "handoff"
    if "/trace/" in lower:
        return "trace"
    if "/eval/" in lower:
        return "eval"
    if "/memory/" in lower:
        return "memory"
    return "artifact"


def _relative_path(root: Path, path: Path) -> str:
    return str(path.resolve().relative_to(root.resolve())).replace("\\", "/")


def _eval_summary(payload: dict[str, Any]) -> AgentRunEvalSummary:
    if not payload:
        return AgentRunEvalSummary(available=False)

    summary = payload.get("summary") if isinstance(payload.get("summary"), dict) else {}
    checks = payload.get("checks") if isinstance(payload.get("checks"), list) else []
    return AgentRunEvalSummary(
        available=True,
        passed=bool(payload.get("passed")),
        total_checks=int(summary.get("total_checks") or len(checks)),
        passed_checks=int(summary.get("passed_checks") or 0),
        warnings=int(summary.get("warnings") or 0),
        errors=int(summary.get("errors") or 0),
        checks=tuple(check for check in checks if isinstance(check, dict)),
    )


def _handoff(root: Path) -> AgentRunHandoff:
    relative_path = "agent_artifacts/HANDOFF.md"
    return AgentRunHandoff(relative_path, (root / relative_path).exists())


def _diagnosis(
    events: list[TraceEvent],
    eval_summary: AgentRunEvalSummary,
    summary: dict[str, Any],
) -> list[str]:
    messages: list[str] = []
    if not events:
        messages.append("No trace events found.")
    if not eval_summary.available:
        messages.append("Eval report is not available.")

    for event in events:
        if event.status == "error":
            detail = event.message or (event.failure or {}).get("message") or event.event_type
            messages.append(f"{event.event_type} failed: {detail}")

    for check in eval_summary.checks:
        if check.get("passed") is False and check.get("severity") == "error":
            messages.append(str(check.get("message") or check.get("name") or "Eval check failed."))

    if summary.get("status") == "error" and not messages:
        messages.append("Run summary recorded an error status.")

    return messages
