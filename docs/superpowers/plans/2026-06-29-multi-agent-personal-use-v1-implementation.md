# Multi-Agent Personal Use V1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the first usable personal/small-team inspection loop for academic multi-agent runs.

**Architecture:** Add a file-based run report aggregator that reads existing `agent_artifacts` outputs and exposes them through a small FastAPI endpoint. Add a front-end report panel inside the existing Result page so multi-agent academic runs can be inspected without changing the old Paper-PPT generation flow.

**Tech Stack:** Python dataclasses, FastAPI, existing `TraceEvent`/`EvalReport` JSON artifacts, pytest, React 19, TypeScript, existing Vite build.

---

## File Structure

- Create: `backend/agent_runtime/run_report.py`
  - Owns `AgentRunReport`, `AgentRunArtifact`, `AgentRunTimelineItem`, `AgentRunToolCall`, `AgentRunEvalSummary`, `AgentRunHandoff`, `AgentRunPlannerSummary`, and `build_agent_run_report(project_dir)`.
  - Reads existing files only; it must not start workflows, call models, mutate memory, or make network requests.
- Create: `tests/agent_runtime/test_run_report.py`
  - Tests successful academic report aggregation and partial/missing eval behavior.
- Create: `backend/api/endpoints/agent_runs.py`
  - Exposes `GET /api/agent-runs/report?project_dir=...`.
  - Exposes `GET /api/agent-runs/report/{job_id}` only when `session_manager` can resolve `job_id` to a project directory.
- Modify: `backend/api/router.py`
  - Includes the new endpoint router.
- Create: `tests/api/test_agent_runs_report.py`
  - Tests report endpoint with a safe project directory and rejects an unsafe missing/outside path.
- Modify: `frontend/src/lib/types.ts`
  - Adds `AgentRunReport` and related TypeScript interfaces.
- Modify: `frontend/src/lib/api.ts`
  - Adds `fetchAgentRunReport({ projectDir, jobId })`.
- Create: `frontend/src/components/agent-report/AgentRunReportPanel.tsx`
  - Renders overview, planner, timeline, tools, artifacts, eval checks, and diagnosis.
- Modify: `frontend/src/pages/ResultPage.tsx`
  - Loads and displays `AgentRunReportPanel` when a result/history entry has `projectDir` and looks like an agent run.

---

### Task 1: Backend Run Report Aggregator

**Files:**
- Create: `tests/agent_runtime/test_run_report.py`
- Create: `backend/agent_runtime/run_report.py`

- [ ] **Step 1: Write failing successful-report test**

Create `tests/agent_runtime/test_run_report.py` with:

```python
import json
from pathlib import Path

from backend.agent_runtime.eval import EvalRunner
from backend.agent_runtime.run_report import build_agent_run_report
from backend.agent_runtime.task import AgentRole
from backend.agent_runtime.trace import TraceRecorder


def _write_successful_academic_run(project_dir: Path) -> None:
    recorder = TraceRecorder(project_dir, run_id="run-1", workflow_id="paper_summary")
    recorder.record_workflow_started(
        metadata={
            "agent_team": ["researcher", "writer", "reviewer"],
            "planner_intent": "Summarize this paper.",
            "planner_confidence": 1.0,
            "planner_reason": "Selected explicit workflow 'paper_summary'.",
            "planner_candidate_scores": [{"workflow_id": "paper_summary", "score": 1.0}],
        }
    )
    role_steps = (
        ("research", AgentRole.RESEARCHER, "write_research", "agent_artifacts/research/findings.md"),
        ("writing", AgentRole.WRITER, "write_markdown", "agent_artifacts/outputs/paper_summary.md"),
        ("review", AgentRole.REVIEWER, "write_review", "agent_artifacts/reviews/paper_summary.md"),
    )
    for task_id, role, tool_name, artifact_path in role_steps:
        path = project_dir / artifact_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"# {task_id}\n", encoding="utf-8")
        recorder.record_role_started(task_id, role)
        recorder.record_tool(
            tool_name,
            role,
            status="complete",
            task_id=task_id,
            artifact_paths=(artifact_path,),
            metadata={
                "permission_decision": "allow",
                "permission_reason": f"{role.value} can use {tool_name}.",
                "provider": "local",
            },
        )
        recorder.record_role_complete(task_id, role, artifact_paths=(artifact_path,))
        recorder.record_artifact(artifact_path, kind="markdown", status="complete")
    handoff = project_dir / "agent_artifacts" / "HANDOFF.md"
    handoff.write_text("# Handoff\n", encoding="utf-8")
    recorder.record_handoff(
        "agent_artifacts/HANDOFF.md",
        completed_steps=("research", "writing", "review"),
        artifact_paths=("agent_artifacts/outputs/paper_summary.md",),
        next_step="Open the summary.",
    )
    recorder.record_workflow_complete(output_path="agent_artifacts/outputs/paper_summary.md")
    recorder.write_summary(status="complete", output_path="agent_artifacts/outputs/paper_summary.md")
    report = EvalRunner(project_dir).evaluate()
    EvalRunner(project_dir).write_report(report)


def test_run_report_summarizes_successful_academic_run(tmp_path: Path) -> None:
    _write_successful_academic_run(tmp_path)

    report = build_agent_run_report(tmp_path)
    payload = report.to_dict()

    assert payload["run_id"] == "run-1"
    assert payload["workflow_id"] == "paper_summary"
    assert payload["status"] == "complete"
    assert payload["passed"] is True
    assert payload["planner"]["confidence"] == 1.0
    assert any(item["event_type"] == "role" and item["role"] == "writer" for item in payload["timeline"])
    assert any(tool["tool_name"] == "write_markdown" for tool in payload["tools"])
    assert any(artifact["path"] == "agent_artifacts/outputs/paper_summary.md" and artifact["exists"] for artifact in payload["artifacts"])
    assert payload["eval"]["total_checks"] >= 1
    assert payload["handoff"]["exists"] is True
    assert payload["diagnosis"] == []
```

