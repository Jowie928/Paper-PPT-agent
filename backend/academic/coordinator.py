from __future__ import annotations

from dataclasses import dataclass, replace

from backend.academic.agents import build_academic_agent_registry
from backend.academic.planner import AcademicPlanner, PlannerDecision, PlannerInput
from backend.academic.workflows.definitions import build_academic_workflow_registry
from backend.agent_runtime.agents import AgentDefinition, AgentRegistry
from backend.agent_runtime.workflow import WorkflowDefinition, WorkflowRegistry


@dataclass(frozen=True)
class CoordinatorDecision:
    workflow: WorkflowDefinition
    agent_team: tuple[str, ...]
    agents: tuple[AgentDefinition, ...]
    reason: str
    planner: PlannerDecision | None = None


class AcademicCoordinator:
    def __init__(
        self,
        *,
        agents: AgentRegistry | None = None,
        workflows: WorkflowRegistry | None = None,
        planner: AcademicPlanner | None = None,
    ) -> None:
        self.agents = agents or build_academic_agent_registry()
        self.workflows = workflows or build_academic_workflow_registry()
        self.planner = planner or AcademicPlanner(self.workflows)

    def plan(self, planner_input: PlannerInput) -> PlannerDecision:
        decision = self.planner.plan(planner_input)
        if not decision.supported:
            return decision
        agents = tuple(self.agents.get(agent_id) for agent_id in decision.agent_team)
        return replace(decision, agents=agents)

    def select_workflow(
        self,
        intent: str,
        *,
        workflow_id: str | None = None,
        source_type: str | None = None,
        has_source: bool = False,
    ) -> CoordinatorDecision:
        planner_decision = self.plan(
            PlannerInput(
                intent,
                workflow_id=workflow_id,
                source_type=source_type,
                has_source=has_source,
            )
        )
        if not planner_decision.supported or planner_decision.workflow is None:
            raise KeyError(planner_decision.unsupported_reason or planner_decision.reason)
        return CoordinatorDecision(
            workflow=planner_decision.workflow,
            agent_team=planner_decision.agent_team,
            agents=planner_decision.agents,
            reason=planner_decision.reason,
            planner=planner_decision,
        )
