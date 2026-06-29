import subprocess
import sys
from pathlib import Path


def test_academic_demo_cli_runs_fake_workflow_and_eval(tmp_path: Path) -> None:
    project_dir = tmp_path / "academic-demo"

    result = subprocess.run(
        [
            sys.executable,
            "scripts/run_academic_agent_demo.py",
            "--workflow",
            "paper_summary",
            "--instruction",
            "Summarize the paper for a systems interview demo.",
            "--project-dir",
            str(project_dir),
        ],
        check=False,
        capture_output=True,
        text=True,
    )

    output_path = project_dir / "agent_artifacts" / "outputs" / "paper_summary.md"
    handoff_path = project_dir / "agent_artifacts" / "HANDOFF.md"
    trace_path = project_dir / "agent_artifacts" / "trace" / "events.jsonl"
    eval_report = project_dir / "agent_artifacts" / "eval" / "eval_report.md"

    assert result.returncode == 0, result.stderr
    assert output_path.exists()
    assert handoff_path.exists()
    assert trace_path.exists()
    assert eval_report.exists()
    assert "workflow_id=paper_summary" in result.stdout
    assert f"output_path={output_path}" in result.stdout
    assert "eval_errors=0" in result.stdout