- [ ] **Step 2: Run successful-report test to verify RED**

Run:

```powershell
python -m pytest tests\agent_runtime\test_run_report.py::test_run_report_summarizes_successful_academic_run -q --basetemp=.pytest_tmp
```

Expected: fail with `ModuleNotFoundError` for `backend.agent_runtime.run_report`.

- [ ] **Step 3: Implement minimal report aggregator**

Create `backend/agent_runtime/run_report.py`:

```python
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from backend.agent_runtime.trace import TraceEvent, read_trace_events


@dataclass(frozen=True)
class AgentRunArtifact:
    path: str
    kind: str
    exists: bool
    size_bytes: int = 0
    source: str = "computed"

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "kind": self.kind,
            "exists": self.exists,
            "size_bytes": self.size_bytes,
            "source": self.source,
        }


@dataclass(frozen=True)
class AgentRunTimelineItem:
    event_type: str
    status: str
    task_id: str | None = None
    role: str | None = None
    stage: str | None = None
    message: str = ""
    artifact_paths: tuple[str, ...] = ()
    failure: dict[str, Any] | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    created_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "event_type": self.event_type,
            "status": self.status,
            "task_id": self.task_id,
            "role": self.role,
            "stage": self.stage,
            "message": self.message,
            "artifact_paths": list(self.artifact_paths),
            "failure": self.failure,
            "metadata": dict(self.metadata),
            "created_at": self.created_at,
        }


@dataclass(frozen=True)
class AgentRunToolCall:
    tool_name: str
    status: str
    task_id: str | None = None
    role: str | None = None
    permission_decision: str = ""
    provider: str = ""
    artifact_paths: tuple[str, ...] = ()
    failure: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "tool_name": self.tool_name,
            "status": self.status,
            "task_id": self.task_id,
            "role": self.role,
            "permission_decision": self.permission_decision,
            "provider": self.provider,
            "artifact_paths": list(self.artifact_paths),
            "failure": self.failure,
        }


@dataclass(frozen=True)
class AgentRunPlannerSummary:
    intent: str = ""
    confidence: float | None = None
    reason: str = ""
    candidate_scores: tuple[dict[str, Any], ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "intent": self.intent,
            "confidence": self.confidence,
            "reason": self.reason,
            "candidate_scores": [dict(item) for item in self.candidate_scores],
        }


@dataclass(frozen=True)
class AgentRunEvalSummary:
    available: bool
    passed: bool | None = None
    total_checks: int = 0
    passed_checks: int = 0
    warnings: int = 0
    errors: int = 0
    checks: tuple[dict[str, Any], ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "available": self.available,
            "passed": self.passed,
            "total_checks": self.total_checks,
            "passed_checks": self.passed_checks,
            "warnings": self.warnings,
            "errors": self.errors,
            "checks": [dict(check) for check in self.checks],
        }


@dataclass(frozen=True)
class AgentRunHandoff:
    path: str
    exists: bool

    def to_dict(self) -> dict[str, Any]:
        return {"path": self.path, "exists": self.exists}


@dataclass(frozen=True)
class AgentRunReport:
    project_dir: str
    run_id: str
    workflow_id: str
    status: str
    passed: bool | None
    output_path: str | None
    summary: dict[str, Any]
    planner: AgentRunPlannerSummary
    timeline: tuple[AgentRunTimelineItem, ...]
    tools: tuple[AgentRunToolCall, ...]
    artifacts: tuple[AgentRunArtifact, ...]
    eval: AgentRunEvalSummary
    handoff: AgentRunHandoff
    diagnosis: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_dir": self.project_dir,
            "run_id": self.run_id,
            "workflow_id": self.workflow_id,
            "status": self.status,
            "passed": self.passed,
            "output_path": self.output_path,
            "summary": dict(self.summary),
            "planner": self.planner.to_dict(),
            "timeline": [item.to_dict() for item in self.timeline],
            "tools": [tool.to_dict() for tool in self.tools],
            "artifacts": [artifact.to_dict() for artifact in self.artifacts],
            "eval": self.eval.to_dict(),
            "handoff": self.handoff.to_dict(),
            "diagnosis": list(self.diagnosis),
        }


def build_agent_run_report(project_dir: str | Path) -> AgentRunReport:
    root = Path(project_dir).resolve()
    events = read_trace_events(root)
    summary = _read_json(root / "agent_artifacts" / "trace" / "summary.json")
    eval_payload = _read_json(root / "agent_artifacts" / "eval" / "eval_report.json")
    workflow_id = str(summary.get("workflow_id") or (events[0].workflow_id if events else "unknown"))
    run_id = str(summary.get("run_id") or (events[0].run_id if events else "unknown"))
    status = str(summary.get("status") or _status_from_events(events))
    eval_summary = _eval_summary(eval_payload)
    diagnosis = tuple(_diagnosis(events, eval_summary, summary))
    return AgentRunReport(
        project_dir=str(root),
        run_id=run_id,
        workflow_id=workflow_id,
        status=status,
        passed=eval_summary.passed,
        output_path=str(summary.get("output_path") or "") or None,
        summary=summary,
        planner=_planner_summary(events),
        timeline=tuple(_timeline(events)),
        tools=tuple(_tools(events)),
        artifacts=tuple(_artifacts(root, events, summary)),
        eval=eval_summary,
        handoff=_handoff(root),
        diagnosis=diagnosis,
    )


def _read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _status_from_events(events: list[TraceEvent]) -> str:
    if any(event.event_type == "workflow" and event.status == "error" for event in events):
        return "error"
    if any(event.event_type == "workflow" and event.status == "complete" for event in events):
        return "complete"
    return "unknown"


def _planner_summary(events: list[TraceEvent]) -> AgentRunPlannerSummary:
    workflow_start = next((event for event in events if event.event_type == "workflow" and event.status == "started"), None)
    metadata = workflow_start.metadata if workflow_start is not None else {}
    scores = metadata.get("planner_candidate_scores")
    return AgentRunPlannerSummary(
        intent=str(metadata.get("planner_intent") or ""),
        confidence=metadata.get("planner_confidence") if isinstance(metadata.get("planner_confidence"), (int, float)) else None,
        reason=str(metadata.get("planner_reason") or ""),
        candidate_scores=tuple(score for score in scores if isinstance(score, dict)) if isinstance(scores, list) else (),
    )


def _timeline(events: list[TraceEvent]) -> list[AgentRunTimelineItem]:
    return [
        AgentRunTimelineItem(
            event_type=event.event_type,
            status=event.status,
            task_id=event.task_id,
            role=event.role.value if event.role else None,
            stage=event.stage,
            message=event.message,
            artifact_paths=event.artifact_paths,
            failure=event.failure,
            metadata=event.metadata,
            created_at=event.created_at,
        )
        for event in events
        if event.event_type in {"workflow", "role", "handoff", "export"}
    ]


def _tools(events: list[TraceEvent]) -> list[AgentRunToolCall]:
    return [
        AgentRunToolCall(
            tool_name=str(event.metadata.get("tool_name") or ""),
            status=event.status,
            task_id=event.task_id,
            role=event.role.value if event.role else None,
            permission_decision=str(event.metadata.get("permission_decision") or ""),
            provider=str(event.metadata.get("provider") or ""),
            artifact_paths=event.artifact_paths,
            failure=event.failure,
        )
        for event in events
        if event.event_type == "tool"
    ]


def _artifacts(root: Path, events: list[TraceEvent], summary: dict[str, Any]) -> list[AgentRunArtifact]:
    paths: dict[str, str] = {}
    for relative_path in summary.get("artifacts") or []:
        if relative_path:
            paths[str(relative_path).replace("\\", "/")] = "summary"
    output_path = summary.get("output_path")
    if output_path:
        paths[str(output_path).replace("\\", "/")] = "summary"
    for event in events:
        for relative_path in event.artifact_paths:
            if relative_path:
                paths[str(relative_path).replace("\\", "/")] = event.event_type
    handoff = "agent_artifacts/HANDOFF.md"
    if (root / handoff).exists():
        paths[handoff] = "handoff"
    return [_artifact_item(root, relative_path, source) for relative_path, source in sorted(paths.items())]


def _artifact_item(root: Path, relative_path: str, source: str) -> AgentRunArtifact:
    path = root / relative_path
    exists = path.exists()
    return AgentRunArtifact(
        path=relative_path,
        kind=_artifact_kind(relative_path),
        exists=exists,
        size_bytes=path.stat().st_size if exists and path.is_file() else 0,
        source=source,
    )


def _artifact_kind(relative_path: str) -> str:
    lower = relative_path.lower()
    if "outputs/" in lower or lower.startswith("exports/"):
        return "output"
    if "research/" in lower:
        return "research"
    if "retrieval/" in lower:
        return "retrieval"
    if "reviews/" in lower:
        return "review"
    if lower.endswith("handoff.md"):
        return "handoff"
    if "/trace/" in lower:
        return "trace"
    if "/eval/" in lower:
        return "eval"
    if "/memory/" in lower:
        return "memory"
    return "artifact"


def _eval_summary(payload: dict[str, Any]) -> AgentRunEvalSummary:
    if not payload:
        return AgentRunEvalSummary(available=False)
    summary = payload.get("summary") if isinstance(payload.get("summary"), dict) else {}
    checks = payload.get("checks") if isinstance(payload.get("checks"), list) else []
    return AgentRunEvalSummary(
        available=True,
        passed=bool(payload.get("passed")),
        total_checks=int(summary.get("total_checks") or len(checks)),
        passed_checks=int(summary.get("passed_checks") or 0),
        warnings=int(summary.get("warnings") or 0),
        errors=int(summary.get("errors") or 0),
        checks=tuple(check for check in checks if isinstance(check, dict)),
    )


def _handoff(root: Path) -> AgentRunHandoff:
    relative_path = "agent_artifacts/HANDOFF.md"
    return AgentRunHandoff(relative_path, (root / relative_path).exists())


def _diagnosis(events: list[TraceEvent], eval_summary: AgentRunEvalSummary, summary: dict[str, Any]) -> list[str]:
    messages: list[str] = []
    if not events:
        messages.append("No trace events found.")
    if not eval_summary.available:
        messages.append("Eval report is not available.")
    for event in events:
        if event.status == "error":
            detail = event.message or (event.failure or {}).get("message") or event.event_type
            messages.append(f"{event.event_type} failed: {detail}")
    for check in eval_summary.checks:
        if check.get("passed") is False:
            messages.append(str(check.get("message") or check.get("name") or "Eval check failed."))
    if summary.get("status") == "error" and not messages:
        messages.append("Run summary recorded an error status.")
    return messages
```

