from types import SimpleNamespace

import pytest

from backend.agent_runtime.llm import (
    JsonResponseError,
    ProviderRoleModelClient,
    extract_json_object,
    repair_json_object,
)
from backend.agent_runtime.task import AgentRole


def test_extract_json_object_from_fenced_response() -> None:
    payload = extract_json_object('```json\n{"ok": true, "count": 2}\n```')

    assert payload == {"ok": True, "count": 2}


def test_repair_json_object_reports_fenced_json_repair() -> None:
    result = repair_json_object('```json\n{"ok": true, "count": 2}\n```')

    assert result.ok is True
    assert result.payload == {"ok": True, "count": 2}
    assert result.raw_text == '```json\n{"ok": true, "count": 2}\n```'
    assert result.repaired_text == '{"ok": true, "count": 2}'
    assert "stripped_markdown_fence" in result.repair_notes


def test_extract_json_object_from_surrounding_text() -> None:
    payload = extract_json_object('Here is the result:\n{"slides": [{"slide_id": 1}]}')

    assert payload == {"slides": [{"slide_id": 1}]}


def test_repair_json_object_extracts_json_from_surrounding_text() -> None:
    result = repair_json_object('Here is the result:\n{"slides": [{"slide_id": 1}]}\nDone.')

    assert result.ok is True
    assert result.payload == {"slides": [{"slide_id": 1}]}
    assert result.repaired_text == '{"slides": [{"slide_id": 1}]}'
    assert "stripped_surrounding_text" in result.repair_notes


def test_extract_json_object_rejects_missing_json() -> None:
    with pytest.raises(JsonResponseError, match="JSON object"):
        extract_json_object("no structured output")


def test_repair_json_object_reports_missing_json_failure() -> None:
    result = repair_json_object("no structured output")

    assert result.ok is False
    assert result.payload is None
    assert result.error


class FakeProvider:
    def __init__(self, content: str) -> None:
        self.content = content
        self.calls = []

    async def chat(self, messages, model, *, temperature=0.7, max_tokens=None, response_format=None):
        self.calls.append(
            {
                "messages": messages,
                "model": model,
                "temperature": temperature,
                "max_tokens": max_tokens,
                "response_format": response_format,
            }
        )
        return SimpleNamespace(content=self.content)


@pytest.mark.asyncio
async def test_provider_role_model_client_parses_json_from_provider() -> None:
    provider = FakeProvider('```json\n{"findings": [{"summary": "A"}]}\n```')
    client = ProviderRoleModelClient(provider)

    payload = await client.complete_json(
        role=AgentRole.RESEARCHER,
        prompt="Return research JSON.",
        model="gpt-test",
    )

    assert payload == {"findings": [{"summary": "A"}]}
    assert provider.calls[0]["model"] == "gpt-test"
    assert provider.calls[0]["temperature"] == 0.2
    assert provider.calls[0]["messages"][0].role == "system"
    assert provider.calls[0]["messages"][1].content == "Return research JSON."
