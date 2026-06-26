from pathlib import Path
import subprocess
import sys

import pytest

from backend.workflows.paper_ppt.smoke import SmokeConfigError, build_external_smoke_request


def test_build_external_smoke_request_reads_openai_compatible_env(monkeypatch) -> None:
    monkeypatch.setenv("PAPER_PPT_AGENT_API_KEY", "test-key")
    monkeypatch.setenv("PAPER_PPT_AGENT_MODEL", "gpt-test")
    monkeypatch.setenv("PAPER_PPT_AGENT_BASE_URL", "https://example.test/v1")

    request = build_external_smoke_request(
        source_path=Path("paper.pdf"),
        source_type="pdf",
        num_pages=1,
    )

    assert request.provider == "openai"
    assert request.api_key == "test-key"
    assert request.model == "gpt-test"
    assert request.base_url == "https://example.test/v1"
    assert request.agent_config == {"runtime": "external_api", "workflow": "paper_ppt_mvp"}


def test_build_external_smoke_request_rejects_missing_credentials(monkeypatch) -> None:
    monkeypatch.delenv("PAPER_PPT_AGENT_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("PAPER_PPT_AGENT_MODEL", "gpt-test")

    with pytest.raises(SmokeConfigError, match="API key"):
        build_external_smoke_request(source_path=None, source_type="pdf", num_pages=1)


def test_smoke_cli_runs_from_project_root(tmp_path: Path) -> None:
    result = subprocess.run(
        [
            sys.executable,
            "scripts/run_paper_ppt_agent_smoke.py",
            "--fake",
            "--no-export",
            "--project-dir",
            str(tmp_path / "smoke"),
        ],
        cwd=Path(__file__).resolve().parents[3],
        capture_output=True,
        text=True,
        timeout=30,
    )

    assert result.returncode == 0, result.stderr
    assert "export:complete" in result.stdout
