import json
import subprocess
import sys
from pathlib import Path

from backend.agent_runtime.eval import EvalRunner, main
from backend.agent_runtime.task import AgentRole
from backend.agent_runtime.trace import TraceRecorder


def _successful_trace(tmp_path: Path) -> TraceRecorder:
    recorder = TraceRecorder(tmp_path, run_id="run-1", workflow_id="paper_to_ppt")
    recorder.record_workflow_started(
        metadata={
            "agent_team": ["researcher", "storyboarder", "slide_builder", "reviewer"],
            "planner_confidence": 1.0,
            "planner_reason": "Selected explicit workflow 'paper_to_ppt'.",
            "planner_candidate_scores": [{"workflow_id": "paper_to_ppt", "score": 1.0}],
        }
    )
    (tmp_path / "exports").mkdir(parents=True)
    (tmp_path / "exports" / "presentation_agent_mvp.pptx").write_bytes(b"pptx")
    for task_id, role in (
        ("research", AgentRole.RESEARCHER),
        ("storyboard", AgentRole.STORYBOARDER),
        ("slide-1", AgentRole.SLIDE_BUILDER),
        ("review-1", AgentRole.REVIEWER),
    ):
        recorder.record_role_started(task_id, role)
        recorder.record_role_complete(task_id, role)
    recorder.record_artifact("exports/presentation_agent_mvp.pptx", kind="pptx", status="complete")
    recorder.record_workflow_complete(output_path="exports/presentation_agent_mvp.pptx")
    recorder.write_summary(status="complete", output_path="exports/presentation_agent_mvp.pptx")
    return recorder


