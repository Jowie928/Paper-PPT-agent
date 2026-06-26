from __future__ import annotations

from dataclasses import dataclass, field

from backend.agent_runtime.task import AgentRole


@dataclass(frozen=True)
class AgentDefinition:
    agent_id: str
    role: AgentRole
    display_name: str
    capabilities: tuple[str, ...] | list[str] = field(default_factory=tuple)
    tool_names: tuple[str, ...] | list[str] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        object.__setattr__(self, "capabilities", tuple(self.capabilities))
        object.__setattr__(self, "tool_names", tuple(self.tool_names))


class AgentRegistry:
    def __init__(self) -> None:
        self._agents: dict[str, AgentDefinition] = {}

    def register(self, agent: AgentDefinition) -> None:
        if agent.agent_id in self._agents:
            raise ValueError(f"Agent '{agent.agent_id}' is already registered.")
        self._agents[agent.agent_id] = agent

    def get(self, agent_id: str) -> AgentDefinition:
        try:
            return self._agents[agent_id]
        except KeyError as exc:
            raise KeyError(f"Unknown agent: {agent_id}") from exc

    def for_role(self, role: AgentRole) -> tuple[AgentDefinition, ...]:
        return tuple(agent for agent in self._agents.values() if agent.role == role)

    def all(self) -> tuple[AgentDefinition, ...]:
        return tuple(self._agents.values())