- [ ] **Step 4: Run successful-report test to verify GREEN**

Run:

```powershell
python -m pytest tests\agent_runtime\test_run_report.py::test_run_report_summarizes_successful_academic_run -q --basetemp=.pytest_tmp
```

Expected: `1 passed`.

- [ ] **Step 5: Write failing missing-eval test**

Append to `tests/agent_runtime/test_run_report.py`:

```python
def test_run_report_handles_missing_eval_report(tmp_path: Path) -> None:
    _write_successful_academic_run(tmp_path)
    eval_path = tmp_path / "agent_artifacts" / "eval" / "eval_report.json"
    eval_path.unlink()

    report = build_agent_run_report(tmp_path).to_dict()

    assert report["eval"]["available"] is False
    assert "Eval report is not available." in report["diagnosis"]
```

- [ ] **Step 6: Run missing-eval test**

Run:

```powershell
python -m pytest tests\agent_runtime\test_run_report.py::test_run_report_handles_missing_eval_report -q --basetemp=.pytest_tmp
```

Expected: pass if Step 3 already covers it. If it fails, fix `_eval_summary()` or `_diagnosis()` only.

- [ ] **Step 7: Run run-report test file**

Run:

```powershell
python -m pytest tests\agent_runtime\test_run_report.py -q --basetemp=.pytest_tmp
```

