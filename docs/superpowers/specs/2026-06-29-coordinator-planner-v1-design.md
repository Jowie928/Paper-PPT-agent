# Coordinator and Planner V1 Design

## Goal

Upgrade the academic multi-agent runtime from a thin keyword workflow selector into an explicit coordinator/planner layer.

The goal is an interview-ready central-agent architecture:

- the coordinator receives the user request
- the planner decides which registered workflow should run
- the decision is structured, explainable, and traceable
- execution still happens through the existing workflow, harness, memory, tool, permission, trace, and handoff boundaries

V1 should prove this is a multi-agent system without becoming a general autonomous graph engine.

## Current Baseline

The current system already has the right lower-level pieces:

- `backend.agent_runtime.agents.AgentRegistry`
- `backend.agent_runtime.workflow.WorkflowRegistry`
- `backend.academic.workflows.definitions.build_academic_workflow_registry()`
- `backend.academic.coordinator.AcademicCoordinator`
- `backend.academic.runner.run_academic_workflow()`
- prompt layering in `backend.agent_runtime.prompts`
- role retry and JSON validation in `backend.agent_runtime.harness`
- memory context in `backend.agent_runtime.memory_context`
- trace/eval in `backend.agent_runtime.trace` and `backend.agent_runtime.eval`
- lightweight handoff in `backend.agent_runtime.handoff`

The weak point is `AcademicCoordinator.select_workflow()`: it returns a workflow and agent team, but the planner decision is not a first-class object. It cannot express confidence, required inputs, unsupported requests, or why a specific workflow beat another workflow.

## References and What to Borrow

### Hermes

Borrow:

- Keep agents, tools, and workflows registered outside the execution loop.
- Treat enabled capabilities as a scoped action space.
- Preserve a central dispatch boundary instead of scattering routing logic through workflows.
- Keep runtime metadata rich enough for trace and later evaluation.

Do not borrow for V1:

- dynamic toolset mutation during a run
- full gateway/session platform routing
- concurrent child-agent spawning
- background review workers
- heavy kanban/task orchestration

### Claude Code

Borrow:

- Keep planner output constrained and structured.
- Keep permission and tool execution outside model/planner text.
- Keep prompt construction layered and explicit.
- Keep failures typed enough for retry, logging, and eval.

Do not borrow for V1:

- broad coding-agent command surface
- interactive permission prompts
- repository edit loops
- complex session compaction
- provider-specific prompt caching behavior

### Current Project Rule

Heavy boundaries are allowed only when they protect a real responsibility boundary.

For coordinator/planner V1, the justified heavy boundary is planning accountability:

- What did the system think the user wanted?
- Which workflow did it choose?
- What other workflows were possible?
- Why can or cannot the system run the request?
- Which agent team will execute?

## Design Options Considered

### Option A: Keep Keyword Selection Only

This is the smallest change, but it keeps the architecture looking like fixed workflow routing. It does not show a real central agent decision layer and will become awkward when more academic operations are added.

### Option B: Add a Deterministic Structured Planner

The planner scores registered workflows using explicit workflow IDs, intent tags, user intent text, and simple input requirements. It returns a structured decision. It cannot invent workflows or execute tools.

This is the V1 choice.

It gives the system a clear multi-agent center while staying small, testable, and easy to explain.

### Option C: Add an LLM Planner Now

An LLM planner is more flexible, but it adds API cost, prompt surface, failure modes, and eval complexity before the deterministic baseline is proven.

This remains a later option behind the same planner interface.

## V1 Scope

Coordinator/planner V1 adds:

- `PlannerInput`: normalized user request plus optional explicit workflow ID and known source metadata.
- `PlannerDecision`: structured decision with selected workflow, confidence, reason, agent team, required inputs, candidate scores, and unsupported reason.
- `WorkflowCandidateScore`: explainable scoring details per registered workflow.
- `AcademicPlanner`: deterministic planner over the registered academic workflows.
- `AcademicCoordinator.plan()`: returns a planner decision.
- Compatibility path: `AcademicCoordinator.select_workflow()` continues returning `CoordinatorDecision` for existing runners.
- Trace metadata: workflow-start trace includes planner intent, confidence, candidate scores, and unsupported information where applicable.

## Non-Goals

V1 does not implement:

- LLM planner calls
- arbitrary workflow graph generation
- dynamic agent creation
- recursive delegation
- parallel subagent spawning
- user approval prompts
- MCP tool discovery changes
- new workflow execution engine
- online planner eval
- self-healing re-planning after role failure

