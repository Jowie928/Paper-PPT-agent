from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Callable, Protocol

from backend.agent_runtime.llm import JsonResponseError
from backend.agent_runtime.task import AgentRole


OUTPUT_CORRECTION_SECTION = (
    "## output_correction\n\n"
    "Your previous response did not satisfy the JSON contract. Return exactly one valid "
    "JSON object with the required fields. Do not include Markdown fences or commentary."
)

logger = logging.getLogger("agent_runtime.harness")


class RoleJsonClient(Protocol):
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


@dataclass(frozen=True)
class RetryPolicy:
    max_attempts: int = 2
    retry_on_invalid_json: bool = True
    retry_on_missing_fields: bool = True

    def __post_init__(self) -> None:
        object.__setattr__(self, "max_attempts", max(1, int(self.max_attempts)))


@dataclass(frozen=True)
class RoleRunFailure:
    task_id: str
    role: AgentRole
    stage: str
    message: str
    raw_payload: Any = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class RoleJsonCompletionResult:
    ok: bool
    attempts: int
    payload: dict[str, Any] | None = None
    failure: RoleRunFailure | None = None


async def run_role_json_completion(
    *,
    task_id: str,
    role: AgentRole,
    prompt: str,
    model: str,
    client: RoleJsonClient,
    retry_policy: RetryPolicy | None = None,
    required_fields: tuple[str, ...] | list[str] | None = None,
    temperature: float = 0.2,
    max_tokens: int | None = None,
    on_attempt: Callable[[dict[str, Any]], None] | None = None,
) -> RoleJsonCompletionResult:
    policy = retry_policy or RetryPolicy()
    fields = tuple(required_fields or ())
    last_failure: RoleRunFailure | None = None

    for attempt in range(1, policy.max_attempts + 1):
        attempt_prompt = prompt if attempt == 1 else _with_output_correction(prompt)
        try:
            payload = await client.complete_json(
                role=role,
                prompt=attempt_prompt,
                model=model,
                temperature=temperature,
                max_tokens=max_tokens,
            )
        except JsonResponseError as exc:
            raw_payload = getattr(exc, "raw_text", None)
            last_failure = RoleRunFailure(
                task_id=task_id,
                role=role,
                stage="json_parse",
                message=str(exc) or exc.__class__.__name__,
                raw_payload=raw_payload,
                metadata={"attempt": attempt, "max_attempts": policy.max_attempts},
            )
            _emit_attempt(
                on_attempt,
                task_id=task_id,
                role=role,
                attempt=attempt,
                max_attempts=policy.max_attempts,
                status="error",
                stage="json_parse",
                retry_reason="invalid_json" if attempt < policy.max_attempts else None,
                raw_payload=raw_payload,
            )
            if policy.retry_on_invalid_json and attempt < policy.max_attempts:
                continue
            return RoleJsonCompletionResult(False, attempt, failure=last_failure)
        except Exception as exc:  # noqa: BLE001 - provider failures become role failures
            failure = RoleRunFailure(
                task_id=task_id,
                role=role,
                stage="json_completion",
                message=str(exc) or exc.__class__.__name__,
                metadata={"attempt": attempt, "max_attempts": policy.max_attempts},
            )
            _emit_attempt(
                on_attempt,
                task_id=task_id,
                role=role,
                attempt=attempt,
                max_attempts=policy.max_attempts,
                status="error",
                stage="json_completion",
                raw_payload=None,
            )
            return RoleJsonCompletionResult(False, attempt, failure=failure)

        if not isinstance(payload, dict):
            last_failure = RoleRunFailure(
                task_id=task_id,
                role=role,
                stage="payload_validation",
                message="Role JSON completion did not return an object.",
                raw_payload=payload,
                metadata={"attempt": attempt, "max_attempts": policy.max_attempts},
            )
            _emit_attempt(
                on_attempt,
                task_id=task_id,
                role=role,
                attempt=attempt,
                max_attempts=policy.max_attempts,
                status="error",
                stage="payload_validation",
                retry_reason="invalid_payload" if attempt < policy.max_attempts else None,
                raw_payload=payload,
            )
            if policy.retry_on_missing_fields and attempt < policy.max_attempts:
                continue
            return RoleJsonCompletionResult(False, attempt, failure=last_failure)

        missing_fields = _missing_required_fields(payload, fields)
        if missing_fields:
            last_failure = RoleRunFailure(
                task_id=task_id,
                role=role,
                stage="payload_validation",
                message=f"Role payload missing required fields: {', '.join(missing_fields)}",
                raw_payload=payload,
                metadata={
                    "attempt": attempt,
                    "max_attempts": policy.max_attempts,
                    "missing_fields": list(missing_fields),
                },
            )
            _emit_attempt(
                on_attempt,
                task_id=task_id,
                role=role,
                attempt=attempt,
                max_attempts=policy.max_attempts,
                status="error",
                stage="payload_validation",
                retry_reason="missing_fields" if attempt < policy.max_attempts else None,
                missing_fields=list(missing_fields),
                raw_payload=payload,
            )
            if policy.retry_on_missing_fields and attempt < policy.max_attempts:
                continue
            return RoleJsonCompletionResult(False, attempt, failure=last_failure)

        _emit_attempt(
            on_attempt,
            task_id=task_id,
            role=role,
            attempt=attempt,
            max_attempts=policy.max_attempts,
            status="complete",
            stage="json_completion",
            payload_keys=sorted(payload.keys()),
        )
        return RoleJsonCompletionResult(True, attempt, payload=payload)

    if last_failure is None:
        last_failure = RoleRunFailure(
            task_id=task_id,
            role=role,
            stage="json_completion",
            message="Role JSON completion exhausted without a payload.",
            metadata={"max_attempts": policy.max_attempts},
        )
    return RoleJsonCompletionResult(False, policy.max_attempts, failure=last_failure)


def role_failure_to_dict(failure: RoleRunFailure) -> dict[str, Any]:
    return {
        "task_id": failure.task_id,
        "role": failure.role.value,
        "stage": failure.stage,
        "message": failure.message,
        "raw_payload": failure.raw_payload,
        "metadata": dict(failure.metadata),
    }


def _with_output_correction(prompt: str) -> str:
    return prompt.rstrip() + "\n\n" + OUTPUT_CORRECTION_SECTION


def _missing_required_fields(payload: dict[str, Any], fields: tuple[str, ...]) -> tuple[str, ...]:
    missing: list[str] = []
    for field_name in fields:
        if field_name not in payload:
            missing.append(field_name)
            continue
        value = payload[field_name]
        if value is None:
            missing.append(field_name)
        elif isinstance(value, str) and not value.strip():
            missing.append(field_name)
    return tuple(missing)


def _emit_attempt(
    on_attempt: Callable[[dict[str, Any]], None] | None,
    *,
    task_id: str,
    role: AgentRole,
    attempt: int,
    max_attempts: int,
    status: str,
    stage: str,
    retry_reason: str | None = None,
    missing_fields: list[str] | None = None,
    raw_payload: Any = None,
    payload_keys: list[str] | None = None,
) -> None:
    if on_attempt is None:
        return
    event = {
        "task_id": task_id,
        "role": role.value,
        "attempt": attempt,
        "max_attempts": max_attempts,
        "status": status,
        "stage": stage,
        "retry_reason": retry_reason,
        "missing_fields": missing_fields or [],
        "raw_payload": raw_payload,
        "payload_keys": payload_keys or [],
    }
    try:
        on_attempt(event)
    except Exception as exc:  # noqa: BLE001 - observers must not affect role execution
        logger.warning("harness attempt observer failed: %s", exc)
