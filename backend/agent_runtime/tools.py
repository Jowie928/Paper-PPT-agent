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
