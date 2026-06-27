# Prompt Harness V1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a small prompt and role-execution harness layer for stable prompt layers, conservative JSON handling, one retry, and structured role failures.

**Architecture:** Keep prompt assembly, JSON extraction, retry decisions, and role-specific artifact writes separated. `backend.agent_runtime.harness` owns model-call retries and failure data, while the existing Paper-PPT and academic runners keep their domain validation and artifact writing.

**Tech Stack:** Python dataclasses, async pytest, existing `AgentTask`/`AgentResult`, existing fake clients and runners.

---

### Task 1: Prompt Layers and Builder

**Files:**
- Modify: `backend/agent_runtime/prompts.py`
- Modify: `backend/agent_runtime/__init__.py`
- Test: `tests/agent_runtime/test_prompts.py`

- [x] **Step 1: Write failing prompt tests**

Add tests that import `PromptBuilder`, `PromptLayer`, `PromptSection`, and `build_prompt`. The tests verify canonical V1 layer order, empty section omission, and backward-compatible `build_prompt()` output.

Run: `python -m pytest tests\agent_runtime\test_prompts.py -q --basetemp=.pytest_tmp`

Observed: failed first because `PromptBuilder` and `PromptLayer` were not implemented.

- [x] **Step 2: Implement prompt builder**

Implemented:

```python
class PromptLayer(StrEnum):
    SYSTEM = "system"
    DEVELOPER = "developer"
    MEMORY = "memory"
    TOOLS = "tools"
    CONTEXT = "context"
    PREVIOUS_OUTPUTS = "previous_outputs"
    TASK = "task"
    OUTPUT_CONTRACT = "output_contract"
```

Added default priorities for those layers, `PromptBuilder.build()`, and kept `build_prompt(sections)` as a compatibility wrapper.

- [x] **Step 3: Verify prompt tests**

Run: `python -m pytest tests\agent_runtime\test_prompts.py -q --basetemp=.pytest_tmp`

Observed: `5 passed`.

### Task 2: JSON Repair, Retry Policy, and Harness

**Files:**
- Modify: `backend/agent_runtime/llm.py`
- Create: `backend/agent_runtime/harness.py`
- Modify: `backend/agent_runtime/__init__.py`
- Test: `tests/agent_runtime/test_llm.py`
- Test: `tests/agent_runtime/test_harness.py`

- [x] **Step 1: Write failing JSON repair tests**

Added tests for `repair_json_object()` covering fenced JSON, prose-wrapped JSON, and missing JSON failure.

Run: `python -m pytest tests\agent_runtime\test_llm.py -q --basetemp=.pytest_tmp`

Observed: failed first because `repair_json_object()` and `JsonRepairResult` were not implemented.

- [x] **Step 2: Write failing harness tests**

Created `tests/agent_runtime/test_harness.py` with fake async clients covering invalid JSON retry, missing required field retry, and final structured failures.

Run: `python -m pytest tests\agent_runtime\test_harness.py -q --basetemp=.pytest_tmp`

Observed: failed first because `backend.agent_runtime.harness` did not exist.

- [x] **Step 3: Implement JSON repair and harness**

Implemented `JsonRepairResult`, `repair_json_object()`, `RetryPolicy`, `RoleRunFailure`, `RoleJsonCompletionResult`, `role_failure_to_dict()`, and `run_role_json_completion()`.

The retry correction section is:

```text
## output_correction

Your previous response did not satisfy the JSON contract. Return exactly one valid JSON object with the required fields. Do not include Markdown fences or commentary.
```

- [x] **Step 4: Verify JSON and harness tests**

Run: `python -m pytest tests\agent_runtime\test_llm.py tests\agent_runtime\test_harness.py -q --basetemp=.pytest_tmp`

Observed: `11 passed`.

### Task 3: Runner Integration

**Files:**
- Modify: `backend/workflows/paper_ppt/runner.py`
- Modify: `backend/academic/runner.py`
- Test: `tests/workflows/paper_ppt/test_runner.py`
- Test: `tests/academic/test_academic_runner.py`

- [x] **Step 1: Write failing Paper-PPT runner tests**

Added tests for structured `payload_validation`, `missing_outputs`, and `artifact_write` failures.

Run: `python -m pytest tests\workflows\paper_ppt\test_runner.py -q --basetemp=.pytest_tmp`

Observed: failed first because failures were not structured and `retry_policy` was not injectable.

- [x] **Step 2: Write failing academic runner test**

Added tests for missing `markdown` retry success and missing `markdown` structured failure when retries are disabled.

Run: `python -m pytest tests\academic\test_academic_runner.py -q --basetemp=.pytest_tmp`

Observed: failed first because the academic runner did not use the shared harness.

- [x] **Step 3: Implement runner integration**

Used `run_role_json_completion()` in `ExternalApiRoleRunner` and `ExternalApiAcademicRoleRunner`. Kept `_apply_role_payload()` as the Paper-PPT validator/artifact writer. Converted validation exceptions to `RoleRunFailure(stage="payload_validation")`, missing expected files to `stage="missing_outputs"`, and artifact write exceptions to `stage="artifact_write"`.

- [x] **Step 4: Verify runner tests**

Run: `python -m pytest tests\workflows\paper_ppt\test_runner.py tests\academic\test_academic_runner.py -q --basetemp=.pytest_tmp`

Observed: `10 passed`; after adding the artifact write no-retry coverage, `tests\workflows\paper_ppt\test_runner.py` reported `6 passed`.

### Task 4: Documentation, Full Verification, and Commit

**Files:**
- Modify: `docs/AGENT_REFERENCE_MAPPING.md`
- Modify: `docs/HANDOFF.md`

- [x] **Step 1: Update documentation**

Added the interview explanation:

```text
The prompt/harness layer separates prompt assembly from role execution.
Prompts use stable named layers, while the harness owns JSON extraction, conservative repair, retry decisions, and structured failures.
This keeps model behavior constrained without turning the MVP into a full agent framework.
```

Also documented the Claude Code prompt/harness separation and Hermes role execution boundary mapping.

- [x] **Step 2: Run focused tests**

Run: `python -m pytest tests\agent_runtime tests\academic tests\workflows\paper_ppt tests\api\test_agent_mvp_dispatch.py -q --basetemp=.pytest_tmp`

Observed: `83 passed`.

- [x] **Step 3: Run Paper-PPT fake smoke**

Run: `python scripts\run_paper_ppt_agent_smoke.py --fake --num-pages 1 --project-dir .pytest_tmp\paper-ppt-tools-smoke`

Observed: initial non-elevated run hit Windows ACL `PermissionError`; elevated rerun exited 0 and wrote `.pytest_tmp\paper-ppt-tools-smoke\exports\presentation_agent_mvp.pptx`.

- [x] **Step 4: Commit**

Run:

```bash
git add -f tests/agent_runtime/test_harness.py tests/agent_runtime/test_llm.py tests/agent_runtime/test_prompts.py tests/workflows/paper_ppt/test_runner.py tests/academic/test_academic_runner.py
git add backend/agent_runtime/prompts.py backend/agent_runtime/llm.py backend/agent_runtime/harness.py backend/agent_runtime/__init__.py backend/workflows/paper_ppt/runner.py backend/academic/runner.py docs/AGENT_REFERENCE_MAPPING.md docs/HANDOFF.md docs/superpowers/plans/2026-06-27-prompt-harness-v1-implementation.md
git commit -m "feat: add prompt harness retry layer"
```

Observed: commit step is completed by the commit that includes this plan.
