from pathlib import Path

from backend.agent_runtime.permissions import PermissionDecision
from backend.agent_runtime.task import AgentRole
from backend.agent_runtime.tool_execution import (
    ToolCall,
    ToolExecutor,
    build_project_tool_registry,
)
from backend.agent_runtime.tool_provider import LocalToolProvider
from backend.agent_runtime.tools import ToolDefinition, ToolRegistry, ToolResult
from backend.agent_runtime.trace import TraceRecorder, read_trace_events


def _executor(tmp_path: Path) -> ToolExecutor:
    return ToolExecutor(
        provider=LocalToolProvider(registry=build_project_tool_registry(tmp_path)),
        trace=TraceRecorder(tmp_path, run_id="run-1", workflow_id="paper_summary"),
    )


def test_tool_executor_writes_markdown_artifact(tmp_path: Path) -> None:
    executor = _executor(tmp_path)

    record = executor.execute(
        AgentRole.WRITER,
        ToolCall(
            "write_markdown",
            {
                "path": "agent_artifacts/outputs/paper_summary.md",
                "content": "# Paper Summary\n",
            },
        ),
        task_id="writing",
    )

    output_path = tmp_path / "agent_artifacts" / "outputs" / "paper_summary.md"
    event = read_trace_events(tmp_path)[0]

    assert record.permission.decision == PermissionDecision.ALLOW
    assert record.result.ok is True
    assert record.result.artifacts == ("agent_artifacts/outputs/paper_summary.md",)
    assert output_path.read_text(encoding="utf-8") == "# Paper Summary\n"
    assert event.event_type == "tool"
    assert event.status == "complete"
    assert event.metadata["tool_name"] == "write_markdown"
    assert event.metadata["provider"] == "local"
    assert event.metadata["arg_keys"] == ["content", "path"]
    assert "# Paper Summary" not in str(event.metadata)


def test_tool_executor_writes_answer_artifact(tmp_path: Path) -> None:
    executor = _executor(tmp_path)

    record = executor.execute(
        AgentRole.ANSWERER,
        ToolCall(
            "write_answer",
            {
                "path": "agent_artifacts/outputs/paper_qa.md",
                "content": "# Paper Q&A\n",
            },
        ),
        task_id="answer",
    )

    output_path = tmp_path / "agent_artifacts" / "outputs" / "paper_qa.md"
    event = read_trace_events(tmp_path)[0]

    assert record.permission.decision == PermissionDecision.ALLOW
    assert record.result.ok is True
    assert record.result.artifacts == ("agent_artifacts/outputs/paper_qa.md",)
    assert output_path.read_text(encoding="utf-8") == "# Paper Q&A\n"
    assert event.metadata["tool_name"] == "write_answer"
    assert event.status == "complete"


def test_tool_executor_reads_retrieval_notes(tmp_path: Path) -> None:
    notes_path = tmp_path / "agent_artifacts" / "retrieval" / "notes.md"
    notes_path.parent.mkdir(parents=True)
    notes_path.write_text("# Retrieval Notes\n", encoding="utf-8")
    executor = _executor(tmp_path)

    record = executor.execute(
        AgentRole.ANSWERER,
        ToolCall("read_retrieval_notes", {"path": "agent_artifacts/retrieval/notes.md"}),
        task_id="answer",
    )

    event = read_trace_events(tmp_path)[0]

    assert record.permission.decision == PermissionDecision.ALLOW
    assert record.result.ok is True
    assert record.result.data == {
        "path": "agent_artifacts/retrieval/notes.md",
        "content": "# Retrieval Notes\n",
    }
    assert event.metadata["tool_name"] == "read_retrieval_notes"
    assert event.status == "complete"


def test_tool_executor_denies_cross_role_calls(tmp_path: Path) -> None:
    executor = _executor(tmp_path)

    record = executor.execute(
        AgentRole.REVIEWER,
        ToolCall(
            "write_markdown",
            {
                "path": "agent_artifacts/outputs/paper_summary.md",
                "content": "# Should Not Write\n",
            },
        ),
        task_id="review",
    )

    event = read_trace_events(tmp_path)[0]

    assert record.permission.decision == PermissionDecision.DENY
    assert record.result.ok is False
    assert "cannot use" in str(record.result.error)
    assert not (tmp_path / "agent_artifacts" / "outputs" / "paper_summary.md").exists()
    assert event.status == "error"
    assert event.failure == {
        "stage": "permission_denied",
        "message": "reviewer cannot use write_markdown.",
    }


def test_tool_executor_denied_calls_do_not_run_handler(tmp_path: Path) -> None:
    called: list[dict] = []
    registry = ToolRegistry()
    registry.register(
        ToolDefinition(
            name="write_slide_svg",
            description="Write a slide SVG.",
            input_schema={"type": "object", "additionalProperties": True},
            output_schema={"type": "object", "additionalProperties": True},
            toolset="slides",
            side_effect="write",
        ),
        handler=lambda args: called.append(args) or ToolResult.success("write_slide_svg"),
    )
    executor = ToolExecutor(provider=LocalToolProvider(registry=registry))

    record = executor.execute(
        AgentRole.REVIEWER,
        ToolCall("write_slide_svg", {"path": "agent_artifacts/slides/slide-1.svg"}),
    )

    assert record.permission.decision == PermissionDecision.DENY
    assert record.result.ok is False
    assert called == []


def test_tool_executor_rejects_path_traversal_as_structured_failure(tmp_path: Path) -> None:
    executor = _executor(tmp_path)

    record = executor.execute(
        AgentRole.WRITER,
        ToolCall("write_markdown", {"path": "../escape.md", "content": "bad"}),
        task_id="writing",
    )

    event = read_trace_events(tmp_path)[0]

    assert record.permission.decision == PermissionDecision.ALLOW
    assert record.result.ok is False
    assert "outside project directory" in str(record.result.error)
    assert not (tmp_path.parent / "escape.md").exists()
    assert event.status == "error"
    assert event.failure == {
        "stage": "tool_execution",
        "message": "Path is outside project directory: ../escape.md",
    }
