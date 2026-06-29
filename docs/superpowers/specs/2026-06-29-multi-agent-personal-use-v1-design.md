# Multi-Agent Personal Use V1 Design

## Goal

Make the new academic multi-agent system usable for one person or a small group.

The current branch already has a runnable multi-agent runtime: coordinator, planner, workflow registry, agent registry, harness, memory, tools, trace, eval, and handoff. V1 should turn that runtime from a CLI/demo path into a lightweight daily-use loop:

1. start an academic agent run
2. inspect what happened
3. open outputs and intermediate artifacts
4. understand failures
5. continue improving modules without changing the main architecture

This is not a production agent platform. It is an interview-ready and personally usable layer over the existing runtime.

## Confirmed Boundary

V1 focuses on the new multi-agent academic workflows:

- `paper_summary`
- `literature_review`
- `paper_qa`
- academic multi-agent `paper_to_ppt` compatibility where existing trace/eval data is available

The old Paper-PPT front-end generation experience should remain stable. V1 may read Paper-PPT trace/eval artifacts when present, but it should not refactor the legacy generation page, slide editor, export path, or existing PPT workflow internals.

## References and Current Project Fit

The project already has enough local structure for this pass:

- FastAPI app and endpoint structure under `backend/api`
- React/Vite frontend under `frontend/src`
- current history/result pages and generation store
- academic runner writing `agent_artifacts`
- `TraceRecorder` writing `agent_artifacts/trace/events.jsonl` and `summary.json`
- `EvalRunner` writing `agent_artifacts/eval/eval_report.json` and `.md`
- handoff writer writing `agent_artifacts/HANDOFF.md`
- tool trace and planner trace checks in eval
- memory storage under `agent_artifacts/memory`

No extra external reference is needed before this stage. Hermes and Claude Code have already informed the architecture boundaries; this pass is about local productization.

## V1 Scope

### 1. Run Entry Productization

Expose a simple way to run the academic multi-agent workflows from the app or API.

V1 should not build a full agent control center. The entry point should let a user choose:

- workflow
- instruction
- source/session if available
- model/API configuration

The run should end up in the same broad history/result ecosystem as existing generation jobs, but it can have a separate multi-agent report view.

### 2. Run Manager and History

Add a lightweight run manager concept based on existing project directories and job history.

V1 should support:

- identifying an academic agent run by `job_id` and/or `project_dir`
- opening a previous run after the server restarts when the project directory still exists
- showing status, workflow, output path, and report availability

V1 should not add a database. The source of truth remains files already written under the project directory.

### 3. Failure Recovery Foundation

V1 should expose failure diagnosis, not full automatic recovery.

The report should answer:

- which workflow ran
- which role or tool failed
- what structured failure stage was recorded
- which artifacts were missing
- whether eval failed because of trace, planner, tool, artifact, or robustness checks

Actual "rerun from this role" can be added later after the report and manifest data are stable.

### 4. Artifact Manifest

Add an artifact manifest model that makes generated files front-end readable.

The manifest should include:

- final output Markdown/PPT path when present
- research notes
- retrieval notes
- review artifact
- handoff file
- trace files
- eval files
- memory files or database path

The manifest can be generated on read from the filesystem first. A persisted `agent_artifacts/manifest.json` may be added if repeated scanning becomes awkward, but V1 should start with computed data to avoid a migration.

### 5. Memory Control

V1 should only prepare for memory control in the run report.

The report may show memory counts and paths. Full memory UI should be a later task:

- list memories
- filter by kind/scope/agent
- delete incorrect memories
- inspect source references

This keeps V1 focused on run usability.

### 6. Academic Tool Enhancements

V1 should not expand MCP or broad tool calling.

The local tool runtime is already useful. The next tool pass should remain academic:

- read source text
- write retrieval notes
- write research notes
- write Markdown output
- write review
- later: evidence/citation checks

MCP remains a later adapter behind the provider interface.

### 7. Front-End Run Report

Replace static report thinking with a front-end readable Run Report.

The page or panel should show:

- Overview: workflow, status, output path, pass/fail, check counts
- Planner: intent, confidence, reason, candidate scores
- Agent timeline: roles, task IDs, status, produced artifacts
- Tool calls: tool name, role, permission decision, status, artifacts
- Artifacts: readable list grouped by kind
- Eval checks: pass/fail grouped by trace/planner/tools/result/robustness
- Failure diagnosis: concise explanation derived from failed checks and error events

No PDF report is needed.

## Architecture

### Backend Aggregator

Add a small backend module such as `backend.agent_runtime.run_report`.

Responsibilities:

- resolve a project directory safely
- read trace summary and events
- read eval report JSON
- read handoff Markdown metadata or path
- compute artifact manifest
- produce a typed `AgentRunReport`

