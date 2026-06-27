# Handoff

## Current Goal

Build a small runnable academic multi-agent system from clean `origin/main`, using Hermes as the multi-agent topology reference and Claude Code as the harness/tool/permission/memory/prompt reference.

## Baseline

- Implementation branch: `hermes-rebuild-mvp`
- Worktree: `D:\Paper-PPT-agent\.worktrees\hermes-rebuild`
- Baseline commit: `origin/main` at `66c19e7d1339ef8c601622e0093a483f0b52f23c`
- Reference-only sources:
  - Hermes: `D:\agent-reference\hermes-agent`
  - Claude Code: `D:\agent-reference\claude-code-2.1.88`

## Architecture Boundary

- Product path uses an external OpenAI-compatible API through existing `backend.llm.create_provider`.
- Tests use fake clients/runners and must not call the network.
- Backend validates model output and writes artifacts; models do not write files directly.
- Coordinator selects from registered workflows; it does not invent arbitrary graphs yet.
- Handoff remains lightweight Markdown.
- Claude Code source is reference-only; do not copy source.

## Implemented Runtime Pieces

- Agent registry: `backend/agent_runtime/agents.py`
- Workflow registry: `backend/agent_runtime/workflow.py`
- Memory stores:
  - `backend.agent_runtime.memory.FileMemoryStore` for run/project/user JSON snapshots.
  - `backend.agent_runtime.memory.SQLiteMemoryService` for typed searchable runtime memory.
  - `backend.agent_runtime.memory_context.MemoryContextBuilder` for bounded prompt injection.
- Tool provider: `backend/agent_runtime/tool_provider.py`
- Permission boundary: `backend/agent_runtime/permissions.py`
- Prompt builder: `backend/agent_runtime/prompts.py`
- Role execution harness: `backend/agent_runtime/harness.py`
- Handoff writer: `backend/agent_runtime/handoff.py`
- Academic coordinator: `backend/academic/coordinator.py`
- Academic text workflow runner: `backend/academic/runner.py`
- Paper-PPT workflow runner: `backend/workflows/paper_ppt/orchestrator.py`

## Runnable Workflows

- `paper_to_ppt`: role flow `Researcher -> Storyboarder -> SlideBuilder -> Reviewer -> Exporter`
- `paper_summary`: role flow `Researcher -> Writing Agent -> Reviewer`
- `literature_review`: role flow `Retrieval Agent -> Researcher -> Writing Agent -> Reviewer`
- `paper_qa`: role flow `Retrieval Agent -> Researcher -> Writing Agent -> Reviewer`

## Memory Module V1

- Reference shape:
  - mem0: lifecycle API (`add`, `search`, `get`, `get_all`, `update`, `delete`, `history`) and metadata filters.
  - Akashic: typed memory semantics (`profile`, `preference`, `procedure`, `event`, plus project-specific `artifact`, `failure`, `review`).
  - Claude Code: runtime service boundary and bounded prompt-layer injection.
- Storage:
  - JSON snapshots remain in `agent_artifacts/memory/<scope>.json`.
  - Typed memory lives in `agent_artifacts/memory/memory.db`.
- Runtime use:
  - Academic text workflows inject bounded memory context when relevant memories exist.
  - Academic text workflows write `artifact` memory after successful output.
  - Paper-PPT writes a minimal `artifact` memory after PPTX export.
- Deferred intentionally:
  - embeddings
  - vector DB
  - LLM memory extraction
  - reranking
  - dashboard/telemetry

## Tools and Permissions V1

- Reference shape:
  - Hermes: registry, toolsets, availability boundary, centralized dispatch.
  - Claude Code: typed tool input/output contracts, permission modes, MCP-shaped extension points.
- Runtime types:
  - `ToolDefinition`: name, description, input/output schemas, provider, toolset, side effect, artifact kinds.
  - `ToolResult`: structured success/failure result with data, error, artifacts, and metadata.
  - `ToolRegistry`: explicit local registration and dispatch with structured error wrapping.
  - `PermissionPolicy`: role-scoped allow/deny checks outside prompts.
  - `LocalToolProvider`: exposes only allowed local tool definitions and denies cross-role execution.
  - `MCPToolProvider`: V1 placeholder behind the same provider interface; no real MCP connection yet.
