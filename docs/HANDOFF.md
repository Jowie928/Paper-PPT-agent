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
- Memory store: `backend/agent_runtime/memory.py`
- Tool provider: `backend/agent_runtime/tool_provider.py`
- Permission boundary: `backend/agent_runtime/permissions.py`
- Prompt builder: `backend/agent_runtime/prompts.py`
- Handoff writer: `backend/agent_runtime/handoff.py`
- Academic coordinator: `backend/academic/coordinator.py`
- Academic text workflow runner: `backend/academic/runner.py`
- Paper-PPT workflow runner: `backend/workflows/paper_ppt/orchestrator.py`

## Runnable Workflows

- `paper_to_ppt`: role flow `Researcher -> Storyboarder -> SlideBuilder -> Reviewer -> Exporter`
- `paper_summary`: role flow `Researcher -> Writing Agent -> Reviewer`
- `literature_review`: role flow `Retrieval Agent -> Researcher -> Writing Agent -> Reviewer`
- `paper_qa`: role flow `Retrieval Agent -> Researcher -> Writing Agent -> Reviewer`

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
- Result: `55 passed`.
- Paper-PPT fake smoke:
  - Command: `python scripts/run_paper_ppt_agent_smoke.py --fake --num-pages 1 --project-dir .pytest_tmp\paper-ppt-agent-smoke`
  - Result: exported `.pytest_tmp\paper-ppt-agent-smoke\exports\presentation_agent_mvp.pptx`
- Academic summary fake smoke:
  - Workflow: `paper_summary`
  - Result: exported `.pytest_tmp\academic-summary-smoke\agent_artifacts\outputs\paper_summary.md`
- Note: smoke commands required elevated execution in this Windows sandbox because direct writes to temporary workspace directories returned ACL permission errors.

## Reference Mapping

See `docs/AGENT_REFERENCE_MAPPING.md`.

## Module Optimization Start Point

The project is ready to begin module-by-module optimization after this baseline:

1. Reference mapping is explicit.
2. More than one academic workflow runs through the same runtime boundary.

Recommended first module: memory.

## Next Step

Start the memory module optimization pass:

- Define expected run/project/user memory behavior.
- Add summary and retrieval APIs on top of the current JSON file store.
- Keep storage simple until the contract is stable.