This module should be pure file aggregation. It should not start workflows, call the model, mutate memory, or make network requests.

### API Layer

Add a small endpoint module such as `backend/api/endpoints/agent_runs.py`.

Initial endpoints:

- `GET /api/agent-runs/report?project_dir=...`
- `GET /api/agent-runs/report/{job_id}` as a convenience path only when `session_manager` still knows the job and its project directory

The response should be directly usable by React. It should include raw enough metadata for debugging, but avoid dumping large artifact contents by default.

The `project_dir` query path is the durable V1 recovery path because it can still work after a server restart when the local run directory remains. The `job_id` path is not responsible for reconstructing old jobs in V1.

### Frontend Layer

Add typed API client methods and a report component.

Likely files:

- `frontend/src/lib/types.ts`
- `frontend/src/lib/api.ts`
- `frontend/src/components/agent-report/AgentRunReportPanel.tsx`
- integrate into `ResultPage` for agent academic runs

The first UI should be utilitarian and scan-friendly. It should not be a dashboard. It should look like a run inspection panel inside the existing result experience.

## Data Model

### AgentRunReport

Expected shape:

```json
{
  "project_dir": "...",
  "run_id": "...",
  "workflow_id": "paper_summary",
  "status": "complete",
  "passed": true,
  "output_path": "agent_artifacts/outputs/paper_summary.md",
  "summary": {
    "total_events": 18,
    "total_retries": 0,
    "roles_run": ["researcher", "writer", "reviewer"]
  },
  "planner": {
    "confidence": 1.0,
    "reason": "Selected explicit workflow 'paper_summary'.",
    "candidate_scores": []
  },
  "timeline": [],
  "tools": [],
  "artifacts": [],
  "eval": {
    "total_checks": 11,
    "errors": 0,
    "warnings": 0,
    "checks": []
  },
  "handoff": {
    "path": "agent_artifacts/HANDOFF.md",
    "exists": true
  },
  "diagnosis": []
}
```

### Artifact Item

Artifact items should be small:

```json
{
  "path": "agent_artifacts/outputs/paper_summary.md",
  "kind": "output",
  "exists": true,
  "size_bytes": 1234,
  "source": "trace"
}
```

## Error Handling

The report API should degrade gracefully:

- missing trace -> return report with `status="unknown"` and diagnosis
- missing eval -> return report with eval unavailable and warning diagnosis
- missing artifacts -> include artifact entries with `exists=false`
- unreadable files -> include a diagnostic message instead of crashing where possible
- project directory outside allowed workspace -> return `400` or `404`

The API should not expose arbitrary filesystem reads. It should reuse or mirror existing project directory resolution rules used by preview endpoints.

## Testing Strategy

Backend tests:

- report builder reads a successful academic run directory
- report builder handles missing eval report
- report builder flags missing artifacts from eval/trace
- API rejects unsafe project paths
- API returns a stable report shape for a fake run

Frontend tests or build checks:

- API types compile
- report panel renders overview, planner, tools, artifacts, and eval checks from fixture data
- empty/missing sections render clear fallback states

Regression:

- `python -m pytest tests/agent_runtime tests/academic tests/workflows/paper_ppt tests/api/test_agent_mvp_dispatch.py -q --basetemp=.pytest_tmp`
- `npm run build` from `frontend`
- academic demo still prints `eval_errors=0`

## Phasing

### Phase 1: Report Data Foundation

- backend run report aggregator
- API endpoint
- tests for successful and partial run directories

### Phase 2: Front-End Report Panel

- API client/types
- report panel
- integrate into result page for multi-agent academic runs

### Phase 3: History and Artifacts

- make history entries open academic run reports reliably
- artifact manifest display

### Phase 4: Failure and Resume Hooks

- failure diagnosis UI
- define rerun-from-role API shape
- do not implement actual resume until this design proves useful

### Phase 5: Memory Control

- memory list/filter/delete API and UI
- source references visible
- no embeddings/vector DB in this pass

### Phase 6: Academic Tool Enhancements

- add evidence/citation-oriented local tools
- keep MCP deferred unless local tool usage shows a real need

## Interview Explanation

The multi-agent runtime is already runnable. This V1 adds the personal-use layer: every run has a readable report assembled from trace, eval, artifacts, handoff, and memory. That makes the system inspectable instead of opaque. It also preserves the architecture boundary: workflows run through the agent runtime, while the report layer only reads artifacts and explains what happened.

## Non-Goals

- no new database
- no cloud dashboard
- no PDF report generation
- no real MCP adapter
- no LLM judge by default
- no rewrite of the old Paper-PPT front-end flow
- no automatic role-level resume in the first implementation slice
- no multi-user permission system
