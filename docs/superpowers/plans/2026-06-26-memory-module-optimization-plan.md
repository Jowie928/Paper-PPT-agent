# Memory Module Optimization Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Upgrade the current lightweight JSON memory into a small but explainable academic-agent memory module, using mem0 as the lifecycle/API reference and Akashic as the typed-memory/injection reference.

**Architecture:** Keep the existing `FileMemoryStore` for simple run/project/user snapshots, and add a typed `MemoryService` beside it for searchable memory items. V1 uses local SQLite plus deterministic keyword/BM25-style retrieval; embeddings, reranking, and LLM memory extraction stay as later extensions behind the same API.

**Tech Stack:** Python, dataclasses, sqlite3, pytest, existing `backend.agent_runtime` boundaries.

---

## Decision Summary

The memory module should not copy mem0 or Akashic directly.

Use mem0 for:

- memory lifecycle shape: `add`, `search`, `get`, `get_all`, `update`, `delete`, `history`
- metadata and filter model
- entity dimensions: `user_id`, `agent_id`, `run_id`
- explicit history for memory changes

Use Akashic for:

- memory kinds: `profile`, `preference`, `procedure`, `event`
- project-specific additions: `artifact`, `failure`, `review`
- `source_ref` for tracing where a memory came from
- `reinforcement` for repeated useful memories
- `supersede` as the update relation, but only as history metadata in V1
- memory context injection with strict size limits

Do not implement in V1:

- vector stores
- graph memory
- LLM-based automatic extraction
- reranker
- telemetry
- dashboard
- proactive/background optimizer
- multi-database provider configuration

## Target Mental Model

There are two different memory categories in this project:

1. **Agent runtime memory**
   - Stores agent preferences, procedures, failures, review lessons, artifact summaries, and workflow facts.
   - Lives in `backend.agent_runtime.memory`.
   - This is the module optimized in this plan.

2. **Paper/domain working memory**
   - Stores parsed paper evidence cards, sections, figures, and slide-specific retrieval context.
   - Already exists mainly in `backend.orchestrator.provider_memory`.
   - Do not merge it into agent runtime memory in V1.

## V1 Scope

V1 should produce a memory module that is useful and interview-ready:

- Typed memory records can be added, searched, updated, deleted, and inspected by history.
- Search supports filters for scope/kind/role/workflow/run.
- Runners can write lightweight memories after each workflow.
- Prompts can inject a bounded memory context block.
- Existing workflows still run without requiring memory records.

V1 should stay local and deterministic:

- SQLite file under `agent_artifacts/memory/memory.db`
- no network calls
- no embedding provider
- no LLM extraction
- tests use real storage, not mocks

## File Structure

- Modify: `backend/agent_runtime/memory.py`
  - Keep `FileMemoryStore`.
  - Add typed memory dataclasses and `SQLiteMemoryService`.
  - Add compatibility aliases where useful.

- Create: `backend/agent_runtime/memory_context.py`
  - Builds prompt-safe memory context blocks from search results.
  - Enforces per-kind and total character budgets.

- Modify: `backend/academic/runner.py`
  - Writes workflow summary/failure/review memories through the new service.
  - Reads memory context before role prompts.

- Modify: `backend/workflows/paper_ppt/orchestrator.py`
  - Writes minimal workflow memories after major stages.
  - Does not inject memory into every slide prompt until context sizing is proven.

- Modify: `backend/agent_runtime/__init__.py`
  - Export new memory classes.

- Test: `tests/agent_runtime/test_memory_service.py`
  - Covers add/search/update/delete/history/filter/context behavior.

- Test: `tests/academic/test_academic_memory_integration.py`
  - Covers academic workflow memory writing and bounded context injection.

- Test: `tests/workflows/paper_ppt/test_orchestrator_mvp.py`
  - Extend existing memory assertion only if Paper-PPT writes new memory items.

- Docs: `docs/AGENT_REFERENCE_MAPPING.md`
  - Update Memory row after implementation.

- Docs: `docs/HANDOFF.md`
  - Update next step and verification after implementation.

---

### Task 1: Memory Contracts and SQLite Store

**Files:**
- Modify: `backend/agent_runtime/memory.py`
- Modify: `backend/agent_runtime/__init__.py`
- Test: `tests/agent_runtime/test_memory_service.py`

- [ ] **Step 1: Write failing tests for the memory lifecycle**

Create `tests/agent_runtime/test_memory_service.py` with tests that expect this behavior:

