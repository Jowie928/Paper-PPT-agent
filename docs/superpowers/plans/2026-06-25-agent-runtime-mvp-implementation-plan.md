# Agent Runtime MVP Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a small runnable Paper-PPT agent system from the clean `origin/main` baseline, with fixed roles, structured artifacts, role-scoped tools/permissions, prompt layering, and a deterministic local runner that produces a real exportable deck.

**Architecture:** Start from `origin/main` in a clean worktree. Add a thin `backend/agent_runtime/` layer for task/result/events/prompts/tools/permissions and a focused `backend/workflows/paper_ppt/` workflow that drives Researcher -> Storyboarder -> SlideBuilder -> Reviewer -> Exporter. V1 deliberately uses a deterministic local runner so the system runs without Claude/Codex login; real Claude/Codex runner adapters come after the contracts are stable.

**Tech Stack:** Python 3.11, FastAPI backend, existing project workspace/export utilities, pytest/pytest-asyncio, existing `GenerationRequest` pipeline dispatch, Markdown handoff doc.

---

## MVP Scope

V1 must produce runnable software, not only abstractions.

The user-visible run path is:

1. Start backend from the clean rebuild worktree.
2. Submit `/generate` with `generation_backend="agent"` and `agent_config.workflow="paper_ppt_mvp"`.
3. Backend parses the uploaded paper with the existing parser.
4. Paper-PPT workflow runs fixed local agents:
   - Researcher writes `agent_artifacts/research/findings.json`.
   - Storyboarder writes `agent_artifacts/storyboard/deck_plan.json` and `slide_specs.json`.
   - SlideBuilder writes valid SVG files.
   - Reviewer writes review JSON.
   - Exporter reuses existing finalize/export code.
5. Job reaches `complete` and returns a PPTX path.

V1 does not call Claude Code, Codex, or provider LLMs. That is intentional: the first milestone validates the architecture and gives a working agent-shaped system quickly.

## File Structure

Create in the clean rebuild worktree:

- `docs/HANDOFF.md`
  - Lightweight conversation/project handoff.

- `backend/agent_runtime/__init__.py`
  - Package exports.

- `backend/agent_runtime/task.py`
  - `AgentTask`, `AgentResult`, `AgentRole`, `AgentRunContext`.

- `backend/agent_runtime/events.py`
  - `AgentEvent`, normalized event helpers.

- `backend/agent_runtime/prompts.py`
  - Prompt sections and prompt assembly.

- `backend/agent_runtime/tools.py`
  - Minimal tool registry and role toolsets.

- `backend/agent_runtime/permissions.py`
  - Role-scoped permission checks.

- `backend/workflows/__init__.py`
  - Workflow namespace.

- `backend/workflows/paper_ppt/__init__.py`
  - Paper-PPT workflow namespace.

- `backend/workflows/paper_ppt/artifacts.py`
  - Artifact paths, JSON read/write, schema checks.

- `backend/workflows/paper_ppt/local_runner.py`
  - Deterministic local runner for MVP roles.

- `backend/workflows/paper_ppt/orchestrator.py`
  - Fixed-role workflow and export integration.

Modify in the clean rebuild worktree:

- `backend/api/schemas.py`
  - Add `workflow` to `AgentGenerationConfig`.

- `backend/orchestrator/pipeline.py`
  - Dispatch `agent_config.workflow == "paper_ppt_mvp"` to the new workflow.

- `backend/api/endpoints/generate.py`
  - Skip Claude/Codex runtime status validation for local `paper_ppt_mvp`.

Tests:

- `tests/agent_runtime/test_task.py`
- `tests/agent_runtime/test_prompts.py`
- `tests/agent_runtime/test_tools_permissions.py`
- `tests/workflows/paper_ppt/test_artifacts.py`
- `tests/workflows/paper_ppt/test_local_runner.py`
- `tests/workflows/paper_ppt/test_orchestrator_mvp.py`

---

### Task 1: Create Clean Rebuild Worktree And Handoff

**Files:**
- Create in clean worktree: `docs/HANDOFF.md`

- [ ] **Step 1: Create the clean worktree**

Run from `D:\Paper-PPT-agent`:

```powershell
git worktree add .worktrees/hermes-rebuild origin/main
```

Expected: a new worktree exists at `D:\Paper-PPT-agent\.worktrees\hermes-rebuild`.

- [ ] **Step 2: Confirm the worktree baseline**

Run:

```powershell
git -C .worktrees/hermes-rebuild rev-parse HEAD
git -C .worktrees/hermes-rebuild status --short
```

Expected:

```text
66c19e7d1339ef8c601622e0093a483f0b52f23c
```

and no changed files.

- [ ] **Step 3: Create lightweight handoff**

Create `docs/HANDOFF.md`:

