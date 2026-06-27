from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class PromptLayer(StrEnum):
    SYSTEM = "system"
    DEVELOPER = "developer"
    MEMORY = "memory"
    TOOLS = "tools"
    CONTEXT = "context"
    PREVIOUS_OUTPUTS = "previous_outputs"
    TASK = "task"
    OUTPUT_CONTRACT = "output_contract"


_DEFAULT_LAYER_PRIORITIES: dict[str, int] = {
    PromptLayer.SYSTEM.value: 10,
    PromptLayer.DEVELOPER.value: 20,
    PromptLayer.MEMORY.value: 30,
    PromptLayer.TOOLS.value: 40,
    PromptLayer.CONTEXT.value: 50,
    PromptLayer.PREVIOUS_OUTPUTS.value: 60,
    PromptLayer.TASK.value: 70,
    PromptLayer.OUTPUT_CONTRACT.value: 80,
}


@dataclass(frozen=True)
class PromptSection:
    name: str | PromptLayer
    content: str
    priority: int = 100

    def __post_init__(self) -> None:
        name = str(self.name)
        object.__setattr__(self, "name", name)
        if self.priority == 100 and name in _DEFAULT_LAYER_PRIORITIES:
            object.__setattr__(self, "priority", _DEFAULT_LAYER_PRIORITIES[name])


class PromptBuilder:
    def build(self, sections: list[PromptSection]) -> str:
        blocks: list[str] = []
        for section in sorted(sections, key=lambda item: (item.priority, item.name)):
            content = section.content.strip()
            if not content:
                continue
            blocks.append(f"## {section.name}\n\n{content}")
        return "\n\n".join(blocks).strip() + "\n"


def build_prompt(sections: list[PromptSection]) -> str:
    return PromptBuilder().build(sections)