## Planner Model

### PlannerInput

Expected public type:

```python
@dataclass(frozen=True)
class PlannerInput:
    intent: str
    workflow_id: str | None = None
    source_type: str | None = None
    has_source: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)
```

Rules:

- `intent` is the user instruction or an empty string.
- `workflow_id` is an optional explicit override from request config.
- `source_type` is a normalized value such as `pdf`, `latex`, or `None`.
- `has_source` tells the planner whether a source file exists.
- `metadata` may include UI/backend request hints, but V1 must not require them.

### WorkflowCandidateScore

Expected public type:

```python
@dataclass(frozen=True)
class WorkflowCandidateScore:
    workflow_id: str
    score: float
    matched_tags: tuple[str, ...] = ()
    reason: str = ""
```

Rules:

- Scores are deterministic.
- Exact explicit workflow matches win with confidence `1.0`.
- Tag matches increase score.
- Workflows with no score remain visible in candidate scores for debugging.
- Ties are resolved by registry order.

### PlannerDecision

Expected public type:

```python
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
```

Rules:

- Supported decisions always include `workflow`, `workflow_id`, `agent_team`, and `agents`.
- Unsupported decisions include `unsupported_reason` and no workflow.
- `required_inputs` describes missing inputs, not future feature ideas.
- The decision is serializable through helper methods or trace metadata.

## Planning Rules

### Explicit Workflow

If `workflow_id` is provided:

- known workflow: return it with confidence `1.0`
- unknown workflow: return unsupported with reason `Unknown workflow: <id>`

This preserves user/operator control and makes tests predictable.

### Intent Routing

If no explicit workflow is provided:

1. Lowercase the intent.
2. Score each registered workflow by matching intent tags.
3. Select the highest scoring workflow.
4. If no workflow scores above zero, return unsupported.
5. Include all candidate scores in the decision.

V1 does not need fuzzy embeddings or LLM classification.

### Input Requirements

V1 workflows operate on academic source material. The planner can report missing source context, but it should not block every workflow on file presence because current runners can still handle empty source context for smoke tests.

The rule:

- if the selected workflow is academic and `has_source` is false, add `source_file` to `required_inputs`
- keep the decision supported so API smoke tests and fake runners still work
- let runner-level validation decide whether a real external run must fail

This keeps planner responsibility narrow: it reports planning requirements, but it does not own IO validation.

## Data Flow

1. API or runner builds `PlannerInput` from the request.
2. `AcademicCoordinator.plan(input)` calls `AcademicPlanner.plan(input)`.
3. The planner reads only the workflow and agent registries.
4. The coordinator resolves `AgentDefinition` objects for the selected workflow team.
5. The runner records planner metadata in trace workflow-start metadata.
6. The runner executes the selected workflow steps exactly as today.
7. Trace/eval can inspect planner confidence and candidate scores later.

## Error Handling

Planner errors should be structured and early:

- unknown explicit workflow -> unsupported decision, then coordinator raises `KeyError` only on compatibility APIs that expect a workflow
- unmatched intent -> unsupported decision with reason
- missing agent definition for a selected workflow -> raise `KeyError`, because this is a registry integrity bug
- missing source -> supported decision with `required_inputs=("source_file",)`

The runner should not start role execution when the planner returns unsupported.

## Testing Strategy

V1 tests should cover:

- explicit workflow selection returns confidence `1.0`
- unknown explicit workflow returns unsupported decision
- slide/PPT intent chooses `paper_to_ppt`
- summary/review/QA intents choose the expected registered workflows
- unmatched intent is unsupported instead of raising from deep registry selection
- missing source appears in `required_inputs` but does not block selection
- `select_workflow()` remains compatible for existing code
- workflow-start trace metadata includes planner confidence and candidate scores

## Interview Explanation

The concise explanation:

> The coordinator is the central agent boundary. It receives the user request, asks a deterministic planner to choose from the registered workflow action space, records why that decision was made, and then hands execution to role agents through the existing harness. It is intentionally not allowed to invent tools or workflows in V1, so the system is explainable and testable while still being a real multi-agent architecture.

## Later Extensions

The same interface can later support:

- LLM planner behind `AcademicPlanner`
- embeddings-based intent matching
- planner eval datasets
- re-planning after structured role failure
- workflow capability metadata
- dynamic MCP tool availability hints
- additional academic workflows beyond PPT, summary, literature review, and QA

These extensions should be added only when trace/eval data shows the deterministic planner is insufficient.
