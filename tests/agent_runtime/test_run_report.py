from pathlib import Path

from backend.agent_runtime.eval import EvalRunner
from backend.agent_runtime.memory import FileMemoryStore, SQLiteMemoryService
from backend.agent_runtime.run_report import build_agent_run_report
from backend.agent_runtime.task import AgentRole
from backend.agent_runtime.trace import TraceRecorder


def _write_successful_academic_run(project_dir: Path) -> None:
    recorder = TraceRecorder(project_dir, run_id="run-1", workflow_id="paper_summary")
    recorder.record_workflow_started(
        metadata={
            "agent_team": ["researcher", "writer", "reviewer"],
            "planner_intent": "Summarize this paper.",
            "planner_confidence": 1.0,
            "planner_reason": "Selected explicit workflow 'paper_summary'.",
            "planner_candidate_scores": [{"workflow_id": "paper_summary", "score": 1.0}],
        }
    )
    role_steps = (
        ("research", AgentRole.RESEARCHER, "write_research", "agent_artifacts/research/findings.md"),
        ("writing", AgentRole.WRITER, "write_markdown", "agent_artifacts/outputs/paper_summary.md"),
        ("review", AgentRole.REVIEWER, "write_review", "agent_artifacts/reviews/paper_summary.md"),
    )
    for task_id, role, tool_name, artifact_path in role_steps:
        path = project_dir / artifact_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"# {task_id}\n", encoding="utf-8")
        recorder.record_role_started(task_id, role)
        recorder.record_tool(
            tool_name,
            role,
            status="complete",
            task_id=task_id,
            artifact_paths=(artifact_path,),
            metadata={
                "permission_decision": "allow",
                "permission_reason": f"{role.value} can use {tool_name}.",
                "provider": "local",
            },
        )
        recorder.record_role_complete(task_id, role, artifact_paths=(artifact_path,))
        recorder.record_artifact(artifact_path, kind="markdown", status="complete")
    handoff = project_dir / "agent_artifacts" / "HANDOFF.md"
    handoff.write_text("# Handoff\n", encoding="utf-8")
    recorder.record_handoff(
        "agent_artifacts/HANDOFF.md",
        completed_steps=("research", "writing", "review"),
        artifact_paths=("agent_artifacts/outputs/paper_summary.md",),
        next_step="Open the summary.",
    )
    recorder.record_workflow_complete(output_path="agent_artifacts/outputs/paper_summary.md")
    recorder.write_summary(status="complete", output_path="agent_artifacts/outputs/paper_summary.md")
    report = EvalRunner(project_dir).evaluate()
    EvalRunner(project_dir).write_report(report)


def test_run_report_summarizes_successful_academic_run(tmp_path: Path) -> None:
    _write_successful_academic_run(tmp_path)

    report = build_agent_run_report(tmp_path)
    payload = report.to_dict()

    assert payload["run_id"] == "run-1"
    assert payload["workflow_id"] == "paper_summary"
    assert payload["status"] == "complete"
    assert payload["passed"] is True
    assert payload["planner"]["confidence"] == 1.0
    assert any(item["event_type"] == "role" and item["role"] == "writer" for item in payload["timeline"])
    assert any(tool["tool_name"] == "write_markdown" for tool in payload["tools"])
    assert any(
        artifact["path"] == "agent_artifacts/outputs/paper_summary.md" and artifact["exists"]
        for artifact in payload["artifacts"]
    )
    assert payload["eval"]["total_checks"] >= 1
    assert payload["handoff"]["exists"] is True
    assert payload["diagnosis"] == []


def test_run_report_handles_missing_eval_report(tmp_path: Path) -> None:
    _write_successful_academic_run(tmp_path)
    eval_path = tmp_path / "agent_artifacts" / "eval" / "eval_report.json"
    eval_path.unlink()

    report = build_agent_run_report(tmp_path).to_dict()

    assert report["eval"]["available"] is False
    assert "Eval report is not available." in report["diagnosis"]


def test_run_report_includes_memory_artifacts(tmp_path: Path) -> None:
    _write_successful_academic_run(tmp_path)
    FileMemoryStore(tmp_path).write("run", {"workflow_id": "paper_summary"})
    SQLiteMemoryService(tmp_path).add(
        kind="preference",
        text="Use concise academic summaries.",
        scope="user",
    )

    report = build_agent_run_report(tmp_path).to_dict()

    memory_artifacts = [artifact for artifact in report["artifacts"] if artifact["kind"] == "memory"]
    assert any(artifact["path"] == "agent_artifacts/memory/run.json" for artifact in memory_artifacts)
    assert any(artifact["path"] == "agent_artifacts/memory/memory.db" for artifact in memory_artifacts)
