# Coordinator Planner V1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a deterministic structured planner behind the academic coordinator so routing is explainable, traceable, and constrained to registered workflows.

**Architecture:** Add `backend.academic.planner` for planner data models and scoring logic, then have `AcademicCoordinator` delegate to it while preserving `select_workflow()` compatibility. Finally, record planner metadata in academic workflow traces without changing role execution.

**Tech Stack:** Python dataclasses, existing `AgentRegistry`/`WorkflowRegistry`, pytest, async pytest for runner integration.

---

## File Structure

- Create: `backend/academic/planner.py`
  - Owns `PlannerInput`, `WorkflowCandidateScore`, `PlannerDecision`, and `AcademicPlanner`.
- Modify: `backend/academic/coordinator.py`
  - Wires `AcademicPlanner` into `AcademicCoordinator`.
  - Keeps `CoordinatorDecision` and `select_workflow()` compatible.
- Modify: `backend/academic/runner.py`
  - Builds `PlannerInput` from request metadata.
  - Writes planner metadata into trace workflow-start metadata.
  - Stops early for unsupported planner decisions.
- Test: `tests/academic/test_planner.py`
  - Covers planner data model and deterministic scoring.
- Modify test: `tests/academic/test_coordinator.py`
  - Covers coordinator `plan()` and `select_workflow()` compatibility.
- Modify test: `tests/academic/test_academic_runner.py`
  - Covers trace metadata integration.

---

### Task 1: Planner Core

**Files:**
- Create: `backend/academic/planner.py`
- Test: `tests/academic/test_planner.py`

- [ ] **Step 1: Write failing planner core tests**

Create `tests/academic/test_planner.py`:

```python
from backend.academic.planner import AcademicPlanner, PlannerInput
from backend.academic.workflows.definitions import build_academic_workflow_registry


def test_planner_selects_explicit_workflow_with_full_confidence() -> None:
    planner = AcademicPlanner(build_academic_workflow_registry())

    decision = planner.plan(PlannerInput("make slides", workflow_id="paper_summary", has_source=True))

    assert decision.supported is True
    assert decision.workflow_id == "paper_summary"
    assert decision.confidence == 1.0
    assert decision.reason == "Selected explicit workflow 'paper_summary'."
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
```

- [ ] **Step 2: Run tests to verify they fail**

Run:

```powershell
python -m pytest tests\academic\test_planner.py -q --basetemp=.pytest_tmp
```

Expected: FAIL because `backend.academic.planner` does not exist.

- [ ] **Step 3: Add planner implementation**

Create `backend/academic/planner.py`:

```python
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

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
            return PlannerDecision(
                planner_input.intent,
                None,
                None,
                0.0,
                "No registered workflow matches the request.",
                candidate_scores=tuple(scores),
                unsupported_reason="No registered workflow matches the request.",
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
            score = float(len(matched_tags))
            scores.append(
                WorkflowCandidateScore(
                    workflow.workflow_id,
                    score,
                    matched_tags=matched_tags,
                    reason=(
                        f"Matched tags: {', '.join(matched_tags)}."
                        if matched_tags
                        else "No intent tags matched."
                    ),
                )
            )
        return scores
```

- [ ] **Step 4: Run planner tests to verify pass**

Run:

```powershell
python -m pytest tests\academic\test_planner.py -q --basetemp=.pytest_tmp
```

Expected: 5 passed.

- [ ] **Step 5: Commit planner core**

Run:

```powershell
git add backend\academic\planner.py
git add -f tests\academic\test_planner.py
git commit -m "feat: add academic planner core"
```

---

### Task 2: Coordinator Integration

**Files:**
- Modify: `backend/academic/coordinator.py`
- Modify test: `tests/academic/test_coordinator.py`

- [ ] **Step 1: Write failing coordinator integration tests**

Append to `tests/academic/test_coordinator.py`:

```python
from backend.academic.planner import PlannerInput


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
```

- [ ] **Step 2: Run coordinator tests to verify fail**

Run:

```powershell
python -m pytest tests\academic\test_coordinator.py -q --basetemp=.pytest_tmp
```

Expected: FAIL because `AcademicCoordinator.plan()` is missing and `PlannerDecision.agents` is not wired.

- [ ] **Step 3: Modify coordinator**

Update `backend/academic/coordinator.py` so it imports planner types, constructs `AcademicPlanner`, and exposes `plan()`:

```python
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
```

- [ ] **Step 4: Run coordinator tests to verify pass**

Run:

```powershell
python -m pytest tests\academic\test_coordinator.py -q --basetemp=.pytest_tmp
```

Expected: all coordinator tests pass.

- [ ] **Step 5: Commit coordinator integration**

Run:

```powershell
git add backend\academic\coordinator.py
git add -f tests\academic\test_coordinator.py
git commit -m "feat: wire planner into academic coordinator"
```