Expected: all run report tests pass.

- [ ] **Step 8: Commit backend aggregator**

Run:

```powershell
git add backend\agent_runtime\run_report.py
git add -f tests\agent_runtime\test_run_report.py
git commit -m "feat: aggregate agent run reports"
```

---

### Task 2: Agent Run Report API

**Files:**
- Create: `backend/api/endpoints/agent_runs.py`
- Modify: `backend/api/router.py`
- Create: `tests/api/test_agent_runs_report.py`

- [ ] **Step 1: Write failing API test for project_dir report**

Create `tests/api/test_agent_runs_report.py` with:

```python
from pathlib import Path

import pytest
from fastapi import HTTPException

from backend.agent_runtime.eval import EvalRunner
from backend.agent_runtime.task import AgentRole
from backend.agent_runtime.trace import TraceRecorder


def _write_api_run(project_dir: Path) -> None:
    recorder = TraceRecorder(project_dir, run_id="run-api", workflow_id="paper_summary")
    recorder.record_workflow_started(
        metadata={
            "planner_confidence": 1.0,
            "planner_reason": "Selected explicit workflow 'paper_summary'.",
            "planner_candidate_scores": [{"workflow_id": "paper_summary", "score": 1.0}],
        }
    )
    output = project_dir / "agent_artifacts" / "outputs" / "paper_summary.md"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("# Summary\n", encoding="utf-8")
    recorder.record_role_started("writing", AgentRole.WRITER)
    recorder.record_tool(
        "write_markdown",
        AgentRole.WRITER,
        status="complete",
        task_id="writing",
        artifact_paths=("agent_artifacts/outputs/paper_summary.md",),
        metadata={"permission_decision": "allow", "provider": "local"},
    )
    recorder.record_role_complete("writing", AgentRole.WRITER, artifact_paths=("agent_artifacts/outputs/paper_summary.md",))
    recorder.record_workflow_complete(output_path="agent_artifacts/outputs/paper_summary.md")
    recorder.write_summary(status="complete", output_path="agent_artifacts/outputs/paper_summary.md")
    report = EvalRunner(project_dir).evaluate()
    EvalRunner(project_dir).write_report(report)


@pytest.mark.asyncio
async def test_agent_run_report_endpoint_reads_project_dir(tmp_path: Path) -> None:
    from backend.api.endpoints.agent_runs import get_agent_run_report

    _write_api_run(tmp_path)

    report = await get_agent_run_report(project_dir=str(tmp_path))

    assert report["run_id"] == "run-api"
    assert report["workflow_id"] == "paper_summary"
    assert report["artifacts"]


@pytest.mark.asyncio
async def test_agent_run_report_endpoint_rejects_missing_project_dir(tmp_path: Path) -> None:
    from backend.api.endpoints.agent_runs import get_agent_run_report

    with pytest.raises(HTTPException) as exc:
        await get_agent_run_report(project_dir=str(tmp_path / "missing"))

    assert exc.value.status_code == 404
```

