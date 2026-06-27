from __future__ import annotations

from collections import defaultdict

from backend.agent_runtime.memory import MemoryHit


class MemoryContextBuilder:
    def __init__(self, *, max_chars: int = 1200, per_kind_limit: int = 3) -> None:
        self.max_chars = max(200, int(max_chars))
        self.per_kind_limit = max(1, int(per_kind_limit))

    def build(self, hits: list[MemoryHit] | tuple[MemoryHit, ...]) -> str:
        if not hits:
            return ""

        grouped: dict[str, list[MemoryHit]] = defaultdict(list)
        for hit in hits:
            if len(grouped[hit.item.kind]) >= self.per_kind_limit:
                continue
            grouped[hit.item.kind].append(hit)

        lines = ["## Memory Context", ""]
        for kind in sorted(grouped):
            lines.extend([f"### {kind}", ""])
            for hit in grouped[kind]:
                lines.append(f"- {_trim_line(hit.item.text)}")
            lines.append("")

        return _trim_block("\n".join(lines).strip() + "\n", self.max_chars)


def _trim_line(value: str, limit: int = 180) -> str:
    text = " ".join(str(value).split())
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 3)].rstrip() + "..."


def _trim_block(value: str, max_chars: int) -> str:
    if len(value) <= max_chars:
        return value
    return value[: max(0, max_chars - 4)].rstrip() + "\n..."
