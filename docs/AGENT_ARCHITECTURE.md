# Agent Architecture

## What This System Is

This branch builds a small academic multi-agent runtime. Paper-PPT remains the production-shaped deck workflow, while the academic text workflows are the compact demonstration path for coordinator, planner, memory, tools, trace, eval, and handoff.

The goal is not to clone Hermes or Claude Code. They are reference systems for boundaries: how to separate agents, workflows, tools, permissions, prompts, memory, and execution traces so the project is explainable and can keep evolving module by module.

## Runtime Flow

1. The request enters an allowed workflow space.
2. The coordinator and planner select a registered workflow.
3. Each role receives a scoped task, prompt context, memory context, and tool list.
4. The role runner returns structured Markdown payloads.
5. Artifact writes go through `ToolExecutor`.
6. Trace records workflow, role, tool, artifact, handoff, and eval-relevant events.
7. Eval reads the generated project directory and checks path, artifacts, and structured failures.

## Hermes-Inspired Boundaries

- Agent definitions live in registries.
- Workflows are registered execution paths.
- Coordinator/planner logic is separate from role execution.
- Tool providers are swappable behind a common boundary.

These ideas let the project add more academic operations later without turning each feature into a one-off workflow function.

## Claude Code-Inspired Boundaries

- Prompts are layered.
- The harness owns JSON extraction, retry, and structured failures.
- Tool permissions are code-owned, not prompt-owned.
- Memory is injected through bounded context, not through unbounded transcript replay.

These ideas keep model output constrained. The model can propose content, but the runtime owns validation, artifact writes, permissions, and traceability.

## Where The System Is Intentionally Heavier

The heavier boundaries are tools, memory, prompt/harness, trace/eval, and coordinator/planner.

Each protects a real interview-relevant system concern:

- tools enforce what each role can do
- memory gives future runs reusable context without relying on one giant prompt
- prompt/harness makes model IO testable
- trace/eval lets us inspect both process and result
- coordinator/planner keeps routing explainable as workflows grow

## Where The System Is Intentionally Light

Handoff is a Markdown snapshot. Eval is deterministic. MCP is a placeholder behind the provider interface. There is no dashboard, no LLM-as-judge default, and no arbitrary agent graph invention.

This is deliberate. V1 should be strong enough to explain in an interview, but small enough that every boundary can be defended from the code.

## Demo Command

```powershell
python scripts\run_academic_agent_demo.py --workflow paper_summary --project-dir .pytest_tmp\academic-demo
python -m backend.agent_runtime.eval --project-dir .pytest_tmp\academic-demo
```

Inspect:

- `.pytest_tmp\academic-demo\agent_artifacts\outputs\paper_summary.md`
- `.pytest_tmp\academic-demo\agent_artifacts\HANDOFF.md`
- `.pytest_tmp\academic-demo\agent_artifacts\trace\events.jsonl`
- `.pytest_tmp\academic-demo\agent_artifacts\eval\eval_report.md`

## Current V1 Limits

- The planner selects among registered workflows; it does not invent new workflows.
- Fake demo mode proves architecture, not model quality.
- External API mode still depends on provider behavior and JSON compliance.
- Paper-PPT artifact writes are not yet fully routed through `ToolExecutor`.
