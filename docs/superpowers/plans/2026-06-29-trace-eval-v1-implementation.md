# Trace Eval V1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement local JSONL tracing, deterministic eval reports, and workflow integration for the academic multi-agent runtime.

**Architecture:** `backend.agent_runtime.trace` owns trace event serialization, JSONL persistence, summaries, and structured logging. `backend.agent_runtime.eval` reads trace/artifact files and produces deterministic JSON/Markdown reports. Existing workflows record trace events without changing their progress event streams, and the harness exposes a callback for attempt metadata without depending on file IO.

**Tech Stack:** Python dataclasses, JSONL files, existing `AgentTask`/`AgentResult`, pytest async tests, local fake runners.

---

### Task 1: Trace Core

**Files:**
- Create: `backend/agent_runtime/trace.py`
- Modify: `backend/agent_runtime/__init__.py`
- Test: `tests/agent_runtime/test_trace.py`

- [x] **Step 1: Write failing trace tests**

Create `tests/agent_runtime/test_trace.py`:

```python
import json
from pathlib import Path

from backend.agent_runtime.task import AgentRole
from backend.agent_runtime.trace import TraceEvent, TraceRecorder, read_trace_events


def test_trace_event_serializes_agent_role() -> None:
    event = TraceEvent(
        run_id="run-1",
        workflow_id="paper_to_ppt",
        event_type="role",
        status="started",
        span_id="span-1",
        task_id="research",
        role=AgentRole.RESEARCHER,
    )

    assert event.to_dict()["role"] == "researcher"


def test_trace_recorder_writes_jsonl_events(tmp_path: Path) -> None:
    recorder = TraceRecorder(tmp_path, run_id="run-1", workflow_id="paper_to_ppt")

    recorder.record(
        TraceEvent(
            run_id="run-1",
            workflow_id="paper_to_ppt",
            event_type="workflow",
            status="started",
            span_id="workflow-1",
            message="start",
        )
    )

    trace_path = tmp_path / "agent_artifacts" / "trace" / "events.jsonl"
    rows = [json.loads(line) for line in trace_path.read_text(encoding="utf-8").splitlines()]

    assert rows[0]["event_type"] == "workflow"
    assert rows[0]["status"] == "started"


def test_trace_recorder_writes_summary_from_events(tmp_path: Path) -> None:
    recorder = TraceRecorder(tmp_path, run_id="run-1", workflow_id="paper_to_ppt")
    recorder.record_role_started("research", AgentRole.RESEARCHER, expected_outputs=("a.json",))
    recorder.record_role_complete("research", AgentRole.RESEARCHER, artifact_paths=("a.json",), attempts=2)
    summary_path = recorder.write_summary(status="complete", output_path="exports/out.pptx")

    summary = json.loads(summary_path.read_text(encoding="utf-8"))

    assert summary["status"] == "complete"
    assert summary["roles_run"] == ["researcher"]
    assert summary["total_retries"] == 1
    assert summary["output_path"] == "exports/out.pptx"
    assert len(read_trace_events(tmp_path)) == 2
```

Run: `python -m pytest tests\agent_runtime\test_trace.py -q --basetemp=.pytest_tmp`

Expected: FAIL because `backend.agent_runtime.trace` does not exist.

- [x] **Step 2: Implement trace core**

Implement `TraceEvent`, `TraceRecorder`, `TraceSpan`, and `read_trace_events()` in `backend/agent_runtime/trace.py`.

Requirements:

- Write JSONL to `agent_artifacts/trace/events.jsonl`.
- Write summary to `agent_artifacts/trace/summary.json`.
- Serialize `AgentRole` as string.
- Generate `span_id` with `uuid4().hex` when not supplied by helper methods.
- Provide helpers:
  - `record_workflow_started(...)`
  - `record_workflow_complete(...)`
  - `record_workflow_error(...)`
  - `record_role_started(...)`
  - `record_role_complete(...)`
  - `record_role_error(...)`
  - `record_artifact(...)`
  - `record_handoff(...)`
  - `record_export(...)`
- Log important events to logger `agent_runtime.trace`.
- Never crash the workflow if trace writing fails; log a warning instead.

- [x] **Step 3: Verify trace tests**

