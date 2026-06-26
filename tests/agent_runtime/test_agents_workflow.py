import pytest

from backend.agent_runtime.agents import AgentDefinition, AgentRegistry
from backend.agent_runtime.task import AgentRole
from backend.agent_runtime.workflow import WorkflowDefinition, WorkflowRegistry, WorkflowStep


def test_agent_registry_registers_and_retrieves_definitions() -> None:
    registry = AgentRegistry()
    agent = AgentDefinition(
        agent_id="research",
        role=AgentRole.RESEARCHER,
        display_name="Research Agent",
        capabilities=("paper_reading", "summarization"),
        tool_names=("read_source", "write_research"),
    )

    registry.register(agent)

    assert registry.get("research") == agent
    assert registry.for_role(AgentRole.RESEARCHER) == (agent,)


def test_agent_registry_rejects_duplicate_ids() -> None:
    registry = AgentRegistry()
    agent = AgentDefinition("research", AgentRole.RESEARCHER, "Research Agent")
    registry.register(agent)

    with pytest.raises(ValueError, match="already registered"):
        registry.register(agent)


def test_workflow_definition_exposes_agent_team() -> None:
    workflow = WorkflowDefinition(
        workflow_id="paper_to_ppt",
        display_name="Paper to PPT",
        intent_tags=("ppt", "slides"),
        steps=(
            WorkflowStep("research", "research"),
            WorkflowStep("plan", "planning"),
            WorkflowStep("build", "slide"),
        ),
    )

    assert workflow.agent_ids == ("research", "planning", "slide")


def test_workflow_registry_selects_by_key_or_intent_tag() -> None:
    registry = WorkflowRegistry()
    workflow = WorkflowDefinition(
        workflow_id="paper_to_ppt",
        display_name="Paper to PPT",
        intent_tags=("ppt", "slides"),
        steps=(WorkflowStep("research", "research"),),
    )
    registry.register(workflow)

    assert registry.get("paper_to_ppt") == workflow
    assert registry.select(intent="make slides from this paper") == workflow


def test_workflow_registry_rejects_unknown_intent() -> None:
    registry = WorkflowRegistry()

    with pytest.raises(KeyError, match="No workflow"):
        registry.select(intent="translate this paragraph")
