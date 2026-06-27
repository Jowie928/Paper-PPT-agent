from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from backend.agent_runtime.task import AgentRole
from backend.agent_runtime.tools import role_tool_names


class PermissionDecision(StrEnum):
    ALLOW = "allow"
    DENY = "deny"


@dataclass(frozen=True)
class PermissionCheck:
    decision: PermissionDecision
    role: AgentRole
    tool_name: str
    reason: str
    requires_user_approval: bool = False


class PermissionPolicy:
    def check(self, role: AgentRole, tool_name: str) -> PermissionCheck:
        if tool_name in role_tool_names(role):
            return PermissionCheck(
                PermissionDecision.ALLOW,
                role,
                tool_name,
                f"{role.value} can use {tool_name}.",
            )
        return PermissionCheck(
            PermissionDecision.DENY,
            role,
            tool_name,
            f"{role.value} cannot use {tool_name}.",
        )


def can_use_tool(role: AgentRole, tool_name: str) -> PermissionDecision:
    return PermissionPolicy().check(role, tool_name).decision
