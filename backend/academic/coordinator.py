from __future__ import annotations

from dataclasses import dataclass

from backend.academic.agents import build_academic_agent_registry
from backend.academic.workflows.definitions import build_academic_workflow_registry
from backend.agent_runtime.agents import AgentDefinition, AgentRegistry
from backend.agent_runtime.workflow import WorkflowDefinition, WorkflowRegistry


@dataclass(frozen=True)
class CoordinatorDecision:
    workflow: WorkflowDefinition
    agent_team: tuple[str, ...]
    agents: tuple[AgentDefinition, ...]
    reason: str


class AcademicCoordinator:
    def __init__(
        self,
        *,
        agents: AgentRegistry | None = None,
        workflows: WorkflowRegistry | None = None,
    ) -> None:
        self.agents = agents or build_academic_agent_registry()
        self.workflows = workflows or build_academic_workflow_registry()

    def select_workflow(
        self,
        intent: str,
        *,
        workflow_id: str | None = None,
    ) -> CoordinatorDecision:
        workflow = self.workflows.select(intent=intent, workflow_id=workflow_id)
        agent_team = workflow.agent_ids
        return CoordinatorDecision(
            workflow=workflow,
            agent_team=agent_team,
            agents=tuple(self.agents.get(agent_id) for agent_id in agent_team),
            reason=(
                f"Selected explicit workflow '{workflow.workflow_id}'."
                if workflow_id
                else f"Matched intent to workflow '{workflow.workflow_id}'."
            ),
        )