- Runtime use:
  - Existing runners still ask for role-scoped tools through `LocalToolProvider.tools_for_role()`.
  - New provider API also supports `available_tools()`, `get_tool()`, and `execute()`.
- Deferred intentionally:
  - real MCP server discovery
  - OS sandboxing
  - interactive approval prompts
  - plugin/tool marketplace
  - routing every Paper-PPT stage through tool execution

## Prompt and Harness V1

- Reference shape:
  - Claude Code: prompt/harness separation, explicit output contracts, and structured boundary failures.
  - Hermes: role execution remains a reusable boundary rather than logic hidden inside one workflow.
- Runtime types:
  - `PromptLayer`: stable V1 layers for `system`, `developer`, `memory`, `tools`, `context`, `previous_outputs`, `task`, and `output_contract`.
  - `PromptBuilder`: deterministic Markdown-like prompt assembly with empty-section omission.
  - `JsonRepairResult`: conservative JSON extraction metadata; no LLM rewrite and no invented fields.
  - `RetryPolicy`: default two attempts, retrying only invalid JSON and missing required fields.
  - `RoleRunFailure`: structured failure data with task id, role, stage, message, raw payload, and metadata.
  - `run_role_json_completion`: shared external-role helper used by Paper-PPT and academic text runners.
- Interview explanation:
  - The prompt/harness layer separates prompt assembly from role execution.
  - Prompts use stable named layers, while the harness owns JSON extraction, conservative repair, retry decisions, and structured failures.
  - This keeps model behavior constrained without turning the MVP into a full agent framework.
- Deferred intentionally:
  - prompt DSL
  - multi-model fallback
  - tool-call loop
  - streaming
  - trace database
  - telemetry dashboard

## Smoke Commands

Fake Paper-PPT export:

```powershell
python scripts/run_paper_ppt_agent_smoke.py --fake --num-pages 1
```

External Paper-PPT smoke:

```powershell
$env:PAPER_PPT_AGENT_API_KEY = "<key>"
$env:PAPER_PPT_AGENT_MODEL = "<model>"
$env:PAPER_PPT_AGENT_BASE_URL = "<optional-openai-compatible-base-url>"
python scripts/run_paper_ppt_agent_smoke.py --source path\to\paper.pdf --source-type pdf --num-pages 1
```

Focused test set:

```powershell
python -m pytest tests/agent_runtime tests/academic tests/workflows/paper_ppt tests/api/test_agent_mvp_dispatch.py -q --basetemp=.pytest_tmp
```

## Latest Verification

- `python -m pytest tests/agent_runtime tests/academic tests/workflows/paper_ppt tests/api/test_agent_mvp_dispatch.py -q --basetemp=.pytest_tmp`
- Result: `83 passed`.
- Paper-PPT fake smoke:
  - Command: `python scripts/run_paper_ppt_agent_smoke.py --fake --num-pages 1 --project-dir .pytest_tmp\paper-ppt-tools-smoke`
  - Result: exported `.pytest_tmp\paper-ppt-tools-smoke\exports\presentation_agent_mvp.pptx`
  - Memory DB: `.pytest_tmp\paper-ppt-tools-smoke\agent_artifacts\memory\memory.db`
- Note: the first smoke attempt under `.pytest_tmp` hit Windows ACL `PermissionError`; the elevated rerun completed successfully.

## Reference Mapping

See `docs/AGENT_REFERENCE_MAPPING.md`.

## Module Optimization Status

The project is ready for module-by-module optimization because:

1. Reference mapping is explicit.
2. More than one academic workflow runs through the same runtime boundary.
3. Memory V1 now has typed storage, deterministic retrieval, history, and bounded prompt injection.
4. Prompt/Harness V1 now gives external API role calls stable prompt layers, JSON repair metadata, retry policy, and structured failures.

Recommended next module: coordinator/planner or trace/evaluation, depending on whether the next interview story should emphasize routing intelligence or observability.

## Next Step

Pick the next module optimization pass and keep it scoped to one boundary.
