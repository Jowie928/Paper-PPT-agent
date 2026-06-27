from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from backend.agent_runtime.task import AgentRole


@dataclass(frozen=True)
class ToolDefinition:
    name: str
    description: str
    input_schema: dict[str, Any]
    output_schema: dict[str, Any] = field(default_factory=dict)
    provider: str = "local"
    toolset: str = "general"
    side_effect: str = "read"
    artifact_kinds: tuple[str, ...] = ()
    enabled: bool = True

    def __post_init__(self) -> None:
        object.__setattr__(self, "input_schema", dict(self.input_schema))
        object.__setattr__(self, "output_schema", dict(self.output_schema))
        object.__setattr__(self, "artifact_kinds", tuple(self.artifact_kinds))

    def to_schema(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": dict(self.input_schema),
            "output_schema": dict(self.output_schema),
            "provider": self.provider,
            "toolset": self.toolset,
            "side_effect": self.side_effect,
            "artifact_kinds": list(self.artifact_kinds),
            "enabled": self.enabled,
        }


@dataclass(frozen=True)
class ToolResult:
    ok: bool
    tool_name: str
    provider: str = "local"
    data: dict[str, Any] = field(default_factory=dict)
    error: str | None = None
    artifacts: tuple[str, ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "data", dict(self.data))
        object.__setattr__(self, "artifacts", tuple(self.artifacts))
        object.__setattr__(self, "metadata", dict(self.metadata))

    @classmethod
    def success(
        cls,
        tool_name: str,
        *,
        data: dict[str, Any] | None = None,
        artifacts: tuple[str, ...] = (),
        metadata: dict[str, Any] | None = None,
        provider: str = "local",
    ) -> "ToolResult":
        return cls(
            True,
            tool_name,
            provider=provider,
            data=dict(data or {}),
            artifacts=tuple(artifacts),
            metadata=dict(metadata or {}),
        )

    @classmethod
    def failure(
        cls,
        tool_name: str,
        error: str,
        *,
        metadata: dict[str, Any] | None = None,
        provider: str = "local",
    ) -> "ToolResult":
        return cls(
            False,
            tool_name,
            provider=provider,
            error=str(error),
            metadata=dict(metadata or {}),
        )


ToolHandler = Callable[[dict[str, Any]], ToolResult | dict[str, Any]]


@dataclass(frozen=True)
class _ToolEntry:
    definition: ToolDefinition
    handler: ToolHandler | None = None


class ToolRegistry:
    def __init__(self) -> None:
        self._entries: dict[str, _ToolEntry] = {}

    def register(self, definition: ToolDefinition, handler: ToolHandler | None = None) -> None:
        self._entries[definition.name] = _ToolEntry(definition, handler)

    def get(self, name: str) -> ToolDefinition | None:
        entry = self._entries.get(name)
        return entry.definition if entry else None

    def definitions(self) -> tuple[ToolDefinition, ...]:
        return tuple(entry.definition for entry in self._entries.values())

    def definitions_for_toolset(self, toolset: str) -> tuple[ToolDefinition, ...]:
        return tuple(
            entry.definition
            for entry in self._entries.values()
            if entry.definition.toolset == toolset
        )

    def dispatch(self, name: str, args: dict[str, Any] | None = None) -> ToolResult:
        entry = self._entries.get(name)
        if entry is None:
            return ToolResult.failure(name, f"Unknown tool: {name}")
        if not entry.definition.enabled:
            return ToolResult.failure(name, f"Tool is disabled: {name}", provider=entry.definition.provider)
        if entry.handler is None:
            return ToolResult.failure(
                name,
                f"Tool handler is not implemented: {name}",
                provider=entry.definition.provider,
            )
        try:
            result = entry.handler(dict(args or {}))
        except Exception as exc:  # noqa: BLE001 - tool boundary returns structured errors
            return ToolResult.failure(
                name,
                f"Tool execution failed: {exc.__class__.__name__}: {exc}",
                provider=entry.definition.provider,
            )
        if isinstance(result, ToolResult):
            return result
        if isinstance(result, dict):
            return ToolResult.success(name, data=result, provider=entry.definition.provider)
        return ToolResult.failure(
            name,
            f"Tool returned unsupported result type: {type(result).__name__}",
            provider=entry.definition.provider,
        )


