from __future__ import annotations

import argparse
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from backend.agent_runtime.trace import TraceEvent, read_trace_events


EXPECTED_ROLES_BY_WORKFLOW: dict[str, tuple[str, ...]] = {
    "paper_to_ppt": ("researcher", "storyboarder", "slide_builder", "reviewer"),
    "paper_summary": ("researcher", "writer", "reviewer"),
    "literature_review": ("retrieval", "researcher", "writer", "reviewer"),
    "paper_qa": ("retrieval", "researcher", "answerer", "reviewer"),
}

TOOL_EVAL_WORKFLOWS = frozenset({"paper_summary", "literature_review", "paper_qa"})
EVIDENCE_EVAL_WORKFLOWS = TOOL_EVAL_WORKFLOWS

GROUNDING_MARKERS = (
    "## evidence",
    "evidence:",
    "source:",
    "sources:",
    "citation:",
    "citations:",
    "reference:",
    "references:",
    "grounding",
    "grounded",
    "证据",
    "引用",
    "来源",
    "依据",
)

EXPECTED_WRITE_TOOL_BY_ROLE: dict[str, str] = {
    "retrieval": "write_retrieval_notes",
    "researcher": "write_research",
    "writer": "write_markdown",
    "answerer": "write_answer",
    "reviewer": "write_review",
}

PERMISSION_DECISIONS = frozenset({"allow", "deny"})

STRUCTURED_FAILURE_STAGES = frozenset(
    {
        "json_completion",
        "json_parse",
        "payload_validation",
        "artifact_write",
        "missing_outputs",
        "permission_denied",
        "tool_execution",
        "unsupported_role",
    }
)


@dataclass(frozen=True)
class EvalCheck:
    name: str
    passed: bool
    severity: str
    message: str
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "passed": self.passed,
            "severity": self.severity,
            "message": self.message,
            "metadata": dict(self.metadata),
        }


@dataclass(frozen=True)
class EvalReport:
    run_id: str
    workflow_id: str
    passed: bool
    checks: tuple[EvalCheck, ...]
    summary: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "workflow_id": self.workflow_id,
            "passed": self.passed,
            "checks": [check.to_dict() for check in self.checks],
            "summary": dict(self.summary),
        }


