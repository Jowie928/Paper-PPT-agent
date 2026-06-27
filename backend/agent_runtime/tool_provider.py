from __future__ import annotations

from typing import Any, Protocol

from backend.agent_runtime.permissions import PermissionDecision, PermissionPolicy
from backend.agent_runtime.task import AgentRole
from backend.agent_runtime.tools import (
    ToolDefinition,
    ToolRegistry,
    ToolResult,
    build_default_tool_registry,
    role_tool_names,
)


RuntimeTool = ToolDefinition


class ToolProvider(Protocol):
    def available_tools(self, role: AgentRole) -> tuple[ToolDefinition, ...]:
        ...

    def get_tool(self, name: str) -> ToolDefinition | None:
        ...

    def execute(self, role: AgentRole, name: str, args: dict[str, Any] | None = None) -> ToolResult:
        ...


class LocalToolProvider:
    provider_name = "local"

    def __init__(
        self,
        *,
        registry: ToolRegistry | None = None,
        policy: PermissionPolicy | None = None,
    ) -> None:
        self.registry = registry or build_default_tool_registry()
        self.policy = policy or PermissionPolicy()

    def available_tools(self, role: AgentRole) -> tuple[ToolDefinition, ...]:
        definitions: list[ToolDefinition] = []
        for name in role_tool_names(role):
            check = self.policy.check(role, name)
            if check.decision != PermissionDecision.ALLOW:
                continue
            definition = self.registry.get(name)
            if definition is not None and definition.enabled:
                definitions.append(definition)
        return tuple(definitions)

    def tools_for_role(self, role: AgentRole) -> tuple[ToolDefinition, ...]:
        return self.available_tools(role)

    def get_tool(self, name: str) -> ToolDefinition | None:
        return self.registry.get(name)

    def execute(
        self,
        role: AgentRole,
        name: str,
        args: dict[str, Any] | None = None,
    ) -> ToolResult:
        check = self.policy.check(role, name)
        if check.decision != PermissionDecision.ALLOW:
            return ToolResult.failure(name, check.reason, provider=self.provider_name)
        return self.registry.dispatch(name, args or {})


class MCPToolProvider:
    provider_name = "mcp"

    def __init__(self, *, server_name: str) -> None:
        self.server_name = server_name

    def available_tools(self, role: AgentRole) -> tuple[ToolDefinition, ...]:
        return ()

    def tools_for_role(self, role: AgentRole) -> tuple[ToolDefinition, ...]:
        return self.available_tools(role)

    def get_tool(self, name: str) -> ToolDefinition | None:
        return None

    def execute(
        self,
        role: AgentRole,
        name: str,
        args: dict[str, Any] | None = None,
    ) -> ToolResult:
        return ToolResult.failure(
            name,
            f"MCP provider '{self.server_name}' is not connected in V1.",
            provider=self.provider_name,
        )
