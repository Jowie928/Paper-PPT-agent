# Academic Demo Closure Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a runnable academic multi-agent demo CLI and a concise architecture document for interview explanation.

**Architecture:** The CLI wraps the existing `run_academic_workflow()` runner instead of adding a new workflow engine. Fake execution is the default so the demo works without network access; external API execution remains opt-in. Eval is run against the generated project directory so trace, artifact, and failure-stage behavior are visible immediately.

**Tech Stack:** Python argparse, asyncio, existing academic runner, existing EvalRunner, pytest subprocess tests, Markdown docs.

---

## File Structure

- Create: `scripts/run_academic_agent_demo.py`
  - CLI entry for academic workflows.
  - Builds a simple request object.
  - Runs `run_academic_workflow()`.
  - Prints progress and stable artifact paths.
  - Runs deterministic eval unless `--skip-eval` is passed.
- Create: `tests/academic/test_academic_demo_cli.py`
  - Subprocess test for fake demo execution.
- Create: `docs/AGENT_ARCHITECTURE.md`
  - Interview-readable architecture narrative.
- Modify: `docs/HANDOFF.md`
  - Add the new demo command to smoke commands and update latest verification after running tests.

---

### Task 1: Academic Demo CLI

**Files:**
- Create: `tests/academic/test_academic_demo_cli.py`
- Create: `scripts/run_academic_agent_demo.py`

- [ ] **Step 1: Write failing CLI test**

Create `tests/academic/test_academic_demo_cli.py`:

```python
import subprocess
import sys
from pathlib import Path


def test_academic_demo_cli_runs_fake_workflow_and_eval(tmp_path: Path) -> None:
    project_dir = tmp_path / "academic-demo"

    result = subprocess.run(
        [
            sys.executable,
            "scripts/run_academic_agent_demo.py",
            "--workflow",
            "paper_summary",
            "--instruction",
            "Summarize the paper for a systems interview demo.",
            "--project-dir",
            str(project_dir),
        ],
        check=False,
        capture_output=True,
        text=True,
    )

    output_path = project_dir / "agent_artifacts" / "outputs" / "paper_summary.md"
    handoff_path = project_dir / "agent_artifacts" / "HANDOFF.md"
    trace_path = project_dir / "agent_artifacts" / "trace" / "events.jsonl"
    eval_report = project_dir / "agent_artifacts" / "eval" / "eval_report.md"

    assert result.returncode == 0, result.stderr
    assert output_path.exists()
    assert handoff_path.exists()
    assert trace_path.exists()
    assert eval_report.exists()
    assert "workflow_id=paper_summary" in result.stdout
    assert f"output_path={output_path}" in result.stdout
    assert "eval_errors=0" in result.stdout
```

- [ ] **Step 2: Run failing CLI test**

Run:

```powershell
python -m pytest tests\academic\test_academic_demo_cli.py -q --basetemp=.pytest_tmp
```

Expected: fail because `scripts/run_academic_agent_demo.py` does not exist.

- [ ] **Step 3: Implement CLI script**

Create `scripts/run_academic_agent_demo.py`:

```python
from __future__ import annotations

import argparse
import asyncio
import os
from pathlib import Path
import sys
from types import SimpleNamespace

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.academic.runner import FakeAcademicRoleRunner, run_academic_workflow
from backend.agent_runtime.eval import EvalRunner


WORKFLOWS = ("paper_summary", "literature_review", "paper_qa")


async def _main() -> int:
    parser = argparse.ArgumentParser(description="Run the academic multi-agent demo flow.")
    parser.add_argument("--workflow", choices=WORKFLOWS, default="paper_summary")
    parser.add_argument("--instruction", default="")
    parser.add_argument("--project-dir", type=Path, default=Path("workspaces/academic-agent-demo"))
    parser.add_argument("--source", type=Path, default=None)
    parser.add_argument("--source-type", choices=["pdf", "latex"], default=None)
    parser.add_argument("--external", action="store_true", help="Use external API execution.")
    parser.add_argument("--provider", default=os.getenv("PAPER_PPT_AGENT_PROVIDER", "openai"))
    parser.add_argument("--model", default=os.getenv("PAPER_PPT_AGENT_MODEL", "fake"))
    parser.add_argument("--api-key", default=os.getenv("PAPER_PPT_AGENT_API_KEY", ""))
    parser.add_argument("--base-url", default=os.getenv("PAPER_PPT_AGENT_BASE_URL"))
    parser.add_argument("--skip-eval", action="store_true")
    args = parser.parse_args()

    request = SimpleNamespace(
        job_id=f"academic-demo-{args.workflow}",
        instruction=args.instruction or _default_instruction(args.workflow),
        agent_config={"runtime": "external_api", "workflow": args.workflow},
        file_path=args.source,
        source_type=args.source_type,
        provider=args.provider,
        model=args.model,
        api_key=args.api_key,
        base_url=args.base_url,
    )

    runner = None if args.external else FakeAcademicRoleRunner()
    final_event = None
    async for event in run_academic_workflow(
        request,
        project_dir=args.project_dir,
        runner=runner,
    ):
        final_event = event
        print(f"{event.stage}:{event.status}:{event.progress:.2f}:{event.message}")

    project_dir = args.project_dir.resolve()
    output_path = ""
    workflow_id = args.workflow
    if final_event and final_event.data:
        workflow_id = str(final_event.data.get("workflow_id") or workflow_id)
        output_path = str(final_event.data.get("output_path") or "")

    print(f"workflow_id={workflow_id}")
    if output_path:
        print(f"output_path={output_path}")
    print(f"project_dir={project_dir}")
    print(f"handoff_path={project_dir / 'agent_artifacts' / 'HANDOFF.md'}")
    print(f"trace_path={project_dir / 'agent_artifacts' / 'trace' / 'events.jsonl'}")

    if args.skip_eval:
        return 0

    report = EvalRunner(project_dir).evaluate()
    _, report_md = EvalRunner(project_dir).write_report(report)
    errors = int(report.summary.get("errors") or 0)
    print(f"eval_errors={errors}")
    print(f"eval_report={report_md}")
    return 0 if report.passed else 1


def _default_instruction(workflow_id: str) -> str:
    if workflow_id == "literature_review":
        return "Create a concise literature review around the paper topic."
    if workflow_id == "paper_qa":
        return "Answer the user's academic question using the paper context."
    return "Summarize the paper's problem, method, evidence, and contribution."


if __name__ == "__main__":
    raise SystemExit(asyncio.run(_main()))
```

