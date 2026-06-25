from backend.agent_runtime.prompts import PromptSection, build_prompt


def test_build_prompt_orders_sections_by_priority() -> None:
    prompt = build_prompt(
        [
            PromptSection("runtime", "Current slide: 1", priority=50),
            PromptSection("system", "You are a careful agent.", priority=10),
            PromptSection("contract", "Write findings.json.", priority=40),
        ]
    )

    assert prompt.index("You are a careful agent.") < prompt.index("Write findings.json.")
    assert prompt.index("Write findings.json.") < prompt.index("Current slide: 1")


def test_build_prompt_skips_empty_sections() -> None:
    prompt = build_prompt(
        [
            PromptSection("system", "Base", priority=10),
            PromptSection("empty", "   ", priority=20),
        ]
    )

    assert "## system" in prompt
    assert "## empty" not in prompt
