# Agent Runtime MVP Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a small runnable Paper-PPT agent system from clean `origin/main`, where the product path uses an external OpenAI-compatible API and tests use fake clients/runners.

**Architecture:** Keep the backend as the control plane. Add a thin `backend/agent_runtime/` harness for task/result/events/prompts/tools/permissions/LLM response parsing, then add a focused `backend/workflows/paper_ppt/` workflow with fixed roles: Researcher -> Storyboarder -> SlideBuilder -> Reviewer -> Exporter. Model output is parsed and validated by the backend; the model never writes files directly.

**Tech Stack:** Python 3.11, FastAPI backend, existing `backend.llm.create_provider` provider abstraction, pytest/pytest-asyncio, existing SVG finalize and PPTX export utilities.

---

## Scope

V1 must be runnable through the existing `/generate` route:

1. Client sends `generation_backend="agent"` with `agent_config.workflow="paper_ppt_mvp"` and `agent_config.runtime="external_api"`.
2. The request must include normal `model_config` credentials. For OpenAI-compatible gateways this means `provider="openai"`, `api_key`, `base_url`, and `model`.
3. Backend parses the paper, builds role prompts, calls the external API role-by-role, parses structured JSON, validates it, and writes artifacts.
4. Backend writes `agent_artifacts/research/findings.json`, `agent_artifacts/storyboard/deck_plan.json`, `agent_artifacts/storyboard/slide_specs.json`, SVG files, notes, review JSON, then exports PPTX.
5. Tests never call the network; they use fake clients and fake role outputs.

V1 intentionally does not implement free-form delegation, persistent memory databases, a heavy handoff subsystem, or a generic DAG engine.

## File Structure

- Create `docs/HANDOFF.md`: lightweight current-state handoff.
- Create `backend/agent_runtime/task.py`: role/task/result/context dataclasses.
- Create `backend/agent_runtime/events.py`: normalized event payloads.
- Create `backend/agent_runtime/prompts.py`: ordered prompt sections.
- Create `backend/agent_runtime/tools.py`: role toolset declarations.
- Create `backend/agent_runtime/permissions.py`: role-scoped permission checks.
- Create `backend/agent_runtime/llm.py`: external role client and strict JSON extraction.
- Create `backend/workflows/paper_ppt/artifacts.py`: artifact paths, writes, reads, validation.
- Create `backend/workflows/paper_ppt/runner.py`: `ExternalApiRoleRunner` and `FakeRoleRunner`.
- Create `backend/workflows/paper_ppt/orchestrator.py`: fixed-role workflow and export integration.
- Modify `backend/api/schemas.py`: add `external_api` runtime and `paper_ppt_mvp` workflow.
- Modify `backend/api/endpoints/generate.py`: require `model_config` for external API agent workflow and skip Claude/Codex login checks.
- Modify `backend/orchestrator/pipeline.py`: dispatch `paper_ppt_mvp` to the new workflow.

## Tasks

- [ ] **Task 1: Handoff and runtime contracts**
  - Write failing tests in `tests/agent_runtime/test_task.py` for `AgentTask`, `AgentResult`, `AgentRunContext`, and `AgentEvent`.
  - Implement `docs/HANDOFF.md`, `backend/agent_runtime/__init__.py`, `task.py`, and `events.py`.
  - Verify: `python -m pytest tests/agent_runtime/test_task.py -q`.
  - Commit: `git add docs/HANDOFF.md backend/agent_runtime tests/agent_runtime/test_task.py && git commit -m "feat: add agent runtime contracts"`.

- [ ] **Task 2: Prompt, tool, permission, and LLM JSON harness**
  - Write failing tests in `tests/agent_runtime/test_prompts.py`, `tests/agent_runtime/test_tools_permissions.py`, and `tests/agent_runtime/test_llm.py`.
  - Implement `PromptSection`, `build_prompt`, role toolsets, `can_use_tool`, `extract_json_object`, and `ProviderRoleModelClient`.
  - Verify: `python -m pytest tests/agent_runtime/test_prompts.py tests/agent_runtime/test_tools_permissions.py tests/agent_runtime/test_llm.py -q`.
  - Commit: `git add backend/agent_runtime tests/agent_runtime && git commit -m "feat: add agent harness boundaries"`.

