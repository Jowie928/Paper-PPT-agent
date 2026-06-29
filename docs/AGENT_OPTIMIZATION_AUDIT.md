# Agent Optimization Audit

## Purpose

This audit captures the next optimization direction for the Hermes/Claude-Code-inspired academic multi-agent branch.

The branch already has the core runtime shape:

- agent registry
- workflow registry
- coordinator and deterministic planner
- role prompt harness
- memory service
- tools and permissions boundary
- trace and eval
- handoff snapshot
- runnable Paper-PPT and academic text workflows

The next goal is not to add random modules. The next goal is to strengthen one real boundary at a time while keeping the public workflows runnable after every pass.

## Current Module Readiness

| Module | Current Status | Interview Value | Main Gap | Priority |
| --- | --- | --- | --- | --- |
| Coordinator / planner | Structured deterministic planner over registered workflows | High | Tag scoring is simple, but enough for V1 | Medium |
| Workflow / agents | Reusable registries and multiple academic workflows | High | Agent metadata is thin | Medium |
| Prompt / harness | Layered prompts, JSON retry, structured failures | High | No provider fallback or role-specific output contracts yet | Medium |
| Tools / permissions | Typed registry, role scopes, provider interface, deny checks | Very high | Tools are listed in task metadata but not used as an execution boundary by role runners | Highest |
| Memory | SQLite item memory, scopes, filters, history, bounded prompt context | High | Search is token overlap; no extraction, dedupe, merge, or decay policy | High |
| Trace / eval | JSONL trace, summary, deterministic eval CLI | High | Eval does not yet check tool decisions or planner quality | Medium |
| Handoff | Lightweight Markdown handoff per run | Medium | Good enough; should stay light | Low |
| MCP | Placeholder provider | Medium later | No real adapter yet | Later |

## Key Finding

The runtime now looks like a multi-agent system structurally, but tool use is still mostly declarative.

In `backend.academic.runner`, each `AgentTask` gets tool names in metadata, and trace records that metadata. In `backend.workflows.paper_ppt.orchestrator`, the same pattern exists for the Paper-PPT flow. However, role execution does not yet route any action through `LocalToolProvider.execute()`.

This means the project can explain tool permissions as a boundary, but cannot yet demonstrate a full loop:

1. agent role has allowed tools
2. role requests a tool action
3. permission policy checks it
4. provider executes or denies it
5. trace records the tool event
6. eval can inspect whether the tool path was valid

That loop is the next best optimization target.

## Recommended Next Optimization

### Tool Runtime Loop V1

Build a small, deterministic tool execution loop for academic workflows.

V1 should not implement general LLM function calling. It should add a controlled local tool runtime that the workflow can call at known boundaries.

Recommended V1 scope:

- Add `ToolCall` data model.
- Add `ToolExecutionRecord` or equivalent result metadata.
- Add `ToolExecutor` that wraps:
  - role
  - tool name
  - args
  - `PermissionPolicy`
  - `ToolProvider`
  - `TraceRecorder`
- Add real local handlers for a small set of safe tools:
  - `read_source`
  - `write_research`
  - `read_research`
  - `write_markdown`
  - `write_review`
- Integrate academic text workflow artifact writes through the tool executor first.
- Record `tool` trace events for allow, deny, complete, and error cases.
- Add eval checks for denied cross-role tool use and expected tool events.

Non-goals:

- LLM-native tool calling
- MCP integration
- user approval UI
- arbitrary shell/file tools
- broad Paper-PPT rewrite

Why this first:

- It turns the existing tools/permissions module from a static schema into a real runtime boundary.
- It strengthens the Claude Code reference point: tool access is outside prompts and enforced by code.
- It creates better trace/eval material.
- It is easier to explain in interviews than memory embeddings or MCP.

## Next Priority After Tools

### Memory Policy V2

After tools are actually used, improve memory with mem0/Akashic-inspired behavior:

- classify memory candidates by kind
- merge duplicate memories
- reinforce repeated facts
- add stale/deleted/superseded states
- record why a memory was written
- keep prompt injection bounded

This should come after Tool Runtime Loop V1 because tool traces and artifacts will provide better memory write signals.

## Later Priorities

### Planner Quality V2

Add capability-aware scoring:

- match user intent to workflow capabilities
- include source requirements
- expose unsupported reasons more clearly
- optionally add a small LLM planner behind the same interface

This is useful, but V1 planner is already enough for the current workflow set.

### Eval V2

Expand deterministic eval:

- planner decision checks
- tool trace checks
- memory write checks
- per-workflow expected artifact checks

Do this after tools and memory produce richer traces.

### MCP Adapter

Keep MCP deferred until local tool execution is real. The current `MCPToolProvider` placeholder is acceptable because it preserves the interface without pretending to support remote tools.

## Proposed Immediate Task

Write a design spec for Tool Runtime Loop V1.

The spec should answer:

- What is a tool call?
- Which roles may call which tools?
- Which tools get real local handlers in V1?
- Where does tool execution happen in academic workflows?
- What does trace record?
- What does eval check?
- What stays deferred?

After the spec is approved, implement it with TDD in small commits.
