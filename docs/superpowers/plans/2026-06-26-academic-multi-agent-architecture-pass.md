# Academic Multi-Agent Architecture Pass Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn the current Paper-PPT agent MVP into the first workflow on a reusable academic multi-agent runtime.

**Architecture:** Add thin but real runtime boundaries for agent registry, workflow registry, coordinator selection, memory, tool providers, and handoff. Keep Paper-PPT runnable by wiring the existing orchestrator through these services instead of rewriting the whole generation flow.

**Tech Stack:** Python 3.11, existing FastAPI backend, pytest/pytest-asyncio, current `backend.agent_runtime` and `backend.workflows.paper_ppt` modules.

---

## Scope

This pass makes the architecture visible and extensible for interviews without building a production-grade autonomous planner.

The Coordinator is a controlled router:
- It selects a workflow from user intent or `agent_config.workflow`.
- It does not freely generate arbitrary execution graphs.
- It records the selected workflow and agent team in memory/handoff.

The Workflow Engine is a definition/registry layer:
- It defines reusable academic workflows such as `paper_to_ppt`, `paper_summary`, `literature_review`, and `paper_qa`.
- Only `paper_to_ppt` executes end to end in this pass.
- The other workflows are registered placeholders with real agent-team metadata, not executable fake products.

The Runtime Services are thin:
- Agent registry: names, roles, capabilities, tool names.
- Tool provider: local role toolsets now, future MCP provider later.
- Memory store: JSON files under `agent_artifacts/memory`.
- Handoff writer: one Markdown snapshot under `docs/HANDOFF.md` or project-level handoff.

## Tasks

- [ ] **Task 1: Runtime registry and workflow definitions**
  - Tests:
    - `tests/agent_runtime/test_agents_workflow.py`
    - Agent registry can register and retrieve agent definitions.
    - Workflow registry can register and select a workflow by key or intent tag.
    - Workflow definition exposes ordered steps and required agent IDs.
  - Files:
    - `backend/agent_runtime/agents.py`
    - `backend/agent_runtime/workflow.py`

- [ ] **Task 2: Memory, tool provider, and handoff services**
  - Tests:
    - `tests/agent_runtime/test_runtime_services.py`
    - File memory store writes/reads run, project, and user memory.
    - Local tool provider exposes tools through the runtime boundary.
    - Handoff writer writes selected workflow, agent team, artifacts, and next step.
  - Files:
    - `backend/agent_runtime/memory.py`
    - `backend/agent_runtime/tool_provider.py`
    - `backend/agent_runtime/handoff.py`

- [ ] **Task 3: Academic coordinator and definitions**
  - Tests:
    - `tests/academic/test_coordinator.py`
    - Coordinator selects `paper_to_ppt` for PPT intent.
    - Coordinator selects `paper_summary`, `literature_review`, and `paper_qa` for matching academic intents.
    - Academic registry includes reusable agents: coordinator, research, planning, slide, writing, review, retrieval, export.
  - Files:
    - `backend/academic/__init__.py`
    - `backend/academic/agents.py`
    - `backend/academic/coordinator.py`
    - `backend/academic/workflows/__init__.py`
    - `backend/academic/workflows/definitions.py`

- [ ] **Task 4: Wire Paper-PPT through runtime services**
  - Tests:
    - Extend `tests/workflows/paper_ppt/test_orchestrator_mvp.py`.
    - Paper-PPT orchestrator writes memory and project handoff.
    - Orchestrator uses coordinator-selected workflow metadata when present.
  - Files:
    - Modify `backend/workflows/paper_ppt/orchestrator.py`
    - Modify `backend/api/endpoints/generate.py` or `backend/orchestrator/pipeline.py` only if dispatch needs coordinator metadata.

- [ ] **Task 5: Verification**
  - Run:
    - `python -m pytest tests/agent_runtime tests/academic tests/workflows/paper_ppt tests/api/test_agent_mvp_dispatch.py -q --basetemp=.pytest_tmp`
    - `python scripts/run_paper_ppt_agent_smoke.py --fake --num-pages 1`
    - `git status --short`

## Self-Review

This plan keeps the main architecture extensible without adding heavy autonomous planning. It makes multi-agent structure explicit enough to explain in an interview and keeps the current Paper-PPT MVP runnable.