- [ ] **Task 3: Paper-PPT artifact store**
  - Write failing tests in `tests/workflows/paper_ppt/test_artifacts.py` for run state, research validation, storyboard validation, SVG validation, and review validation.
  - Implement `backend/workflows/__init__.py`, `backend/workflows/paper_ppt/__init__.py`, and `backend/workflows/paper_ppt/artifacts.py`.
  - Verify: `python -m pytest tests/workflows/paper_ppt/test_artifacts.py -q`.
  - Commit: `git add backend/workflows tests/workflows/paper_ppt/test_artifacts.py && git commit -m "feat: add paper ppt artifact store"`.

- [ ] **Task 4: External API role runner**
  - Write failing tests in `tests/workflows/paper_ppt/test_runner.py` for fake runner, external role JSON parsing, slide SVG/notes writes, and missing output failures.
  - Implement `backend/workflows/paper_ppt/runner.py`.
  - Verify: `python -m pytest tests/workflows/paper_ppt/test_runner.py -q`.
  - Commit: `git add backend/workflows/paper_ppt/runner.py tests/workflows/paper_ppt/test_runner.py && git commit -m "feat: add external api role runner"`.

- [ ] **Task 5: Runnable Paper-PPT MVP orchestrator**
  - Write failing tests in `tests/workflows/paper_ppt/test_orchestrator_mvp.py` using `FakeRoleRunner` and `export=False`.
  - Implement `backend/workflows/paper_ppt/orchestrator.py`.
  - Verify: `python -m pytest tests/workflows/paper_ppt/test_orchestrator_mvp.py -q`.
  - Commit: `git add backend/workflows/paper_ppt/orchestrator.py tests/workflows/paper_ppt/test_orchestrator_mvp.py && git commit -m "feat: add paper ppt external api workflow"`.

- [ ] **Task 6: API dispatch**
  - Write failing tests in `tests/api/test_agent_mvp_dispatch.py` for schema validation, missing `model_config`, and pipeline workflow dispatch.
  - Modify `backend/api/schemas.py`, `backend/api/endpoints/generate.py`, and `backend/orchestrator/pipeline.py`.
  - Verify: `python -m pytest tests/api/test_agent_mvp_dispatch.py -q`.
  - Commit: `git add backend/api/schemas.py backend/api/endpoints/generate.py backend/orchestrator/pipeline.py tests/api/test_agent_mvp_dispatch.py && git commit -m "feat: route external api agent workflow"`.

- [ ] **Task 7: Verification**
  - Run: `python -m pytest tests/agent_runtime tests/workflows/paper_ppt tests/api/test_agent_mvp_dispatch.py -q`.
  - Run: `python -c "from backend.workflows.paper_ppt.orchestrator import run_paper_ppt_agent_mvp; print(run_paper_ppt_agent_mvp.__name__)"`.
  - Run: `git status --short`.

## Post-MVP

1. Add reviewer failure -> reviser -> reviewer loop.
2. Add persistent lightweight memory snapshots only when role prompts need them.
3. Add frontend defaults for `paper_ppt_mvp`.
4. Add Anthropic-native role client if OpenAI-compatible gateways are not enough.

## Self-Review

Spec coverage:
- Clean rebuild: worktree is based on `origin/main`.
- Hermes-style topology: fixed role chain with role-scoped tools.
- Claude-Code-style harness boundaries: prompt layering, tool contract, permission checks, backend-owned file writes.
- External API product path: `ExternalApiRoleRunner`.
- Testability: fake client/runner only in tests.

Intentional gaps:
- No general DAG engine.
- No heavy handoff store.
- No free-form multi-agent delegation in V1.
