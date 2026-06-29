# Trace and Eval V1 Design

## Goal

Add a lightweight trace and evaluation layer for the academic multi-agent runtime.

The goal is not to build an observability platform. V1 should make each run explainable, replayable enough for debugging, and easy to discuss in interviews:

- what workflow ran
- which agent roles executed
- which harness attempts happened
- which artifacts were produced
- where failures happened
- whether the run passed basic trace/result/robustness checks

## Why This Module Matters

Agent evaluation is harder than ordinary model evaluation because the final answer is not the whole system behavior.

For this project, a run can produce a valid PPTX or Markdown artifact while still hiding weak execution behavior:

- the coordinator selected the wrong workflow but the fake runner still generated output
- a role retried due to missing fields but the final artifact looks fine
- a later agent masked an earlier bad artifact
- a workflow passed only because expected outputs were too loose
- a final result exists, but the agent path is not stable enough to explain

V1 should therefore evaluate both path and outcome:

- trace evaluation checks whether the execution path is reasonable
- result evaluation checks whether final artifacts exist and pass basic validation
- robustness evaluation checks whether boundary failures are structured and predictable

## References and What to Borrow

### Anthropic Agent Evals

Borrow:

- Separate the concepts of task, trial, transcript, outcome, grader, and eval harness.
- Start with a small, high-signal eval set before building a large benchmark.
- Prefer deterministic graders where possible.
- Use LLM-as-judge only where deterministic checks cannot answer the question.
- Treat transcript or trace review as first-class, not just final-output scoring.

Do not borrow for V1:

- large-scale eval management
- complex statistical reporting
- generalized LLM judge calibration workflow
- online sampling pipeline

### TraceRoot

Borrow:

- Trace each run as a timeline of LLM calls, agent actions, tool usage, and failures.
- Preserve structured metadata for later queries.
- Make failure modes explicit enough to summarize.
- Use detector-style categories such as hallucination risk, tool failure, logic failure, and intent drift as future eval dimensions.

Do not borrow for V1:

- OpenTelemetry integration
- cloud dashboard
- automatic GitHub PR fixes
- self-healing production workflow
- hosted observability backend

### Current Project

The current project already has several pieces that make V1 small:

- `backend.agent_runtime.events.AgentEvent`
- workflow progress events from Paper-PPT and academic runners
- `PaperPPTArtifactStore` already creates `agent_artifacts/events.jsonl`
- `RoleRunFailure` from the prompt/harness layer
- structured `AgentResult`
- handoff writer
- deterministic fake runners for tests

V1 should connect these pieces instead of creating a parallel framework.

## V1 Scope

Trace/Eval V1 adds:

- `TraceRecorder` for local JSONL traces.
- `TraceEvent` type with stable fields.
- `TraceSummary` generation at run end.
- role-level trace recording in Paper-PPT and academic workflows.
- harness attempt trace metadata.
- artifact validation trace metadata.
- deterministic eval graders for trace path and output artifacts.
- eval report writer for JSON and Markdown.
- a small CLI to summarize traces and run local eval.
- structured Python logging for key trace events.

## Non-Goals

V1 does not implement:

- dashboard UI
- OpenTelemetry
- database-backed trace search
- hosted monitoring
- alerting
- LLM-as-judge by default
- automatic repair or self-healing
- distributed tracing across processes
- model cost accounting beyond optional metadata fields
- large benchmark suite
- online production sampling

## Trace Model

### Files

Each project run should write:

- `agent_artifacts/trace/events.jsonl`
- `agent_artifacts/trace/summary.json`
- `agent_artifacts/eval/eval_report.json`
- `agent_artifacts/eval/eval_report.md`

### TraceEvent

Expected public type:

```python
@dataclass(frozen=True)
class TraceEvent:
    run_id: str
    workflow_id: str
    event_type: str
    status: str
    span_id: str
    parent_id: str | None = None
    task_id: str | None = None
    role: AgentRole | None = None
    stage: str | None = None
    message: str = ""
    started_at: str | None = None
    ended_at: str | None = None
    duration_ms: int | None = None
    artifact_paths: tuple[str, ...] = ()
    failure: dict[str, Any] | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
```

