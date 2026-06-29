from backend.academic.planner import AcademicPlanner, PlannerInput
from backend.academic.workflows.definitions import build_academic_workflow_registry


def test_planner_selects_explicit_workflow_with_full_confidence() -> None:
    planner = AcademicPlanner(build_academic_workflow_registry())

    decision = planner.plan(PlannerInput("make slides", workflow_id="paper_summary", has_source=True))

    assert decision.supported is True
    assert decision.workflow_id == "paper_summary"
    assert decision.confidence == 1.0
    assert decision.reason == "Selected explicit workflow 'paper_summary'."
    assert decision.agents == ()
    assert decision.required_inputs == ()


def test_planner_returns_unsupported_for_unknown_explicit_workflow() -> None:
    planner = AcademicPlanner(build_academic_workflow_registry())

    decision = planner.plan(PlannerInput("make slides", workflow_id="unknown_flow", has_source=True))

    assert decision.supported is False
    assert decision.workflow is None
    assert decision.workflow_id is None
    assert decision.unsupported_reason == "Unknown workflow: unknown_flow"


def test_planner_scores_registered_workflows_by_intent_tags() -> None:
    planner = AcademicPlanner(build_academic_workflow_registry())

    decision = planner.plan(PlannerInput("帮我把这篇论文做成答辩 PPT", has_source=True))

    assert decision.supported is True
    assert decision.workflow_id == "paper_to_ppt"
    assert decision.confidence > 0
    assert decision.agent_team == ("research", "planning", "slide", "review", "export")
    ppt_score = next(score for score in decision.candidate_scores if score.workflow_id == "paper_to_ppt")
    assert "ppt" in ppt_score.matched_tags


def test_planner_returns_unsupported_for_unmatched_intent() -> None:
    planner = AcademicPlanner(build_academic_workflow_registry())

    decision = planner.plan(PlannerInput("please book a restaurant", has_source=True))

    assert decision.supported is False
    assert decision.unsupported_reason == "No registered workflow matches the request."
    assert all(score.score == 0 for score in decision.candidate_scores)


def test_planner_reports_missing_source_without_blocking_selection() -> None:
    planner = AcademicPlanner(build_academic_workflow_registry())

    decision = planner.plan(PlannerInput("Summarize this paper."))

    assert decision.supported is True
    assert decision.workflow_id == "paper_summary"
    assert decision.required_inputs == ("source_file",)