Run: `python -m pytest tests\agent_runtime\test_trace.py -q --basetemp=.pytest_tmp`

Expected: PASS.

### Task 2: Harness Attempt Observer

**Files:**
- Modify: `backend/agent_runtime/harness.py`
- Test: `tests/agent_runtime/test_harness.py`

- [x] **Step 1: Write failing observer tests**

Append to `tests/agent_runtime/test_harness.py`:

```python
@pytest.mark.asyncio
async def test_harness_observer_receives_missing_field_retry_metadata() -> None:
    events = []
    client = FakeJsonClient([{"summary": "wrong"}, {"markdown": "# OK"}])

    result = await run_role_json_completion(
        task_id="writing",
        role=AgentRole.WRITER,
        prompt="Original prompt.",
        model="gpt-test",
        client=client,
        required_fields=("markdown",),
        on_attempt=events.append,
    )

    assert result.ok is True
    assert events[0]["status"] == "error"
    assert events[0]["stage"] == "payload_validation"
    assert events[0]["retry_reason"] == "missing_fields"
    assert events[0]["missing_fields"] == ["markdown"]
    assert events[1]["status"] == "complete"


@pytest.mark.asyncio
async def test_harness_observer_receives_invalid_json_metadata() -> None:
    events = []
    client = FakeJsonClient([JsonResponseError("invalid JSON", raw_text="not json")])

    result = await run_role_json_completion(
        task_id="research",
        role=AgentRole.RESEARCHER,
        prompt="Original prompt.",
        model="gpt-test",
        client=client,
        retry_policy=RetryPolicy(max_attempts=1),
        on_attempt=events.append,
    )

    assert result.ok is False
    assert events[0]["status"] == "error"
    assert events[0]["stage"] == "json_parse"
    assert events[0]["raw_payload"] == "not json"
```

Run: `python -m pytest tests\agent_runtime\test_harness.py -q --basetemp=.pytest_tmp`

Expected: FAIL because `run_role_json_completion()` has no `on_attempt` argument.

- [x] **Step 2: Implement observer callback**

Update `run_role_json_completion()`:

```python
on_attempt: Callable[[dict[str, Any]], None] | None = None
```

Emit one small dict per attempt with:

- `task_id`
- `role`
- `attempt`
- `max_attempts`
- `status`
- `stage`
- `retry_reason`
- `missing_fields`
- `raw_payload` only on failure

Callback errors should not break role execution.

- [x] **Step 3: Verify harness tests**

Run: `python -m pytest tests\agent_runtime\test_harness.py -q --basetemp=.pytest_tmp`

Expected: PASS.

### Task 3: Workflow Trace Integration

**Files:**
- Modify: `backend/workflows/paper_ppt/orchestrator.py`
- Modify: `backend/academic/runner.py`
- Test: `tests/workflows/paper_ppt/test_orchestrator_mvp.py`
- Test: `tests/academic/test_academic_runner.py`

- [x] **Step 1: Write failing workflow trace tests**

Add Paper-PPT test:

```python
def _trace_summary(project_dir: Path) -> dict:
    return json.loads(
        (project_dir / "agent_artifacts" / "trace" / "summary.json").read_text(encoding="utf-8")
    )


@pytest.mark.asyncio
async def test_paper_ppt_workflow_writes_trace_summary(tmp_path: Path) -> None:
    request = _request(num_pages=1)

    events = [
        event
        async for event in run_paper_ppt_agent_mvp(
            request,
            project_dir=tmp_path,
            runner_factory=lambda store: FakeRoleRunner(store),
            export=False,
        )
    ]

    summary = _trace_summary(tmp_path)

    assert events[-1].status == "complete"
    assert summary["workflow_id"] == "paper_to_ppt"
    assert summary["status"] == "complete"
    assert {"researcher", "storyboarder", "slide_builder", "reviewer"} <= set(summary["roles_run"])
```

Add academic test:

```python
@pytest.mark.asyncio
async def test_academic_workflow_writes_trace_summary(tmp_path: Path) -> None:
    request = _request("paper_summary", "Summarize this paper.")

    events = [
        event
        async for event in run_academic_workflow(
            request,
            project_dir=tmp_path,
            runner=FakeAcademicRoleRunner(),
        )
    ]

    summary = json.loads(
        (tmp_path / "agent_artifacts" / "trace" / "summary.json").read_text(encoding="utf-8")
    )

    assert events[-1].status == "complete"
    assert summary["workflow_id"] == "paper_summary"
    assert summary["status"] == "complete"
    assert "researcher" in summary["roles_run"]
```

