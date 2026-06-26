from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


class SmokeConfigError(RuntimeError):
    pass


@dataclass(frozen=True)
class SmokeGenerationRequest:
    file_path: Path | None
    source_type: str
    provider: str
    model: str
    api_key: str
    base_url: str | None = None
    canvas_format: str = "ppt169"
    num_pages: int = 1
    instruction: str = "Run a Paper-PPT external API smoke test."
    language: str = "zh"
    detail_level: str = "normal"
    job_id: str = "paper-ppt-agent-smoke"
    generation_backend: str = "agent"
    agent_config: dict[str, str] | None = None
    deepseek_settings: dict | None = None
    openai_settings: dict | None = None


def build_external_smoke_request(
    *,
    source_path: Path | None,
    source_type: str,
    num_pages: int,
    instruction: str = "Run a Paper-PPT external API smoke test.",
    canvas_format: str = "ppt169",
    language: str = "zh",
    detail_level: str = "normal",
) -> SmokeGenerationRequest:
    api_key = _env_first("PAPER_PPT_AGENT_API_KEY", "OPENAI_API_KEY")
    if not api_key:
        raise SmokeConfigError(
            "External API smoke requires an API key. Set PAPER_PPT_AGENT_API_KEY or OPENAI_API_KEY."
        )

    model = _env_first("PAPER_PPT_AGENT_MODEL", "OPENAI_MODEL")
    if not model:
        raise SmokeConfigError(
            "External API smoke requires a model. Set PAPER_PPT_AGENT_MODEL or OPENAI_MODEL."
        )

    provider = _env_first("PAPER_PPT_AGENT_PROVIDER") or "openai"
    base_url = _env_first("PAPER_PPT_AGENT_BASE_URL", "OPENAI_BASE_URL")

    return SmokeGenerationRequest(
        file_path=source_path,
        source_type=source_type,
        provider=provider,
        model=model,
        api_key=api_key,
        base_url=base_url,
        canvas_format=canvas_format,
        num_pages=max(1, num_pages),
        instruction=instruction,
        language=language,
        detail_level=detail_level,
        agent_config={"runtime": "external_api", "workflow": "paper_ppt_mvp"},
    )


def _env_first(*names: str) -> str | None:
    for name in names:
        value = os.getenv(name)
        if value and value.strip():
            return value.strip()
    return None
