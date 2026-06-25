from __future__ import annotations

from enum import StrEnum

from backend.agent_runtime.task import AgentRole
from backend.agent_runtime.tools import role_tool_names


class PermissionDecision(StrEnum):
    ALLOW = "allow"
    DENY = "deny"


def can_use_tool(role: AgentRole, tool_name: str) -> PermissionDecision:
    if tool_name in role_tool_names(role):
        return PermissionDecision.ALLOW
    return PermissionDecision.DENY