- [ ] **Step 2: Run API tests to verify RED**

Run:

```powershell
python -m pytest tests\api\test_agent_runs_report.py -q --basetemp=.pytest_tmp
```

Expected: fail with `ModuleNotFoundError` for `backend.api.endpoints.agent_runs`.

- [ ] **Step 3: Implement API endpoint**

Create `backend/api/endpoints/agent_runs.py`:

```python
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, status

from backend.agent_runtime.run_report import build_agent_run_report
from backend.session.manager import session_manager

router = APIRouter()


@router.get("/agent-runs/report")
async def get_agent_run_report(project_dir: str = Query(min_length=1)) -> dict:
    resolved = Path(project_dir).expanduser().resolve()
    if not resolved.exists() or not resolved.is_dir():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent run project directory not found.")
    return build_agent_run_report(resolved).to_dict()


@router.get("/agent-runs/report/{job_id}")
async def get_agent_run_report_for_job(job_id: str) -> dict:
    job = session_manager.get_job(job_id)
    if job is None or not job.project_dir:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
    return await get_agent_run_report(project_dir=job.project_dir)
```

Modify `backend/api/router.py`:

```python
from .endpoints import agent_runs, download, font_update, generate, image_search, preview, providers, refine, session, status, template_import, templates, upload, usage, versions
...
api_router.include_router(agent_runs.router, tags=["agent-runs"])
```

- [ ] **Step 4: Run API tests to verify GREEN**

Run:

```powershell
python -m pytest tests\api\test_agent_runs_report.py -q --basetemp=.pytest_tmp
```

Expected: `2 passed`.

- [ ] **Step 5: Run focused backend tests**

Run:

```powershell
python -m pytest tests\agent_runtime\test_run_report.py tests\api\test_agent_runs_report.py -q --basetemp=.pytest_tmp
```

