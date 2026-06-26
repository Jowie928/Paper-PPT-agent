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

## Smoke Commands

Fake end-to-end export:

```powershell
python scripts/run_paper_ppt_agent_smoke.py --fake --num-pages 1
```

External API smoke uses environment variables:

```powershell
$env:PAPER_PPT_AGENT_API_KEY = "<key>"
$env:PAPER_PPT_AGENT_MODEL = "<model>"
$env:PAPER_PPT_AGENT_BASE_URL = "<optional-openai-compatible-base-url>"
python scripts/run_paper_ppt_agent_smoke.py --source path\to\paper.pdf --source-type pdf --num-pages 1
```

If `--source` is omitted, the smoke flow skips paper parsing and exercises the role workflow only.

## Latest Verification

- `python -m pytest tests/agent_runtime tests/workflows/paper_ppt tests/api/test_agent_mvp_dispatch.py -q --basetemp=.pytest_tmp`
- Result: 35 passed.
- Fake smoke export produced `workspaces/paper-ppt-agent-smoke/exports/presentation_agent_mvp.pptx`.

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
