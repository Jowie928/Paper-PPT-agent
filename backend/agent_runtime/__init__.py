from backend.agent_runtime.agents import AgentDefinition, AgentRegistry
from backend.agent_runtime.events import AgentEvent
from backend.agent_runtime.handoff import HandoffSnapshot, HandoffWriter
from backend.agent_runtime.harness import (
    RoleJsonCompletionResult,
    RoleRunFailure,
    RetryPolicy,
    role_failure_to_dict,
    run_role_json_completion,
)
from backend.agent_runtime.llm import (
    JsonRepairResult,
    JsonResponseError,
    ProviderRoleModelClient,
    extract_json_object,
    repair_json_object,
)
from backend.agent_runtime.memory import (
    FileMemoryStore,
    MemoryHit,
    MemoryItem,
    MemoryQuery,
    SQLiteMemoryService,
)
from backend.agent_runtime.permissions import PermissionCheck, PermissionPolicy
from backend.agent_runtime.prompts import PromptBuilder, PromptLayer, PromptSection, build_prompt
from backend.agent_runtime.task import AgentResult, AgentRole, AgentRunContext, AgentTask
from backend.agent_runtime.tool_execution import (
    ToolCall,
    ToolExecutionRecord,
    ToolExecutor,
    build_project_tool_registry,
)
from backend.agent_runtime.tool_provider import LocalToolProvider, MCPToolProvider, RuntimeTool, ToolProvider
from backend.agent_runtime.tools import (
    ToolDefinition,
    ToolRegistry,
    ToolResult,
    build_default_tool_registry,
)
from backend.agent_runtime.trace import TraceEvent, TraceRecorder, TraceSpan, read_trace_events
from backend.agent_runtime.workflow import WorkflowDefinition, WorkflowRegistry, WorkflowStep

__all__ = [
    "AgentDefinition",
    "AgentEvent",
    "AgentRegistry",
    "AgentResult",
    "AgentRole",
    "AgentRunContext",
    "AgentTask",
    "EvalCheck",
    "EvalReport",
    "EvalRunner",
    "FileMemoryStore",
    "HandoffSnapshot",
    "HandoffWriter",
    "JsonResponseError",
    "LocalToolProvider",
    "MemoryHit",
    "MemoryItem",
    "MemoryQuery",
    "MCPToolProvider",
    "PermissionCheck",
    "PermissionPolicy",
    "PromptBuilder",
    "PromptLayer",
    "PromptSection",
    "JsonRepairResult",
    "ProviderRoleModelClient",
    "RetryPolicy",
    "RoleJsonCompletionResult",
    "RoleRunFailure",
    "RuntimeTool",
    "SQLiteMemoryService",
    "ToolDefinition",
    "ToolCall",
    "ToolExecutionRecord",
    "ToolExecutor",
    "ToolProvider",
    "ToolRegistry",
    "ToolResult",
    "TraceEvent",
    "TraceRecorder",
    "TraceSpan",
    "WorkflowDefinition",
    "WorkflowRegistry",
    "WorkflowStep",
    "build_prompt",
    "build_default_tool_registry",
    "build_project_tool_registry",
    "extract_json_object",
    "repair_json_object",
    "role_failure_to_dict",
    "run_role_json_completion",
    "read_trace_events",
]


_LAZY_EXPORTS = {
    "EvalCheck": ("backend.agent_runtime.eval", "EvalCheck"),
    "EvalReport": ("backend.agent_runtime.eval", "EvalReport"),
    "EvalRunner": ("backend.agent_runtime.eval", "EvalRunner"),
}


def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        from importlib import import_module

        module_name, attribute_name = _LAZY_EXPORTS[name]
        return getattr(import_module(module_name), attribute_name)
    raise AttributeError(f"module 'backend.agent_runtime' has no attribute {name!r}")
