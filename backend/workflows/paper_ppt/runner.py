from __future__ import annotations

from collections.abc import Callable
from copy import deepcopy
from typing import Any, Protocol

from backend.agent_runtime.task import AgentResult, AgentRole, AgentTask
from backend.workflows.paper_ppt.artifacts import PaperPPTArtifactStore


class RoleModelClient(Protocol):
    async def complete_json(
        self,
        *,
        role: AgentRole,
        prompt: str,
        model: str,
        temperature: float = 0.2,
        max_tokens: int | None = None,
    ) -> dict[str, Any]:
        ...


class ExternalApiRoleRunner:
    def __init__(
        self,
        store: PaperPPTArtifactStore,
        *,
        client: RoleModelClient,
        model: str,
    ) -> None:
        self.store = store
        self.client = client
        self.model = model

    async def run(self, task: AgentTask) -> AgentResult:
        try:
            payload = await self.client.complete_json(
                role=task.role,
                prompt=task.prompt,
                model=self.model,
            )
            _apply_role_payload(self.store, task, payload)
            missing = _missing_outputs(task)
            if missing:
                return AgentResult(
                    task.task_id,
                    task.role,
                    False,
                    error=f"Missing expected outputs: {', '.join(missing)}",
                )
            return AgentResult(task.task_id, task.role, True, data={"payload": payload})
        except Exception as exc:  # noqa: BLE001 - role failures become structured results
            return AgentResult(
                task.task_id,
                task.role,
                False,
                error=str(exc) or exc.__class__.__name__,
            )


class FakeRoleRunner:
    def __init__(
        self,
        store: PaperPPTArtifactStore,
        *,
        payloads: dict[AgentRole | str, dict[str, Any] | Callable[[AgentTask], dict[str, Any]]] | None = None,
    ) -> None:
        self.store = store
        self.payloads = payloads or {}

    async def run(self, task: AgentTask) -> AgentResult:
        try:
            payload = self._payload_for(task)
            _apply_role_payload(self.store, task, payload)
            missing = _missing_outputs(task)
            if missing:
                return AgentResult(
                    task.task_id,
                    task.role,
                    False,
                    error=f"Missing expected outputs: {', '.join(missing)}",
                )
            return AgentResult(task.task_id, task.role, True, data={"payload": payload})
        except Exception as exc:  # noqa: BLE001 - test runner mirrors external result shape
            return AgentResult(
                task.task_id,
                task.role,
                False,
                error=str(exc) or exc.__class__.__name__,
            )

    def _payload_for(self, task: AgentTask) -> dict[str, Any]:
        configured = self.payloads.get(task.task_id, self.payloads.get(task.role))
        if callable(configured):
            return configured(task)
        if configured is not None:
            return deepcopy(configured)
        return _default_payload(task)


def _apply_role_payload(
    store: PaperPPTArtifactStore,
    task: AgentTask,
    payload: dict[str, Any],
) -> None:
    if task.role == AgentRole.RESEARCHER:
        findings = payload.get("findings")
        if not isinstance(findings, list):
            raise ValueError("Researcher payload must include findings list.")
        store.write_json(
            "agent_artifacts/research/findings.json",
            {"schema_version": 1, "findings": findings},
        )
        return

    if task.role == AgentRole.STORYBOARDER:
        deck_plan = payload.get("deck_plan")
        slides = payload.get("slides")
        if not isinstance(deck_plan, dict):
            raise ValueError("Storyboarder payload must include deck_plan object.")
        if not isinstance(slides, list):
            raise ValueError("Storyboarder payload must include slides list.")
        store.write_json(
            "agent_artifacts/storyboard/deck_plan.json",
            {"schema_version": 1, **deck_plan},
        )
        store.write_json(
            "agent_artifacts/storyboard/slide_specs.json",
            {"schema_version": 1, "slides": slides},
        )
        return

    if task.role == AgentRole.SLIDE_BUILDER:
        slide_id = int(payload.get("slide_id") or task.metadata.get("slide_id") or 0)
        svg = str(payload.get("svg") or "")
        if slide_id < 1:
            raise ValueError("SlideBuilder payload must include a positive slide_id.")
        if not svg.strip():
            raise ValueError("SlideBuilder payload must include svg.")
        store.write_slide_svg(slide_id, svg)
        store.write_slide_notes(slide_id, str(payload.get("notes") or ""))
        return

    if task.role == AgentRole.REVIEWER:
        slide_id = int(payload.get("slide_id") or task.metadata.get("slide_id") or 0)
        if slide_id < 1:
            raise ValueError("Reviewer payload must include a positive slide_id.")
        store.write_json(
            f"agent_artifacts/reviews/slide_{slide_id:03d}_round_0.json",
            {
                "schema_version": 1,
                "slide_id": slide_id,
                "passed": payload.get("passed") is True,
                "issues": list(payload.get("issues") or []),
                "summary": str(payload.get("summary") or ""),
            },
        )
        return

    raise ValueError(f"Unsupported Paper-PPT role: {task.role.value}")


def _missing_outputs(task: AgentTask) -> list[str]:
    return [
        relative
        for relative in task.expected_outputs
        if not (task.project_dir / relative).exists()
    ]


def _default_payload(task: AgentTask) -> dict[str, Any]:
    if task.role == AgentRole.RESEARCHER:
        return {
            "findings": [
                {
                    "id": "finding-1",
                    "summary": "The paper should be converted into a concise slide narrative.",
                }
            ]
        }

    if task.role == AgentRole.STORYBOARDER:
        total_slides = int(task.metadata.get("total_slides") or 1)
        return {
            "deck_plan": {
                "title": "Paper Summary",
                "target_slide_count": total_slides,
                "narrative_arc": "Problem -> Method -> Takeaway",
            },
            "slides": [
                {
                    "slide_id": slide_id,
                    "title": "Paper Summary" if slide_id == 1 else f"Key Point {slide_id}",
                    "key_message": "This MVP validates the external API agent workflow.",
                }
                for slide_id in range(1, total_slides + 1)
            ],
        }

    if task.role == AgentRole.SLIDE_BUILDER:
        slide_id = int(task.metadata.get("slide_id") or 1)
        title = str(task.metadata.get("title") or f"Slide {slide_id}")
        return {
            "slide_id": slide_id,
            "svg": (
                '<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="720" '
                'viewBox="0 0 1280 720">'
                '<rect width="1280" height="720" fill="#ffffff"/>'
                f'<text x="80" y="160" font-size="48">{_escape_xml(title)}</text>'
                "</svg>"
            ),
            "notes": f"# {title}\n\nGenerated by the fake Paper-PPT role runner.\n",
        }

    if task.role == AgentRole.REVIEWER:
        return {
            "slide_id": int(task.metadata.get("slide_id") or 1),
            "passed": True,
            "issues": [],
            "summary": "Fake review passed.",
        }

    raise ValueError(f"No default fake payload for role: {task.role.value}")


def _escape_xml(value: str) -> str:
    return (
        value.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )
