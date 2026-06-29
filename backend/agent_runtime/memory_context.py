from __future__ import annotations

from collections import defaultdict

from backend.agent_runtime.memory import MemoryHit


_KIND_PRIORITY = {
    "procedure": 0,
    "preference": 1,
    "failure": 2,
    "review": 3,
    "artifact": 4,
    "event": 5,
    "profile": 6,
}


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
        for kind in sorted(grouped, key=_kind_sort_key):
            lines.extend([f"### {kind}", ""])
            for hit in grouped[kind]:
                lines.append(f"- {_trim_line(_format_hit(hit))}")
            lines.append("")

        return _trim_block("\n".join(lines).strip() + "\n", self.max_chars)


def _kind_sort_key(kind: str) -> tuple[int, str]:
    return (_KIND_PRIORITY.get(kind, len(_KIND_PRIORITY)), kind)


def _format_hit(hit: MemoryHit) -> str:
    if hit.item.source_ref:
        return f"{hit.item.text} (source: {hit.item.source_ref})"
    return hit.item.text


def _trim_line(value: str, limit: int = 180) -> str:
    text = " ".join(str(value).split())
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 3)].rstrip() + "..."


def _trim_block(value: str, max_chars: int) -> str:
    if len(value) <= max_chars:
        return value
    return value[: max(0, max_chars - 4)].rstrip() + "\n..."