def _successful_academic_trace(
    tmp_path: Path,
    *,
    skip_tool_task_id: str = "",
    omit_permission_for_task_id: str = "",
) -> TraceRecorder:
    recorder = TraceRecorder(tmp_path, run_id="run-1", workflow_id="paper_summary")
    recorder.record_workflow_started(
        metadata={
            "agent_team": ["researcher", "writer", "reviewer"],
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
        path = tmp_path / artifact_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"# {task_id}\n", encoding="utf-8")
        recorder.record_role_started(task_id, role)
        if task_id != skip_tool_task_id:
            metadata = {}
            if task_id != omit_permission_for_task_id:
                metadata["permission_decision"] = "allow"
            recorder.record_tool(
                tool_name,
                role,
                status="complete",
                task_id=task_id,
                artifact_paths=(artifact_path,),
                metadata=metadata,
            )
        recorder.record_role_complete(task_id, role, artifact_paths=(artifact_path,))
        recorder.record_artifact(artifact_path, kind="markdown", status="complete")
    recorder.record_workflow_complete(output_path="agent_artifacts/outputs/paper_summary.md")
    recorder.write_summary(status="complete", output_path="agent_artifacts/outputs/paper_summary.md")
    return recorder


def test_eval_runner_passes_successful_trace(tmp_path: Path) -> None:
    _successful_trace(tmp_path)

    report = EvalRunner(tmp_path).evaluate()

    assert report.passed is True
    assert any(check.name == "trace.workflow_completed" for check in report.checks)


def test_eval_runner_fails_when_expected_role_missing(tmp_path: Path) -> None:
    recorder = TraceRecorder(tmp_path, run_id="run-1", workflow_id="paper_to_ppt")
    recorder.record_workflow_started(
        metadata={"agent_team": ["researcher", "storyboarder", "slide_builder", "reviewer"]}
    )
    recorder.record_role_started("research", AgentRole.RESEARCHER)
    recorder.record_role_complete("research", AgentRole.RESEARCHER)
    recorder.write_summary(status="complete")

    report = EvalRunner(tmp_path).evaluate()

    assert report.passed is False
    assert any(check.name == "trace.expected_roles" and not check.passed for check in report.checks)


def test_eval_runner_flags_missing_artifact(tmp_path: Path) -> None:
    recorder = TraceRecorder(tmp_path, run_id="run-1", workflow_id="paper_to_ppt")
    recorder.record_artifact("exports/missing.pptx", kind="pptx", status="complete")
    recorder.write_summary(status="complete", output_path="exports/missing.pptx")

    report = EvalRunner(tmp_path).evaluate()

    assert report.passed is False
    assert any(check.name == "result.artifact_exists" and not check.passed for check in report.checks)


def test_eval_runner_checks_planner_metadata_for_registered_workflow(tmp_path: Path) -> None:
    _successful_academic_trace(tmp_path)

    report = EvalRunner(tmp_path).evaluate()

    assert report.passed is True
    assert any(check.name == "planner.trace_metadata" and check.passed for check in report.checks)


def test_eval_runner_fails_when_planner_metadata_is_missing(tmp_path: Path) -> None:
    recorder = TraceRecorder(tmp_path, run_id="run-1", workflow_id="paper_summary")
    recorder.record_workflow_started(metadata={"agent_team": ["researcher", "writer", "reviewer"]})
    recorder.write_summary(status="complete")

    report = EvalRunner(tmp_path).evaluate()

    assert report.passed is False
    assert any(
        check.name == "planner.trace_metadata" and not check.passed
        for check in report.checks
    )


def test_eval_runner_checks_academic_tool_trace_for_completed_roles(tmp_path: Path) -> None:
    _successful_academic_trace(tmp_path)

    report = EvalRunner(tmp_path).evaluate()

    assert report.passed is True
    assert any(check.name == "tools.expected_role_writes" and check.passed for check in report.checks)
    assert any(check.name == "tools.permission_metadata" and check.passed for check in report.checks)


def test_eval_runner_warns_when_academic_output_lacks_grounding_markers(tmp_path: Path) -> None:
    _successful_academic_trace(tmp_path)

    report = EvalRunner(tmp_path).evaluate()

    check = next(check for check in report.checks if check.name == "evidence.grounding_markers")
    assert report.passed is True
    assert check.passed is False
    assert check.severity == "warning"
    assert check.metadata["output_path"] == "agent_artifacts/outputs/paper_summary.md"


def test_eval_runner_accepts_academic_output_with_evidence_marker(tmp_path: Path) -> None:
    _successful_academic_trace(tmp_path)
    output = tmp_path / "agent_artifacts" / "outputs" / "paper_summary.md"
    output.write_text(
        "# Paper Summary\n\n## Evidence\n\n- Source: method section supports the claim.\n",
        encoding="utf-8",
    )

    report = EvalRunner(tmp_path).evaluate()

    check = next(check for check in report.checks if check.name == "evidence.grounding_markers")
    assert report.passed is True
    assert check.passed is True
    assert check.metadata["matched_markers"] == ["## evidence", "source:"]


def test_eval_runner_accepts_paper_qa_answerer_write_tool(tmp_path: Path) -> None:
    recorder = TraceRecorder(tmp_path, run_id="run-1", workflow_id="paper_qa")
    recorder.record_workflow_started(
        metadata={
            "agent_team": ["retrieval", "research", "answer", "review"],
            "planner_confidence": 1.0,
            "planner_reason": "Selected explicit workflow 'paper_qa'.",
            "planner_candidate_scores": [{"workflow_id": "paper_qa", "score": 1.0}],
        }
    )
    role_steps = (
        ("retrieval", AgentRole.RETRIEVAL, "write_retrieval_notes", "agent_artifacts/retrieval/notes.md"),
        ("research", AgentRole.RESEARCHER, "write_research", "agent_artifacts/research/findings.md"),
        ("answer", AgentRole.ANSWERER, "write_answer", "agent_artifacts/outputs/paper_qa.md"),
        ("review", AgentRole.REVIEWER, "write_review", "agent_artifacts/reviews/paper_qa.md"),
    )
    for task_id, role, tool_name, artifact_path in role_steps:
        path = tmp_path / artifact_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"# {task_id}\n", encoding="utf-8")
        recorder.record_role_started(task_id, role)
        recorder.record_tool(
            tool_name,
            role,
            status="complete",
            task_id=task_id,
            artifact_paths=(artifact_path,),
            metadata={"permission_decision": "allow"},
        )
        recorder.record_role_complete(task_id, role, artifact_paths=(artifact_path,))
        recorder.record_artifact(artifact_path, kind="markdown", status="complete")
    recorder.record_workflow_complete(output_path="agent_artifacts/outputs/paper_qa.md")
    recorder.write_summary(status="complete", output_path="agent_artifacts/outputs/paper_qa.md")

    report = EvalRunner(tmp_path).evaluate()

    assert report.passed is True
    expected_roles = next(
        check.metadata["expected_roles"]
        for check in report.checks
        if check.name == "trace.expected_roles"
    )
    expected_tools = next(
        check.metadata["expected"]
        for check in report.checks
        if check.name == "tools.expected_role_writes"
    )
    assert "answerer" in expected_roles
    assert {"task_id": "answer", "role": "answerer", "tool_name": "write_answer"} in expected_tools


