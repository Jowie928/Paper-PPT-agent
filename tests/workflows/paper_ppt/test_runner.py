from pathlib import Path

import pytest

from backend.agent_runtime.task import AgentRole, AgentTask
from backend.workflows.paper_ppt.artifacts import PaperPPTArtifactStore
from backend.workflows.paper_ppt.runner import ExternalApiRoleRunner, FakeRoleRunner


def _task(tmp_path: Path, role: AgentRole, outputs: list[str], **metadata) -> AgentTask:
    return AgentTask(
        task_id=f"{role.value}-1",
        role=role,
        project_dir=tmp_path,
        prompt=f"Run {role.value}",
        expected_outputs=outputs,
        metadata=metadata,
    )


class FakeRoleClient:
    def __init__(self, payload):
        self.payload = payload
        self.calls = []

    async def complete_json(self, *, role, prompt, model, temperature=0.2, max_tokens=None):
        self.calls.append({"role": role, "prompt": prompt, "model": model})
        return self.payload


@pytest.mark.asyncio
async def test_fake_role_runner_writes_configured_research_payload(tmp_path: Path) -> None:
    store = PaperPPTArtifactStore(tmp_path, run_id="job-1")
    store.initialize(total_slides=1)
    runner = FakeRoleRunner(
        store,
        payloads={
            AgentRole.RESEARCHER: {
                "findings": [{"id": "f1", "summary": "Backend owns artifact writes."}]
            }
        },
    )

    result = await runner.run(
        _task(tmp_path, AgentRole.RESEARCHER, ["agent_artifacts/research/findings.json"])
    )

    assert result.ok is True
    assert store.validate_research()[0]["summary"] == "Backend owns artifact writes."


@pytest.mark.asyncio
async def test_external_api_role_runner_parses_research_payload(tmp_path: Path) -> None:
    store = PaperPPTArtifactStore(tmp_path, run_id="job-1")
    store.initialize(total_slides=1)
    client = FakeRoleClient({"findings": [{"id": "f1", "summary": "External API result"}]})
    runner = ExternalApiRoleRunner(store, client=client, model="gpt-test")

    result = await runner.run(
        _task(tmp_path, AgentRole.RESEARCHER, ["agent_artifacts/research/findings.json"])
    )

    assert result.ok is True
    assert client.calls[0]["model"] == "gpt-test"
    assert store.validate_research()[0]["summary"] == "External API result"


@pytest.mark.asyncio
async def test_external_api_role_runner_writes_slide_svg_and_notes(tmp_path: Path) -> None:
    store = PaperPPTArtifactStore(tmp_path, run_id="job-1")
    store.initialize(total_slides=1)
    client = FakeRoleClient(
        {
            "slide_id": 1,
            "svg": '<svg xmlns="http://www.w3.org/2000/svg"><text>Intro</text></svg>',
            "notes": "Speaker notes",
        }
    )
    runner = ExternalApiRoleRunner(store, client=client, model="gpt-test")

    result = await runner.run(
        _task(tmp_path, AgentRole.SLIDE_BUILDER, ["svg_output/slide_001.svg"], slide_id=1)
    )

    assert result.ok is True
    assert (tmp_path / "svg_output" / "slide_001.svg").exists()
    assert (tmp_path / "notes" / "slide_001.md").read_text(encoding="utf-8") == "Speaker notes"


@pytest.mark.asyncio
async def test_external_api_role_runner_reports_missing_expected_outputs(tmp_path: Path) -> None:
    store = PaperPPTArtifactStore(tmp_path, run_id="job-1")
    store.initialize(total_slides=1)
    client = FakeRoleClient({"slide_id": 1, "notes": "No SVG"})
    runner = ExternalApiRoleRunner(store, client=client, model="gpt-test")

    result = await runner.run(
        _task(tmp_path, AgentRole.SLIDE_BUILDER, ["svg_output/slide_001.svg"], slide_id=1)
    )

    assert result.ok is False
    assert result.error
