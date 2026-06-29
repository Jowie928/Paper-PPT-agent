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

    eval_runner = EvalRunner(project_dir)
    report = eval_runner.evaluate()
    _, report_md = eval_runner.write_report(report)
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
