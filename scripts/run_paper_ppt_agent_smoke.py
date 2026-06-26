from __future__ import annotations

import argparse
import asyncio
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.workflows.paper_ppt.orchestrator import run_paper_ppt_agent_mvp
from backend.workflows.paper_ppt.runner import FakeRoleRunner
from backend.workflows.paper_ppt.smoke import SmokeConfigError, build_external_smoke_request


async def _main() -> int:
    parser = argparse.ArgumentParser(description="Run the Paper-PPT agent MVP smoke flow.")
    parser.add_argument("--fake", action="store_true", help="Use the fake role runner without API calls.")
    parser.add_argument("--source", type=Path, default=None, help="Optional PDF or LaTeX source path.")
    parser.add_argument("--source-type", choices=["pdf", "latex"], default="pdf")
    parser.add_argument("--project-dir", type=Path, default=Path("workspaces/paper-ppt-agent-smoke"))
    parser.add_argument("--num-pages", type=int, default=1)
    parser.add_argument("--no-export", action="store_true", help="Stop after artifact validation.")
    args = parser.parse_args()

    try:
        request = build_external_smoke_request(
            source_path=args.source,
            source_type=args.source_type,
            num_pages=args.num_pages,
        )
    except SmokeConfigError:
        if not args.fake:
            raise
        request = _fake_request(args)

    runner_factory = (lambda store: FakeRoleRunner(store)) if args.fake else None
    final_event = None
    async for event in run_paper_ppt_agent_mvp(
        request,
        project_dir=args.project_dir,
        runner_factory=runner_factory,
        export=not args.no_export,
    ):
        final_event = event
        print(f"{event.stage}:{event.status}:{event.progress:.2f}:{event.message}")

    if final_event and final_event.data:
        output_path = final_event.data.get("output_path")
        if output_path:
            print(f"output_path={output_path}")
    return 0


def _fake_request(args: argparse.Namespace):
    from backend.workflows.paper_ppt.smoke import SmokeGenerationRequest

    return SmokeGenerationRequest(
        file_path=args.source,
        source_type=args.source_type,
        provider="openai",
        model="fake",
        api_key="fake",
        num_pages=max(1, args.num_pages),
        agent_config={"runtime": "external_api", "workflow": "paper_ppt_mvp"},
    )


if __name__ == "__main__":
    raise SystemExit(asyncio.run(_main()))
