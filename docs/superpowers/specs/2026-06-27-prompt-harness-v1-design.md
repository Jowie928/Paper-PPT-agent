# Prompt and Harness V1 Design

## Goal

Add a small prompt and role-execution harness layer that makes role prompts, JSON output handling, retry behavior, and failures explicit.

This module should strengthen the external-API path without turning the MVP into a production-grade agent framework.

## References

- Claude Code reference:
  - Prompt layering and permission/harness separation.
  - Structured tool/output schemas from `D:\agent-reference\claude-code-2.1.88\package\sdk-tools.d.ts`.
  - The core idea to borrow is not source code, but the separation between prompt layers, tool contracts, execution modes, and structured failures.
- Current project:
  - `backend.agent_runtime.prompts`
  - `backend.agent_runtime.llm`
  - `backend.workflows.paper_ppt.runner`
  - `backend.academic.runner`
  - These already have a simple prompt builder, JSON extraction, and role-specific payload validation.

## V1 Scope

V1 adds:

- Stable prompt layer names.
- A `PromptBuilder` wrapper around existing `PromptSection` sorting.
- Backward-compatible `build_prompt()` behavior.
- Conservative JSON repair/extraction helpers.
- A retry policy for role JSON completion.
- Structured role failure data.
- Shared harness helper for external API role calls.

V1 improves reliability at the boundary where a model response becomes backend-owned artifacts.

## Non-Goals

V1 does not implement:

- prompt DSL or template language
- multi-model fallback
- agent self-reflection loops
- tool-call loop
- streaming support
- trace database
- telemetry dashboard
- automatic prompt optimization
- generalized workflow engine

## Prompt Layering

Prompt layers should be stable and named.

V1 layer names:

- `system`
- `developer`
- `memory`
- `tools`
- `context`
- `previous_outputs`
- `task`
- `output_contract`

The existing ad-hoc names can still render, but new workflow code should prefer these stable names.

Layer rules:

- Empty layers are omitted.
- Lower priority renders earlier.
- Ties sort by name for deterministic output.
- Rendering stays Markdown-like because current tests and prompts already use that shape.

The output shape remains:

```text
## system

...

## task

...
```

## Prompt Builder

`PromptBuilder` should keep the existing simple mental model:

- input: `PromptSection` objects
- output: a single prompt string
- no hidden global state
- no model-specific formatting

Expected public API:

- `PromptLayer`: small enum or constants for stable layer names
- `PromptSection`: existing dataclass, backward-compatible
- `PromptBuilder.build(sections) -> str`
- `build_prompt(sections) -> str`: compatibility wrapper

The builder should also be able to assert that preferred V1 layers render in canonical order when priorities match defaults.

## JSON Repair and Extraction

Current `extract_json_object()` already:

- removes markdown fences
- scans for the first JSON object
- raises `JsonResponseError` when no object exists

V1 should keep this conservative approach and add small repair metadata:

- `JsonRepairResult`
  - `ok`
  - `payload`
  - `raw_text`
  - `repaired_text`
  - `repair_notes`
  - `error`

Allowed repairs:

- strip Markdown code fences
- strip surrounding prose before/after the first JSON object
- preserve exact parsed object

Not allowed:

- invent missing fields
- rewrite malformed JSON with an LLM
- silently coerce arrays into objects
- hide parsing errors

## Retry Policy

`RetryPolicy` should be intentionally small.

Fields:

- `max_attempts`: default `2`
- `retry_on_invalid_json`: default `True`
- `retry_on_missing_fields`: default `True`

V1 should retry only when:

- the model response contains no parseable JSON object
- the parsed payload fails a required-field check supplied by a role runner

V1 should not retry:

- artifact write errors
- permission errors
- unsupported role errors
- source parsing errors
- export errors

Retry prompt behavior:

- first attempt uses the original prompt
- second attempt appends a short correction section:

```text
## output_correction

Your previous response did not satisfy the JSON contract. Return exactly one valid JSON object with the required fields. Do not include Markdown fences or commentary.
```

## Structured Failures

Role execution failures should become structured data before being collapsed into `AgentResult.error`.

Expected public type:

- `RoleRunFailure`
  - `task_id`
  - `role`
  - `stage`
  - `message`
  - `raw_payload`
  - `metadata`

Stages:

- `json_completion`
- `json_parse`
- `payload_validation`
- `artifact_write`
- `missing_outputs`
- `unsupported_role`

This makes failures easier to explain in interviews and available for reuse when the trace/handoff module is expanded.

## Harness Helper

Add a shared helper around external role JSON calls.

Expected behavior:

1. Receive role, task id, prompt, model, client, retry policy, and optional required fields.
2. Call `client.complete_json()` or a lower-level JSON completion function.
3. Validate required fields when provided.
4. Retry once on invalid JSON or missing required fields.
5. Return a success object with payload and attempt count.
6. Return or raise structured failure on final failure.

The helper should be usable by:

- Paper-PPT `ExternalApiRoleRunner`
- academic text `ExternalApiAcademicRoleRunner`

The current fake runners should stay simple and deterministic.

## Integration Strategy

V1 should not rewrite workflow orchestration.

Paper-PPT integration:

- Keep `_apply_role_payload()` as the role-specific validator/artifact writer.
- Use the harness helper before `_apply_role_payload()`.
- Convert final harness/validation failures into `AgentResult(ok=False, error=..., data={"failure": ...})`.

Academic text integration:

- Require non-empty `markdown`.
- Use the same retry/failure helper for external calls.
- Keep fake runner unchanged except for compatibility with shared failure shape if needed.

Prompt integration:

- Keep existing prompt content mostly unchanged.
- Gradually rename sections toward stable V1 layers.
- Do not change user-visible workflow output solely for naming.

## Error Handling

Errors should stay structured and deterministic:

- invalid JSON -> `RoleRunFailure(stage="json_parse")`
- missing required field -> `RoleRunFailure(stage="payload_validation")`
- role-specific validation error -> `RoleRunFailure(stage="payload_validation")`
- missing expected artifact -> `RoleRunFailure(stage="missing_outputs")`
- handler exception -> `RoleRunFailure(stage="artifact_write")` when it happens during artifact writes

Raw model payload should be stored in failure metadata/data for JSON completion, JSON parse, and payload validation failures, but should not be written to user-facing output artifacts.

## Testing

Required tests:

- prompt builder renders canonical layer order
- empty prompt sections are omitted
- old `build_prompt()` behavior still works
- JSON repair handles fenced JSON
- JSON repair extracts JSON surrounded by prose
- JSON repair fails when no object exists
- retry policy retries invalid JSON once
- retry policy retries missing required fields once
- retry policy does not retry artifact write errors
- Paper-PPT external runner returns structured failure data for invalid payload
- academic external runner returns structured failure data for missing markdown
- existing focused workflow tests still pass

Tests should use fake clients/runners and must not call the network.

## Documentation Updates

After implementation:

- update `docs/AGENT_REFERENCE_MAPPING.md`
- update `docs/HANDOFF.md`
- add a concise interview explanation:

```text
The prompt/harness layer separates prompt assembly from role execution.
Prompts use stable named layers, while the harness owns JSON extraction, conservative repair, retry decisions, and structured failures.
This keeps model behavior constrained without turning the MVP into a full agent framework.
```

## Open Decisions Resolved for V1

- Use Markdown-like prompt rendering, not provider-specific message arrays.
- Keep `build_prompt()` backward-compatible.
- Retry at most once.
- Retry only invalid JSON and missing required model fields.
- Keep role-specific payload validation in existing runners.
- Do not introduce tracing storage in this pass.
