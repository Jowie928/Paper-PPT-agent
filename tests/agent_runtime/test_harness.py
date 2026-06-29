import pytest

from backend.agent_runtime.harness import RetryPolicy, run_role_json_completion
from backend.agent_runtime.llm import JsonResponseError
from backend.agent_runtime.task import AgentRole


class FakeJsonClient:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = []

    async def complete_json(self, *, role, prompt, model, temperature=0.2, max_tokens=None):
        self.calls.append(
            {
                "role": role,
                "prompt": prompt,
                "model": model,
                "temperature": temperature,
                "max_tokens": max_tokens,
            }
        )
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


@pytest.mark.asyncio
async def test_harness_retries_invalid_json_once_with_correction_prompt() -> None:
    client = FakeJsonClient(
        [
            JsonResponseError("invalid JSON", raw_text="not json"),
            {"markdown": "# OK"},
        ]
    )

    result = await run_role_json_completion(
        task_id="writing",
        role=AgentRole.WRITER,
        prompt="Original prompt.",
        model="gpt-test",
        client=client,
        required_fields=("markdown",),
    )

    assert result.ok is True
    assert result.attempts == 2
    assert result.payload == {"markdown": "# OK"}
    assert client.calls[0]["prompt"] == "Original prompt."
    assert "## output_correction" in client.calls[1]["prompt"]
    assert "Return exactly one valid JSON object" in client.calls[1]["prompt"]


@pytest.mark.asyncio
async def test_harness_retries_missing_required_field_once() -> None:
    client = FakeJsonClient([{"summary": "wrong"}, {"markdown": "# OK"}])

    result = await run_role_json_completion(
        task_id="writing",
        role=AgentRole.WRITER,
        prompt="Original prompt.",
        model="gpt-test",
        client=client,
        required_fields=("markdown",),
    )

    assert result.ok is True
    assert result.attempts == 2
    assert result.payload == {"markdown": "# OK"}


@pytest.mark.asyncio
async def test_harness_returns_structured_failure_after_missing_field_retries() -> None:
    client = FakeJsonClient([{"summary": "wrong"}])

    result = await run_role_json_completion(
        task_id="writing",
        role=AgentRole.WRITER,
        prompt="Original prompt.",
        model="gpt-test",
        client=client,
        retry_policy=RetryPolicy(max_attempts=1),
        required_fields=("markdown",),
    )

    assert result.ok is False
    assert result.attempts == 1
    assert result.failure is not None
    assert result.failure.task_id == "writing"
    assert result.failure.role == AgentRole.WRITER
    assert result.failure.stage == "payload_validation"
    assert result.failure.raw_payload == {"summary": "wrong"}
    assert result.failure.metadata["missing_fields"] == ["markdown"]


@pytest.mark.asyncio
async def test_harness_returns_structured_failure_after_invalid_json_retries() -> None:
    client = FakeJsonClient([JsonResponseError("invalid JSON", raw_text="not json")])

    result = await run_role_json_completion(
        task_id="research",
        role=AgentRole.RESEARCHER,
        prompt="Original prompt.",
        model="gpt-test",
        client=client,
        retry_policy=RetryPolicy(max_attempts=1),
    )

    assert result.ok is False
    assert result.attempts == 1
    assert result.failure is not None
    assert result.failure.stage == "json_parse"
    assert result.failure.raw_payload == "not json"


@pytest.mark.asyncio
async def test_harness_observer_receives_missing_field_retry_metadata() -> None:
    events = []
    client = FakeJsonClient([{"summary": "wrong"}, {"markdown": "# OK"}])

    result = await run_role_json_completion(
        task_id="writing",
        role=AgentRole.WRITER,
        prompt="Original prompt.",
        model="gpt-test",
        client=client,
        required_fields=("markdown",),
        on_attempt=events.append,
    )

    assert result.ok is True
    assert events[0]["status"] == "error"
    assert events[0]["stage"] == "payload_validation"
    assert events[0]["retry_reason"] == "missing_fields"
    assert events[0]["missing_fields"] == ["markdown"]
    assert events[1]["status"] == "complete"


@pytest.mark.asyncio
async def test_harness_observer_receives_invalid_json_metadata() -> None:
    events = []
    client = FakeJsonClient([JsonResponseError("invalid JSON", raw_text="not json")])

    result = await run_role_json_completion(
        task_id="research",
        role=AgentRole.RESEARCHER,
        prompt="Original prompt.",
        model="gpt-test",
        client=client,
        retry_policy=RetryPolicy(max_attempts=1),
        on_attempt=events.append,
    )

    assert result.ok is False
    assert events[0]["status"] == "error"
    assert events[0]["stage"] == "json_parse"
    assert events[0]["raw_payload"] == "not json"