```python
from pathlib import Path

from backend.agent_runtime.memory import MemoryItem, MemoryQuery, SQLiteMemoryService


def test_memory_service_adds_and_gets_item(tmp_path: Path) -> None:
    service = SQLiteMemoryService(tmp_path)

    item = service.add(
        kind="preference",
        text="User prefers concise academic summaries.",
        scope="user",
        metadata={"source": "manual"},
        user_id="local-user",
    )

    loaded = service.get(item.id)

    assert loaded is not None
    assert loaded.kind == "preference"
    assert loaded.scope == "user"
    assert loaded.text == "User prefers concise academic summaries."
    assert loaded.metadata["source"] == "manual"
    assert loaded.user_id == "local-user"


def test_memory_service_searches_with_filters(tmp_path: Path) -> None:
    service = SQLiteMemoryService(tmp_path)
    service.add(kind="procedure", text="Reviewer must check citation grounding.", scope="agent", agent_id="review")
    service.add(kind="preference", text="User likes concise summaries.", scope="user", user_id="local-user")

    hits = service.search(
        MemoryQuery(
            text="citation review grounding",
            kinds=("procedure",),
            agent_id="review",
            limit=3,
        )
    )

    assert [hit.item.kind for hit in hits] == ["procedure"]
    assert hits[0].score > 0


def test_memory_service_records_update_and_delete_history(tmp_path: Path) -> None:
    service = SQLiteMemoryService(tmp_path)
    item = service.add(kind="failure", text="Slide SVG overflowed text.", scope="agent", agent_id="slide")

    updated = service.update(item.id, text="Slide SVG overflowed title text.", relation="supersede")
    service.delete(item.id)
    history = service.history(item.id)

    assert updated is not None
    assert updated.text == "Slide SVG overflowed title text."
    assert [entry["action"] for entry in history] == ["add", "update", "delete"]
```

- [ ] **Step 2: Run tests and verify red**

Run:

```powershell
python -m pytest tests/agent_runtime/test_memory_service.py -q --basetemp=.pytest_tmp
```

Expected: fails because `SQLiteMemoryService`, `MemoryItem`, and `MemoryQuery` do not exist.

- [ ] **Step 3: Implement minimal contracts**

Add to `backend/agent_runtime/memory.py`:

```python
@dataclass(frozen=True)
class MemoryItem:
    id: str
    kind: str
    text: str
    scope: str
    metadata: dict[str, Any]
    user_id: str = ""
    agent_id: str = ""
    run_id: str = ""
    workflow_id: str = ""
    source_ref: str = ""
    reinforcement: int = 1
    created_at: str = ""
    updated_at: str = ""


@dataclass(frozen=True)
class MemoryQuery:
    text: str
    kinds: tuple[str, ...] = ()
    scope: str = ""
    user_id: str = ""
    agent_id: str = ""
    run_id: str = ""
    workflow_id: str = ""
    limit: int = 8


@dataclass(frozen=True)
class MemoryHit:
    item: MemoryItem
    score: float
```

Then implement `SQLiteMemoryService` with:

- `add`
- `get`
- `get_all`
- `search`
- `update`
- `delete`
- `history`

Use a single local DB:

```text
agent_artifacts/memory/memory.db
```

Use deterministic keyword scoring in V1:

- tokenize query and memory text
- score by token overlap
- add a small reinforcement boost
- sort by score desc, then `updated_at` desc

- [ ] **Step 4: Export new classes**

Update `backend/agent_runtime/__init__.py` to export:

- `MemoryItem`
- `MemoryQuery`
- `MemoryHit`
- `SQLiteMemoryService`

- [ ] **Step 5: Run lifecycle tests**

Run:

```powershell
python -m pytest tests/agent_runtime/test_memory_service.py -q --basetemp=.pytest_tmp
```

Expected: all tests pass.

---

### Task 2: Memory Context Builder

**Files:**
- Create: `backend/agent_runtime/memory_context.py`
- Test: `tests/agent_runtime/test_memory_service.py`

- [ ] **Step 1: Write failing tests for bounded prompt injection**

Append tests:

```python
from backend.agent_runtime.memory_context import MemoryContextBuilder


def test_memory_context_builder_groups_and_bounds_hits(tmp_path: Path) -> None:
    service = SQLiteMemoryService(tmp_path)
    service.add(kind="procedure", text="Reviewer must verify citations against paper evidence.", scope="agent", agent_id="review")
    service.add(kind="preference", text="User prefers concise Chinese explanations.", scope="user", user_id="local-user")

    hits = service.search(MemoryQuery(text="review citations concise explanations", limit=10))
    block = MemoryContextBuilder(max_chars=260).build(hits)

    assert "## Memory Context" in block
    assert "procedure" in block
    assert "preference" in block
    assert len(block) <= 260
```

