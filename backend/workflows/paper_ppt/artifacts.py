from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class ArtifactError(RuntimeError):
    pass


class PaperPPTArtifactStore:
    def __init__(self, project_dir: str | Path, *, run_id: str) -> None:
        self.project_dir = Path(project_dir).resolve()
        self.run_id = run_id
        self.artifact_dir = self.project_dir / "agent_artifacts"

    def initialize(self, *, total_slides: int) -> dict[str, Any]:
        for directory in (
            self.artifact_dir,
            self.artifact_dir / "research",
            self.artifact_dir / "storyboard",
            self.artifact_dir / "reviews",
            self.project_dir / "svg_output",
            self.project_dir / "notes",
            self.project_dir / "exports",
            self.project_dir / "sources",
        ):
            directory.mkdir(parents=True, exist_ok=True)

        state = {
            "schema_version": 1,
            "run_id": self.run_id,
            "total_slides": total_slides,
        }
        self.write_json("agent_artifacts/run_state.json", state)
        (self.artifact_dir / "events.jsonl").touch()
        return state

    def write_json(self, relative_path: str, payload: dict[str, Any]) -> Path:
        path = self._resolve_relative(relative_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    def read_json(self, relative_path: str) -> dict[str, Any]:
        path = self._resolve_relative(relative_path)
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError as exc:
            raise ArtifactError(f"Missing artifact: {relative_path}") from exc
        except json.JSONDecodeError as exc:
            raise ArtifactError(f"Artifact is not valid JSON: {relative_path}") from exc
        if not isinstance(payload, dict):
            raise ArtifactError(f"Artifact must contain a JSON object: {relative_path}")
        return payload

    def append_event(self, event: dict[str, Any]) -> None:
        path = self.artifact_dir / "events.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(event, ensure_ascii=False) + "\n")

    def validate_research(self) -> list[dict[str, Any]]:
        payload = self.read_json("agent_artifacts/research/findings.json")
        findings = payload.get("findings")
        if not isinstance(findings, list) or not findings:
            raise ArtifactError("Research artifact must contain at least one finding.")
        for finding in findings:
            if not isinstance(finding, dict) or not str(finding.get("summary") or "").strip():
                raise ArtifactError("Each research finding must include a summary.")
        return findings

    def validate_storyboard(self, *, expected_slides: int) -> list[dict[str, Any]]:
        deck_plan = self.read_json("agent_artifacts/storyboard/deck_plan.json")
        specs = self.read_json("agent_artifacts/storyboard/slide_specs.json")
        if not str(deck_plan.get("title") or "").strip():
            raise ArtifactError("Storyboard deck_plan.json must include a title.")
        slides = specs.get("slides")
        if not isinstance(slides, list):
            raise ArtifactError("Storyboard slide_specs.json must contain a slides list.")
        if len(slides) != expected_slides:
            raise ArtifactError(f"Expected {expected_slides} slide specs, got {len(slides)}.")
        for slide in slides:
            if not isinstance(slide, dict) or int(slide.get("slide_id") or 0) < 1:
                raise ArtifactError("Each slide spec must include a positive slide_id.")
        return slides

    def write_slide_svg(self, slide_id: int, svg: str) -> Path:
        path = self.project_dir / "svg_output" / f"slide_{slide_id:03d}.svg"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(svg, encoding="utf-8")
        return path

    def write_slide_notes(self, slide_id: int, notes: str) -> Path:
        path = self.project_dir / "notes" / f"slide_{slide_id:03d}.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(notes, encoding="utf-8")
        return path

    def validate_slide_svg(self, slide_id: int) -> Path:
        path = self.project_dir / "svg_output" / f"slide_{slide_id:03d}.svg"
        if not path.exists():
            raise ArtifactError(f"Missing slide SVG: {path.name}")
        content = path.read_text(encoding="utf-8").lstrip()
        if not (content.startswith("<svg") or "<svg" in content[:120]):
            raise ArtifactError(f"{path.name} is not a valid SVG artifact.")
        return path

    def validate_review(self, slide_id: int, *, round_id: int = 0) -> dict[str, Any]:
        payload = self.read_json(
            f"agent_artifacts/reviews/slide_{slide_id:03d}_round_{round_id}.json"
        )
        if payload.get("passed") is not True:
            raise ArtifactError(f"Slide {slide_id} did not pass review.")
        return payload

    def _resolve_relative(self, relative_path: str) -> Path:
        candidate = (self.project_dir / relative_path).resolve()
        try:
            candidate.relative_to(self.project_dir)
        except ValueError as exc:
            raise ArtifactError(f"Artifact path escapes project directory: {relative_path}") from exc
        return candidate