- [ ] **Step 4: Run CLI test**

Run:

```powershell
python -m pytest tests\academic\test_academic_demo_cli.py -q --basetemp=.pytest_tmp
```

Expected: pass.

- [ ] **Step 5: Commit CLI slice**

Run:

```powershell
git add scripts\run_academic_agent_demo.py
git add -f tests\academic\test_academic_demo_cli.py
git commit -m "feat: add academic agent demo cli"
```

---

### Task 2: Architecture Narrative

**Files:**
- Create: `docs/AGENT_ARCHITECTURE.md`
- Modify: `docs/HANDOFF.md`

- [ ] **Step 1: Write architecture doc**

Create `docs/AGENT_ARCHITECTURE.md` with these sections:

```markdown
# Agent Architecture

## What This System Is

This branch builds a small academic multi-agent runtime. Paper-PPT remains the production-shaped deck workflow, while the academic text workflows are the compact demonstration path for coordinator, planner, memory, tools, trace, eval, and handoff.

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

## Claude Code-Inspired Boundaries

- Prompts are layered.
- The harness owns JSON extraction, retry, and structured failures.
- Tool permissions are code-owned, not prompt-owned.
- Memory is injected through bounded context, not through unbounded transcript replay.

## Where The System Is Intentionally Heavier

The heavier boundaries are tools, memory, prompt/harness, trace/eval, and coordinator/planner. Each protects a real interview-relevant system concern: enforcement, context reuse, reliable model IO, observability, and explainable routing.

## Where The System Is Intentionally Light

Handoff is a Markdown snapshot. Eval is deterministic. MCP is a placeholder. There is no dashboard, no LLM-as-judge default, and no arbitrary agent graph invention.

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
```

- [ ] **Step 2: Update handoff smoke commands**

Add the academic demo command under `docs/HANDOFF.md` smoke commands:

```powershell
python scripts/run_academic_agent_demo.py --workflow paper_summary --project-dir .pytest_tmp\academic-demo
```

- [ ] **Step 3: Commit docs slice**

Run:

```powershell
git add docs\AGENT_ARCHITECTURE.md docs\HANDOFF.md
git commit -m "docs: explain agent architecture demo"
```

---

### Task 3: Regression and Demo Verification

**Files:**
- No code changes expected.

- [ ] **Step 1: Run focused regression**

Run:

```powershell
python -m pytest tests\agent_runtime tests\academic tests\workflows\paper_ppt tests\api\test_agent_mvp_dispatch.py -q --basetemp=.pytest_tmp
```

Expected: all tests pass.

- [ ] **Step 2: Run academic demo CLI**

Run:

```powershell
python scripts\run_academic_agent_demo.py --workflow paper_summary --project-dir .pytest_tmp\academic-demo-final
```

Expected: command exits `0`, prints `workflow_id=paper_summary`, `eval_errors=0`, and writes Markdown, handoff, trace, and eval report files.

- [ ] **Step 3: Run Paper-PPT smoke/eval**

Run:

```powershell
python scripts\run_paper_ppt_agent_smoke.py --fake --num-pages 1 --project-dir .pytest_tmp\paper-ppt-demo-closure-smoke
python -m backend.agent_runtime.eval --project-dir .pytest_tmp\paper-ppt-demo-closure-smoke
```

Expected: smoke exports a PPTX and eval prints `errors=0`.

If Windows ACL blocks `.pytest_tmp`, rerun the same command with elevated permissions.

## Self-Review

- Spec coverage: CLI, architecture doc, handoff update, regression, and demo verification are covered.
- Scope check: no frontend, MCP, new workflow type, or LLM judge is included.
- Type consistency: planned script imports `FakeAcademicRoleRunner`, `run_academic_workflow`, and `EvalRunner`, which already exist.
