from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from backend.agent_runtime.permissions import PermissionCheck, PermissionDecision, PermissionPolicy
from backend.agent_runtime.task import AgentRole
from backend.agent_runtime.tool_provider import ToolProvider
from backend.agent_runtime.tools import (
    ToolDefinition,
    ToolRegistry,
    ToolResult,
    build_default_tool_registry,
)
from backend.agent_runtime.trace import TraceRecorder


@dataclass(frozen=True)
class ToolCall:
    name: str
    args: dict[str, Any] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "args", dict(self.args))
        object.__setattr__(self, "metadata", dict(self.metadata))


@dataclass(frozen=True)
class ToolExecutionRecord:
    role: AgentRole
    call: ToolCall
    permission: PermissionCheck
    result: ToolResult


class ToolExecutor:
    def __init__(
        self,
        *,
        provider: ToolProvider,
        policy: PermissionPolicy | None = None,
        trace: TraceRecorder | None = None,
    ) -> None:
        self.provider = provider
        self.policy = policy or PermissionPolicy()
        self.trace = trace

    def execute(
        self,
        role: AgentRole,
        call: ToolCall,
        *,
        task_id: str | None = None,
    ) -> ToolExecutionRecord:
        permission = self.policy.check(role, call.name)
        if permission.decision != PermissionDecision.ALLOW:
            result = ToolResult.failure(
                call.name,
                permission.reason,
                provider=_provider_name(self.provider),
            )
            self._record_trace(
                role,
                call,
                permission=permission,
                result=result,
                task_id=task_id,
                failure={"stage": "permission_denied", "message": permission.reason},
            )
            return ToolExecutionRecord(role, call, permission, result)

        try:
            result = self.provider.execute(role, call.name, call.args)
        except Exception as exc:  # noqa: BLE001 - executor boundary returns structured errors
            result = ToolResult.failure(
                call.name,
                f"Tool execution failed: {exc.__class__.__name__}: {exc}",
                provider=_provider_name(self.provider),
            )

        failure = None
        if not result.ok:
            failure = {
                "stage": "tool_execution",
                "message": result.error or f"{call.name} failed.",
            }
        self._record_trace(
            role,
            call,
            permission=permission,
            result=result,
            task_id=task_id,
            failure=failure,
        )
        return ToolExecutionRecord(role, call, permission, result)

    def _record_trace(
        self,
        role: AgentRole,
        call: ToolCall,
        *,
        permission: PermissionCheck,
        result: ToolResult,
        task_id: str | None,
        failure: dict[str, Any] | None,
    ) -> None:
        if self.trace is None:
            return
        self.trace.record_tool(
            call.name,
            role,
            status="complete" if result.ok else "error",
            task_id=task_id,
            message=result.error or "",
            artifact_paths=result.artifacts,
            failure=failure,
            metadata={
                "provider": result.provider or _provider_name(self.provider),
                "permission_decision": permission.decision.value,
                "permission_reason": permission.reason,
                "arg_keys": sorted(call.args.keys()),
                **call.metadata,
            },
        )


def build_project_tool_registry(project_dir: str | Path) -> ToolRegistry:
    registry = build_default_tool_registry()
    root = Path(project_dir).resolve()
    _register_handler(registry, "read_source", _read_text_handler(root, "read_source"))
    _register_handler(registry, "write_research", _write_text_handler(root, "write_research"))
    _register_handler(registry, "read_research", _read_text_handler(root, "read_research"))
    _register_handler(
        registry,
        "write_retrieval_notes",
        _write_text_handler(root, "write_retrieval_notes"),
    )
    _register_handler(
        registry,
        "read_retrieval_notes",
        _read_text_handler(root, "read_retrieval_notes"),
    )
    _register_handler(registry, "write_markdown", _write_text_handler(root, "write_markdown"))
    _register_handler(registry, "write_answer", _write_text_handler(root, "write_answer"))
    _register_handler(registry, "write_review", _write_text_handler(root, "write_review"))
    return registry


def _register_handler(registry: ToolRegistry, name: str, handler) -> None:
    definition = registry.get(name) or ToolDefinition(
        name=name,
        description=f"Project-local tool handler for {name}.",
        input_schema={"type": "object", "additionalProperties": True},
        output_schema={"type": "object", "additionalProperties": True},
    )
    registry.register(definition, handler)


def _write_text_handler(project_dir: Path, tool_name: str):
    def handler(args: dict[str, Any]) -> ToolResult:
        try:
            path, relative_path = _safe_project_path(project_dir, args.get("path"))
        except ValueError as exc:
            return ToolResult.failure(tool_name, str(exc))
        content = args.get("content")
        if not isinstance(content, str):
            return ToolResult.failure(tool_name, "Tool argument 'content' must be a string.")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return ToolResult.success(
            tool_name,
            data={"path": relative_path},
            artifacts=(relative_path,),
            metadata={"bytes": len(content.encode("utf-8"))},
        )

    return handler


def _read_text_handler(project_dir: Path, tool_name: str):
    def handler(args: dict[str, Any]) -> ToolResult:
        try:
            path, relative_path = _safe_project_path(project_dir, args.get("path"))
        except ValueError as exc:
            return ToolResult.failure(tool_name, str(exc))
        if not path.exists():
            return ToolResult.failure(tool_name, f"Path does not exist: {args.get('path')}")
        content = path.read_text(encoding="utf-8")
        return ToolResult.success(
            tool_name,
            data={"path": relative_path, "content": content},
            metadata={"bytes": len(content.encode("utf-8"))},
        )

    return handler


def _safe_project_path(project_dir: Path, raw_path: Any) -> tuple[Path, str]:
    if not isinstance(raw_path, str) or not raw_path.strip():
        raise ValueError("Tool argument 'path' must be a non-empty string.")
    candidate = Path(raw_path)
    if candidate.is_absolute():
        raise ValueError(f"Absolute paths are not allowed: {raw_path}")
    resolved = (project_dir / candidate).resolve()
    try:
        relative = resolved.relative_to(project_dir)
    except ValueError:
        raise ValueError(f"Path is outside project directory: {raw_path}") from None
    return resolved, str(relative).replace("\\", "/")


def _provider_name(provider: ToolProvider) -> str:
    return str(getattr(provider, "provider_name", "local"))
