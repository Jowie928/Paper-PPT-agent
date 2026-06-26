from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any


class AgentRole(StrEnum):
    COORDINATOR = "coordinator"
    RESEARCHER = "researcher"
    STORYBOARDER = "storyboarder"
    SLIDE_BUILDER = "slide_builder"
    WRITER = "writer"
    RETRIEVAL = "retrieval"
    ANSWERER = "answerer"
    DATA_ANALYST = "data_analyst"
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
