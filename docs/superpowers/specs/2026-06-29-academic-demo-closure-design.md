# Academic Demo Closure Design

## Goal

Add a small runnable academic multi-agent demo path that proves the current architecture works end to end without requiring API keys.

The demo should show the full system path:

1. workflow selection by coordinator/planner
2. role-by-role academic agent execution
3. artifact writes through the tool runtime
4. memory, trace, eval, and handoff outputs
5. a concise architecture document for interview explanation

## Recommended Approach

Use a dedicated CLI script, `scripts/run_academic_agent_demo.py`, as the runnable entry.

This is preferred over changing the main API or extending the Paper-PPT smoke script because it keeps the demo boundary clear:

- Paper-PPT remains the production-shaped PPT workflow.
- Academic text workflows become the compact architecture demonstration.
- The CLI can default to fake role execution, so the system is runnable in tests and interviews without network access.
- External API execution can still be enabled explicitly for realistic model runs.

## Alternatives Considered

### Extend the existing Paper-PPT smoke script

This would reuse CLI conventions, but it mixes text workflows with the PPT smoke path and makes the demo harder to explain.

### Add a frontend/API demo route first

This would be more product-like, but it touches more surface area and distracts from the architecture closure. It can come later after the CLI path is stable.

## CLI Behavior

The script should support:

- `--workflow`: one of `paper_summary`, `literature_review`, `paper_qa`; default `paper_summary`
- `--instruction`: optional user request
- `--project-dir`: output directory; default `workspaces/academic-agent-demo`
- `--source` and `--source-type`: optional paper source input
- `--external`: use the external API role runner instead of the fake runner
- provider/model/key flags and environment fallbacks for external runs
- `--skip-eval`: skip deterministic eval when only generating artifacts is desired

Default mode is fake execution. This is intentional because the first demo target is "can run locally now", not "must call a model".

The script should print progress events in the same style as the Paper-PPT smoke script, then print stable final paths:

- `workflow_id`
- `output_path`
- `project_dir`
- `handoff_path`
- `trace_path`
- `eval_errors`
- `eval_report`

If eval runs and fails, the CLI should return exit code `1`.

## Architecture Document

Add `docs/AGENT_ARCHITECTURE.md` as the interview-ready explanation.

It should cover:

- the main runtime flow
- which parts are inspired by Hermes
- which parts are inspired by Claude Code
- why handoff stays light
- where complexity is intentionally heavier, and why
- current V1 limitations
- how to run the demo and inspect outputs

The document should not duplicate every implementation detail from `docs/HANDOFF.md`. It should be the readable architecture narrative.

## Testing

Use TDD for the CLI:

- A subprocess test should run the demo in fake mode and assert:
  - exit code is `0`
  - Markdown output exists
  - handoff exists
  - trace exists
  - eval report exists
  - stdout includes `eval_errors=0`
- A focused parser/default behavior test is unnecessary unless the CLI grows more complex.

Full regression remains:

```powershell
python -m pytest tests\agent_runtime tests\academic tests\workflows\paper_ppt tests\api\test_agent_mvp_dispatch.py -q --basetemp=.pytest_tmp
```

## Scope Boundaries

Do not add:

- a frontend view
- new workflow types
- new memory algorithms
- real MCP execution
- LLM-as-judge eval
- a dashboard

The purpose is to make the existing architecture demonstrable, not to add another framework layer.

## Acceptance Criteria

- A single command can run an academic multi-agent workflow locally without network access.
- The command writes artifact, memory, trace, eval, and handoff outputs.
- The architecture document explains the system in interview-friendly language.
- Existing tests and Paper-PPT smoke/eval remain green.
