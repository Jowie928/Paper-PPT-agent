import json
from pathlib import Path

from backend.agent_runtime.task import AgentRole
from backend.agent_runtime.trace import TraceEvent, TraceRecorder, read_trace_events


def test_trace_event_serializes_agent_role() -> None:
    event = TraceEvent(
        run_id="run-1",
        workflow_id="paper_to_ppt",
        event_type="role",
        status="started",
        span_id="span-1",
        task_id="research",
        role=AgentRole.RESEARCHER,
    )

    assert event.to_dict()["role"] == "researcher"


def test_trace_recorder_writes_jsonl_events(tmp_path: Path) -> None:
    recorder = TraceRecorder(tmp_path, run_id="run-1", workflow_id="paper_to_ppt")

    recorder.record(
        TraceEvent(
            run_id="run-1",
            workflow_id="paper_to_ppt",
            event_type="workflow",
            status="started",
            span_id="workflow-1",
            message="start",
        )
    )

    trace_path = tmp_path / "agent_artifacts" / "trace" / "events.jsonl"
    rows = [json.loads(line) for line in trace_path.read_text(encoding="utf-8").splitlines()]

    assert rows[0]["event_type"] == "workflow"
    assert rows[0]["status"] == "started"


def test_trace_recorder_writes_summary_from_events(tmp_path: Path) -> None:
    recorder = TraceRecorder(tmp_path, run_id="run-1", workflow_id="paper_to_ppt")
    recorder.record_role_started("research", AgentRole.RESEARCHER, expected_outputs=("a.json",))
    recorder.record_role_complete(
        "research",
        AgentRole.RESEARCHER,
        artifact_paths=("a.json",),
        attempts=2,
    )

    summary_path = recorder.write_summary(status="complete", output_path="exports/out.pptx")
    summary = json.loads(summary_path.read_text(encoding="utf-8"))

    assert summary["status"] == "complete"
    assert summary["roles_run"] == ["researcher"]
    assert summary["total_retries"] == 1
    assert summary["output_path"] == "exports/out.pptx"
    assert len(read_trace_events(tmp_path)) == 2


def test_trace_recorder_records_harness_attempt(tmp_path: Path) -> None:
    recorder = TraceRecorder(tmp_path, run_id="run-1", workflow_id="paper_to_ppt")

    recorder.record_harness_attempt(
        {
            "task_id": "research",
            "role": "researcher",
            "attempt": 1,
            "max_attempts": 2,
            "status": "error",
            "stage": "payload_validation",
            "retry_reason": "missing_fields",
            "missing_fields": ["findings"],
        }
    )

    event = read_trace_events(tmp_path)[0]

    assert event.event_type == "harness_attempt"
    assert event.status == "error"
    assert event.role == AgentRole.RESEARCHER
    assert event.failure == {"stage": "payload_validation", "message": "missing_fields"}


def test_trace_recorder_records_tool_event(tmp_path: Path) -> None:
    recorder = TraceRecorder(tmp_path, run_id="run-1", workflow_id="paper_summary")

    recorder.record_tool(
        "write_markdown",
        AgentRole.WRITER,
        status="complete",
        task_id="writing",
        artifact_paths=("agent_artifacts/outputs/paper_summary.md",),
        metadata={"permission_decision": "allow"},
    )

    event = read_trace_events(tmp_path)[0]

    assert event.event_type == "tool"
    assert event.status == "complete"
    assert event.task_id == "writing"
    assert event.role == AgentRole.WRITER
    assert event.metadata["tool_name"] == "write_markdown"
    assert event.metadata["permission_decision"] == "allow"


def test_trace_summary_write_failure_does_not_crash_workflow(tmp_path: Path) -> None:
    recorder = TraceRecorder(tmp_path, run_id="run-1", workflow_id="paper_to_ppt")
    recorder.record_workflow_started()
    recorder.summary_path.mkdir(parents=True)

    path = recorder.write_summary(status="complete")

    assert path == recorder.summary_path


def test_trace_types_are_exported_from_agent_runtime_package() -> None:
    from backend.agent_runtime import TraceEvent as ExportedTraceEvent
    from backend.agent_runtime import TraceRecorder as ExportedTraceRecorder

    assert ExportedTraceEvent is TraceEvent
    assert ExportedTraceRecorder is TraceRecorder
