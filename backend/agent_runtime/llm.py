from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Protocol

from backend.agent_runtime.task import AgentRole
from backend.llm.types import LLMMessage


class JsonResponseError(ValueError):
    def __init__(self, message: str, *, raw_text: str | None = None) -> None:
        super().__init__(message)
        self.raw_text = raw_text


@dataclass(frozen=True)
class JsonRepairResult:
    payload: dict[str, Any] | None
    raw_text: str
    repaired_text: str
    repair_notes: tuple[str, ...] = ()
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.payload is not None and self.error is None


class RoleProvider(Protocol):
    async def chat(
        self,
        messages: list[LLMMessage],
        model: str,
        *,
        temperature: float = 0.7,
        max_tokens: int | None = None,
        response_format: Any = None,
    ) -> Any:
        ...


def repair_json_object(text: str) -> JsonRepairResult:
    notes: list[str] = []
    stripped = text.strip()
    if stripped.startswith("```"):
        lines = stripped.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        stripped = "\n".join(lines).strip()
        notes.append("stripped_markdown_fence")

    decoder = json.JSONDecoder()
    for index, char in enumerate(stripped):
        if char != "{":
            continue
        try:
            value, end = decoder.raw_decode(stripped[index:])
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            repaired_text = stripped[index : index + end]
            if repaired_text != stripped:
                notes.append("stripped_surrounding_text")
            return JsonRepairResult(
                payload=value,
                raw_text=text,
                repaired_text=repaired_text,
                repair_notes=tuple(notes),
            )
    return JsonRepairResult(
        payload=None,
        raw_text=text,
        repaired_text=stripped,
        repair_notes=tuple(notes),
        error="Model response did not contain a JSON object.",
    )


def extract_json_object(text: str) -> dict[str, Any]:
    result = repair_json_object(text)
    if result.ok and result.payload is not None:
        return result.payload
    raise JsonResponseError(
        result.error or "Model response did not contain a JSON object.",
        raw_text=text,
    )


class ProviderRoleModelClient:
    def __init__(self, provider: RoleProvider) -> None:
        self._provider = provider

    async def complete_json(
        self,
        *,
        role: AgentRole,
        prompt: str,
        model: str,
        temperature: float = 0.2,
        max_tokens: int | None = None,
    ) -> dict[str, Any]:
        messages = [
            LLMMessage.system(
                "You are a Paper-PPT role runner. Return only one valid JSON object."
            ),
            LLMMessage.user(prompt),
        ]
        response = await self._provider.chat(
            messages,
            model,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        raw_text = str(response.content or "")
        try:
            return extract_json_object(raw_text)
        except JsonResponseError as exc:
            raise JsonResponseError(
                f"{role.value} returned invalid JSON: {exc}",
                raw_text=exc.raw_text,
            ) from exc
