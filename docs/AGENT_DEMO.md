# Academic Agent Demo

This demo is the lightweight end-to-end path for the academic multi-agent runtime.
It is meant for local verification and interview explanation, not for benchmarking model quality.

## Run Locally

Fake mode is the default and does not require an API key:

```powershell
python scripts\run_academic_agent_demo.py --workflow paper_summary
```

The command runs the academic workflow, writes artifacts, then runs deterministic eval.

Supported workflows:

- `paper_summary`
- `literature_review`
- `paper_qa`

You can choose an explicit output directory:

```powershell
python scripts\run_academic_agent_demo.py --workflow literature_review --project-dir workspaces\academic-literature-demo
```

## What It Exercises

The demo touches the main agent architecture boundaries:

1. coordinator and planner choose a registered workflow
2. role agents execute in sequence
3. prompt and memory context are assembled for each role
4. artifact writes go through `ToolExecutor`
5. trace records workflow, role, tool, artifact, and handoff events
6. eval checks the generated trace and artifacts
7. handoff summarizes the run for the next session

## Inspect Outputs

For the default run, inspect:

- `workspaces\academic-agent-demo\agent_artifacts\outputs\paper_summary.md`
- `workspaces\academic-agent-demo\agent_artifacts\HANDOFF.md`
- `workspaces\academic-agent-demo\agent_artifacts\trace\events.jsonl`
- `workspaces\academic-agent-demo\agent_artifacts\trace\summary.json`
- `workspaces\academic-agent-demo\agent_artifacts\eval\eval_report.md`

The CLI prints `eval_errors=0` when deterministic eval passes.

## External API Mode

External mode uses the existing provider path and requires a model and API key:

```powershell
$env:PAPER_PPT_AGENT_API_KEY = "<key>"
$env:PAPER_PPT_AGENT_MODEL = "<model>"
python scripts\run_academic_agent_demo.py --external --workflow paper_summary
```

Use fake mode first when validating architecture changes. External mode is useful after the deterministic path is stable.

## Architecture Notes

See `docs/AGENT_ARCHITECTURE.md` for the interview-level architecture explanation and `docs/AGENT_REFERENCE_MAPPING.md` for the Hermes / Claude Code reference mapping.