Run: `python -m pytest tests\workflows\paper_ppt\test_orchestrator_mvp.py tests\academic\test_academic_runner.py -q --basetemp=.pytest_tmp`

Expected: FAIL because workflows do not write trace summaries.

- [x] **Step 2: Integrate traces into workflows**

Add `TraceRecorder` to both workflow runners.

Paper-PPT:

- Create recorder after workflow selection.
- Record workflow start.
- Record each `AgentTask` role start/complete/error.
- Record artifact validation after existing validation calls.
- Record handoff writes.
- Record export or no-export completion.
- Write summary on success.
- Before raising role failures, record role/workflow error and write error summary.

Academic:

- Create recorder after workflow selection.
- Record workflow start.
- Record each step's role start/complete/error.
- Record Markdown artifact writes.
- Record handoff writes.
- Write summary on success.
- Before raising role failures, record role/workflow error and write error summary.

- [x] **Step 3: Verify workflow trace tests**

Run: `python -m pytest tests\workflows\paper_ppt\test_orchestrator_mvp.py tests\academic\test_academic_runner.py -q --basetemp=.pytest_tmp`

Expected: PASS.

### Task 4: Eval Runner and CLI

**Files:**
- Create: `backend/agent_runtime/eval.py`
- Modify: `backend/agent_runtime/__init__.py`
- Test: `tests/agent_runtime/test_eval.py`

- [x] **Step 1: Write failing eval tests**

Create `tests/agent_runtime/test_eval.py`:

```python
import json
from pathlib import Path

from backend.agent_runtime.eval import EvalRunner, main
from backend.agent_runtime.task import AgentRole
from backend.agent_runtime.trace import TraceRecorder


def _successful_trace(tmp_path: Path) -> TraceRecorder:
    recorder = TraceRecorder(tmp_path, run_id="run-1", workflow_id="paper_to_ppt")
    recorder.record_workflow_started(metadata={"agent_team": ["researcher", "storyboarder"]})
    (tmp_path / "exports").mkdir(parents=True)
    (tmp_path / "exports" / "presentation_agent_mvp.pptx").write_bytes(b"pptx")
    recorder.record_role_started("research", AgentRole.RESEARCHER)
    recorder.record_role_complete("research", AgentRole.RESEARCHER)
    recorder.record_role_started("storyboard", AgentRole.STORYBOARDER)
    recorder.record_role_complete("storyboard", AgentRole.STORYBOARDER)
    recorder.record_artifact("exports/presentation_agent_mvp.pptx", kind="pptx", status="complete")
    recorder.record_workflow_complete(output_path="exports/presentation_agent_mvp.pptx")
    recorder.write_summary(status="complete", output_path="exports/presentation_agent_mvp.pptx")
    return recorder


def test_eval_runner_passes_successful_trace(tmp_path: Path) -> None:
    _successful_trace(tmp_path)

    report = EvalRunner(tmp_path).evaluate()

    assert report.passed is True
    assert any(check.name == "trace.workflow_completed" for check in report.checks)


def test_eval_runner_fails_when_expected_role_missing(tmp_path: Path) -> None:
    recorder = TraceRecorder(tmp_path, run_id="run-1", workflow_id="paper_to_ppt")
    recorder.record_workflow_started(metadata={"agent_team": ["researcher", "storyboarder"]})
    recorder.record_role_started("research", AgentRole.RESEARCHER)
    recorder.record_role_complete("research", AgentRole.RESEARCHER)
    recorder.write_summary(status="complete")

    report = EvalRunner(tmp_path).evaluate()

    assert report.passed is False
    assert any(check.name == "trace.expected_roles" and not check.passed for check in report.checks)


def test_eval_runner_flags_missing_artifact(tmp_path: Path) -> None:
    recorder = TraceRecorder(tmp_path, run_id="run-1", workflow_id="paper_to_ppt")
    recorder.record_artifact("exports/missing.pptx", kind="pptx", status="complete")
    recorder.write_summary(status="complete", output_path="exports/missing.pptx")

    report = EvalRunner(tmp_path).evaluate()

    assert report.passed is False
    assert any(check.name == "result.artifact_exists" and not check.passed for check in report.checks)


def test_eval_cli_writes_json_and_markdown_reports(tmp_path: Path, capsys) -> None:
    _successful_trace(tmp_path)

    exit_code = main(["--project-dir", str(tmp_path)])

    assert exit_code == 0
    assert (tmp_path / "agent_artifacts" / "eval" / "eval_report.json").exists()
    assert (tmp_path / "agent_artifacts" / "eval" / "eval_report.md").exists()
    assert "workflow_id=paper_to_ppt" in capsys.readouterr().out
```

