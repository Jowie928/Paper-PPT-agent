# Academic Agent Start V1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a small API and frontend entry that can launch academic multi-agent text workflows and show their run report.

**Architecture:** Keep orchestration in the backend academic runner and coordinator. The new API only adapts HTTP input into a normal session job and records progress events. The frontend only adds a compact start path and reuses existing websocket/history/result/report surfaces.

**Tech Stack:** FastAPI, Pydantic, asyncio scheduler, existing `session_manager`, React/Zustand/Vite.

---

### Task 1: Backend Academic Run API

**Files:**
- Modify: `backend/api/schemas.py`
- Create: `backend/api/endpoints/academic_agent_runs.py`
- Modify: `backend/api/router.py`
- Test: `tests/api/test_academic_agent_runs.py`

- [ ] **Step 1: Write failing API tests**

Add tests that call the endpoint helper directly with `FakeAcademicRoleRunner` and assert job lifecycle, invalid workflow rejection, and completion metadata.

- [ ] **Step 2: Verify RED**

Run: `python -m pytest tests\api\test_academic_agent_runs.py -q --basetemp=.pytest_tmp`

Expected: FAIL because `backend.api.endpoints.academic_agent_runs` does not exist.

- [ ] **Step 3: Implement API**

Create `POST /api/academic-agent-runs`, request/response schemas, job creation, scheduler submission, event projection via `payloads_from_progress_event`, and error projection via `ProgressEvent`.

- [ ] **Step 4: Verify GREEN**

Run: `python -m pytest tests\api\test_academic_agent_runs.py -q --basetemp=.pytest_tmp`

Expected: PASS.

- [ ] **Step 5: Commit**

Run: `git add backend/api tests/api docs/superpowers && git commit -m "feat: start academic agent runs"`

### Task 2: Frontend Start Entry

**Files:**
- Modify: `frontend/src/lib/types.ts`
- Modify: `frontend/src/lib/api.ts`
- Modify: `frontend/src/hooks/useGeneration.ts`
- Modify: `frontend/src/pages/GeneratePage.tsx`
- Modify: `frontend/src/pages/ResultPage.tsx`

- [ ] **Step 1: Add frontend API types/client**

Add `AcademicAgentRunRequest`, `AcademicAgentRunResponse`, and `startAcademicAgentRun`.

- [ ] **Step 2: Add store action**

Add `startAcademicAgentRun` to `useGeneration`, create a run snapshot with provider `agent:academic`, and put it into existing history.

- [ ] **Step 3: Add compact UI**

Add a small academic-agent launch panel to the generation configuration area with workflow, runtime, and instruction controls. On submit, start the run, connect websocket, and navigate to `/result?job=<id>`.

- [ ] **Step 4: Make result report-first for academic runs**

Treat `agent:academic` jobs as agent results and avoid making a missing PPT preview hide the run report.

- [ ] **Step 5: Verify build**

Run: `npm run build` from `frontend`.

Expected: TypeScript and Vite build pass.

### Task 3: Regression

**Files:**
- No production edits expected.

- [ ] **Step 1: Run focused backend regression**

Run: `python -m pytest tests\academic tests\api\test_academic_agent_runs.py tests\api\test_agent_runs_report.py -q --basetemp=.pytest_tmp`

Expected: PASS.

- [ ] **Step 2: Run broader agent regression**

Run: `python -m pytest tests\agent_runtime tests\academic tests\workflows\paper_ppt tests\api\test_agent_mvp_dispatch.py tests\api\test_agent_runs_report.py -q --basetemp=.pytest_tmp`

Expected: PASS.

- [ ] **Step 3: Run local demo**

Run: `python scripts\run_academic_agent_demo.py --workflow paper_summary --project-dir .pytest_tmp\academic-agent-start-v1-demo`

Expected: exits 0 and writes trace/report artifacts.

- [ ] **Step 4: Commit any frontend adjustments**

Run: `git add frontend && git commit -m "feat: add academic agent launch UI"`