ROLE_TOOLSETS: dict[AgentRole, tuple[str, ...]] = {
    AgentRole.RESEARCHER: ("read_source", "write_research"),
    AgentRole.STORYBOARDER: ("read_research", "write_storyboard"),
    AgentRole.SLIDE_BUILDER: ("read_storyboard", "write_slide_svg", "write_notes"),
    AgentRole.REVIEWER: ("read_slide_svg", "read_research", "write_review"),
    AgentRole.REVISER: ("read_review", "write_slide_svg", "write_notes"),
    AgentRole.EXPORTER: ("read_slide_svg", "read_notes", "export_pptx"),
    AgentRole.RETRIEVAL: ("read_source", "write_retrieval_notes"),
    AgentRole.WRITER: ("read_research", "read_retrieval_notes", "write_markdown"),
    AgentRole.ANSWERER: ("read_research", "read_retrieval_notes", "write_answer"),
    AgentRole.DATA_ANALYST: (),
    AgentRole.COORDINATOR: (),
}


def role_tool_names(role: AgentRole) -> tuple[str, ...]:
    return ROLE_TOOLSETS.get(role, ())


def build_default_tool_registry() -> ToolRegistry:
    registry = ToolRegistry()
    for definition in _default_tool_definitions():
        registry.register(definition)
    return registry


def all_tool_names() -> tuple[str, ...]:
    return tuple(definition.name for definition in _default_tool_definitions())


def _default_tool_definitions() -> tuple[ToolDefinition, ...]:
    return tuple(
        ToolDefinition(
            name=name,
            description=description,
            input_schema={"type": "object", "additionalProperties": True},
            output_schema={"type": "object", "additionalProperties": True},
            toolset=toolset,
            side_effect=side_effect,
            artifact_kinds=artifact_kinds,
        )
        for name, description, toolset, side_effect, artifact_kinds in (
            ("read_source", "Read source paper context prepared by the workflow.", "research", "read", ("source",)),
            ("write_research", "Write paper-grounded research findings.", "research", "write", ("research",)),
            ("read_research", "Read research findings from an earlier agent.", "research", "read", ("research",)),
            ("write_storyboard", "Write a deck storyboard and slide plan.", "storyboard", "write", ("storyboard",)),
            ("read_storyboard", "Read storyboard and slide specifications.", "storyboard", "read", ("storyboard",)),
            ("write_slide_svg", "Write or revise a slide SVG artifact.", "slides", "write", ("svg",)),
            ("read_slide_svg", "Read generated slide SVG artifacts.", "slides", "read", ("svg",)),
            ("write_notes", "Write speaker notes for slides.", "slides", "write", ("notes",)),
            ("read_notes", "Read speaker notes for export.", "slides", "read", ("notes",)),
            ("write_review", "Write a structured review artifact.", "review", "write", ("review",)),
            ("read_review", "Read review feedback for revision.", "review", "read", ("review",)),
            ("export_pptx", "Export finalized slide artifacts to PowerPoint.", "export", "export", ("pptx",)),
            ("write_retrieval_notes", "Write retrieval notes for academic text workflows.", "retrieval", "write", ("retrieval",)),
            ("read_retrieval_notes", "Read retrieval notes for academic text workflows.", "retrieval", "read", ("retrieval",)),
            ("write_markdown", "Write a Markdown academic artifact.", "writing", "write", ("markdown",)),
            ("write_answer", "Write a Markdown answer artifact.", "writing", "write", ("markdown",)),
        )
    )
