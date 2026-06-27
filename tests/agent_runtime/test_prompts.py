from backend.agent_runtime.prompts import PromptBuilder, PromptLayer, PromptSection, build_prompt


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


def test_prompt_builder_renders_canonical_v1_layer_order() -> None:
    prompt = PromptBuilder().build(
        [
            PromptSection(PromptLayer.TASK, "Write the final artifact."),
            PromptSection(PromptLayer.MEMORY, "Relevant prior decision."),
            PromptSection(PromptLayer.SYSTEM, "You are a controlled agent."),
            PromptSection(PromptLayer.OUTPUT_CONTRACT, "Return JSON only."),
            PromptSection(PromptLayer.CONTEXT, "Parsed source context."),
            PromptSection(PromptLayer.DEVELOPER, "Prefer concise output."),
            PromptSection(PromptLayer.PREVIOUS_OUTPUTS, "Earlier agent notes."),
            PromptSection(PromptLayer.TOOLS, "Available tools: none."),
        ]
    )

    expected_order = [
        "## system",
        "## developer",
        "## memory",
        "## tools",
        "## context",
        "## previous_outputs",
        "## task",
        "## output_contract",
    ]
    positions = [prompt.index(name) for name in expected_order]

    assert positions == sorted(positions)


def test_build_prompt_skips_empty_sections() -> None:
    prompt = build_prompt(
        [
            PromptSection("system", "Base", priority=10),
            PromptSection("empty", "   ", priority=20),
        ]
    )

    assert "## system" in prompt
    assert "## empty" not in prompt


def test_build_prompt_remains_compatible_wrapper() -> None:
    prompt = build_prompt(
        [
            PromptSection("task", "Write findings.", priority=20),
            PromptSection("system", "Base behavior.", priority=10),
        ]
    )

    assert prompt == "## system\n\nBase behavior.\n\n## task\n\nWrite findings.\n"


def test_prompt_builder_is_exported_from_agent_runtime_package() -> None:
    from backend.agent_runtime import PromptBuilder as ExportedPromptBuilder
    from backend.agent_runtime import PromptLayer as ExportedPromptLayer

    assert ExportedPromptBuilder is PromptBuilder
    assert ExportedPromptLayer.TASK == PromptLayer.TASK
