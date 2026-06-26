from types import SimpleNamespace

import pytest

from backend.api.schemas import AgentGenerationConfig
from backend.orchestrator.pipeline import GenerationRequest, run_pipeline


def test_agent_config_accepts_external_api_paper_ppt_mvp() -> None:
    config = AgentGenerationConfig(runtime="external_api", workflow="paper_ppt_mvp")

    assert config.runtime == "external_api"
    assert config.workflow == "paper_ppt_mvp"


def test_agent_config_accepts_external_api_academic_workflows() -> None:
    assert AgentGenerationConfig(runtime="external_api", workflow="paper_summary").workflow == "paper_summary"
    assert AgentGenerationConfig(runtime="external_api", workflow="literature_review").workflow == "literature_review"
    assert AgentGenerationConfig(runtime="external_api", workflow="paper_qa").workflow == "paper_qa"


def test_external_api_agent_workflow_requires_model_config() -> None:
    from backend.api.endpoints.generate import _requires_model_config

    config = AgentGenerationConfig(runtime="external_api", workflow="paper_ppt_mvp")
    summary_config = AgentGenerationConfig(runtime="external_api", workflow="paper_summary")

    assert _requires_model_config("agent", config) is True
    assert _requires_model_config("agent", summary_config) is True
    assert _requires_model_config("provider", None) is True
    assert _requires_model_config("agent", AgentGenerationConfig()) is False


@pytest.mark.asyncio
async def test_pipeline_dispatches_paper_ppt_mvp(monkeypatch, tmp_path) -> None:
    async def fake_workflow(request):
        yield SimpleNamespace(
            stage="export",
            status="complete",
            message="fake workflow complete",
            progress=1.0,
            data={"output_path": "deck.pptx"},
        )

    async def legacy_agent_pipeline(request):
        raise AssertionError("legacy agent pipeline should not run")

    import backend.orchestrator.agent_pipeline as legacy
    import backend.workflows.paper_ppt.orchestrator as paper_ppt

    monkeypatch.setattr(legacy, "run_agent_pipeline", legacy_agent_pipeline)
    monkeypatch.setattr(paper_ppt, "run_paper_ppt_agent_mvp", fake_workflow)

    request = GenerationRequest(
        file_path=tmp_path / "paper.pdf",
        source_type="pdf",
        provider="openai",
        model="gpt-test",
        api_key="test-key",
        generation_backend="agent",
        agent_config={"runtime": "external_api", "workflow": "paper_ppt_mvp"},
    )

    events = [event async for event in run_pipeline(request)]

    assert events[-1].stage == "export"
    assert events[-1].status == "complete"
    assert events[-1].message == "fake workflow complete"


@pytest.mark.asyncio
async def test_pipeline_dispatches_external_api_academic_workflow(monkeypatch, tmp_path) -> None:
    async def fake_academic_workflow(request):
        yield SimpleNamespace(
            stage="export",
            status="complete",
            message="fake academic workflow complete",
            progress=1.0,
            data={"output_path": "summary.md", "workflow_id": "paper_summary"},
        )

    async def legacy_agent_pipeline(request):
        raise AssertionError("legacy agent pipeline should not run")

    import backend.academic.runner as academic_runner
    import backend.orchestrator.agent_pipeline as legacy

    monkeypatch.setattr(legacy, "run_agent_pipeline", legacy_agent_pipeline)
    monkeypatch.setattr(academic_runner, "run_academic_workflow", fake_academic_workflow)

    request = GenerationRequest(
        file_path=tmp_path / "paper.pdf",
        source_type="pdf",
        provider="openai",
        model="gpt-test",
        api_key="test-key",
        generation_backend="agent",
        agent_config={"runtime": "external_api", "workflow": "paper_summary"},
    )

    events = [event async for event in run_pipeline(request)]

    assert events[-1].stage == "export"
    assert events[-1].status == "complete"
    assert events[-1].data["workflow_id"] == "paper_summary"
