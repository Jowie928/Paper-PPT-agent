from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class HandoffSnapshot:
    workflow_id: str
    workflow_name: str
    agent_team: tuple[str, ...] | list[str] = field(default_factory=tuple)
    completed_steps: tuple[str, ...] | list[str] = field(default_factory=tuple)
    artifact_paths: tuple[str, ...] | list[str] = field(default_factory=tuple)
    next_step: str = ""
    future_work: tuple[str, ...] | list[str] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        object.__setattr__(self, "agent_team", tuple(self.agent_team))
        object.__setattr__(self, "completed_steps", tuple(self.completed_steps))
        object.__setattr__(self, "artifact_paths", tuple(self.artifact_paths))
        object.__setattr__(self, "future_work", tuple(self.future_work))


class HandoffWriter:
    def __init__(self, project_dir: str | Path) -> None:
        self.project_dir = Path(project_dir).resolve()

    def write(self, snapshot: HandoffSnapshot) -> Path:
        path = self.project_dir / "agent_artifacts" / "HANDOFF.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(_render_snapshot(snapshot), encoding="utf-8")
        return path


def _render_snapshot(snapshot: HandoffSnapshot) -> str:
    lines = [
        "# Agent Handoff",
        "",
        "## Workflow",
        "",
        f"- ID: {snapshot.workflow_id}",
        f"- Name: {snapshot.workflow_name}",
        f"- Agent team: {', '.join(snapshot.agent_team)}",
        "",
        "## Completed Steps",
        "",
    ]
    if snapshot.completed_steps:
        lines.extend(f"- {step}" for step in snapshot.completed_steps)
    else:
        lines.append("- None")
    lines.extend(["", "## Artifacts", ""])
    if snapshot.artifact_paths:
        lines.extend(f"- {path}" for path in snapshot.artifact_paths)
    else:
        lines.append("- None")
    lines.extend(["", "## Next Step", "", snapshot.next_step or "Continue the selected workflow."])
    if snapshot.future_work:
        lines.extend(["", "## Future Work", ""])
        lines.extend(f"- {item}" for item in snapshot.future_work)
    lines.append("")
    return "\n".join(lines)