V1 event types:

- `workflow`
- `role`
- `harness_attempt`
- `artifact`
- `tool`
- `handoff`
- `export`
- `eval`

V1 statuses:

- `started`
- `progress`
- `complete`
- `error`
- `skipped`

### TraceRecorder

Expected public API:

- `TraceRecorder(project_dir, run_id, workflow_id)`
- `record(event: TraceEvent) -> None`
- `span(event_type, ...) -> TraceSpan`
- `write_summary() -> Path`
- `read_events(project_dir) -> list[TraceEvent]`

`TraceSpan` should be a small context helper:

```python
with recorder.span("role", task_id="research", role=AgentRole.RESEARCHER):
    ...
```

For async workflow code, V1 can also expose explicit `record_started()` and `record_complete()` helpers to avoid forcing context-manager use everywhere.

### Event Shape Rules

- `run_id`, `workflow_id`, `event_type`, `status`, and `span_id` are required.
- `role` should serialize to its string value.
- `failure` should reuse `role_failure_to_dict()` when available.
- `metadata` must be JSON-serializable.
- raw model payloads may appear only in failure metadata inherited from harness results.
- full prompts should not be stored in V1 traces.
- prompt metadata may include:
  - `prompt_hash`
  - `prompt_chars`
  - `prompt_layers`
- artifact paths should be relative to the project directory when possible.

## What To Trace

### Workflow

Record:

- workflow selected
- coordinator reason
- agent team
- project directory
- source type
- total slides or workflow output target

### Role Execution

Record one role span per `AgentTask`:

- task id
- role
- expected outputs
- tool names available to the role
- attempts from harness result when available
- produced artifacts
- failure stage if failed

### Harness Attempts

The harness should optionally accept a trace callback or recorder.

Record:

- attempt number
- max attempts
- retry reason
- required fields
- missing fields
- JSON repair notes when available
- final parse/validation status

V1 should not store full provider responses for successful calls.

### Artifact Validation

Record:

- artifact path
- artifact kind
- validation status
- validation error if any

### Export

Record:

- postprocess start/end
- export start/end
- output path
- export error if any

### Handoff

Record:

- handoff path
- completed steps
- artifact paths
- next step

## Eval Model

### Eval Layers

V1 uses three layers:

1. Trace eval
   - Did the expected roles run?
   - Did the workflow follow the registered step order?
   - Did failures have structured stages?
   - Did retry count stay within policy?
   - Did the run avoid unsupported role/tool access?

2. Result eval
   - Did required artifacts exist?
   - Did JSON artifacts parse?
   - Did Markdown artifacts contain non-empty content?
   - Did SVG artifacts pass existing SVG validation?
   - Did PPTX export exist when export was requested?

3. Robustness eval
   - Invalid JSON should produce `json_parse`.
   - Missing required model fields should produce `payload_validation`.
   - Missing expected outputs should produce `missing_outputs`.
   - Artifact write failures should produce `artifact_write`.
   - Unsupported roles should produce `unsupported_role`.

### Grader Types

V1 supports deterministic graders only.

Expected public types:

```python
@dataclass(frozen=True)
class EvalCheck:
    name: str
    passed: bool
    severity: str
    message: str
    metadata: dict[str, Any] = field(default_factory=dict)
```

```python
@dataclass(frozen=True)
class EvalReport:
    run_id: str
    workflow_id: str
    passed: bool
    checks: tuple[EvalCheck, ...]
    summary: dict[str, Any]
```

Severity values:

- `info`
- `warning`
- `error`

The report passes only when no `error` checks fail.

### EvalRunner

Expected public API:

- `EvalRunner(project_dir)`
- `evaluate_trace() -> list[EvalCheck]`
- `evaluate_artifacts() -> list[EvalCheck]`
- `evaluate_robustness_cases() -> list[EvalCheck]`
- `write_report(report) -> tuple[Path, Path]`

Robustness cases should be implemented as unit tests and optional CLI scenarios, not as mandatory work during every real workflow run.