Expected: all selected tests pass.

- [ ] **Step 6: Commit API slice**

Run:

```powershell
git add backend\api\endpoints\agent_runs.py backend\api\router.py
git add -f tests\api\test_agent_runs_report.py
git commit -m "feat: expose agent run reports"
```

---

### Task 3: Front-End API Types and Client

**Files:**
- Modify: `frontend/src/lib/types.ts`
- Modify: `frontend/src/lib/api.ts`

- [ ] **Step 1: Add TypeScript report types**

Modify `frontend/src/lib/types.ts` by adding these interfaces near other API response types:

```ts
export interface AgentRunArtifact {
  path: string;
  kind: string;
  exists: boolean;
  size_bytes: number;
  source: string;
}

export interface AgentRunTimelineItem {
  event_type: string;
  status: string;
  task_id?: string | null;
  role?: string | null;
  stage?: string | null;
  message: string;
  artifact_paths: string[];
  failure?: Record<string, unknown> | null;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface AgentRunToolCall {
  tool_name: string;
  status: string;
  task_id?: string | null;
  role?: string | null;
  permission_decision: string;
  provider: string;
  artifact_paths: string[];
  failure?: Record<string, unknown> | null;
}

export interface AgentRunPlannerSummary {
  intent: string;
  confidence?: number | null;
  reason: string;
  candidate_scores: Array<Record<string, unknown>>;
}

export interface AgentRunEvalSummary {
  available: boolean;
  passed?: boolean | null;
  total_checks: number;
  passed_checks: number;
  warnings: number;
  errors: number;
  checks: Array<{
    name?: string;
    passed?: boolean;
    severity?: string;
    message?: string;
    metadata?: Record<string, unknown>;
  }>;
}

export interface AgentRunReport {
  project_dir: string;
  run_id: string;
  workflow_id: string;
  status: string;
  passed?: boolean | null;
  output_path?: string | null;
  summary: Record<string, unknown>;
  planner: AgentRunPlannerSummary;
  timeline: AgentRunTimelineItem[];
  tools: AgentRunToolCall[];
  artifacts: AgentRunArtifact[];
  eval: AgentRunEvalSummary;
  handoff: {
    path: string;
    exists: boolean;
  };
  diagnosis: string[];
}
```

- [ ] **Step 2: Add API client**

Modify the type import in `frontend/src/lib/api.ts` to include `AgentRunReport`.

Add this function near other fetch helpers:

```ts
export async function fetchAgentRunReport(params: { projectDir?: string | null; jobId?: string | null }): Promise<AgentRunReport> {
  if (params.jobId) {
    return request<AgentRunReport>(`/api/agent-runs/report/${encodeURIComponent(params.jobId)}`);
  }
  if (!params.projectDir) {
    throw new ApiError("Agent run project directory is required.", 400);
  }
  const query = new URLSearchParams({ project_dir: params.projectDir });
  return request<AgentRunReport>(`/api/agent-runs/report?${query.toString()}`);
}
```

- [ ] **Step 3: Run frontend type build**

Run:

```powershell
npm run build
```

from `frontend`.

Expected: TypeScript compiles. If unrelated Vite bundling errors appear, inspect before changing scope.

- [ ] **Step 4: Commit front-end API slice**

Run:

```powershell
git add frontend\src\lib\types.ts frontend\src\lib\api.ts
git commit -m "feat: add agent run report client"
```

---

### Task 4: Front-End Run Report Panel and ResultPage Integration

**Files:**
- Create: `frontend/src/components/agent-report/AgentRunReportPanel.tsx`
- Modify: `frontend/src/pages/ResultPage.tsx`
- Modify: `frontend/src/styles/globals.css` if the panel needs small layout classes

- [ ] **Step 1: Create report panel component**

Create `frontend/src/components/agent-report/AgentRunReportPanel.tsx`:

