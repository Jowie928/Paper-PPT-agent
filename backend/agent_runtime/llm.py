from __future__ import annotations

import json
from typing import Any, Protocol

from backend.agent_runtime.task import AgentRole
from backend.llm.types import LLMMessage


class JsonResponseError(ValueError):
    pass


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


def extract_json_object(text: str) -> dict[str, Any]:
    stripped = text.strip()
    if stripped.startswith("```"):
        lines = stripped.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        stripped = "\n".join(lines).strip()

    decoder = json.JSONDecoder()
    for index, char in enumerate(stripped):
        if char != "{":
            continue
        try:
            value, _ = decoder.raw_decode(stripped[index:])
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            return value
    raise JsonResponseError("Model response did not contain a JSON object.")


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
        try:
            return extract_json_object(str(response.content or ""))
        except JsonResponseError as exc:
            raise JsonResponseError(f"{role.value} returned invalid JSON: {exc}") from exc