### Eval CLI

Add a small CLI:

```powershell
python -m backend.agent_runtime.eval --project-dir .pytest_tmp\paper-ppt-tools-smoke
```

Expected output:

```text
workflow_id=paper_to_ppt
checks=12
passed=12
warnings=0
errors=0
report=...\agent_artifacts\eval\eval_report.md
```

If no trace exists, the CLI should return a clear error:

```text
No trace found at agent_artifacts/trace/events.jsonl
```

## Logging

Logging is worth doing in V1, but it should not become a separate subsystem.

Use Python structured logging as a mirror of important trace events:

- logger name: `agent_runtime.trace`
- log levels:
  - `info` for start/complete
  - `warning` for retries and eval warnings
  - `error` for role/workflow failures
- structured fields should match trace fields where practical

Trace remains the source of truth for run replay. Logging is for live debugging and terminal/server observability.

## Integration Strategy

### Agent Runtime

Add:

- `backend/agent_runtime/trace.py`
- `backend/agent_runtime/eval.py`

Export key public types from `backend/agent_runtime/__init__.py`.

### Paper-PPT Workflow

Integrate `TraceRecorder` in `run_paper_ppt_agent_mvp()`:

- create recorder after project directory and workflow selection
- record workflow start
- record each role task start/end
- record artifact validation
- record export
- record handoff writes
- write summary at final success or failure

V1 should preserve the existing yielded `PaperPPTProgressEvent` stream.

### Academic Workflow

Integrate the same recorder in `run_academic_workflow()`:

- record workflow start
- record selected workflow and agent team
- record each role task start/end
- record Markdown artifact write
- record handoff writes
- write summary at final success or failure

V1 should preserve the existing yielded `AcademicProgressEvent` stream.

### Harness

Extend `run_role_json_completion()` with an optional observer:

```python
on_attempt: Callable[[dict[str, Any]], None] | None = None
```

This keeps the harness decoupled from file IO and avoids a dependency cycle.

The callback receives small structured data:

- task id
- role
- attempt
- max attempts
- status
- stage
- retry reason
- missing fields
- repair notes if available

## Trace Summary

`summary.json` should include:

- run id
- workflow id
- status
- started at
- ended at
- duration
- roles run
- total events
- total retries
- artifacts
- failure stages
- output path

This is the first artifact to inspect during handoff.

## Failure Behavior

If a workflow fails:

- record the failure event
- write `summary.json` with `status="error"`
- include structured `failure` data when available
- keep the existing exception behavior unless a runner already returns `AgentResult(ok=False)`

Trace writing failures should not crash the workflow by default. If the trace directory cannot be written, log a warning and continue.

## Testing Strategy

Required tests:

- `TraceRecorder` writes JSONL events.
- `TraceRecorder` writes summary from events.
- events serialize `AgentRole` correctly.
- workflow success writes trace events and summary.
- workflow failure writes an error trace and summary.
- Paper-PPT trace includes expected roles.
- academic trace includes selected workflow and agent team.
- harness attempt observer records retry metadata.
- eval runner passes a fake successful trace.
- eval runner fails when expected roles are missing.
- eval runner flags missing artifacts.
- eval runner recognizes structured robustness failure stages.
- eval CLI writes JSON and Markdown reports.

Tests should use fake runners and must not call the network.

## Interview Explanation

The trace/eval layer treats an agent run as both a final artifact and an execution path.
Trace records workflow, role, harness attempt, artifact, handoff, and export events into local JSONL.
Eval then reads the trace and artifacts in three layers: path quality, result quality, and robustness behavior.
This avoids the common trap where an agent looks correct only because the final output happens to pass.

## Deferred Improvements

After V1 is stable, possible follow-up work:

- LLM-as-judge for open-ended Markdown quality.
- small curated eval datasets per workflow.
- trace comparison across runs.
- lightweight HTML report.
- online failure sampling.
- integration with OpenTelemetry or TraceRoot-style dashboards.
- latency and model cost analysis.
- coordinator intent-drift detector.
