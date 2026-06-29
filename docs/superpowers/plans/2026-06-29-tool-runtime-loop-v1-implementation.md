# Tool Runtime Loop V1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a real local tool execution loop so academic workflow artifact operations go through role permissions, provider dispatch, and trace events.

**Architecture:** Introduce `backend.agent_runtime.tool_execution` for `ToolCall`, `ToolExecutionRecord`, and `ToolExecutor`. Add project-local tool handlers behind the existing `ToolRegistry`, then route academic text workflow writes through the executor while keeping Paper-PPT unchanged.

**Tech Stack:** Python dataclasses, existing `ToolRegistry`, `LocalToolProvider`, `PermissionPolicy`, `TraceRecorder`, pytest.

---

## File Structure

- Create: `backend/agent_runtime/tool_execution.py`
  - Owns `ToolCall`, `ToolExecutionRecord`, `ToolExecutor`, project-local handlers, and `build_project_tool_registry()`.
- Modify: `backend/agent_runtime/trace.py`
  - Adds `record_tool()`.
- Modify: `backend/agent_runtime/eval.py`
  - Allows structured tool failure stages.
- Modify: `backend/agent_runtime/__init__.py`
  - Exports new tool execution public types.
- Modify: `backend/academic/runner.py`
  - Uses `ToolExecutor` for academic artifact writes.
- Test: `tests/agent_runtime/test_tool_execution.py`
  - Covers allowed writes, denied calls, trace events, and path traversal.
- Modify test: `tests/academic/test_academic_runner.py`
  - Covers academic workflow tool trace events.

---

### Task 1: Tool Trace Helper

**Files:**
- Modify: `backend/agent_runtime/trace.py`
- Test: `tests/agent_runtime/test_trace.py`

- [ ] **Step 1: Write failing trace test**

Append this test to `tests/agent_runtime/test_trace.py`:

```python
def test_trace_recorder_records_tool_event(tmp_path: Path) -> None:
    recorder = TraceRecorder(tmp_path, run_id="run-1", workflow_id="paper_summary")

    recorder.record_tool(
        "write_markdown",
        AgentRole.WRITER,
        status="complete",
        task_id="writing",
        artifact_paths=("agent_artifacts/outputs/paper_summary.md",),
        metadata={"permission_decision": "allow"},
    )

    event = read_trace_events(tmp_path)[0]

    assert event.event_type == "tool"
    assert event.status == "complete"
    assert event.task_id == "writing"
    assert event.role == AgentRole.WRITER
    assert event.metadata["tool_name"] == "write_markdown"
    assert event.metadata["permission_decision"] == "allow"
```

- [ ] **Step 2: Run failing trace test**

Run:

```powershell
python -m pytest tests\agent_runtime\test_trace.py::test_trace_recorder_records_tool_event -q --basetemp=.pytest_tmp
```

Expected: fail because `TraceRecorder.record_tool()` does not exist.

- [ ] **Step 3: Implement `TraceRecorder.record_tool()`**

Add a method to `TraceRecorder` that records event type `tool`, includes `tool_name` in metadata, sets `ended_at` for `complete` and `error`, and accepts `failure`, `artifact_paths`, `task_id`, and `role`.

- [ ] **Step 4: Verify trace tests**

Run:

```powershell
python -m pytest tests\agent_runtime\test_trace.py -q --basetemp=.pytest_tmp
```

Expected: all trace tests pass.

- [ ] **Step 5: Commit**

Run:

```powershell
git add backend\agent_runtime\trace.py
git add -f tests\agent_runtime\test_trace.py
git commit -m "feat: trace tool execution events"
```

---

### Task 2: Tool Executor Core

**Files:**
- Create: `backend/agent_runtime/tool_execution.py`
- Modify: `backend/agent_runtime/__init__.py`
- Test: `tests/agent_runtime/test_tool_execution.py`

- [ ] **Step 1: Write failing core tests**

Create `tests/agent_runtime/test_tool_execution.py` with tests for:

- `ToolExecutor` writes a Markdown artifact with `write_markdown`.
- denied cross-role calls return structured failure.
- denied calls do not run the handler.
- path traversal writes fail as structured tool failures.

Use `LocalToolProvider(registry=build_project_tool_registry(tmp_path))` and `TraceRecorder`.

- [ ] **Step 2: Run failing tool execution tests**

Run:

```powershell
python -m pytest tests\agent_runtime\test_tool_execution.py -q --basetemp=.pytest_tmp
```