- [ ] **Step 2: Run tests and verify red**

Run:

```powershell
python -m pytest tests/agent_runtime/test_memory_service.py -q --basetemp=.pytest_tmp
```

Expected: fails because `MemoryContextBuilder` does not exist.

- [ ] **Step 3: Implement context builder**

Create `backend/agent_runtime/memory_context.py`:

```python
class MemoryContextBuilder:
    def __init__(self, *, max_chars: int = 1200, per_kind_limit: int = 3) -> None:
        self.max_chars = max(200, max_chars)
        self.per_kind_limit = max(1, per_kind_limit)

    def build(self, hits: list[MemoryHit] | tuple[MemoryHit, ...]) -> str:
        ...
```

Rules:

- return empty string when no hits
- group by `kind`
- include at most `per_kind_limit` items per kind
- truncate long lines
- never exceed `max_chars`
- produce a block shaped like:

```text
## Memory Context

### procedure
- Reviewer must verify citations against paper evidence.

### preference
- User prefers concise Chinese explanations.
```

- [ ] **Step 4: Run context tests**

Run:

```powershell
python -m pytest tests/agent_runtime/test_memory_service.py -q --basetemp=.pytest_tmp
```

Expected: all tests pass.

---

### Task 3: Academic Runner Memory Integration

**Files:**
- Modify: `backend/academic/runner.py`
- Test: `tests/academic/test_academic_memory_integration.py`

- [ ] **Step 1: Write failing integration tests**

Create `tests/academic/test_academic_memory_integration.py`:

```python
from pathlib import Path
from types import SimpleNamespace

import pytest

from backend.academic.runner import FakeAcademicRoleRunner, run_academic_workflow
from backend.agent_runtime.memory import MemoryQuery, SQLiteMemoryService


def _request(workflow_id: str) -> SimpleNamespace:
    return SimpleNamespace(
        job_id=f"job-{workflow_id}",
        instruction="Summarize this paper concisely.",
        agent_config={"workflow": workflow_id},
        file_path=None,
        source_type=None,
        provider="openai",
        model="fake",
        api_key="",
        base_url=None,
    )


@pytest.mark.asyncio
async def test_academic_runner_writes_workflow_memory_items(tmp_path: Path) -> None:
    request = _request("paper_summary")

    events = [
        event
        async for event in run_academic_workflow(
            request,
            project_dir=tmp_path,
            runner=FakeAcademicRoleRunner(),
        )
    ]

    service = SQLiteMemoryService(tmp_path)
    hits = service.search(MemoryQuery(text="paper summary workflow completed", workflow_id="paper_summary"))

    assert events[-1].status == "complete"
    assert any(hit.item.kind == "artifact" for hit in hits)
    assert any(hit.item.workflow_id == "paper_summary" for hit in hits)
```

- [ ] **Step 2: Run test and verify red**

Run:

```powershell
python -m pytest tests/academic/test_academic_memory_integration.py -q --basetemp=.pytest_tmp
```

Expected: fails because academic runner does not write item memories.

- [ ] **Step 3: Write minimal workflow memories**

In `backend/academic/runner.py`:

- create `SQLiteMemoryService(project_path)`
- after final output is written, add an `artifact` memory:

```text
Completed paper_summary workflow and wrote agent_artifacts/outputs/paper_summary.md
```

Metadata should include:

- `workflow_id`
- `output_path`
- `agent_team`

- [ ] **Step 4: Add optional context injection**

Before building each role prompt:

- query memory with user instruction and workflow id
- build memory context with `MemoryContextBuilder`
- add it as a prompt section named `memory_context`

If no memory exists, inject nothing.

- [ ] **Step 5: Run academic integration tests**

Run:

```powershell
python -m pytest tests/academic/test_academic_memory_integration.py tests/academic/test_academic_runner.py -q --basetemp=.pytest_tmp
```

Expected: all tests pass.

---

### Task 4: Paper-PPT Minimal Memory Writes

**Files:**
- Modify: `backend/workflows/paper_ppt/orchestrator.py`
- Test: `tests/workflows/paper_ppt/test_orchestrator_mvp.py`

- [ ] **Step 1: Extend existing test**

Extend `test_mvp_orchestrator_records_runtime_memory_and_handoff` to assert:

```python
from backend.agent_runtime.memory import MemoryQuery, SQLiteMemoryService

service = SQLiteMemoryService(tmp_path)
hits = service.search(MemoryQuery(text="paper to ppt workflow completed", workflow_id="paper_to_ppt"))

assert any(hit.item.kind == "artifact" for hit in hits)
```

- [ ] **Step 2: Run test and verify red**

Run:

```powershell
python -m pytest tests/workflows/paper_ppt/test_orchestrator_mvp.py::test_mvp_orchestrator_records_runtime_memory_and_handoff -q --basetemp=.pytest_tmp
```

Expected: fails because Paper-PPT orchestrator does not write SQLite memory items.

- [ ] **Step 3: Write minimal stage memories**

In `run_paper_ppt_agent_mvp`:

- initialize `SQLiteMemoryService(project_path)`
- after export, write one `artifact` memory with output path
- when a role fails, later revisions can write `failure`; do not add failure write in V1 unless there is already a structured failure branch

- [ ] **Step 4: Run Paper-PPT tests**

Run:

```powershell
python -m pytest tests/workflows/paper_ppt/test_orchestrator_mvp.py -q --basetemp=.pytest_tmp
```

Expected: all tests pass.

---

### Task 5: Docs and Verification

**Files:**
- Modify: `docs/AGENT_REFERENCE_MAPPING.md`
- Modify: `docs/HANDOFF.md`

- [ ] **Step 1: Update reference mapping**

Update Memory row to:

```text
Memory | mem0 + Akashic + Claude Code | FileMemoryStore + SQLiteMemoryService + MemoryContextBuilder | Runtime memory is typed/searchable and separate from paper/domain working memory | Add embeddings/LLM extraction only after deterministic V1 is stable
```

- [ ] **Step 2: Update handoff**

Update `docs/HANDOFF.md` with:

- new memory module shape
- verification commands
- next recommended module after memory

- [ ] **Step 3: Run focused verification**

Run:

```powershell
python -m pytest tests/agent_runtime tests/academic tests/workflows/paper_ppt tests/api/test_agent_mvp_dispatch.py -q --basetemp=.pytest_tmp
```

Expected: all tests pass.

- [ ] **Step 4: Run smoke checks**

Run:

```powershell
python scripts/run_paper_ppt_agent_smoke.py --fake --num-pages 1 --project-dir .pytest_tmp\paper-ppt-memory-smoke
```

Run a fake academic workflow smoke:

```powershell
python -c 'import asyncio; from pathlib import Path; from types import SimpleNamespace; from backend.academic.runner import FakeAcademicRoleRunner, run_academic_workflow; src="async def main():\n    req = SimpleNamespace(job_id=\"academic-memory-smoke\", instruction=\"Summarize this paper concisely.\", agent_config=dict(workflow=\"paper_summary\"), file_path=None, source_type=None, provider=\"openai\", model=\"fake\", api_key=\"\", base_url=None)\n    last = None\n    async for event in run_academic_workflow(req, project_dir=Path(r\".pytest_tmp\\academic-memory-smoke\"), runner=FakeAcademicRoleRunner()):\n        last = event\n    print(last.data[\"output_path\"])\n"; ns=globals(); exec(src, ns); asyncio.run(ns["main"]())'
```

Expected:

- Paper-PPT smoke exports a PPTX.
- Academic smoke exports `paper_summary.md`.
- Both workspaces contain `agent_artifacts/memory/memory.db`.

- [ ] **Step 5: Commit**

Run:

```powershell
git add backend/agent_runtime/memory.py backend/agent_runtime/memory_context.py backend/agent_runtime/__init__.py backend/academic/runner.py backend/workflows/paper_ppt/orchestrator.py docs/AGENT_REFERENCE_MAPPING.md docs/HANDOFF.md
git add -f tests/agent_runtime/test_memory_service.py tests/academic/test_academic_memory_integration.py
git commit -m "feat: add typed memory service"
```

## Later Extensions

After V1 is stable, evaluate these in separate passes:

1. Embedding adapter
   - Add provider interface only.
   - Do not bind to OpenAI/Chroma/Qdrant directly in the runtime API.

2. LLM memory extraction
   - Extract only from completed workflow summaries or explicit user feedback.
   - Use Akashic-style high threshold for long-term memories.

3. Supersede and dedupe
   - Add conflict detection for procedure/preference memories.
   - Track replacement history.

4. Agent-specific memory
   - Store reviewer rules, slide builder failures, and planner heuristics.
   - Inject only into matching role prompts.

5. Memory dashboard/API
   - Only after memory has enough real records to inspect.

## Interview Explanation

The concise explanation should be:

```text
The memory module uses mem0 as the lifecycle reference: add/search/update/delete/history with metadata filters.
It uses Akashic as the semantic reference: typed memories like profile, preference, procedure, event, artifact, and failure.
For this project, I intentionally kept V1 local and deterministic with SQLite and bounded prompt injection.
This gives the architecture real extensibility without importing a full vector-memory platform before the agent needs it.
```