def test_eval_runner_fails_when_academic_role_write_tool_missing(tmp_path: Path) -> None:
    _successful_academic_trace(tmp_path, skip_tool_task_id="writing")

    report = EvalRunner(tmp_path).evaluate()

    assert report.passed is False
    assert any(
        check.name == "tools.expected_role_writes" and not check.passed
        for check in report.checks
    )


def test_eval_runner_flags_tool_trace_without_permission_metadata(tmp_path: Path) -> None:
    _successful_academic_trace(tmp_path, omit_permission_for_task_id="writing")

    report = EvalRunner(tmp_path).evaluate()

    assert report.passed is False
    assert any(
        check.name == "tools.permission_metadata" and not check.passed
        for check in report.checks
    )


def test_eval_runner_accepts_tool_failure_stages(tmp_path: Path) -> None:
    recorder = TraceRecorder(tmp_path, run_id="run-1", workflow_id="paper_summary")
    recorder.record_tool(
        "write_markdown",
        AgentRole.WRITER,
        status="error",
        failure={"stage": "tool_execution", "message": "Path is outside project directory."},
    )
    recorder.record_tool(
        "write_markdown",
        AgentRole.REVIEWER,
        status="error",
        failure={"stage": "permission_denied", "message": "reviewer cannot use write_markdown."},
    )

    checks = EvalRunner(tmp_path).evaluate_robustness_cases()

    assert checks[0].passed is True


def test_eval_cli_writes_json_and_markdown_reports(tmp_path: Path, capsys) -> None:
    _successful_trace(tmp_path)

    exit_code = main(["--project-dir", str(tmp_path)])

    assert exit_code == 0
    report_json = tmp_path / "agent_artifacts" / "eval" / "eval_report.json"
    report_md = tmp_path / "agent_artifacts" / "eval" / "eval_report.md"
    assert report_json.exists()
    assert report_md.exists()
    assert json.loads(report_json.read_text(encoding="utf-8"))["passed"] is True
    assert "workflow_id=paper_to_ppt" in capsys.readouterr().out


def test_eval_module_cli_runs_without_runtime_warning(tmp_path: Path) -> None:
    _successful_trace(tmp_path)

    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "backend.agent_runtime.eval",
            "--project-dir",
            str(tmp_path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0
    assert "RuntimeWarning" not in result.stderr


def test_eval_types_are_exported_from_agent_runtime_package() -> None:
    from backend.agent_runtime import EvalReport as ExportedEvalReport
    from backend.agent_runtime import EvalRunner as ExportedEvalRunner

    assert ExportedEvalReport.__name__ == "EvalReport"
    assert ExportedEvalRunner is EvalRunner
