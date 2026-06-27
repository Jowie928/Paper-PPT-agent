# Tools and Permissions V1 Design

## Goal

Build a small but explainable tool and permission layer for the academic multi-agent runtime.

This pass should make tools feel like a real runtime boundary, not a list of strings in prompts. The result should be strong enough to discuss in an interview, while staying small enough to maintain in this MVP.

## References

- Claude Code reference:
  - `D:\agent-reference\claude-code-2.1.88\package\sdk-tools.d.ts`
  - Use as the reference for typed tool inputs, typed tool outputs, permission modes, background execution metadata, and MCP-shaped extension points.
- Hermes reference:
  - `D:\agent-reference\hermes-agent\tools\registry.py`
  - `D:\agent-reference\hermes-agent\toolsets.py`
  - Use as the reference for tool registry, toolsets, provider availability checks, dispatch, and centralized error wrapping.
- Current project:
  - `backend.agent_runtime.tools`
  - `backend.agent_runtime.tool_provider`
  - `backend.agent_runtime.permissions`
  - These already provide a thin role-to-tool boundary and should be evolved rather than replaced wholesale.

## V1 Scope

V1 adds these runtime concepts:

- `ToolDefinition`
  - Name, description, input schema, output schema, provider, side-effect level, artifact hints, and optional availability check name.
- `ToolResult`
  - Structured success/failure result with data, error, artifact paths, metadata, and provider name.
- `ToolRegistry`
  - Registers local tool definitions and handlers.
  - Lists tools by role/toolset.
  - Dispatches tools through a single path.
  - Wraps unknown tools and handler exceptions into `ToolResult`.
- `PermissionPolicy`
  - Decides whether a role can use a tool.
  - Returns an explicit decision object, not just a boolean.
  - Keeps permission logic outside prompts.
- `LocalToolProvider`
  - Reads from the registry and policy.
  - Exposes only allowed tool definitions to each role.
- `MCPToolProvider` placeholder
  - Defines the adapter shape only.
  - Does not connect to real MCP servers in V1.

## Non-Goals

V1 does not implement:

- real OS sandboxing
- interactive user approval prompts
- plugin marketplace
- dynamic remote MCP discovery
- browser/terminal command execution
- tool UI
- telemetry dashboard
- complex policy DSL

The boundary must exist, but the implementation should stay deterministic and local.

## Components

### Tool Definition

Each tool definition describes how the model and runtime should understand a capability.

Fields:

- `name`: stable tool id, such as `read_source`.
- `description`: concise role-facing purpose.
- `input_schema`: JSON-schema-like dict for arguments.
- `output_schema`: JSON-schema-like dict for result data.
- `provider`: `local` in V1.
- `toolset`: grouping such as `research`, `storyboard`, `slides`, `review`, `export`.
- `side_effect`: one of `read`, `write`, or `export`.
- `artifact_kinds`: optional tuple such as `research`, `storyboard`, `svg`, `pptx`.
- `enabled`: static boolean for V1.

### Tool Registry

The registry owns tool metadata and dispatch.

Responsibilities:

- register built-in local tools at startup
- return a definition by name
- list definitions by toolset or role
- execute a handler by name
- normalize handler output into `ToolResult`
- return structured errors for unknown tools, invalid calls, or exceptions

The registry should be small and explicit. Unlike Hermes, V1 should not auto-import every module. The current codebase is still small enough for direct registration.

### Tool Result

All tool execution returns the same shape:

- `ok`: boolean
- `tool_name`: string
- `provider`: string
- `data`: dict
- `error`: optional string
- `artifacts`: tuple of relative artifact paths
- `metadata`: dict

This makes tool output usable by traces, handoff, tests, and future agent loops without parsing raw strings.

### Permission Policy

Permission decisions are role-scoped.

Decision fields:

- `decision`: `allow` or `deny`
- `role`: role name
- `tool_name`: requested tool
- `reason`: concise explanation
- `requires_user_approval`: always false in V1

V1 policy uses explicit allowlists per role:

- `Researcher`: read source, write research
- `Storyboarder`: read research, write storyboard
- `SlideBuilder`: read storyboard, write slide SVG, write notes
- `Reviewer`: read research, read slide SVG, write review
- `Reviser`: read review, write slide SVG, write notes
- `Exporter`: read slide SVG, read notes, export PPTX
- `Retrieval`: read source, write retrieval notes
- `Writer`: read research/retrieval context, write Markdown artifact
- `Answerer`: read research/retrieval context, write Markdown answer
- `DataAnalyst`: reserved for later academic data workflows; no tools in V1 unless a workflow uses it

The policy should deny unknown tools and tools not assigned to the role.

### Providers

`ToolProvider` is the read surface used by runners.

V1 provider shape:

- `available_tools(role) -> tuple[ToolDefinition, ...]`
- `get_tool(name) -> ToolDefinition | None`
- `execute(role, name, args) -> ToolResult`

`LocalToolProvider` implements this using `ToolRegistry` and `PermissionPolicy`.

`MCPToolProvider` remains a placeholder class/protocol so future MCP support plugs into the same interface. It should not be imported by runners yet.

## Data Flow

1. Runner receives workflow step and agent role.
2. Runner asks `LocalToolProvider.available_tools(role)`.
3. Prompt metadata receives only the allowed tool names and descriptions.
4. If a runtime path executes a tool, it calls `LocalToolProvider.execute(role, tool_name, args)`.
5. Provider asks `PermissionPolicy` for a decision.
6. Denied calls return `ToolResult(ok=False, error=...)`.
7. Allowed calls dispatch through `ToolRegistry`.
8. Handler output is normalized into `ToolResult`.
9. Runner can record artifacts in memory, handoff, or trace later.

Current workflows may still write artifacts directly in backend code. V1 is allowed to introduce tool execution tests without forcing every existing workflow stage through tool dispatch immediately.

## Error Handling

Errors must be structured and boring:

- unknown tool: denied or registry error result
- role not allowed: permission error result
- handler exception: error result with sanitized message
- invalid arguments: error result

No handler exception should escape the provider boundary in normal tool execution tests.

## Testing

Required tests:

- registry stores and returns tool definitions
- registry dispatch returns `ToolResult`
- unknown tool returns structured failure
- handler exception returns structured failure
- provider lists only role-allowed tools
- policy denies cross-role tools
- exporter can access export tool
- existing Paper-PPT and academic workflows still pass

Tests should use real registry/provider objects, not mocks.

## Documentation Updates

After implementation:

- update `docs/AGENT_REFERENCE_MAPPING.md`
- update `docs/HANDOFF.md`
- add a short interview explanation for tools/permissions:

```text
The tools layer follows Hermes's registry/toolset idea and Claude Code's typed tool boundary.
Agents do not directly import arbitrary functions. They receive role-scoped tool definitions from a provider.
Every execution passes through a permission policy and returns a structured ToolResult.
MCP is planned as another provider behind the same interface, not as special-case workflow code.
```

## Implementation Shape

Expected files:

- modify `backend/agent_runtime/tools.py`
- modify `backend/agent_runtime/tool_provider.py`
- modify `backend/agent_runtime/permissions.py`
- modify `backend/agent_runtime/__init__.py`
- add or extend tests under `tests/agent_runtime`
- update docs after tests pass

## Open Decisions Resolved for V1

- Use explicit registration instead of auto-discovery.
- Use static role allowlists instead of a policy DSL.
- Keep user approval placeholders in data models, but do not implement interactive approval.
- Keep MCP as an adapter shape only.
- Do not route the whole Paper-PPT workflow through tool execution yet; that can happen after the boundary is stable.