Run: `python -m pytest tests\agent_runtime\test_eval.py -q --basetemp=.pytest_tmp`

Expected: FAIL because `backend.agent_runtime.eval` does not exist.

- [x] **Step 2: Implement eval runner**

Implement:

- `EvalCheck`
- `EvalReport`
- `EvalRunner.evaluate()`
- `EvalRunner.evaluate_trace()`
- `EvalRunner.evaluate_artifacts()`
- `EvalRunner.write_report()`
- `main(argv=None)`

Keep V1 deterministic:

- expected roles by workflow:
  - `paper_to_ppt`: researcher, storyboarder, slide_builder, reviewer
  - `paper_summary`: researcher, writer, reviewer
  - `literature_review`: retrieval, researcher, writer, reviewer
  - `paper_qa`: retrieval, researcher, writer, reviewer
- missing trace file returns an error check and CLI exit code 1.
- report passes only when no failed `error` checks exist.

- [x] **Step 3: Verify eval tests**

Run: `python -m pytest tests\agent_runtime\test_eval.py -q --basetemp=.pytest_tmp`

Expected: PASS.

### Task 5: Documentation, Full Verification, and Commit

**Files:**
- Modify: `docs/HANDOFF.md`
- Modify: `docs/AGENT_REFERENCE_MAPPING.md`
- Modify: `docs/superpowers/plans/2026-06-29-trace-eval-v1-implementation.md`

- [x] **Step 1: Update documentation**

Update `docs/HANDOFF.md` with:

- Trace/Eval V1 runtime pieces.
- New CLI command:
  - `python -m backend.agent_runtime.eval --project-dir <project-dir>`
- Latest verification results.

Update `docs/AGENT_REFERENCE_MAPPING.md`:

- Change Trace/events implementation from progress events only to TraceRecorder + EvalRunner.
- Note deferred dashboard/OTel/LLM judge.

- [x] **Step 2: Run focused tests**

Run:

```powershell
python -m pytest tests\agent_runtime tests\academic tests\workflows\paper_ppt tests\api\test_agent_mvp_dispatch.py -q --basetemp=.pytest_tmp
```

Expected: PASS.

- [x] **Step 3: Run fake Paper-PPT smoke and eval CLI**

Run:

```powershell
python scripts\run_paper_ppt_agent_smoke.py --fake --num-pages 1 --project-dir .pytest_tmp\paper-ppt-trace-eval-smoke
```

Expected: command exits 0 and writes `agent_artifacts/trace/summary.json`.

Then run:

```powershell
python -m backend.agent_runtime.eval --project-dir .pytest_tmp\paper-ppt-trace-eval-smoke
```

Expected: command exits 0 and writes `agent_artifacts/eval/eval_report.md`.

- [x] **Step 4: Commit**

Run:

```bash
git add -f tests/agent_runtime/test_trace.py tests/agent_runtime/test_eval.py tests/agent_runtime/test_harness.py tests/workflows/paper_ppt/test_orchestrator_mvp.py tests/academic/test_academic_runner.py
git add backend/agent_runtime/trace.py backend/agent_runtime/eval.py backend/agent_runtime/harness.py backend/agent_runtime/__init__.py backend/workflows/paper_ppt/orchestrator.py backend/academic/runner.py docs/HANDOFF.md docs/AGENT_REFERENCE_MAPPING.md docs/superpowers/plans/2026-06-29-trace-eval-v1-implementation.md
git commit -m "feat: add trace eval runtime"
```

Expected: commit succeeds on `hermes-rebuild-mvp`.
