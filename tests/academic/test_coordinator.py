from backend.academic.agents import build_academic_agent_registry
from backend.academic.coordinator import AcademicCoordinator
from backend.academic.planner import PlannerInput
from backend.academic.workflows.definitions import build_academic_workflow_registry


def test_academic_agent_registry_includes_reusable_agent_team() -> None:
    registry = build_academic_agent_registry()
    agent_ids = tuple(agent.agent_id for agent in registry.all())

    assert "coordinator" in agent_ids
    assert "research" in agent_ids
    assert "planning" in agent_ids
    assert "slide" in agent_ids
    assert "writing" in agent_ids
    assert "review" in agent_ids
    assert "retrieval" in agent_ids
    assert "export" in agent_ids


def test_academic_workflow_registry_contains_future_academic_workflows() -> None:
    registry = build_academic_workflow_registry()
    workflow_ids = tuple(workflow.workflow_id for workflow in registry.all())

    assert "paper_to_ppt" in workflow_ids
    assert "paper_summary" in workflow_ids
    assert "literature_review" in workflow_ids
    assert "paper_qa" in workflow_ids


def test_coordinator_selects_paper_to_ppt_for_slide_intent() -> None:
    coordinator = AcademicCoordinator()

    decision = coordinator.select_workflow("帮我把这篇论文做成答辩 PPT")

    assert decision.workflow.workflow_id == "paper_to_ppt"
    assert decision.agent_team == ("research", "planning", "slide", "review", "export")


def test_coordinator_selects_other_academic_workflows() -> None:
    coordinator = AcademicCoordinator()

    assert coordinator.select_workflow("总结这篇论文的方法和贡献").workflow.workflow_id == "paper_summary"
    assert coordinator.select_workflow("查一下这篇论文的相关工作").workflow.workflow_id == "literature_review"
    assert coordinator.select_workflow("回答这篇论文里的实验问题").workflow.workflow_id == "paper_qa"


def test_coordinator_honors_explicit_workflow_id() -> None:
    coordinator = AcademicCoordinator()

    decision = coordinator.select_workflow(
        "make slides",
        workflow_id="paper_summary",
    )

    assert decision.workflow.workflow_id == "paper_summary"


def test_coordinator_returns_structured_planner_decision() -> None:
    coordinator = AcademicCoordinator()

    decision = coordinator.plan(PlannerInput("总结这篇论文的方法和贡献", has_source=True))

    assert decision.supported is True
    assert decision.workflow_id == "paper_summary"
    assert decision.agents[0].agent_id == "research"
    assert decision.confidence > 0


def test_coordinator_select_workflow_raises_for_unsupported_planner_decision() -> None:
    coordinator = AcademicCoordinator()

    try:
        coordinator.select_workflow("please book a restaurant")
    except KeyError as exc:
        assert "No registered workflow matches the request." in str(exc)
    else:
        raise AssertionError("select_workflow should raise for unsupported planner decisions")