Expected: fail because `backend.agent_runtime.tool_execution` does not exist.

- [ ] **Step 3: Implement tool execution module**

Implement:

- `ToolCall`
- `ToolExecutionRecord`
- `ToolExecutor`
- `build_project_tool_registry(project_dir)`
- safe read/write handlers for:
  - `read_source`
  - `write_research`
  - `read_research`
  - `write_retrieval_notes`
  - `write_markdown`
  - `write_review`

Security rules:

- reject absolute paths
- reject paths resolving outside `project_dir`
- write handlers create parent directories
- trace records arg keys, not full content

- [ ] **Step 4: Export public types**

Update `backend/agent_runtime/__init__.py` to export:

- `ToolCall`
- `ToolExecutionRecord`
- `ToolExecutor`
- `build_project_tool_registry`

- [ ] **Step 5: Verify tool execution tests**

Run:

```powershell
python -m pytest tests\agent_runtime\test_tool_execution.py -q --basetemp=.pytest_tmp
```

Expected: all tool execution tests pass.

- [ ] **Step 6: Commit**

Run:

```powershell
git add backend\agent_runtime\tool_execution.py backend\agent_runtime\__init__.py
git add -f tests\agent_runtime\test_tool_execution.py
git commit -m "feat: add local tool execution runtime"
```

---

### Task 3: Academic Workflow Integration

**Files:**
- Modify: `backend/academic/runner.py`
- Modify test: `tests/academic/test_academic_runner.py`

- [ ] **Step 1: Write failing academic integration test**

Append a test that runs `paper_summary` with `FakeAcademicRoleRunner`, reads `agent_artifacts/trace/events.jsonl`, and asserts at least one `tool/complete` event for `write_markdown`.

- [ ] **Step 2: Run failing academic test**

Run:

```powershell
python -m pytest tests\academic\test_academic_runner.py::test_academic_workflow_records_tool_events_for_artifact_writes -q --basetemp=.pytest_tmp
```

Expected: fail because academic artifact writes are still direct file writes.

- [ ] **Step 3: Route academic writes through `ToolExecutor`**

In `backend/academic/runner.py`:

- create `tool_registry = build_project_tool_registry(project_path)`
- create `LocalToolProvider(registry=tool_registry)`
- create `ToolExecutor(provider=tool_provider, trace=trace)`
- replace direct Markdown artifact writes with tool calls
- map roles:
  - `RETRIEVAL` -> `write_retrieval_notes`
  - `RESEARCHER` -> `write_research`
  - `WRITER` -> `write_markdown`
  - `REVIEWER` -> `write_review`
- keep `trace.record_artifact()` after successful tool execution

- [ ] **Step 4: Verify academic tests**

Run:

```powershell
python -m pytest tests\academic -q --basetemp=.pytest_tmp
```

Expected: all academic tests pass.

- [ ] **Step 5: Commit**

Run:

```powershell
git add backend\academic\runner.py
git add -f tests\academic\test_academic_runner.py
git commit -m "feat: route academic artifacts through tools"
```

---

### Task 4: Eval and Regression

**Files:**
- Modify: `backend/agent_runtime/eval.py`
- Test: existing eval tests

- [ ] **Step 1: Add tool failure stages to eval**

Add `permission_denied` and `tool_execution` to `STRUCTURED_FAILURE_STAGES`.

- [ ] **Step 2: Run focused regression**

Run:

```powershell
python -m pytest tests\agent_runtime tests\academic tests\workflows\paper_ppt tests\api\test_agent_mvp_dispatch.py -q --basetemp=.pytest_tmp
```

Expected: all tests pass.

- [ ] **Step 3: Run smoke/eval**

Run:

```powershell
python scripts\run_paper_ppt_agent_smoke.py --fake --num-pages 1 --project-dir .pytest_tmp\paper-ppt-tool-loop-smoke
python -m backend.agent_runtime.eval --project-dir .pytest_tmp\paper-ppt-tool-loop-smoke
```

Expected eval output includes `errors=0`.

- [ ] **Step 4: Commit eval update if changed**

Run:

```powershell
git add backend\agent_runtime\eval.py
git commit -m "feat: recognize tool failure stages in eval"
```

Skip this commit if eval stage support was already committed with Task 2.

## Self-Review

- Spec coverage: tool call model, executor, handlers, trace, academic integration, and eval stages are covered.
- Scope check: MCP, LLM tool calling, user approvals, and Paper-PPT rewrite remain deferred.
- Type consistency: planned names match the design spec.
