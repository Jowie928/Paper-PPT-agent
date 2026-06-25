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
