from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class WorkflowStep:
    step_id: str
    agent_id: str
    optional: bool = False


@dataclass(frozen=True)
class WorkflowDefinition:
    workflow_id: str
    display_name: str
    intent_tags: tuple[str, ...] | list[str] = field(default_factory=tuple)
    steps: tuple[WorkflowStep, ...] | list[WorkflowStep] = field(default_factory=tuple)
    description: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "intent_tags",
            tuple(tag.lower() for tag in self.intent_tags),
        )
        object.__setattr__(self, "steps", tuple(self.steps))

    @property
    def agent_ids(self) -> tuple[str, ...]:
        return tuple(step.agent_id for step in self.steps)


class WorkflowRegistry:
    def __init__(self) -> None:
        self._workflows: dict[str, WorkflowDefinition] = {}

    def register(self, workflow: WorkflowDefinition) -> None:
        if workflow.workflow_id in self._workflows:
            raise ValueError(f"Workflow '{workflow.workflow_id}' is already registered.")
        self._workflows[workflow.workflow_id] = workflow

    def get(self, workflow_id: str) -> WorkflowDefinition:
        try:
            return self._workflows[workflow_id]
        except KeyError as exc:
            raise KeyError(f"Unknown workflow: {workflow_id}") from exc

    def select(self, *, intent: str, workflow_id: str | None = None) -> WorkflowDefinition:
        if workflow_id:
            return self.get(workflow_id)

        normalized = intent.lower()
        for workflow in self._workflows.values():
            if any(tag in normalized for tag in workflow.intent_tags):
                return workflow
        raise KeyError(f"No workflow matches intent: {intent}")

    def all(self) -> tuple[WorkflowDefinition, ...]:
        return tuple(self._workflows.values())
