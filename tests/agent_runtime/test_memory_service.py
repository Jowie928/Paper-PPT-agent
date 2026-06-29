from pathlib import Path

from backend.agent_runtime.memory_context import MemoryContextBuilder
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

    assert isinstance(item, MemoryItem)
    assert loaded is not None
    assert loaded.kind == "preference"
    assert loaded.scope == "user"
    assert loaded.text == "User prefers concise academic summaries."
    assert loaded.metadata["source"] == "manual"
    assert loaded.user_id == "local-user"


def test_memory_service_searches_with_filters(tmp_path: Path) -> None:
    service = SQLiteMemoryService(tmp_path)
    service.add(
        kind="procedure",
        text="Reviewer must check citation grounding.",
        scope="agent",
        agent_id="review",
    )
    service.add(
        kind="preference",
        text="User likes concise summaries.",
        scope="user",
        user_id="local-user",
    )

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
    item = service.add(
        kind="failure",
        text="Slide SVG overflowed text.",
        scope="agent",
        agent_id="slide",
    )

    updated = service.update(
        item.id,
        text="Slide SVG overflowed title text.",
        relation="supersede",
    )
    service.delete(item.id)
    history = service.history(item.id)

    assert updated is not None
    assert updated.text == "Slide SVG overflowed title text."
    assert [entry["action"] for entry in history] == ["add", "update", "delete"]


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


def test_memory_search_prefers_concise_relevant_memory_over_noisy_memory(
    tmp_path: Path,
) -> None:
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

    hits = service.search(
        MemoryQuery(text="use academic summaries", kinds=("preference",), scope="user")
    )

    assert hits[0].item.id == reinforced.id
    assert hits[0].item.reinforcement == 2


def test_memory_context_builder_groups_and_bounds_hits(tmp_path: Path) -> None:
    service = SQLiteMemoryService(tmp_path)
    service.add(
        kind="procedure",
        text="Reviewer must verify citations against paper evidence.",
        scope="agent",
        agent_id="review",
    )
    service.add(
        kind="preference",
        text="User prefers concise Chinese explanations.",
        scope="user",
        user_id="local-user",
    )

    hits = service.search(MemoryQuery(text="review citations concise explanations", limit=10))
    block = MemoryContextBuilder(max_chars=260).build(hits)

    assert "## Memory Context" in block
    assert "procedure" in block
    assert "preference" in block
    assert len(block) <= 260


def test_memory_context_builder_orders_kinds_and_includes_source_refs(tmp_path: Path) -> None:
    service = SQLiteMemoryService(tmp_path)
    service.add(
        kind="artifact",
        text="Completed paper summary workflow.",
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
