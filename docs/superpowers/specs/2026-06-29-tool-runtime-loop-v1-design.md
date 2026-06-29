# Tool Runtime Loop V1 Design

## Goal

Turn the existing tools and permissions boundary from a static catalog into a real runtime loop.

V1 should demonstrate this path:

1. a role requests a local tool action
2. permission policy checks the role/tool pair
3. the local provider executes or denies the action
4. trace records the tool event
5. eval can inspect tool behavior

This strengthens the Claude Code-style harness boundary without making the project a full tool-calling agent framework.

## Current Baseline

The project already has:

- `ToolDefinition`
- `ToolResult`
- `ToolRegistry`
- `PermissionPolicy`
- `LocalToolProvider`
- `MCPToolProvider` stub
- tool names listed in `AgentTask.metadata`
- trace event support for generic event types

The missing part is execution. Academic and Paper-PPT workflows currently use tool metadata, but artifact reads/writes happen directly in workflow code instead of going through `LocalToolProvider.execute()`.

## References and What to Borrow

### Hermes

Borrow:

- Keep tools registered outside the workflow loop.
- Keep providers swappable.
- Keep tool results structured.
- Keep tool events traceable.

Do not borrow for V1:

- dynamic toolset refresh
- gateway tool routing
- concurrent tool execution
- remote tools

### Claude Code

Borrow:

- Tool permission checks are code-owned, not prompt-owned.
- Tool execution failures are structured and visible.
- The role runner cannot bypass the harness boundary.

Do not borrow for V1:

- native LLM function calling
- user approval prompts
- shell/file editing tools
- interactive permission UI

## V1 Scope

Tool Runtime Loop V1 adds:

- `ToolCall`: a typed request to execute one tool.
- `ToolExecutionRecord`: the permission check plus tool result.
- `ToolExecutor`: a small wrapper around `PermissionPolicy`, `ToolProvider`, and optional `TraceRecorder`.
- project-local tool handlers for safe academic workflow artifacts.
- `TraceRecorder.record_tool()` helper.
- academic text workflow artifact writes through `ToolExecutor`.
- eval allowance for structured tool failure stages.

## Non-Goals

V1 does not implement:

- LLM-decided tool calls
- MCP execution
- browser/search/shell tools
- arbitrary filesystem access
- user approval prompts
- parallel tool calls
- tool retry policy
- Paper-PPT artifact rewrite

## Data Model

### ToolCall

Expected public type:

```python
@dataclass(frozen=True)
class ToolCall:
    name: str
    args: dict[str, Any] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)
```

Rules:

- `name` is the registered tool name.
- `args` is JSON-like and copied on construction.
- `metadata` is for workflow facts such as `step_id` and `agent_id`.
- Trace records arg keys, not full arg values, to avoid dumping long artifact content.

### ToolExecutionRecord

Expected public type:

```python
@dataclass(frozen=True)
class ToolExecutionRecord:
    role: AgentRole
    call: ToolCall
    permission: PermissionCheck
    result: ToolResult
```

Rules:

- Every execution attempt returns a record.
- Denied calls return a `ToolResult.failure()`.
- Provider exceptions remain structured through `ToolRegistry.dispatch()`.

## ToolExecutor

Expected public API:

```python
class ToolExecutor:
    def __init__(
        self,
        *,
        provider: ToolProvider,
        policy: PermissionPolicy | None = None,
        trace: TraceRecorder | None = None,
    ) -> None:
        ...

    def execute(
        self,
        role: AgentRole,
        call: ToolCall,
        *,
        task_id: str | None = None,
    ) -> ToolExecutionRecord:
        ...
```

Execution order:

1. Run `PermissionPolicy.check(role, call.name)`.
2. If denied, return structured failure and trace a `tool/error` event.
3. If allowed, call `provider.execute(role, call.name, call.args)`.
4. Trace `tool/complete` when result is ok.
5. Trace `tool/error` when result is not ok.

## Project Local Tool Handlers

V1 should add project-local handlers behind the existing registry.

Supported safe tools:

- `read_source`
- `write_research`
- `read_research`
- `write_retrieval_notes`
- `write_markdown`
- `write_review`

Write tool args:

```python
{"path": "agent_artifacts/outputs/paper_summary.md", "content": "..."}
```

Read tool args:

```python
{"path": "source_paper.md"}
```

Rules:

- paths are always relative to `project_dir`
- absolute paths are rejected
- `..` escape outside `project_dir` is rejected
- write handlers create parent directories
- write handlers return artifact paths
- read handlers return text and path metadata

## Academic Workflow Integration

Only academic text workflows are integrated in V1.

Current direct write:

```python
output_path.write_text(markdown.rstrip() + "\n", encoding="utf-8")
```

V1 replacement:

1. Map role to write tool:
   - `RETRIEVAL` -> `write_retrieval_notes`
   - `RESEARCHER` -> `write_research`
   - `WRITER` -> `write_markdown`
   - `REVIEWER` -> `write_review`
2. Build `ToolCall` with path and content.
3. Execute through `ToolExecutor`.
4. If execution fails, raise a workflow error through the existing failure path.
5. Keep `record_artifact()` after successful execution so eval still sees output artifacts.

Paper-PPT remains unchanged in V1 because it has more specialized SVG/PPTX artifact handling.

## Trace

Add `TraceRecorder.record_tool()`.

Tool trace metadata should include:

- tool name
- role
- task id
- provider
- permission decision
- permission reason
- arg keys
- workflow metadata from `ToolCall.metadata`

Failure stages:

- `permission_denied`
- `tool_execution`

Trace must not include full artifact content.

## Eval

V1 eval should accept structured tool failure stages:

- `permission_denied`
- `tool_execution`

Full eval checks for expected tool paths can be added after academic workflow tool events are stable.

## Testing

Tests should prove:

- allowed tool calls execute and write artifacts
- denied tool calls do not execute handlers
- tool events are recorded in trace
- path traversal is rejected as a structured tool failure
- academic workflow emits tool trace events while still producing Markdown artifacts
- focused regression remains green

## Interview Explanation

The concise explanation:

> Tools are not just prompt text. Each role receives a scoped set of tools, and actual artifact operations go through a `ToolExecutor`. The executor checks permissions, dispatches through a provider, returns structured results, and records trace events. This makes the tools layer enforceable and testable while keeping V1 deterministic.
