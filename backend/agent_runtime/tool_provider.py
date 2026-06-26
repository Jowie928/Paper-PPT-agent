from __future__ import annotations

from dataclasses import dataclass

from backend.agent_runtime.task import AgentRole
from backend.agent_runtime.tools import role_tool_names


@dataclass(frozen=True)
class RuntimeTool:
    name: str
    provider: str


class LocalToolProvider:
    provider_name = "local"

    def tools_for_role(self, role: AgentRole) -> tuple[RuntimeTool, ...]:
        return tuple(
            RuntimeTool(name=name, provider=self.provider_name)
            for name in role_tool_names(role)
        )
