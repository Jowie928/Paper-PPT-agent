from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Literal


MemoryScope = Literal["run", "project", "user"]


class FileMemoryStore:
    def __init__(self, project_dir: str | Path) -> None:
        self.project_dir = Path(project_dir).resolve()
        self.memory_dir = self.project_dir / "agent_artifacts" / "memory"

    def read(self, scope: MemoryScope) -> dict[str, Any]:
        path = self._path(scope)
        if not path.exists():
            return {}
        payload = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            return {}
        return payload

    def write(self, scope: MemoryScope, payload: dict[str, Any]) -> Path:
        path = self._path(scope)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    def merge(self, scope: MemoryScope, payload: dict[str, Any]) -> Path:
        current = self.read(scope)
        current.update(payload)
        return self.write(scope, current)

    def _path(self, scope: MemoryScope) -> Path:
        return self.memory_dir / f"{scope}.json"
