from pathlib import Path

from backend.agent_runtime.handoff import HandoffSnapshot, HandoffWriter
from backend.agent_runtime.memory import FileMemoryStore
from backend.agent_runtime.task import AgentRole
from backend.agent_runtime.tool_provider import LocalToolProvider


def test_file_memory_store_writes_and_reads_scopes(tmp_path: Path) -> None:
    store = FileMemoryStore(tmp_path)

    store.write("run", {"workflow": "paper_to_ppt"})
    store.write("project", {"paper_title": "Demo"})
    store.write("user", {"style": "concise"})

    assert store.read("run") == {"workflow": "paper_to_ppt"}
    assert store.read("project") == {"paper_title": "Demo"}
    assert store.read("user") == {"style": "concise"}
    assert (tmp_path / "agent_artifacts" / "memory" / "run.json").exists()


def test_file_memory_store_merges_scope_payloads(tmp_path: Path) -> None:
    store = FileMemoryStore(tmp_path)

    store.write("run", {"workflow": "paper_to_ppt"})
    store.merge("run", {"status": "complete"})

    assert store.read("run") == {"workflow": "paper_to_ppt", "status": "complete"}


def test_local_tool_provider_exposes_role_tools() -> None:
    provider = LocalToolProvider()

    tools = provider.tools_for_role(AgentRole.SLIDE_BUILDER)

    assert "write_slide_svg" in tuple(tool.name for tool in tools)
    assert all(tool.provider == "local" for tool in tools)


def test_handoff_writer_writes_snapshot(tmp_path: Path) -> None:
    writer = HandoffWriter(tmp_path)
    snapshot = HandoffSnapshot(
        workflow_id="paper_to_ppt",
        workflow_name="Paper to PPT",
        agent_team=("research", "planning", "slide", "review", "export"),
        completed_steps=("research", "planning"),
        artifact_paths=("agent_artifacts/research/findings.json",),
        next_step="Build slide SVGs.",
        future_work=("Add role-level resume for failed agent steps.",),
    )

    path = writer.write(snapshot)
    text = path.read_text(encoding="utf-8")

    assert path == tmp_path / "agent_artifacts" / "HANDOFF.md"
    assert "paper_to_ppt" in text
    assert "research, planning, slide, review, export" in text
    assert "Build slide SVGs." in text
    assert "## Future Work" in text
    assert "- Add role-level resume for failed agent steps." in text