---

### Task 3: Runner Trace Integration

**Files:**
- Modify: `backend/academic/runner.py`
- Modify test: `tests/academic/test_academic_runner.py`

- [ ] **Step 1: Write failing runner trace test**

Append to `tests/academic/test_academic_runner.py`:

```python
@pytest.mark.asyncio
async def test_academic_workflow_trace_includes_planner_metadata(tmp_path: Path) -> None:
    request = _request("paper_summary", "Summarize this paper.")

    events = [
        event
        async for event in run_academic_workflow(
            request,
            project_dir=tmp_path,
            runner=FakeAcademicRoleRunner(),
        )
    ]

    rows = [
        json.loads(line)
        for line in (tmp_path / "agent_artifacts" / "trace" / "events.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    workflow_start = next(row for row in rows if row["event_type"] == "workflow" and row["status"] == "started")

    assert events[-1].status == "complete"
    assert workflow_start["metadata"]["planner_confidence"] == 1.0
    assert workflow_start["metadata"]["planner_reason"] == "Selected explicit workflow 'paper_summary'."
    assert workflow_start["metadata"]["planner_candidate_scores"]
```

- [ ] **Step 2: Run runner trace test to verify fail**

Run:

```powershell
python -m pytest tests\academic\test_academic_runner.py::test_academic_workflow_trace_includes_planner_metadata -q --basetemp=.pytest_tmp
```

Expected: FAIL because planner metadata is not yet written into workflow-start trace metadata.

- [ ] **Step 3: Modify runner planner input and trace metadata**

Update imports in `backend/academic/runner.py`:

```python
from backend.academic.planner import PlannerInput
```

Update `_select_workflow()`:

```python
def _select_workflow(request: Any) -> CoordinatorDecision:
    config = getattr(request, "agent_config", None) or {}
    workflow_id = None
    if isinstance(config, dict):
        configured = config.get("workflow")
        if configured:
            workflow_id = str(configured)
    intent = str(getattr(request, "instruction", None) or "")
    file_path = getattr(request, "file_path", None)
    source_type = getattr(request, "source_type", None)
    return AcademicCoordinator().select_workflow(
        intent,
        workflow_id=workflow_id,
        source_type=str(source_type) if source_type else None,
        has_source=bool(file_path),
    )
```

Update workflow-start metadata in `run_academic_workflow()`:

```python
planner_metadata = decision.planner.trace_metadata() if decision.planner is not None else {}
trace.record_workflow_started(
    metadata={
        "workflow_name": decision.workflow.display_name,
        "agent_team": list(decision.agent_team),
        "coordinator_reason": decision.reason,
        "project_dir": str(project_path),
        **planner_metadata,
    }
)
```

- [ ] **Step 4: Run runner trace test to verify pass**

Run:

```powershell
python -m pytest tests\academic\test_academic_runner.py::test_academic_workflow_trace_includes_planner_metadata -q --basetemp=.pytest_tmp
```

Expected: 1 passed.

- [ ] **Step 5: Run focused academic tests**

Run:

```powershell
python -m pytest tests\academic -q --basetemp=.pytest_tmp
```

Expected: all academic tests pass.

- [ ] **Step 6: Commit runner trace integration**

Run:

```powershell
git add backend\academic\runner.py
git add -f tests\academic\test_academic_runner.py
git commit -m "feat: trace academic planner decisions"
```

---

### Task 4: Full Focused Regression

**Files:**
- No source changes expected unless tests expose a real issue.

- [ ] **Step 1: Run focused runtime regression**

Run:

```powershell
python -m pytest tests\agent_runtime tests\academic tests\workflows\paper_ppt tests\api\test_agent_mvp_dispatch.py -q --basetemp=.pytest_tmp
```

Expected: all tests pass.

- [ ] **Step 2: Run smoke/eval if focused regression passes**

Run:

```powershell
python scripts\run_paper_ppt_agent_smoke.py --fake --num-pages 1 --project-dir .pytest_tmp\paper-ppt-planner-smoke
python -m backend.agent_runtime.eval --project-dir .pytest_tmp\paper-ppt-planner-smoke
```

Expected eval output includes `errors=0`.

- [ ] **Step 3: Inspect git status**

Run:

```powershell
git status --short
```

Expected: clean after the three implementation commits, or only expected generated artifacts under ignored paths.

## Self-Review

- Spec coverage: planner input, decision, candidate scores, coordinator compatibility, runner trace metadata, and missing source reporting are all mapped to tasks.
- Unfinished-marker scan: no unfinished markers remain.
- Type consistency: `PlannerInput`, `WorkflowCandidateScore`, `PlannerDecision`, and `AcademicPlanner` names match the design spec and planned imports.