class EvalRunner:
    def __init__(self, project_dir: str | Path) -> None:
        self.project_dir = Path(project_dir).resolve()
        self.summary_path = self.project_dir / "agent_artifacts" / "trace" / "summary.json"

    def evaluate(self) -> EvalReport:
        events = read_trace_events(self.project_dir)
        summary = self._read_summary()
        workflow_id = _workflow_id(events, summary)
        run_id = _run_id(events, summary)
        checks = (
            self.evaluate_trace(events, summary, workflow_id)
            + self.evaluate_planner(events, workflow_id)
            + self.evaluate_tools(events, workflow_id)
            + self.evaluate_artifacts(events, summary)
            + self.evaluate_evidence(events, summary, workflow_id)
            + self.evaluate_robustness_cases(events)
        )
        passed = not any(check.severity == "error" and not check.passed for check in checks)
        report_summary = {
            "total_checks": len(checks),
            "passed_checks": sum(1 for check in checks if check.passed),
            "warnings": sum(1 for check in checks if check.severity == "warning" and not check.passed),
            "errors": sum(1 for check in checks if check.severity == "error" and not check.passed),
        }
        return EvalReport(
            run_id=run_id,
            workflow_id=workflow_id,
            passed=passed,
            checks=tuple(checks),
            summary={**summary, **report_summary},
        )

    def evaluate_trace(
        self,
        events: list[TraceEvent] | None = None,
        summary: dict[str, Any] | None = None,
        workflow_id: str | None = None,
    ) -> list[EvalCheck]:
        events = events if events is not None else read_trace_events(self.project_dir)
        summary = summary if summary is not None else self._read_summary()
        workflow_id = workflow_id or _workflow_id(events, summary)
        checks: list[EvalCheck] = []
        checks.append(
            EvalCheck(
                "trace.exists",
                bool(events),
                "error",
                "Trace events file exists and contains events."
                if events
                else "No trace events found.",
            )
        )
        workflow_completed = any(
            event.event_type == "workflow" and event.status == "complete" for event in events
        ) or summary.get("status") == "complete"
        checks.append(
            EvalCheck(
                "trace.workflow_completed",
                workflow_completed,
                "error",
                "Workflow completed."
                if workflow_completed
                else "Workflow did not record a complete status.",
            )
        )
        expected_roles = EXPECTED_ROLES_BY_WORKFLOW.get(workflow_id, ())
        roles_run = _roles_run(events, summary)
        missing_roles = [role for role in expected_roles if role not in roles_run]
        checks.append(
            EvalCheck(
                "trace.expected_roles",
                not missing_roles,
                "error",
                "Expected roles are present."
                if not missing_roles
                else f"Missing expected roles: {', '.join(missing_roles)}",
                metadata={"expected_roles": list(expected_roles), "roles_run": roles_run},
            )
        )
        return checks

    def evaluate_planner(
        self,
        events: list[TraceEvent] | None = None,
        workflow_id: str | None = None,
    ) -> list[EvalCheck]:
        events = events if events is not None else read_trace_events(self.project_dir)
        workflow_id = workflow_id or _workflow_id(events, self._read_summary())
        if workflow_id not in EXPECTED_ROLES_BY_WORKFLOW:
            return []

        workflow_start = next(
            (
                event
                for event in events
                if event.event_type == "workflow" and event.status == "started"
            ),
            None,
        )
        metadata = workflow_start.metadata if workflow_start is not None else {}
        missing = _missing_planner_metadata(metadata, workflow_id)
        return [
            EvalCheck(
                "planner.trace_metadata",
                not missing,
                "error",
                "Workflow trace includes planner confidence, reason, and candidates."
                if not missing
                else "Workflow trace is missing planner decision metadata.",
                metadata={"missing": missing},
            )
        ]

    def evaluate_tools(
        self,
        events: list[TraceEvent] | None = None,
        workflow_id: str | None = None,
    ) -> list[EvalCheck]:
        events = events if events is not None else read_trace_events(self.project_dir)
        workflow_id = workflow_id or _workflow_id(events, self._read_summary())
        tool_events = [event for event in events if event.event_type == "tool"]
        checks: list[EvalCheck] = []

        if tool_events or workflow_id in TOOL_EVAL_WORKFLOWS:
            invalid_metadata = [
                _tool_event_label(event)
                for event in tool_events
                if not _tool_name(event)
                or str(event.metadata.get("permission_decision") or "") not in PERMISSION_DECISIONS
            ]
            checks.append(
                EvalCheck(
                    "tools.permission_metadata",
                    not invalid_metadata,
                    "error",
                    "Tool events include tool name and permission decision."
                    if not invalid_metadata
                    else "Tool events are missing permission metadata.",
                    metadata={"invalid_events": invalid_metadata},
                )
            )

        if workflow_id not in TOOL_EVAL_WORKFLOWS:
            return checks

        expected = _expected_role_write_tools(events)
        completed = {
            (
                event.task_id or "",
                event.role.value if event.role else "",
                _tool_name(event),
            )
            for event in tool_events
            if event.status == "complete"
        }
        missing = [
            {"task_id": task_id, "role": role, "tool_name": tool_name}
            for task_id, role, tool_name in expected
            if (task_id, role, tool_name) not in completed
        ]
        checks.append(
            EvalCheck(
                "tools.expected_role_writes",
                not missing,
                "error",
                "Completed academic roles have matching write-tool traces."
                if not missing
                else "Completed academic roles are missing expected write-tool traces.",
                metadata={
                    "expected": [
                        {"task_id": task_id, "role": role, "tool_name": tool_name}
                        for task_id, role, tool_name in expected
                    ],
                    "missing": missing,
                },
            )
        )
        return checks

    def evaluate_artifacts(
        self,
        events: list[TraceEvent] | None = None,
        summary: dict[str, Any] | None = None,
    ) -> list[EvalCheck]:
        events = events if events is not None else read_trace_events(self.project_dir)
        summary = summary if summary is not None else self._read_summary()
        artifact_paths = _artifact_paths(events, summary)
        if not artifact_paths:
            return [
                EvalCheck(
                    "result.artifacts_declared",
                    False,
                    "warning",
                    "No artifacts were declared in trace events or summary.",
                )
            ]
        checks: list[EvalCheck] = []
        for relative_path in artifact_paths:
            path = self.project_dir / relative_path
            exists = path.exists()
            checks.append(
                EvalCheck(
                    "result.artifact_exists",
                    exists,
                    "error",
                    f"Artifact exists: {relative_path}"
                    if exists
                    else f"Missing artifact: {relative_path}",
                    metadata={"path": relative_path},
                )
            )
        return checks

    def evaluate_evidence(
        self,
        events: list[TraceEvent] | None = None,
        summary: dict[str, Any] | None = None,
        workflow_id: str | None = None,
    ) -> list[EvalCheck]:
        events = events if events is not None else read_trace_events(self.project_dir)
        summary = summary if summary is not None else self._read_summary()
        workflow_id = workflow_id or _workflow_id(events, summary)
        if workflow_id not in EVIDENCE_EVAL_WORKFLOWS:
            return []

        output_path = _final_output_path(events, summary)
        if not output_path:
            return [
                EvalCheck(
                    "evidence.grounding_markers",
                    False,
                    "warning",
                    "No final academic output path was recorded for evidence checking.",
                    metadata={"output_path": ""},
                )
            ]

        resolved = _resolve_project_file(self.project_dir, output_path)
        if resolved is None or not resolved.exists() or not resolved.is_file():
            return [
                EvalCheck(
                    "evidence.grounding_markers",
                    False,
                    "warning",
                    "Final academic output was not readable for evidence checking.",
                    metadata={"output_path": output_path},
                )
            ]

        content = resolved.read_text(encoding="utf-8", errors="replace").lower()
        matched = [marker for marker in GROUNDING_MARKERS if marker in content]
        return [
            EvalCheck(
                "evidence.grounding_markers",
                bool(matched),
                "warning",
                "Final academic output includes explicit evidence/source grounding markers."
                if matched
                else "Final academic output does not include explicit evidence/source grounding markers.",
                metadata={"output_path": output_path, "matched_markers": matched},
            )
        ]

    def evaluate_robustness_cases(
        self,
        events: list[TraceEvent] | None = None,
    ) -> list[EvalCheck]:
        events = events if events is not None else read_trace_events(self.project_dir)
        invalid_stages: list[str] = []
        for event in events:
            if event.status != "error" or not event.failure:
                continue
            stage = str(event.failure.get("stage") or "")
            if stage and stage not in STRUCTURED_FAILURE_STAGES:
                invalid_stages.append(stage)
        return [
            EvalCheck(
                "robustness.structured_failure_stages",
                not invalid_stages,
                "error",
                "Structured failure stages are recognized."
                if not invalid_stages
                else f"Unrecognized failure stages: {', '.join(sorted(set(invalid_stages)))}",
                metadata={"invalid_stages": invalid_stages},
            )
        ]

    def write_report(self, report: EvalReport) -> tuple[Path, Path]:
        eval_dir = self.project_dir / "agent_artifacts" / "eval"
        eval_dir.mkdir(parents=True, exist_ok=True)
        json_path = eval_dir / "eval_report.json"
        md_path = eval_dir / "eval_report.md"
        json_path.write_text(
            json.dumps(report.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        md_path.write_text(_render_markdown(report), encoding="utf-8")
        return json_path, md_path

    def _read_summary(self) -> dict[str, Any]:
        if not self.summary_path.exists():
            return {}
        payload = json.loads(self.summary_path.read_text(encoding="utf-8"))
        return payload if isinstance(payload, dict) else {}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run deterministic agent trace evals.")
    parser.add_argument("--project-dir", required=True)
    args = parser.parse_args(argv)
    project_dir = Path(args.project_dir)
    trace_path = project_dir / "agent_artifacts" / "trace" / "events.jsonl"
    if not trace_path.exists():
        print("No trace found at agent_artifacts/trace/events.jsonl")
        return 1

    runner = EvalRunner(project_dir)
    report = runner.evaluate()
    _, md_path = runner.write_report(report)
    print(f"workflow_id={report.workflow_id}")
    print(f"checks={len(report.checks)}")
    print(f"passed={report.summary.get('passed_checks', 0)}")
    print(f"warnings={report.summary.get('warnings', 0)}")
    print(f"errors={report.summary.get('errors', 0)}")
    print(f"report={md_path}")
    return 0 if report.passed else 1


def _workflow_id(events: list[TraceEvent], summary: dict[str, Any]) -> str:
    if summary.get("workflow_id"):
        return str(summary["workflow_id"])
    if events:
        return events[0].workflow_id
    return "unknown"


def _run_id(events: list[TraceEvent], summary: dict[str, Any]) -> str:
    if summary.get("run_id"):
        return str(summary["run_id"])
    if events:
        return events[0].run_id
    return "unknown"


def _roles_run(events: list[TraceEvent], summary: dict[str, Any]) -> list[str]:
    roles = [str(role) for role in summary.get("roles_run") or []]
    for event in events:
        if event.event_type == "role" and event.status == "complete" and event.role:
            if event.role.value not in roles:
                roles.append(event.role.value)
    return roles


def _artifact_paths(events: list[TraceEvent], summary: dict[str, Any]) -> list[str]:
    paths: list[str] = []
    for relative_path in summary.get("artifacts") or []:
        _append_path(paths, relative_path)
    if summary.get("output_path"):
        _append_path(paths, summary["output_path"])
    for event in events:
        for relative_path in event.artifact_paths:
            _append_path(paths, relative_path)
    return paths


def _final_output_path(events: list[TraceEvent], summary: dict[str, Any]) -> str:
    output_path = summary.get("output_path")
    if output_path:
        return str(output_path).replace("\\", "/")
    for event in reversed(events):
        if event.event_type == "workflow" and event.status == "complete":
            metadata_output = event.metadata.get("output_path")
            if metadata_output:
                return str(metadata_output).replace("\\", "/")
        for relative_path in reversed(event.artifact_paths):
            normalized = str(relative_path).replace("\\", "/")
            if "/outputs/" in normalized or normalized.startswith("outputs/"):
                return normalized
    return ""


def _resolve_project_file(project_dir: Path, raw_path: str) -> Path | None:
    candidate = Path(raw_path)
    resolved = candidate.resolve() if candidate.is_absolute() else (project_dir / candidate).resolve()
    try:
        resolved.relative_to(project_dir)
    except ValueError:
        return None
    return resolved


def _missing_planner_metadata(metadata: dict[str, Any], workflow_id: str) -> list[str]:
    missing: list[str] = []
    confidence = metadata.get("planner_confidence")
    if not isinstance(confidence, (int, float)):
        missing.append("planner_confidence")
    if not str(metadata.get("planner_reason") or "").strip():
        missing.append("planner_reason")
    scores = metadata.get("planner_candidate_scores")
    if not isinstance(scores, list) or not scores:
        missing.append("planner_candidate_scores")
    elif workflow_id not in {
        str(score.get("workflow_id") or "")
        for score in scores
        if isinstance(score, dict)
    }:
        missing.append("planner_candidate_scores.selected_workflow")
    return missing


def _expected_role_write_tools(events: list[TraceEvent]) -> list[tuple[str, str, str]]:
    expected: list[tuple[str, str, str]] = []
    for event in events:
        if event.event_type != "role" or event.status != "complete" or event.role is None:
            continue
        role = event.role.value
        tool_name = EXPECTED_WRITE_TOOL_BY_ROLE.get(role)
        if tool_name:
            expected.append((event.task_id or "", role, tool_name))
    return expected


def _tool_name(event: TraceEvent) -> str:
    return str(event.metadata.get("tool_name") or "")


def _tool_event_label(event: TraceEvent) -> str:
    role = event.role.value if event.role else "unknown-role"
    task_id = event.task_id or "unknown-task"
    tool_name = _tool_name(event) or "unknown-tool"
    return f"{task_id}:{role}:{tool_name}"


def _append_path(paths: list[str], value: Any) -> None:
    if not value:
        return
    path = str(value).replace("\\", "/")
    if path not in paths:
        paths.append(path)


def _render_markdown(report: EvalReport) -> str:
    lines = [
        "# Agent Eval Report",
        "",
        f"- run_id: `{report.run_id}`",
        f"- workflow_id: `{report.workflow_id}`",
        f"- passed: `{str(report.passed).lower()}`",
        f"- checks: `{len(report.checks)}`",
        "",
        "## Checks",
        "",
    ]
    for check in report.checks:
        status = "PASS" if check.passed else "FAIL"
        lines.append(f"- {status} [{check.severity}] {check.name}: {check.message}")
    return "\n".join(lines).rstrip() + "\n"


if __name__ == "__main__":
    raise SystemExit(main())
