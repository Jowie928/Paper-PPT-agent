from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PromptSection:
    name: str
    content: str
    priority: int = 100


def build_prompt(sections: list[PromptSection]) -> str:
    blocks: list[str] = []
    for section in sorted(sections, key=lambda item: (item.priority, item.name)):
        content = section.content.strip()
        if not content:
            continue
        blocks.append(f"## {section.name}\n\n{content}")
    return "\n\n".join(blocks).strip() + "\n"
