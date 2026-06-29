# Memory V2 Light Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Improve memory write quality, deterministic search ranking, and prompt injection readability without adding embeddings or a memory platform.

**Architecture:** Keep `SQLiteMemoryService` and `MemoryContextBuilder` as the only runtime memory changes. Duplicate writes reinforce existing rows, search scoring remains local keyword-based, and prompt injection gains stable kind priority plus short source references.

**Tech Stack:** Python dataclasses, sqlite3, existing memory tests, pytest.

---

## File Structure

- Modify: `backend/agent_runtime/memory.py`
  - Add duplicate detection inside `SQLiteMemoryService.add()`.
  - Record `reinforce` history events.
  - Adjust deterministic `_score()` to include coverage, density, and reinforcement.
- Modify: `backend/agent_runtime/memory_context.py`
  - Add stable kind priority.
  - Include short source references when present.
- Modify: `tests/agent_runtime/test_memory_service.py`
  - Add tests for reinforcement, ranking, and context source refs.

---

### Task 1: Store Dedupe and Search Scoring

**Files:**
- Modify: `tests/agent_runtime/test_memory_service.py`
- Modify: `backend/agent_runtime/memory.py`

- [ ] **Step 1: Write failing dedupe and ranking tests**

Append these tests to `tests/agent_runtime/test_memory_service.py`:

```python
def test_memory_service_reinforces_duplicate_memories(tmp_path: Path) -> None:
    service = SQLiteMemoryService(tmp_path)

    first = service.add(
        kind="procedure",
        text="Reviewer must check citation grounding.",
        scope="agent",
        agent_id="reviewer",
        source_ref="agent_artifacts/reviews/paper_summary.md",
    )
    second = service.add(
        kind="procedure",
        text="Reviewer must check citation grounding.",
        scope="agent",
        agent_id="reviewer",
        source_ref="agent_artifacts/reviews/paper_summary.md",
    )
    all_items = service.get_all(MemoryQuery(text="", kinds=("procedure",), agent_id="reviewer"))
    history = service.history(first.id)

    assert second.id == first.id
    assert second.reinforcement == 2
    assert len(all_items) == 1
    assert [entry["action"] for entry in history] == ["add", "reinforce"]


def test_memory_search_prefers_concise_relevant_memory_over_noisy_memory(tmp_path: Path) -> None:
    service = SQLiteMemoryService(tmp_path)
    concise = service.add(
        kind="procedure",
        text="Citation grounding requires checking paper evidence.",
        scope="agent",
        agent_id="reviewer",
    )
    service.add(
        kind="procedure",
        text=(
            "Citation grounding requires checking paper evidence, but this memory also "
            "mentions layout colors animation deployment unrelated dashboards and many extra terms."
        ),
        scope="agent",
        agent_id="reviewer",
    )

    hits = service.search(
        MemoryQuery(
            text="citation grounding paper evidence",
            kinds=("procedure",),
            agent_id="reviewer",
            limit=2,
        )
    )

    assert hits[0].item.id == concise.id


def test_memory_search_uses_reinforcement_as_small_tiebreaker(tmp_path: Path) -> None:
    service = SQLiteMemoryService(tmp_path)
    service.add(kind="preference", text="Use concise academic summaries.", scope="user")
    reinforced = service.add(kind="preference", text="Use grounded academic summaries.", scope="user")
    service.add(kind="preference", text="Use grounded academic summaries.", scope="user")

    hits = service.search(MemoryQuery(text="use academic summaries", kinds=("preference",), scope="user"))

    assert hits[0].item.id == reinforced.id
    assert hits[0].item.reinforcement == 2
```

- [ ] **Step 2: Run failing tests**

Run:

```powershell
python -m pytest tests\agent_runtime\test_memory_service.py::test_memory_service_reinforces_duplicate_memories tests\agent_runtime\test_memory_service.py::test_memory_search_prefers_concise_relevant_memory_over_noisy_memory tests\agent_runtime\test_memory_service.py::test_memory_search_uses_reinforcement_as_small_tiebreaker -q --basetemp=.pytest_tmp
```

Expected: at least the duplicate and concise-ranking tests fail.

- [ ] **Step 3: Implement duplicate reinforcement**

In `backend/agent_runtime/memory.py`, update `SQLiteMemoryService.add()` so it:

- builds a candidate `MemoryItem`
- finds an active duplicate with the same `kind`, `scope`, `user_id`, `agent_id`, `run_id`, `workflow_id`, `source_ref`, and normalized `text`
- updates the existing row's reinforcement and metadata instead of inserting
- records history action `reinforce`
- returns the reinforced `MemoryItem`

