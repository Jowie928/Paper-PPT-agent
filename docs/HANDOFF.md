# Handoff

## Current Goal

Build a small runnable Paper-PPT agent system from clean `origin/main`, using Hermes as the multi-agent topology reference and Claude Code as the harness/tool/permission/memory/prompt reference.

## Baseline

- Implementation branch: `hermes-rebuild-mvp`
- Baseline commit: `origin/main` at `66c19e7d1339ef8c601622e0093a483f0b52f23c`
- Reference-only branch state: previous `main` contains exploratory changes and docs, but code implementation starts from the clean baseline.

## V1 Boundary

- Product path uses an external OpenAI-compatible API through existing `backend.llm.create_provider`.
- Tests use fake clients/runners and must not call the network.
- Backend validates model output and writes artifacts; models do not write files directly.
- Handoff remains this single Markdown file.

## Fixed Role Flow

Researcher -> Storyboarder -> SlideBuilder -> Reviewer -> Exporter

## Active Files

- `backend/agent_runtime/*`
- `backend/workflows/paper_ppt/*`
- `backend/api/schemas.py`
- `backend/api/endpoints/generate.py`
- `backend/orchestrator/pipeline.py`

## Next Step

Execute `docs/superpowers/plans/2026-06-25-agent-runtime-mvp-implementation-plan.md` with TDD.