```tsx
import { AlertTriangle, Bot, CheckCircle2, FileText, GitBranch, Hammer, XCircle } from "lucide-react";
import { Badge } from "../ui/badge";
import type { AgentRunReport } from "../../lib/types";

interface AgentRunReportPanelProps {
  report: AgentRunReport;
}

export function AgentRunReportPanel({ report }: AgentRunReportPanelProps) {
  const failedChecks = report.eval.checks.filter((check) => check.passed === false);
  return (
    <section className="agent-run-report">
      <header className="agent-run-report-header">
        <div>
          <h2>Run Report</h2>
          <p>{report.workflow_id} · {report.run_id}</p>
        </div>
        <Badge variant={report.passed === false ? "destructive" : report.status === "complete" ? "success" : "default"}>
          {report.passed === false ? "failed" : report.status}
        </Badge>
      </header>

      <div className="agent-run-report-grid">
        <ReportCard icon={<GitBranch size={16} />} title="Planner">
          <p>{report.planner.reason || "No planner reason recorded."}</p>
          <dl>
            <dt>Confidence</dt>
            <dd>{report.planner.confidence == null ? "N/A" : report.planner.confidence.toFixed(2)}</dd>
            <dt>Candidates</dt>
            <dd>{report.planner.candidate_scores.length}</dd>
          </dl>
        </ReportCard>

        <ReportCard icon={<Bot size={16} />} title="Agents">
          <p>{report.timeline.filter((event) => event.event_type === "role" && event.status === "complete").length} completed role events</p>
          <ul>
            {report.timeline.filter((event) => event.event_type === "role").slice(0, 6).map((event, index) => (
              <li key={`${event.task_id ?? "task"}-${event.status}-${index}`}>
                <span>{event.role ?? "role"}</span>
                <Badge variant={event.status === "error" ? "destructive" : event.status === "complete" ? "success" : "default"}>{event.status}</Badge>
              </li>
            ))}
          </ul>
        </ReportCard>

        <ReportCard icon={<Hammer size={16} />} title="Tools">
          <p>{report.tools.length} tool calls</p>
          <ul>
            {report.tools.slice(0, 6).map((tool, index) => (
              <li key={`${tool.tool_name}-${tool.task_id ?? index}`}>
                <span>{tool.tool_name}</span>
                <Badge variant={tool.status === "error" ? "destructive" : "success"}>{tool.permission_decision || tool.status}</Badge>
              </li>
            ))}
          </ul>
        </ReportCard>

        <ReportCard icon={<FileText size={16} />} title="Artifacts">
          <p>{report.artifacts.filter((artifact) => artifact.exists).length}/{report.artifacts.length} available</p>
          <ul>
            {report.artifacts.slice(0, 8).map((artifact) => (
              <li key={artifact.path}>
                <span>{artifact.kind}: {artifact.path}</span>
                {artifact.exists ? <CheckCircle2 size={13} /> : <XCircle size={13} />}
              </li>
            ))}
          </ul>
        </ReportCard>
      </div>

      <section className="agent-run-report-section">
        <h3>Eval Checks</h3>
        {report.eval.available ? (
          <div className="agent-run-checks">
            {report.eval.checks.map((check, index) => (
              <div className="agent-run-check" key={`${check.name ?? "check"}-${index}`}>
                {check.passed ? <CheckCircle2 size={15} /> : <AlertTriangle size={15} />}
                <span>{check.name ?? "check"}</span>
                <em>{check.message ?? ""}</em>
              </div>
            ))}
          </div>
        ) : (
          <p className="agent-run-muted">Eval report is not available.</p>
        )}
      </section>

      <section className="agent-run-report-section">
        <h3>Diagnosis</h3>
        {report.diagnosis.length > 0 || failedChecks.length > 0 ? (
          <ul className="agent-run-diagnosis">
            {report.diagnosis.map((item) => <li key={item}>{item}</li>)}
            {failedChecks.map((check, index) => <li key={`${check.name ?? "failed"}-${index}`}>{check.message ?? check.name}</li>)}
          </ul>
        ) : (
          <p className="agent-run-muted">No blocking issues detected.</p>
        )}
      </section>
    </section>
  );
}

function ReportCard({ icon, title, children }: { icon: React.ReactNode; title: string; children: React.ReactNode }) {
  return (
    <section className="agent-run-card">
      <h3>{icon}{title}</h3>
      {children}
    </section>
  );
}
```

- [ ] **Step 2: Add minimal CSS**

Append to `frontend/src/styles/globals.css`:

```css
.agent-run-report {
  display: grid;
  gap: 16px;
}

.agent-run-report-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
}

.agent-run-report-header h2 {
  margin: 0;
  font-size: 20px;
}

.agent-run-report-header p,
.agent-run-muted {
  color: var(--muted-foreground);
  margin: 4px 0 0;
}

.agent-run-report-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 12px;
}

.agent-run-card,
.agent-run-report-section {
  border: 1px solid var(--border);
  border-radius: 8px;
  background: var(--card);
  padding: 14px;
}

.agent-run-card h3,
.agent-run-report-section h3 {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 0 0 10px;
  font-size: 14px;
}

.agent-run-card ul,
.agent-run-diagnosis {
  display: grid;
  gap: 8px;
  margin: 10px 0 0;
  padding: 0;
  list-style: none;
}

.agent-run-card li,
.agent-run-check {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  font-size: 13px;
}

.agent-run-card li span,
.agent-run-check span {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.agent-run-card dl {
  display: grid;
  grid-template-columns: auto 1fr;
  gap: 6px 10px;
  margin: 10px 0 0;
  font-size: 13px;
}

.agent-run-card dt {
  color: var(--muted-foreground);
}

.agent-run-checks {
  display: grid;
  gap: 8px;
}

.agent-run-check {
  justify-content: flex-start;
}

.agent-run-check em {
  color: var(--muted-foreground);
  font-style: normal;
  margin-left: auto;
  text-align: right;
}
```

