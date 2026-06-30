# Academic Output Panel Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Show the final academic agent Markdown artifact in the result page so runs are readable, not only inspectable through trace/eval reports.

**Architecture:** Reuse the existing `agent-runs` API namespace and job/project directory metadata. Add a whitelisted artifact reader for `output`, `handoff`, and `eval_report`, then render the `output` artifact as Markdown in ResultPage for academic agent runs. Do not add arbitrary file browsing or PDF export.

**Tech Stack:** FastAPI, existing `session_manager`, existing trace summary/run report, React, ReactMarkdown, remark-gfm, Vite.

---

### Task 1: Backend Artifact Reader

**Files:**
- Modify: `backend/api/endpoints/agent_runs.py`
- Test: `tests/api/test_agent_runs_report.py`

- [ ] **Step 1: Write failing tests**

Add tests for:
- `get_agent_run_artifact_for_job(job_id, kind="output")` returns the final Markdown content.
- `get_agent_run_artifact_for_job(job_id, kind="eval_report")` returns the eval report Markdown.
- Missing job/project/artifact returns `404`.

- [ ] **Step 2: Verify RED**

Run: `python -m pytest tests\api\test_agent_runs_report.py -q --basetemp=.pytest_tmp`

Expected: FAIL because `get_agent_run_artifact_for_job` does not exist.

- [ ] **Step 3: Implement minimal reader**

Use `build_agent_run_report(project_dir)` for output path discovery, allow only `output`, `handoff`, and `eval_report`, resolve paths under the job project directory, and return `{job_id, kind, path, content}`.

- [ ] **Step 4: Verify GREEN**

Run: `python -m pytest tests\api\test_agent_runs_report.py -q --basetemp=.pytest_tmp`

Expected: PASS.

### Task 2: Frontend Academic Output Panel

**Files:**
- Modify: `frontend/src/lib/types.ts`
- Modify: `frontend/src/lib/api.ts`
- Modify: `frontend/src/pages/ResultPage.tsx`
- Modify: `frontend/src/styles/globals.css`

- [ ] **Step 1: Add types/client**

Add `AgentRunArtifactContent` and `fetchAgentRunArtifact`.

- [ ] **Step 2: Load output for academic runs**

When ResultPage identifies an academic agent run, fetch `kind=output` by job id.

- [ ] **Step 3: Render Markdown**

Use `ReactMarkdown` with `remark-gfm` to show the output in a report-style panel. Keep loading/error states compact.

- [ ] **Step 4: Verify build**

Run: `npm run build` from `frontend`.

Expected: PASS with only existing chunk-size warning.

### Task 3: Regression

**Files:**
- No production edits expected.

- [ ] **Step 1: Focused backend tests**

Run: `python -m pytest tests\api\test_agent_runs_report.py tests\api\test_academic_agent_runs.py tests\academic -q --basetemp=.pytest_tmp`

Expected: PASS.

- [ ] **Step 2: Demo**

Run: `python scripts\run_academic_agent_demo.py --workflow paper_summary --project-dir .pytest_tmp\academic-output-panel-demo`

Expected: `eval_errors=0`.