```markdown
# Handoff

## Current Goal

Build a small runnable Paper-PPT agent system from clean `origin/main`, using Hermes as the multi-agent topology reference and Claude Code as the harness/tool/permission/memory/prompt reference.

## Current Baseline

- Clean baseline: `origin/main` at `66c19e7d1339ef8c601622e0093a483f0b52f23c`
- Reference implementation branch: previous `main` ahead of `origin/main`, kept only for ideas/tests
- Main design spec: `docs/superpowers/specs/2026-06-25-hermes-claude-code-rebuild-design.md`

## Decisions

- Handoff stays lightweight: this single Markdown file.
- V1 must be runnable without Claude/Codex login.
- V1 uses fixed Paper-PPT roles, not a general agent DAG.
- The backend workflow remains the control plane.
- Agents communicate through artifacts, not hidden natural-language state.

## Active Files

- `backend/agent_runtime/*`
- `backend/workflows/paper_ppt/*`
- `backend/api/schemas.py`
- `backend/orchestrator/pipeline.py`
- `backend/api/endpoints/generate.py`

## Open Questions

- When V1 is stable, whether to connect Claude Code first or Codex first.
- How much existing `agent_pipeline.py` behavior should be wrapped versus replaced.

## Next Step

Implement the MVP plan in `docs/superpowers/plans/2026-06-25-agent-runtime-mvp-implementation-plan.md`.
```

- [ ] **Step 4: Commit handoff**

Run:

```powershell
git -C .worktrees/hermes-rebuild add docs/HANDOFF.md
git -C .worktrees/hermes-rebuild commit -m "docs: add rebuild handoff"
```

Expected: commit succeeds with only `docs/HANDOFF.md`.

---

### Task 2: Agent Runtime Task And Event Contracts

**Files:**
- Create: `backend/agent_runtime/__init__.py`
- Create: `backend/agent_runtime/task.py`
- Create: `backend/agent_runtime/events.py`
- Test: `tests/agent_runtime/test_task.py`

- [ ] **Step 1: Write failing task contract tests**

Create `tests/agent_runtime/test_task.py`:

```python
from pathlib import Path

from backend.agent_runtime.events import AgentEvent
from backend.agent_runtime.task import AgentResult, AgentRole, AgentRunContext, AgentTask


def test_agent_task_normalizes_paths(tmp_path: Path) -> None:
    task = AgentTask(
        task_id="research-1",
        role=AgentRole.RESEARCHER,
        project_dir=tmp_path,
        prompt="Read the paper.",
        expected_outputs=["agent_artifacts/research/findings.json"],
    )

    assert task.project_dir == tmp_path.resolve()
    assert task.expected_outputs == ("agent_artifacts/research/findings.json",)


def test_agent_result_requires_structured_status() -> None:
    result = AgentResult(task_id="task-1", role=AgentRole.REVIEWER, ok=False, error="bad svg")

    assert result.status == "error"
    assert result.error == "bad svg"


def test_agent_run_context_holds_memory_and_permissions(tmp_path: Path) -> None:
    context = AgentRunContext(
        run_id="job-1",
        project_dir=tmp_path,
        memory={"preference": "concise"},
        permissions={"write": ["agent_artifacts"]},
    )

    assert context.project_dir == tmp_path.resolve()
    assert context.memory["preference"] == "concise"
    assert context.permissions["write"] == ["agent_artifacts"]


def test_agent_event_payload_shape() -> None:
    event = AgentEvent(
        type="agent.started",
        run_id="job-1",
        task_id="research-1",
        role=AgentRole.RESEARCHER,
        message="Researcher started.",
        data={"stage": "research"},
    )

    payload = event.to_dict()

    assert payload["type"] == "agent.started"
    assert payload["run_id"] == "job-1"
    assert payload["role"] == "researcher"
    assert payload["data"] == {"stage": "research"}
```

- [ ] **Step 2: Run test to verify it fails**

Run:

```powershell
python -m pytest tests/agent_runtime/test_task.py -q
```

Expected: import failure for `backend.agent_runtime`.

- [ ] **Step 3: Implement task contract**

Create `backend/agent_runtime/task.py`:

```python
from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any


class AgentRole(StrEnum):
    RESEARCHER = "researcher"
    STORYBOARDER = "storyboarder"
    SLIDE_BUILDER = "slide_builder"
    REVIEWER = "reviewer"
    REVISER = "reviser"
    EXPORTER = "exporter"


@dataclass(frozen=True)
class AgentTask:
    task_id: str
    role: AgentRole
    project_dir: Path
    prompt: str
    expected_outputs: tuple[str, ...] | list[str]
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "project_dir", Path(self.project_dir).resolve())
        object.__setattr__(self, "expected_outputs", tuple(self.expected_outputs))
        object.__setattr__(self, "metadata", dict(self.metadata))


@dataclass(frozen=True)
class AgentResult:
    task_id: str
    role: AgentRole
    ok: bool
    error: str | None = None
    data: dict[str, Any] = field(default_factory=dict)

    @property
    def status(self) -> str:
        return "complete" if self.ok else "error"


@dataclass(frozen=True)
class AgentRunContext:
    run_id: str
    project_dir: Path
    memory: dict[str, Any] = field(default_factory=dict)
    permissions: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "project_dir", Path(self.project_dir).resolve())
        object.__setattr__(self, "memory", dict(self.memory))
        object.__setattr__(self, "permissions", dict(self.permissions))
```

Create `backend/agent_runtime/events.py`:

```python
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from backend.agent_runtime.task import AgentRole


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


@dataclass(frozen=True)
class AgentEvent:
    type: str
    run_id: str
    task_id: str
    role: AgentRole
    message: str = ""
    data: dict[str, Any] = field(default_factory=dict)
    created_at: str = field(default_factory=now_iso)

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": self.type,
            "run_id": self.run_id,
            "task_id": self.task_id,
            "role": self.role.value,
            "message": self.message,
            "data": dict(self.data),
            "created_at": self.created_at,
        }
```

Create `backend/agent_runtime/__init__.py`:

```python
from backend.agent_runtime.events import AgentEvent
from backend.agent_runtime.task import AgentResult, AgentRole, AgentRunContext, AgentTask

__all__ = [
    "AgentEvent",
    "AgentResult",
    "AgentRole",
    "AgentRunContext",
    "AgentTask",
]
```

- [ ] **Step 4: Run tests**

Run:

```powershell
python -m pytest tests/agent_runtime/test_task.py -q
```

Expected: all tests pass.

- [ ] **Step 5: Commit task contracts**

Run:

```powershell
git add backend/agent_runtime tests/agent_runtime/test_task.py
git commit -m "feat: add agent runtime task contracts"
```

---

### Task 3: Prompt Sections

**Files:**
- Create: `backend/agent_runtime/prompts.py`
- Test: `tests/agent_runtime/test_prompts.py`

- [ ] **Step 1: Write failing prompt tests**

Create `tests/agent_runtime/test_prompts.py`:

```python
from backend.agent_runtime.prompts import PromptSection, build_prompt


def test_build_prompt_orders_sections_by_priority() -> None:
    prompt = build_prompt(
        [
            PromptSection("runtime", "Current slide: 1", priority=50),
            PromptSection("system", "You are a careful agent.", priority=10),
            PromptSection("contract", "Write findings.json.", priority=40),
        ]
    )

    assert prompt.index("You are a careful agent.") < prompt.index("Write findings.json.")
    assert prompt.index("Write findings.json.") < prompt.index("Current slide: 1")


def test_build_prompt_skips_empty_sections() -> None:
    prompt = build_prompt(
        [
            PromptSection("system", "Base", priority=10),
            PromptSection("empty", "   ", priority=20),
        ]
    )

    assert "## system" in prompt
    assert "## empty" not in prompt
```

- [ ] **Step 2: Run test to verify it fails**

Run:

```powershell
python -m pytest tests/agent_runtime/test_prompts.py -q
```

Expected: import failure for `backend.agent_runtime.prompts`.

- [ ] **Step 3: Implement prompt sections**

Create `backend/agent_runtime/prompts.py`:

```python
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PromptSection:
    name: str
    content: str
    priority: int = 100


def build_prompt(sections: list[PromptSection]) -> str:
    blocks: list[str] = []
    for section in sorted(sections, key=lambda item: (item.priority, item.name)):
        content = section.content.strip()
        if not content:
            continue
        blocks.append(f"## {section.name}\n\n{content}")
    return "\n\n".join(blocks).strip() + "\n"
```

- [ ] **Step 4: Run tests**

Run:

```powershell
python -m pytest tests/agent_runtime/test_prompts.py -q
```

Expected: all tests pass.

- [ ] **Step 5: Commit prompt sections**

Run:

```powershell
git add backend/agent_runtime/prompts.py tests/agent_runtime/test_prompts.py
git commit -m "feat: add agent prompt sections"
```

---

### Task 4: Role Toolsets And Permission Checks

**Files:**
- Create: `backend/agent_runtime/tools.py`
- Create: `backend/agent_runtime/permissions.py`
- Test: `tests/agent_runtime/test_tools_permissions.py`

- [ ] **Step 1: Write failing tests**

Create `tests/agent_runtime/test_tools_permissions.py`:

```python
from backend.agent_runtime.permissions import PermissionDecision, can_use_tool
from backend.agent_runtime.task import AgentRole
from backend.agent_runtime.tools import ToolDefinition, role_tool_names


def test_role_tool_names_are_scoped() -> None:
    assert "write_slide_svg" in role_tool_names(AgentRole.SLIDE_BUILDER)
    assert "write_slide_svg" not in role_tool_names(AgentRole.REVIEWER)
    assert "write_review" in role_tool_names(AgentRole.REVIEWER)


def test_permission_denies_unscoped_tool() -> None:
    decision = can_use_tool(AgentRole.REVIEWER, "write_slide_svg")

    assert decision == PermissionDecision.DENY


def test_permission_allows_scoped_tool() -> None:
    decision = can_use_tool(AgentRole.STORYBOARDER, "write_storyboard")

    assert decision == PermissionDecision.ALLOW


def test_tool_definition_to_schema() -> None:
    tool = ToolDefinition(
        name="write_review",
        description="Write a slide review.",
        input_schema={"type": "object", "properties": {"slide_id": {"type": "integer"}}},
    )

    schema = tool.to_schema()

    assert schema["name"] == "write_review"
    assert schema["description"] == "Write a slide review."
```

- [ ] **Step 2: Run test to verify it fails**

Run:

```powershell
python -m pytest tests/agent_runtime/test_tools_permissions.py -q
```

Expected: import failures for tools/permissions.

- [ ] **Step 3: Implement tool registry**

Create `backend/agent_runtime/tools.py`:

```python
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from backend.agent_runtime.task import AgentRole


@dataclass(frozen=True)
class ToolDefinition:
    name: str
    description: str
    input_schema: dict[str, Any]

    def to_schema(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": dict(self.input_schema),
        }


ROLE_TOOLSETS: dict[AgentRole, tuple[str, ...]] = {
    AgentRole.RESEARCHER: ("read_source", "write_research"),
    AgentRole.STORYBOARDER: ("read_research", "write_storyboard"),
    AgentRole.SLIDE_BUILDER: ("read_storyboard", "write_slide_svg", "write_notes"),
    AgentRole.REVIEWER: ("read_slide_svg", "read_research", "write_review"),
    AgentRole.REVISER: ("read_review", "write_slide_svg", "write_notes"),
    AgentRole.EXPORTER: (),
}


def role_tool_names(role: AgentRole) -> tuple[str, ...]:
    return ROLE_TOOLSETS.get(role, ())
```

Create `backend/agent_runtime/permissions.py`:

```python
from __future__ import annotations

from enum import StrEnum

from backend.agent_runtime.task import AgentRole
from backend.agent_runtime.tools import role_tool_names


class PermissionDecision(StrEnum):
    ALLOW = "allow"
    DENY = "deny"


def can_use_tool(role: AgentRole, tool_name: str) -> PermissionDecision:
    if tool_name in role_tool_names(role):
        return PermissionDecision.ALLOW
    return PermissionDecision.DENY
```

- [ ] **Step 4: Run tests**

Run:

```powershell
python -m pytest tests/agent_runtime/test_tools_permissions.py -q
```

Expected: all tests pass.

- [ ] **Step 5: Commit tool and permission boundary**

Run:

```powershell
git add backend/agent_runtime/tools.py backend/agent_runtime/permissions.py tests/agent_runtime/test_tools_permissions.py
git commit -m "feat: add role scoped tools and permissions"
```

---

### Task 5: Paper-PPT Artifact Store

**Files:**
- Create: `backend/workflows/__init__.py`
- Create: `backend/workflows/paper_ppt/__init__.py`
- Create: `backend/workflows/paper_ppt/artifacts.py`
- Test: `tests/workflows/paper_ppt/test_artifacts.py`

- [ ] **Step 1: Write failing artifact tests**

Create `tests/workflows/paper_ppt/test_artifacts.py`:

```python
from pathlib import Path

import pytest

from backend.workflows.paper_ppt.artifacts import ArtifactError, PaperPPTArtifactStore


def test_store_initializes_run_state(tmp_path: Path) -> None:
    store = PaperPPTArtifactStore(tmp_path, run_id="job-1")

    state = store.initialize(total_slides=2)

    assert state["run_id"] == "job-1"
    assert state["total_slides"] == 2
    assert (tmp_path / "agent_artifacts" / "run_state.json").exists()
    assert (tmp_path / "agent_artifacts" / "events.jsonl").exists()


def test_validate_research_requires_findings(tmp_path: Path) -> None:
    store = PaperPPTArtifactStore(tmp_path, run_id="job-1")
    store.initialize(total_slides=1)
    store.write_json("agent_artifacts/research/findings.json", {"findings": []})

    with pytest.raises(ArtifactError, match="at least one finding"):
        store.validate_research()


def test_validate_storyboard_requires_slide_specs(tmp_path: Path) -> None:
    store = PaperPPTArtifactStore(tmp_path, run_id="job-1")
    store.initialize(total_slides=1)
    store.write_json("agent_artifacts/storyboard/deck_plan.json", {"title": "Demo", "target_slide_count": 1})
    store.write_json("agent_artifacts/storyboard/slide_specs.json", {"slides": [{"slide_id": 1, "title": "Intro"}]})

    slides = store.validate_storyboard(expected_slides=1)

    assert slides[0]["slide_id"] == 1
```

- [ ] **Step 2: Run test to verify it fails**

Run:

```powershell
python -m pytest tests/workflows/paper_ppt/test_artifacts.py -q
```

Expected: import failure for `backend.workflows`.

- [ ] **Step 3: Implement artifact store**

Create `backend/workflows/__init__.py`:

```python
"""Workflow implementations."""
```

Create `backend/workflows/paper_ppt/__init__.py`:

```python
"""Paper-PPT fixed-role agent workflow."""
```

Create `backend/workflows/paper_ppt/artifacts.py`:

```python
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4


class ArtifactError(RuntimeError):
    pass


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


class PaperPPTArtifactStore:
    def __init__(self, root: str | Path, *, run_id: str) -> None:
        self.root = Path(root).resolve()
        self.run_id = run_id
        self.root.mkdir(parents=True, exist_ok=True)

    def initialize(self, *, total_slides: int) -> dict[str, Any]:
        if total_slides < 1:
            raise ArtifactError("total_slides must be at least 1")
        state = {
            "schema_version": 1,
            "run_id": self.run_id,
            "status": "running",
            "total_slides": total_slides,
            "created_at": now_iso(),
            "updated_at": now_iso(),
            "slides": [
                {"slide_id": slide_id, "status": "pending", "needs_user_attention": False}
                for slide_id in range(1, total_slides + 1)
            ],
        }
        self.write_json("agent_artifacts/run_state.json", state)
        events_path = self._resolve("agent_artifacts/events.jsonl")
        events_path.parent.mkdir(parents=True, exist_ok=True)
        events_path.touch(exist_ok=True)
        return state

    def read_json(self, relative_path: str | Path) -> dict[str, Any]:
        path = self._resolve(relative_path)
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError as exc:
            raise ArtifactError(f"Missing artifact: {relative_path}") from exc
        except json.JSONDecodeError as exc:
            raise ArtifactError(f"Malformed JSON artifact: {relative_path}") from exc
        if not isinstance(payload, dict):
            raise ArtifactError(f"Expected JSON object: {relative_path}")
        return payload

    def write_json(self, relative_path: str | Path, payload: dict[str, Any]) -> Path:
        path = self._resolve(relative_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
        try:
            tmp_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            os.replace(tmp_path, path)
        finally:
            if tmp_path.exists():
                tmp_path.unlink()
        return path

    def append_event(self, event_type: str, payload: dict[str, Any]) -> None:
        event = {
            "schema_version": 1,
            "run_id": self.run_id,
            "type": event_type,
            "payload": dict(payload),
            "created_at": now_iso(),
        }
        path = self._resolve("agent_artifacts/events.jsonl")
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(event, ensure_ascii=False, sort_keys=True))
            handle.write("\n")

    def validate_research(self) -> dict[str, Any]:
        payload = self.read_json("agent_artifacts/research/findings.json")
        findings = payload.get("findings")
        if not isinstance(findings, list) or not findings:
            raise ArtifactError("Research requires at least one finding")
        return payload

    def validate_storyboard(self, *, expected_slides: int) -> list[dict[str, Any]]:
        deck_plan = self.read_json("agent_artifacts/storyboard/deck_plan.json")
        slide_specs = self.read_json("agent_artifacts/storyboard/slide_specs.json")
        if deck_plan.get("target_slide_count") != expected_slides:
            raise ArtifactError("Storyboard target slide count does not match")
        slides = slide_specs.get("slides")
        if not isinstance(slides, list) or len(slides) != expected_slides:
            raise ArtifactError("Storyboard requires one slide spec per slide")
        return slides

    def _resolve(self, relative_path: str | Path) -> Path:
        path = (self.root / relative_path).resolve()
        try:
            path.relative_to(self.root)
        except ValueError as exc:
            raise ArtifactError(f"Artifact path escapes workspace: {relative_path}") from exc
        return path
```

- [ ] **Step 4: Run tests**

Run:

```powershell
python -m pytest tests/workflows/paper_ppt/test_artifacts.py -q
```

Expected: all tests pass.

- [ ] **Step 5: Commit artifact store**

Run:

```powershell
git add backend/workflows tests/workflows/paper_ppt/test_artifacts.py
git commit -m "feat: add paper ppt artifact store"
```

---

### Task 6: Deterministic Local Agent Runner

**Files:**
- Create: `backend/workflows/paper_ppt/local_runner.py`
- Test: `tests/workflows/paper_ppt/test_local_runner.py`

- [ ] **Step 1: Write failing local runner tests**

Create `tests/workflows/paper_ppt/test_local_runner.py`:

```python
from pathlib import Path

import pytest

from backend.agent_runtime.task import AgentRole, AgentTask
from backend.workflows.paper_ppt.artifacts import PaperPPTArtifactStore
from backend.workflows.paper_ppt.local_runner import LocalPaperPPTAgentRunner


@pytest.mark.asyncio
async def test_local_runner_writes_research_artifact(tmp_path: Path) -> None:
    store = PaperPPTArtifactStore(tmp_path, run_id="job-1")
    store.initialize(total_slides=1)
    runner = LocalPaperPPTAgentRunner(store)
    task = AgentTask(
        task_id="research",
        role=AgentRole.RESEARCHER,
        project_dir=tmp_path,
        prompt="Research.",
        expected_outputs=["agent_artifacts/research/findings.json"],
    )

    result = await runner.run(task)

    assert result.ok
    payload = store.read_json("agent_artifacts/research/findings.json")
    assert payload["findings"][0]["summary"]


@pytest.mark.asyncio
async def test_local_runner_writes_slide_svg(tmp_path: Path) -> None:
    store = PaperPPTArtifactStore(tmp_path, run_id="job-1")
    store.initialize(total_slides=1)
    runner = LocalPaperPPTAgentRunner(store)
    task = AgentTask(
        task_id="slide-1",
        role=AgentRole.SLIDE_BUILDER,
        project_dir=tmp_path,
        prompt="Build slide.",
        expected_outputs=["svg_output/slide_001.svg"],
        metadata={"slide_id": 1, "title": "Demo"},
    )

    result = await runner.run(task)

    assert result.ok
    assert (tmp_path / "svg_output" / "slide_001.svg").exists()
```

- [ ] **Step 2: Run test to verify it fails**

Run:

```powershell
python -m pytest tests/workflows/paper_ppt/test_local_runner.py -q
```

Expected: import failure for `local_runner`.

- [ ] **Step 3: Implement local runner**

Create `backend/workflows/paper_ppt/local_runner.py`:

```python
from __future__ import annotations

from pathlib import Path

from backend.agent_runtime.task import AgentResult, AgentRole, AgentTask
from backend.workflows.paper_ppt.artifacts import PaperPPTArtifactStore


class LocalPaperPPTAgentRunner:
    """Deterministic role runner for the MVP.

    It proves the agent contracts and artifact flow without requiring external
    agent login or LLM credentials.
    """

    def __init__(self, store: PaperPPTArtifactStore) -> None:
        self.store = store

    async def run(self, task: AgentTask) -> AgentResult:
        try:
            if task.role == AgentRole.RESEARCHER:
                self._run_researcher(task)
            elif task.role == AgentRole.STORYBOARDER:
                self._run_storyboarder(task)
            elif task.role == AgentRole.SLIDE_BUILDER:
                self._run_slide_builder(task)
            elif task.role == AgentRole.REVIEWER:
                self._run_reviewer(task)
            else:
                return AgentResult(task.task_id, task.role, False, error=f"Unsupported local role: {task.role}")
            missing = [rel for rel in task.expected_outputs if not (task.project_dir / rel).exists()]
            if missing:
                return AgentResult(task.task_id, task.role, False, error=f"Missing outputs: {', '.join(missing)}")
            return AgentResult(task.task_id, task.role, True)
        except Exception as exc:
            return AgentResult(task.task_id, task.role, False, error=str(exc) or exc.__class__.__name__)

    def _run_researcher(self, task: AgentTask) -> None:
        self.store.write_json(
            "agent_artifacts/research/findings.json",
            {
                "schema_version": 1,
                "findings": [
                    {
                        "id": "fact-1",
                        "kind": "summary",
                        "summary": "The uploaded paper is converted into a concise presentation narrative.",
                        "evidence": [{"source": "parsed_paper", "section": "abstract"}],
                    }
                ],
            },
        )

    def _run_storyboarder(self, task: AgentTask) -> None:
        total_slides = int(task.metadata.get("total_slides") or 1)
        self.store.write_json(
            "agent_artifacts/storyboard/deck_plan.json",
            {
                "schema_version": 1,
                "title": "Paper Summary",
                "target_slide_count": total_slides,
                "narrative_arc": "Problem -> Method -> Takeaway",
            },
        )
        self.store.write_json(
            "agent_artifacts/storyboard/slide_specs.json",
            {
                "schema_version": 1,
                "slides": [
                    {
                        "slide_id": slide_id,
                        "title": "Paper Summary" if slide_id == 1 else f"Key Point {slide_id}",
                        "purpose": "Summarize the paper in a deck-ready format.",
                        "key_message": "This MVP verifies the agent workflow and export path.",
                    }
                    for slide_id in range(1, total_slides + 1)
                ],
            },
        )

    def _run_slide_builder(self, task: AgentTask) -> None:
        slide_id = int(task.metadata.get("slide_id") or 1)
        title = str(task.metadata.get("title") or f"Slide {slide_id}")
        svg_dir = task.project_dir / "svg_output"
        notes_dir = task.project_dir / "notes"
        svg_dir.mkdir(parents=True, exist_ok=True)
        notes_dir.mkdir(parents=True, exist_ok=True)
        svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="1600" height="900" viewBox="0 0 1600 900">
  <rect width="1600" height="900" fill="#f8fafc"/>
  <rect x="90" y="90" width="1420" height="720" rx="24" fill="#ffffff" stroke="#cbd5e1" stroke-width="3"/>
  <text x="140" y="190" font-family="Arial, sans-serif" font-size="64" font-weight="700" fill="#0f172a">{_escape_xml(title)}</text>
  <text x="140" y="310" font-family="Arial, sans-serif" font-size="34" fill="#334155">Agent workflow MVP</text>
  <text x="140" y="380" font-family="Arial, sans-serif" font-size="30" fill="#475569">Researcher -> Storyboarder -> SlideBuilder -> Reviewer -> Exporter</text>
  <text x="140" y="470" font-family="Arial, sans-serif" font-size="28" fill="#64748b">This deterministic local agent validates artifacts, progress, and PPTX export.</text>
</svg>
"""
        (svg_dir / f"slide_{slide_id:03d}.svg").write_text(svg, encoding="utf-8")
        (notes_dir / f"slide_{slide_id:03d}.md").write_text(
            f"# {title}\n\nGenerated by the local Paper-PPT agent MVP.\n",
            encoding="utf-8",
        )

    def _run_reviewer(self, task: AgentTask) -> None:
        slide_id = int(task.metadata.get("slide_id") or 1)
        self.store.write_json(
            f"agent_artifacts/reviews/slide_{slide_id:03d}_round_0.json",
            {
                "schema_version": 1,
                "slide_id": slide_id,
                "passed": True,
                "issues": [],
                "summary": "MVP slide passed deterministic review.",
            },
        )


def _escape_xml(value: str) -> str:
    return (
        value.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )
```

- [ ] **Step 4: Run tests**

Run:

```powershell
python -m pytest tests/workflows/paper_ppt/test_local_runner.py -q
```

Expected: all tests pass.

- [ ] **Step 5: Commit local runner**

Run:

```powershell
git add backend/workflows/paper_ppt/local_runner.py tests/workflows/paper_ppt/test_local_runner.py
git commit -m "feat: add local paper ppt agent runner"
```

---

### Task 7: Runnable Paper-PPT MVP Orchestrator

**Files:**
- Create: `backend/workflows/paper_ppt/orchestrator.py`
- Test: `tests/workflows/paper_ppt/test_orchestrator_mvp.py`

- [ ] **Step 1: Write failing orchestrator test**

Create `tests/workflows/paper_ppt/test_orchestrator_mvp.py`:

```python
from dataclasses import dataclass
from pathlib import Path

import pytest

from backend.workflows.paper_ppt.orchestrator import run_paper_ppt_agent_mvp


@dataclass
class DummyRequest:
    job_id: str = "job-1"
    canvas_format: str = "ppt169"
    num_pages: int = 2


@pytest.mark.asyncio
async def test_mvp_orchestrator_writes_slides_and_completes(tmp_path: Path) -> None:
    events = []

    async for event in run_paper_ppt_agent_mvp(DummyRequest(), project_dir=tmp_path, export=False):
        events.append(event)

    assert events[-1].stage == "export"
    assert events[-1].status == "complete"
    assert (tmp_path / "svg_output" / "slide_001.svg").exists()
    assert (tmp_path / "svg_output" / "slide_002.svg").exists()
    assert (tmp_path / "agent_artifacts" / "reviews" / "slide_001_round_0.json").exists()
```

- [ ] **Step 2: Run test to verify it fails**

Run:

```powershell
python -m pytest tests/workflows/paper_ppt/test_orchestrator_mvp.py -q
```

Expected: import failure for `orchestrator`.

- [ ] **Step 3: Implement MVP orchestrator**

Create `backend/workflows/paper_ppt/orchestrator.py`:

```python
from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from backend.generator.project_manager import get_notes, get_svg_files, init_project
from backend.generator.svg_finalize import finalize_project
from backend.generator.svg_to_pptx import create_pptx
from backend.orchestrator.agent_pipeline import AgentProgressEvent
from backend.config import settings
from backend.runtime import aoffload
from backend.runtime.resource_gates import heavy_stage_slot
from backend.agent_runtime.prompts import PromptSection, build_prompt
from backend.agent_runtime.task import AgentRole, AgentTask
from backend.workflows.paper_ppt.artifacts import PaperPPTArtifactStore
from backend.workflows.paper_ppt.local_runner import LocalPaperPPTAgentRunner


async def run_paper_ppt_agent_mvp(
    request: Any,
    *,
    project_dir: str | Path | None = None,
    export: bool = True,
) -> AsyncIterator[AgentProgressEvent]:
    run_id = str(getattr(request, "job_id", None) or "paper-ppt-agent-mvp")
    total_slides = int(getattr(request, "num_pages", None) or 2)
    if total_slides < 1:
        total_slides = 1

    if project_dir is None:
        project_path = init_project(
            name="paper_ppt_agent_mvp",
            canvas_format=getattr(request, "canvas_format", "ppt169"),
            base_dir=settings.workspaces_dir,
        )
    else:
        project_path = Path(project_dir).resolve()
        project_path.mkdir(parents=True, exist_ok=True)
        for subdir in ("svg_output", "svg_final", "notes", "exports", "sources"):
            (project_path / subdir).mkdir(exist_ok=True)

    store = PaperPPTArtifactStore(project_path, run_id=run_id)
    store.initialize(total_slides=total_slides)
    runner = LocalPaperPPTAgentRunner(store)

    yield AgentProgressEvent("agent_prepare", "started", "Preparing Paper-PPT agent MVP.", 0.02, data={"project_dir": str(project_path)})
    yield AgentProgressEvent("agent_prepare", "complete", "Paper-PPT agent MVP workspace ready.", 0.05)

    yield AgentProgressEvent("agent_research", "started", "Running local Researcher.", 0.10)
    research_prompt = build_prompt(
        [
            PromptSection("system", "You are the Researcher for a Paper-PPT workflow.", 10),
            PromptSection("contract", "Write agent_artifacts/research/findings.json.", 30),
        ]
    )
    result = await runner.run(
        AgentTask(
            "research",
            AgentRole.RESEARCHER,
            project_path,
            research_prompt,
            ["agent_artifacts/research/findings.json"],
        )
    )
    _raise_if_failed(result.error if not result.ok else None)
    store.validate_research()
    yield AgentProgressEvent("agent_research", "complete", "Research artifacts written.", 0.22)

    yield AgentProgressEvent("agent_storyboard", "started", "Running local Storyboarder.", 0.25)
    storyboard_prompt = build_prompt(
        [
            PromptSection("system", "You are the Storyboarder for a Paper-PPT workflow.", 10),
            PromptSection("contract", "Write deck_plan.json and slide_specs.json.", 30),
        ]
    )
    result = await runner.run(
        AgentTask(
            "storyboard",
            AgentRole.STORYBOARDER,
            project_path,
            storyboard_prompt,
            [
                "agent_artifacts/storyboard/deck_plan.json",
                "agent_artifacts/storyboard/slide_specs.json",
            ],
            metadata={"total_slides": total_slides},
        )
    )
    _raise_if_failed(result.error if not result.ok else None)
    slides = store.validate_storyboard(expected_slides=total_slides)
    yield AgentProgressEvent("agent_storyboard", "complete", "Storyboard artifacts written.", 0.35)

    yield AgentProgressEvent("agent_build", "started", "Building slides with local SlideBuilder.", 0.38, data={"total_slides": total_slides})
    for slide in slides:
        slide_id = int(slide["slide_id"])
        result = await runner.run(
            AgentTask(
                f"slide-{slide_id}",
                AgentRole.SLIDE_BUILDER,
                project_path,
                f"Build slide {slide_id}.",
                [f"svg_output/slide_{slide_id:03d}.svg"],
                metadata=slide,
            )
        )
        _raise_if_failed(result.error if not result.ok else None)
        yield AgentProgressEvent(
            "agent_build",
            "progress",
            f"Built slide {slide_id}/{total_slides}.",
            0.38 + slide_id / total_slides * 0.25,
            data={"page": slide_id},
        )
    yield AgentProgressEvent("agent_build", "complete", "All MVP slides built.", 0.65)

    yield AgentProgressEvent("agent_review", "started", "Reviewing MVP slides.", 0.68)
    for slide in slides:
        slide_id = int(slide["slide_id"])
        result = await runner.run(
            AgentTask(
                f"review-{slide_id}",
                AgentRole.REVIEWER,
                project_path,
                f"Review slide {slide_id}.",
                [f"agent_artifacts/reviews/slide_{slide_id:03d}_round_0.json"],
                metadata={"slide_id": slide_id},
            )
        )
        _raise_if_failed(result.error if not result.ok else None)
    yield AgentProgressEvent("agent_review", "complete", "MVP review passed.", 0.76)

    if not export:
        yield AgentProgressEvent("export", "complete", "MVP workflow completed without PPTX export.", 1.0, data={"project_dir": str(project_path)})
        return

    yield AgentProgressEvent("postprocess", "started", "Finalizing MVP SVGs.", 0.80)
    async with heavy_stage_slot():
        stats = await aoffload(finalize_project, project_path)
    yield AgentProgressEvent("postprocess", "complete", f"Processed {stats.get('total_files', 0)} files.", 0.88)

    yield AgentProgressEvent("export", "started", "Exporting MVP deck.", 0.92)
    svg_files = get_svg_files(project_path, source="final")
    notes = get_notes(project_path, svg_files)
    output_path = project_path / "exports" / "presentation_agent_mvp.pptx"
    async with heavy_stage_slot():
        await aoffload(
            create_pptx,
            svg_files,
            output_path,
            getattr(request, "canvas_format", "ppt169"),
            notes,
        )
    yield AgentProgressEvent("export", "complete", "Paper-PPT agent MVP deck generated.", 1.0, data={"output_path": str(output_path)})


def _raise_if_failed(error: str | None) -> None:
    if error:
        raise RuntimeError(error)
```

- [ ] **Step 4: Run orchestrator test**

Run:

```powershell
python -m pytest tests/workflows/paper_ppt/test_orchestrator_mvp.py -q
```

Expected: test passes.

- [ ] **Step 5: Commit orchestrator**

Run:

```powershell
git add backend/workflows/paper_ppt/orchestrator.py tests/workflows/paper_ppt/test_orchestrator_mvp.py
git commit -m "feat: add runnable paper ppt agent mvp workflow"
```

---

### Task 8: API Dispatch For Agent MVP

**Files:**
- Modify: `backend/api/schemas.py`
- Modify: `backend/orchestrator/pipeline.py`
- Modify: `backend/api/endpoints/generate.py`

- [ ] **Step 1: Add workflow config field**

Modify `backend/api/schemas.py` in `AgentGenerationConfig`:

```python
class AgentGenerationConfig(BaseModel):
    """Configuration for the independent Claude Code / Codex generation path."""

    runtime: Literal["claude_code", "codex", "local"] = "claude_code"
    workflow: Literal["legacy_agent", "paper_ppt_mvp"] = "legacy_agent"
    model: str | None = None
    reasoning_effort: Literal["low", "medium", "high", "xhigh"] | None = None
    max_turns: int | None = Field(default=None, ge=1)
    load_project_settings: bool = True
    allow_external_research: bool = False
    allow_deep_research: bool = False
    enable_visual_qa: bool = True
    reply_language: Literal["zh", "en"] = "zh"
```

- [ ] **Step 2: Dispatch workflow in pipeline**

Modify the agent branch in `backend/orchestrator/pipeline.py`:

```python
    if getattr(request, "generation_backend", "provider") == "agent":
        agent_config = getattr(request, "agent_config", None) or {}
        if agent_config.get("workflow") == "paper_ppt_mvp":
            from backend.workflows.paper_ppt.orchestrator import run_paper_ppt_agent_mvp

            async for event in run_paper_ppt_agent_mvp(request):
                yield ProgressEvent(
                    event.stage,
                    event.status,
                    event.message,
                    event.progress,
                    event.data,
                )
            return

        from .agent_pipeline import run_agent_pipeline

        async for event in run_agent_pipeline(request):
            yield ProgressEvent(
                event.stage,
                event.status,
                event.message,
                event.progress,
                event.data,
            )
        return
```

- [ ] **Step 3: Skip external runtime validation for local MVP**

Modify `backend/api/endpoints/generate.py` inside `generate_presentation`:

```python
    if generation_backend == "agent":
        agent_workflow = (
            request.options.agent_config.workflow
            if request.options.agent_config
            else "legacy_agent"
        )
        runtime = (
            request.options.agent_config.runtime
            if request.options.agent_config
            else "claude_code"
        )
        if agent_workflow == "paper_ppt_mvp":
            runtime_status = {"available": True}
            agent_defaults = {"model": "local-agent-mvp"}
        else:
            from backend.orchestrator.agent_pipeline import agent_runtime_defaults, agent_runtime_status

            runtime_status = await agent_runtime_status(runtime)
            if not runtime_status.get("available"):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=runtime_status.get("message") or f"Agent runtime '{runtime}' is not ready.",
                )
            agent_defaults = agent_runtime_defaults(runtime)
    else:
        agent_defaults = {}
```

- [ ] **Step 4: Run focused tests**

Run:

```powershell
python -m pytest tests/agent_runtime tests/workflows/paper_ppt -q
```

Expected: all new tests pass.

- [ ] **Step 5: Commit API dispatch**

Run:

```powershell
git add backend/api/schemas.py backend/orchestrator/pipeline.py backend/api/endpoints/generate.py
git commit -m "feat: route local agent mvp workflow"
```

---

### Task 9: Verification

**Files:**
- No new files.

- [ ] **Step 1: Run MVP tests**

Run:

```powershell
python -m pytest tests/agent_runtime tests/workflows/paper_ppt -q
```

Expected: all tests pass.

- [ ] **Step 2: Run relevant existing tests**

Run:

```powershell
python -m pytest tests/session -q
```

Expected: session progress tests pass.

- [ ] **Step 3: Run smoke import**

Run:

```powershell
python -c "from backend.workflows.paper_ppt.orchestrator import run_paper_ppt_agent_mvp; print(run_paper_ppt_agent_mvp)"
```

Expected: prints a function object without import errors.

- [ ] **Step 4: Commit verification notes if any docs changed**

If no files changed, do not commit.

Run:

```powershell
git status --short
```

Expected: no uncommitted changes except intentionally ignored runtime files.

---

## Post-MVP Next Steps

After this MVP works:

1. Add a `ClaudeCodeRoleRunner` or `CodexRoleRunner` behind the same `AgentTask -> AgentResult` contract.
2. Replace deterministic local role bodies one role at a time.
3. Add frontend affordance for `paper_ppt_mvp` only if the API run path is stable.
4. Add reviewer failure -> reviser -> reviewer loop.
5. Add real memory snapshots only when role runners need them.

## Self-Review

Spec coverage:

- Clean rebuild from `origin/main`: Task 1.
- Lightweight handoff: Task 1.
- Agent task/result/events: Task 2.
- Prompt layering: Task 3.
- Tool/permission boundary: Task 4.
- Artifact contract: Task 5.
- Runnable local role system: Tasks 6-8.
- Export path: Task 7.
- Tests and verification: Tasks 2-9.

Intentional gaps:

- Real Claude/Codex runner adapter is post-MVP.
- Full frontend UI is post-MVP.
- Free-form delegation is post-MVP.
- Persistent agent memory snapshot is post-MVP.
