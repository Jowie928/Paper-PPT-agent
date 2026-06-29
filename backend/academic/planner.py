from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from backend.agent_runtime.agents import AgentDefinition
from backend.agent_runtime.workflow import WorkflowDefinition, WorkflowRegistry


@dataclass(frozen=True)
class PlannerInput:
    intent: str
    workflow_id: str | None = None
    source_type: str | None = None
    has_source: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "intent", str(self.intent or ""))
        object.__setattr__(self, "workflow_id", str(self.workflow_id) if self.workflow_id else None)
        object.__setattr__(self, "source_type", str(self.source_type) if self.source_type else None)
        object.__setattr__(self, "metadata", dict(self.metadata))


@dataclass(frozen=True)
class WorkflowCandidateScore:
    workflow_id: str
    score: float
    matched_tags: tuple[str, ...] = ()
    reason: str = ""


@dataclass(frozen=True)
class PlannerDecision:
    intent: str
    workflow: WorkflowDefinition | None
    workflow_id: str | None
    confidence: float
    reason: str
    agent_team: tuple[str, ...] = ()
    agents: tuple[AgentDefinition, ...] = ()
    required_inputs: tuple[str, ...] = ()
    candidate_scores: tuple[WorkflowCandidateScore, ...] = ()
    unsupported_reason: str | None = None

    @property
    def supported(self) -> bool:
        return self.workflow is not None and self.unsupported_reason is None

    def trace_metadata(self) -> dict[str, Any]:
        return {
            "planner_intent": self.intent,
            "planner_confidence": self.confidence,
            "planner_reason": self.reason,
            "planner_required_inputs": list(self.required_inputs),
            "planner_unsupported_reason": self.unsupported_reason,
            "planner_candidate_scores": [
                {
                    "workflow_id": score.workflow_id,
                    "score": score.score,
                    "matched_tags": list(score.matched_tags),
                    "reason": score.reason,
                }
                for score in self.candidate_scores
            ],
        }


class AcademicPlanner:
    def __init__(self, workflows: WorkflowRegistry) -> None:
        self.workflows = workflows

    def plan(self, planner_input: PlannerInput) -> PlannerDecision:
        if planner_input.workflow_id:
            return self._plan_explicit(planner_input)

        scores = self._score_workflows(planner_input.intent)
        best = max(scores, key=lambda score: score.score, default=None)
        if best is None or best.score <= 0:
            reason = "No registered workflow matches the request."
            return PlannerDecision(
                planner_input.intent,
                None,
                None,
                0.0,
                reason,
                candidate_scores=tuple(scores),
                unsupported_reason=reason,
            )

        workflow = self.workflows.get(best.workflow_id)
        return self._supported_decision(
            planner_input,
            workflow,
            confidence=min(0.95, best.score),
            reason=f"Matched intent to workflow '{workflow.workflow_id}'.",
            candidate_scores=tuple(scores),
        )

    def _plan_explicit(self, planner_input: PlannerInput) -> PlannerDecision:
        try:
            workflow = self.workflows.get(planner_input.workflow_id or "")
        except KeyError:
            reason = f"Unknown workflow: {planner_input.workflow_id}"
            return PlannerDecision(
                planner_input.intent,
                None,
                None,
                0.0,
                reason,
                unsupported_reason=reason,
            )

        return self._supported_decision(
            planner_input,
            workflow,
            confidence=1.0,
            reason=f"Selected explicit workflow '{workflow.workflow_id}'.",
            candidate_scores=tuple(self._score_workflows(planner_input.intent)),
        )

    def _supported_decision(
        self,
        planner_input: PlannerInput,
        workflow: WorkflowDefinition,
        *,
        confidence: float,
        reason: str,
        candidate_scores: tuple[WorkflowCandidateScore, ...],
    ) -> PlannerDecision:
        required_inputs = ("source_file",) if not planner_input.has_source else ()
        return PlannerDecision(
            planner_input.intent,
            workflow,
            workflow.workflow_id,
            confidence,
            reason,
            agent_team=workflow.agent_ids,
            required_inputs=required_inputs,
            candidate_scores=candidate_scores,
        )

    def _score_workflows(self, intent: str) -> list[WorkflowCandidateScore]:
        normalized = intent.lower()
        scores: list[WorkflowCandidateScore] = []
        for workflow in self.workflows.all():
            matched_tags = tuple(tag for tag in workflow.intent_tags if tag in normalized)
            scores.append(
                WorkflowCandidateScore(
                    workflow.workflow_id,
                    float(len(matched_tags)),
                    matched_tags=matched_tags,
                    reason=(
                        f"Matched tags: {', '.join(matched_tags)}."
                        if matched_tags
                        else "No intent tags matched."
                    ),
                )
            )
        return scores