- [ ] **Step 4: Implement improved scoring**

Update `_score(query_tokens, item)`:

```python
coverage = len(overlap) / len(query_tokens)
density = len(overlap) / len(item_tokens)
reinforcement_boost = min(item.reinforcement, 20) * 0.01
return coverage + density * 0.25 + reinforcement_boost
```

Keep the no-query behavior as a small reinforcement-based score.

- [ ] **Step 5: Run memory tests**

Run:

```powershell
python -m pytest tests\agent_runtime\test_memory_service.py -q --basetemp=.pytest_tmp
```

Expected: all memory service tests pass.

- [ ] **Step 6: Commit store slice**

Run:

```powershell
git add backend\agent_runtime\memory.py
git add -f tests\agent_runtime\test_memory_service.py
git commit -m "feat: reinforce duplicate memories"
```

---

### Task 2: Memory Context Injection

**Files:**
- Modify: `tests/agent_runtime/test_memory_service.py`
- Modify: `backend/agent_runtime/memory_context.py`

- [ ] **Step 1: Write failing context test**

Append this test to `tests/agent_runtime/test_memory_service.py`:

```python
def test_memory_context_builder_orders_kinds_and_includes_source_refs(tmp_path: Path) -> None:
    service = SQLiteMemoryService(tmp_path)
    service.add(
        kind="artifact",
        text="Completed paper_summary workflow.",
        scope="project",
        workflow_id="paper_summary",
        source_ref="agent_artifacts/outputs/paper_summary.md",
    )
    service.add(
        kind="procedure",
        text="Reviewer must verify citations against paper evidence.",
        scope="agent",
        agent_id="reviewer",
        source_ref="agent_artifacts/reviews/paper_summary.md",
    )

    hits = service.search(MemoryQuery(text="paper summary citations evidence", limit=10))
    block = MemoryContextBuilder(max_chars=600).build(hits)

    assert block.index("### procedure") < block.index("### artifact")
    assert "source: agent_artifacts/reviews/paper_summary.md" in block
```

- [ ] **Step 2: Run failing context test**

Run:

```powershell
python -m pytest tests\agent_runtime\test_memory_service.py::test_memory_context_builder_orders_kinds_and_includes_source_refs -q --basetemp=.pytest_tmp
```

Expected: fail because source refs are not included and kind order is alphabetical.

- [ ] **Step 3: Implement context ordering and source refs**

In `backend/agent_runtime/memory_context.py`:

- add kind priority:

```python
_KIND_PRIORITY = {
    "procedure": 0,
    "preference": 1,
    "failure": 2,
    "review": 3,
    "artifact": 4,
    "event": 5,
    "profile": 6,
}
```

- sort grouped kinds by priority then name
- append ` (source: <source_ref>)` when `hit.item.source_ref` is present
- keep line and block truncation

- [ ] **Step 4: Run memory tests**

Run:

```powershell
python -m pytest tests\agent_runtime\test_memory_service.py -q --basetemp=.pytest_tmp
```

Expected: all memory service tests pass.

- [ ] **Step 5: Commit context slice**

Run:

```powershell
git add backend\agent_runtime\memory_context.py
git add -f tests\agent_runtime\test_memory_service.py
git commit -m "feat: clarify memory context injection"
```

---

### Task 3: Regression

**Files:**
- No code changes expected.

- [ ] **Step 1: Run focused regression**

Run:

```powershell
python -m pytest tests\agent_runtime tests\academic tests\workflows\paper_ppt tests\api\test_agent_mvp_dispatch.py -q --basetemp=.pytest_tmp
```

Expected: all tests pass.

- [ ] **Step 2: Run academic demo CLI**

Run:

```powershell
python scripts\run_academic_agent_demo.py --workflow paper_summary --project-dir .pytest_tmp\memory-v2-academic-demo
```

Expected: command exits `0` and prints `eval_errors=0`. If Windows ACL blocks `.pytest_tmp`, rerun the same command with elevated permissions.

## Self-Review

- Spec coverage: duplicate reinforcement, deterministic scoring, and prompt injection source refs are covered.
- Scope check: no embeddings, vector DB, LLM extraction, dashboard, or API layer changes.
- Type consistency: planned changes use existing `SQLiteMemoryService`, `MemoryQuery`, `MemoryContextBuilder`, and `MemoryItem` fields.