- [ ] **Step 3: Integrate into ResultPage**

Modify `frontend/src/pages/ResultPage.tsx`:

- Add import:

```ts
import { AgentRunReportPanel } from "../components/agent-report/AgentRunReportPanel";
```

- Add `fetchAgentRunReport` to the API import.
- Add `AgentRunReport` to the type import.
- Add state near other result state:

```ts
const [agentRunReport, setAgentRunReport] = useState<AgentRunReport | null>(null);
const [agentRunReportError, setAgentRunReportError] = useState<string | null>(null);
```

- Add an effect after `projectDir` can be derived:

```ts
useEffect(() => {
  const projectDir = historyEntry?.projectDir ?? deriveProjectDirFromOutputPath(outputPath);
  if (!projectDir || !isAgentResult) {
    setAgentRunReport(null);
    setAgentRunReportError(null);
    return;
  }
  let cancelled = false;
  fetchAgentRunReport({ projectDir })
    .then((report) => {
      if (!cancelled) {
        setAgentRunReport(report);
        setAgentRunReportError(null);
      }
    })
    .catch((error) => {
      if (!cancelled) {
        setAgentRunReport(null);
        setAgentRunReportError(error instanceof Error ? error.message : "Failed to load agent run report.");
      }
    });
  return () => {
    cancelled = true;
  };
}, [historyEntry?.projectDir, isAgentResult, outputPath]);
```

- Render the panel in the result workspace below the main progress/agent console area:

```tsx
{agentRunReport ? <AgentRunReportPanel report={agentRunReport} /> : agentRunReportError ? <div className="workspace-panel-error">{agentRunReportError}</div> : null}
```

Place it where the page already renders result-side panels, keeping existing PPT preview and editor behavior unchanged.

- [ ] **Step 4: Run frontend build**

Run from `frontend`:

```powershell
npm run build
```

Expected: build succeeds.

- [ ] **Step 5: Commit front-end panel**

Run:

```powershell
git add frontend\src\components\agent-report\AgentRunReportPanel.tsx frontend\src\pages\ResultPage.tsx frontend\src\styles\globals.css
git commit -m "feat: show agent run reports in results"
```

---

### Task 5: Regression and Demo Verification

**Files:**
- No code changes expected.

- [ ] **Step 1: Run focused backend regression**

Run:

```powershell
python -m pytest tests\agent_runtime tests\academic tests\workflows\paper_ppt tests\api\test_agent_mvp_dispatch.py tests\api\test_agent_runs_report.py -q --basetemp=.pytest_tmp
```

Expected: all tests pass.

- [ ] **Step 2: Run frontend build**

Run from `frontend`:

```powershell
npm run build
```

Expected: build succeeds.

- [ ] **Step 3: Run academic demo**

Run:

```powershell
python scripts\run_academic_agent_demo.py --workflow paper_summary --project-dir .pytest_tmp\personal-use-v1-academic-demo
```

Expected: command exits `0` and prints `eval_errors=0`. If Windows ACL blocks `.pytest_tmp`, rerun the same command with elevated permissions.

- [ ] **Step 4: Verify report API on demo output**

Run:

```powershell
python -m pytest tests\agent_runtime\test_run_report.py tests\api\test_agent_runs_report.py -q --basetemp=.pytest_tmp
```

Expected: all report tests pass.

- [ ] **Step 5: Final status**

Run:

```powershell
git status --short
```

Expected: clean working tree.

## Self-Review

- Spec coverage: this plan implements the first usable loop: report data foundation, API, artifacts, planner/tools/eval/timeline display, and ResultPage integration.
- Deferred by design: actual role resume, memory edit UI, tool enhancement, real MCP, and old Paper-PPT front-end refactor remain out of this implementation slice.
- Type consistency: backend response keys match the TypeScript interfaces and panel usage.
- Scope check: no database, no PDF, no LLM judge, no new dashboard.
