# Agent Reference Mapping

This project uses Hermes and Claude Code as architecture references, not as copied source code.
The goal is an interview-ready academic multi-agent system that stays small enough to explain and modify.

## Current Baseline

The current baseline is an academic multi-agent runtime with one production-shaped PPT workflow and several thin text workflows.
The text workflows are intentionally small, but they use the same coordinator, agent registry, workflow registry, memory store, tool boundary, prompt builder, trace/eval layer, and handoff writer.

Runnable workflows:

- `paper_to_ppt`: creates a PPTX through the Paper-PPT role flow.
- `paper_summary`: creates a Markdown paper summary.
- `literature_review`: creates a Markdown related-work synthesis.
- `paper_qa`: creates a Markdown paper-grounded answer.

## Reference Mapping

| Module | Main Reference | Current Implementation | Boundary Kept | Next Optimization |
| --- | --- | --- | --- | --- |
| Agent registry | Hermes | `backend.agent_runtime.agents.AgentRegistry` and academic agent definitions | Agents are reusable role definitions, not hardcoded functions inside one workflow | Add richer agent metadata, delegation hints, and role-specific constraints |
| Workflow registry | Hermes | `backend.agent_runtime.workflow.WorkflowRegistry` and academic workflow definitions | Workflows are controlled execution paths selected by coordinator | Add planner/router scoring without allowing arbitrary graph invention |
| Coordinator | Hermes | `backend.academic.coordinator.AcademicCoordinator` | Central workflow selection is separate from workflow execution | Upgrade from keyword matching to explicit intent planning |
| Role execution harness | Claude Code | `backend.agent_runtime.harness` plus Paper-PPT and academic external runners | Prompt assembly, JSON extraction, retry decisions, and artifact writes are separate boundaries | Add model fallback only after trace evidence shows repeated external failures |
| Tool provider | Hermes + Claude Code | `ToolRegistry`, `ToolDefinition`, `ToolResult`, `LocalToolProvider`, and `MCPToolProvider` placeholder | Tools are discovered by role/provider, not imported directly by agents | Add real MCP adapter only after local tool execution is used by workflows |
| Permission boundary | Claude Code | `PermissionPolicy` and explicit `PermissionCheck` decisions | Permission decisions remain outside prompts | Add user confirmation points only for tools with real external side effects |
| Memory | mem0 + Akashic + Claude Code | `backend.agent_runtime.memory.FileMemoryStore`, `SQLiteMemoryService`, and `MemoryContextBuilder` | Runtime memory is typed/searchable and separate from paper/domain working memory | Add embeddings/LLM extraction only after deterministic V1 is stable |
| Prompt layering | Claude Code | `PromptLayer`, `PromptBuilder`, and compatibility `build_prompt()` | Prompts are assembled from stable named layers without provider-specific formatting | Gradually rename older workflow sections to V1 layer names |
| Handoff | Lightweight local design | `backend.agent_runtime.handoff.HandoffWriter` | Handoff is a small Markdown snapshot, not a heavy project manager | Keep it lightweight; add only current workflow, artifacts, and next step |
| Trace/events | Anthropic evals + TraceRoot + Hermes | `TraceRecorder`, local JSONL traces, `EvalRunner`, and workflow progress events | Trace/eval records execution path without becoming a dashboard or monitoring platform | Add LLM-as-judge only after deterministic eval gaps are visible |

## Optimization Gate

Module optimization should start after these two conditions are true:

1. The reference mapping is explicit.
2. More than one academic workflow can run through the same runtime boundary.

Both are now true. Future module work should optimize one boundary at a time and keep the public workflow path runnable after every change.

## Recommended Module Order

1. Memory
   - Current V1 keeps JSON run/project/user snapshots and adds typed SQLite item memory.
   - Search is deterministic and metadata-filtered; prompt injection is bounded by `MemoryContextBuilder`.
   - Add embeddings, LLM extraction, and dedupe only when real workflow records show useful cross-run reuse that deterministic token overlap cannot find.

2. Tools and permissions
   - Current V1 has typed tool schemas, structured `ToolResult`, registry dispatch, and role-scoped permission checks.
   - `LocalToolProvider` exposes allowed tools and denies cross-role execution through `PermissionPolicy`.
   - `MCPToolProvider` is a placeholder behind the same interface; real MCP is worth introducing when local tools are insufficient for paper search, citation, or file operations and permission boundaries are stable.

3. Prompt and harness
   - Current V1 splits prompt layers into stable categories.
   - JSON repair stays conservative: strip fences, extract the first object, and expose repair metadata.
   - The role harness retries only invalid JSON and missing required fields, then returns structured failures.
   - Add trace storage only after structured failures need cross-run analysis.

4. Coordinator and planner
   - Replace simple keyword selection with planner scoring.
   - Keep workflow registry as the allowed action space.
   - Do not let the planner invent unregistered workflows in the first version.
   - LLM-assisted hybrid intent routing is worth introducing when users often omit explicit workflow selection and deterministic routing is low-confidence or ambiguous.
   - Step-level recovery/replan is worth introducing when traces show structured role or tool failures that need a retry/review/abort decision.
   - A full Plan-and-Execute/ReAct loop should stay deferred until traces show that dynamic execution is needed.

5. Trace and evaluation
   - Current V1 persists workflow, role, harness attempt, artifact, handoff, and export events.
   - `TraceRecorder` writes local JSONL and summary files under `agent_artifacts/trace`.
   - `EvalRunner` produces deterministic JSON/Markdown reports from trace and artifact files.
   - Stronger citation checks are worth introducing when source-level grounding becomes an acceptance criterion beyond demos.
   - Evaluator-optimizer loops are worth introducing when reviewer/eval issues are frequent enough that a bounded revise pass improves output quality.
   - Dashboard, OpenTelemetry, and LLM-as-judge remain deferred until deterministic reports expose gaps that require them.

6. Workflow execution
   - Current V1 runs role steps in a fixed, easy-to-debug sequence.
   - Controlled parallel slide build/review is worth introducing when real Paper-PPT runs spend most wall time on independent per-slide generation or review.
   - Dedicated run history/manager UI is worth introducing when users need to browse, compare, or resume many saved runs rather than inspect one result at a time.

## Boundary Rule

Heavy modules are acceptable only when they protect a real boundary:

- Memory can become heavier when it improves context reuse or handoff quality.
- Tools can become heavier when permissions and MCP need a stable contract.
- Prompts can become heavier when layered injection prevents prompt drift.
- Harness can become heavier when repeated external role failures require trace-backed recovery or model fallback.
- Trace/eval can become heavier when deterministic reports expose gaps that require LLM-as-judge or cross-run comparison.
- Coordinator can become heavier when multiple workflows require explainable routing or trace-backed step-level recovery.

Do not add heavy abstractions only because a reference project has them.
