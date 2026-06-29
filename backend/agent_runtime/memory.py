from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4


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


@dataclass(frozen=True)
class MemoryItem:
    id: str
    kind: str
    text: str
    scope: str
    metadata: dict[str, Any] = field(default_factory=dict)
    user_id: str = ""
    agent_id: str = ""
    run_id: str = ""
    workflow_id: str = ""
    source_ref: str = ""
    reinforcement: int = 1
    created_at: str = ""
    updated_at: str = ""

    def __post_init__(self) -> None:
        object.__setattr__(self, "metadata", dict(self.metadata))


@dataclass(frozen=True)
class MemoryQuery:
    text: str
    kinds: tuple[str, ...] | list[str] = field(default_factory=tuple)
    scope: str = ""
    user_id: str = ""
    agent_id: str = ""
    run_id: str = ""
    workflow_id: str = ""
    limit: int = 8

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "kinds",
            tuple(kind for kind in self.kinds if str(kind).strip()),
        )
        object.__setattr__(self, "limit", max(1, int(self.limit)))


@dataclass(frozen=True)
class MemoryHit:
    item: MemoryItem
    score: float


class SQLiteMemoryService:
    def __init__(self, project_dir: str | Path) -> None:
        self.project_dir = Path(project_dir).resolve()
        self.memory_dir = self.project_dir / "agent_artifacts" / "memory"
        self.db_path = self.memory_dir / "memory.db"
        self.memory_dir.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def add(
        self,
        *,
        kind: str,
        text: str,
        scope: str,
        metadata: dict[str, Any] | None = None,
        user_id: str = "",
        agent_id: str = "",
        run_id: str = "",
        workflow_id: str = "",
        source_ref: str = "",
        reinforcement: int = 1,
    ) -> MemoryItem:
        now = _now_iso()
        item = MemoryItem(
            id=uuid4().hex,
            kind=_clean(kind),
            text=_clean_text(text),
            scope=_clean(scope),
            metadata=dict(metadata or {}),
            user_id=_clean(user_id),
            agent_id=_clean(agent_id),
            run_id=_clean(run_id),
            workflow_id=_clean(workflow_id),
            source_ref=_clean(source_ref),
            reinforcement=max(1, int(reinforcement)),
            created_at=now,
            updated_at=now,
        )
        duplicate = self._find_duplicate(item)
        if duplicate is not None:
            return self._reinforce(duplicate, item)
        with self._connect() as db:
            db.execute(
                """
                INSERT INTO memory_items (
                    id, kind, text, scope, metadata, user_id, agent_id, run_id,
                    workflow_id, source_ref, reinforcement, status, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?)
                """,
                _item_row(item),
            )
            self._record_history(db, item, action="add")
        return item

    def get(self, memory_id: str) -> MemoryItem | None:
        with self._connect() as db:
            row = db.execute(
                """
                SELECT id, kind, text, scope, metadata, user_id, agent_id, run_id,
                       workflow_id, source_ref, reinforcement, created_at, updated_at
                FROM memory_items
                WHERE id = ? AND status = 'active'
                """,
                (_clean(memory_id),),
            ).fetchone()
        return _row_to_item(row) if row else None

    def get_all(self, query: MemoryQuery | None = None) -> tuple[MemoryItem, ...]:
        query = query or MemoryQuery(text="")
        with self._connect() as db:
            rows = db.execute(
                f"""
                SELECT id, kind, text, scope, metadata, user_id, agent_id, run_id,
                       workflow_id, source_ref, reinforcement, created_at, updated_at
                FROM memory_items
                WHERE status = 'active' {_filter_sql(query)}
                ORDER BY updated_at DESC, id ASC
                LIMIT ?
                """,
                (*_filter_values(query), query.limit),
            ).fetchall()
        return tuple(item for row in rows if (item := _row_to_item(row)) is not None)

    def search(self, query: MemoryQuery) -> list[MemoryHit]:
        query_tokens = _tokens(query.text)
        hits: list[MemoryHit] = []
        for item in self.get_all(MemoryQuery(**{**query.__dict__, "text": ""})):
            score = _score(query_tokens, item)
            if query_tokens and score <= 0:
                continue
            hits.append(MemoryHit(item=item, score=score))
        hits.sort(key=lambda hit: (hit.score, hit.item.updated_at, hit.item.id), reverse=True)
        return hits[: query.limit]

    def update(
        self,
        memory_id: str,
        *,
        text: str | None = None,
        metadata: dict[str, Any] | None = None,
        relation: str = "update",
    ) -> MemoryItem | None:
        current = self.get(memory_id)
        if current is None:
            return None
        now = _now_iso()
        next_metadata = dict(current.metadata)
        if metadata:
            next_metadata.update(metadata)
        next_text = _clean_text(text) if text is not None else current.text
        updated = MemoryItem(
            id=current.id,
            kind=current.kind,
            text=next_text,
            scope=current.scope,
            metadata=next_metadata,
            user_id=current.user_id,
            agent_id=current.agent_id,
            run_id=current.run_id,
            workflow_id=current.workflow_id,
            source_ref=current.source_ref,
            reinforcement=current.reinforcement,
            created_at=current.created_at,
            updated_at=now,
        )
        with self._connect() as db:
            db.execute(
                """
                UPDATE memory_items
                SET text = ?, metadata = ?, updated_at = ?
                WHERE id = ? AND status = 'active'
                """,
                (
                    updated.text,
                    json.dumps(updated.metadata, ensure_ascii=False, sort_keys=True),
                    updated.updated_at,
                    updated.id,
                ),
            )
            self._record_history(db, updated, action="update", relation=relation)
        return updated

    def delete(self, memory_id: str) -> bool:
        current = self.get(memory_id)
        if current is None:
            return False
        with self._connect() as db:
            cursor = db.execute(
                """
                UPDATE memory_items
                SET status = 'deleted', updated_at = ?
                WHERE id = ? AND status = 'active'
                """,
                (_now_iso(), current.id),
            )
            self._record_history(db, current, action="delete")
        return cursor.rowcount > 0

    def history(self, memory_id: str) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute(
                """
                SELECT action, relation, text, metadata, created_at
                FROM memory_history
                WHERE memory_id = ?
                ORDER BY id ASC
                """,
                (_clean(memory_id),),
            ).fetchall()
        return [
            {
                "action": row["action"],
                "relation": row["relation"],
                "text": row["text"],
                "metadata": _load_json_object(row["metadata"]),
                "created_at": row["created_at"],
            }
            for row in rows
        ]

    def _initialize(self) -> None:
        with self._connect() as db:
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS memory_items (
                    id TEXT PRIMARY KEY,
                    kind TEXT NOT NULL,
                    text TEXT NOT NULL,
                    scope TEXT NOT NULL,
                    metadata TEXT NOT NULL,
                    user_id TEXT NOT NULL DEFAULT '',
                    agent_id TEXT NOT NULL DEFAULT '',
                    run_id TEXT NOT NULL DEFAULT '',
                    workflow_id TEXT NOT NULL DEFAULT '',
                    source_ref TEXT NOT NULL DEFAULT '',
                    reinforcement INTEGER NOT NULL DEFAULT 1,
                    status TEXT NOT NULL DEFAULT 'active',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS ix_memory_items_active
                    ON memory_items (status, kind, scope, user_id, agent_id, run_id, workflow_id);
                CREATE TABLE IF NOT EXISTS memory_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    memory_id TEXT NOT NULL,
                    action TEXT NOT NULL,
                    relation TEXT NOT NULL DEFAULT '',
                    text TEXT NOT NULL,
                    metadata TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS ix_memory_history_memory_id
                    ON memory_history (memory_id, id);
                """
            )

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.db_path)
        db.row_factory = sqlite3.Row
        return db

    def _record_history(
        self,
        db: sqlite3.Connection,
        item: MemoryItem,
        *,
        action: str,
        relation: str = "",
    ) -> None:
        db.execute(
            """
            INSERT INTO memory_history (memory_id, action, relation, text, metadata, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                item.id,
                action,
                relation,
                item.text,
                json.dumps(item.metadata, ensure_ascii=False, sort_keys=True),
                _now_iso(),
            ),
        )

    def _find_duplicate(self, item: MemoryItem) -> MemoryItem | None:
        with self._connect() as db:
            rows = db.execute(
                """
                SELECT id, kind, text, scope, metadata, user_id, agent_id, run_id,
                       workflow_id, source_ref, reinforcement, created_at, updated_at
                FROM memory_items
                WHERE status = 'active'
                  AND kind = ?
                  AND scope = ?
                  AND user_id = ?
                  AND agent_id = ?
                  AND run_id = ?
                  AND workflow_id = ?
                  AND source_ref = ?
                ORDER BY updated_at DESC, id ASC
                """,
                (
                    item.kind,
                    item.scope,
                    item.user_id,
                    item.agent_id,
                    item.run_id,
                    item.workflow_id,
                    item.source_ref,
                ),
            ).fetchall()
        target = _identity_text(item.text)
        for row in rows:
            current = _row_to_item(row)
            if current is not None and _identity_text(current.text) == target:
                return current
        return None

    def _reinforce(self, current: MemoryItem, incoming: MemoryItem) -> MemoryItem:
        now = _now_iso()
        metadata = {**current.metadata, **incoming.metadata}
        reinforced = MemoryItem(
            id=current.id,
            kind=current.kind,
            text=current.text,
            scope=current.scope,
            metadata=metadata,
            user_id=current.user_id,
            agent_id=current.agent_id,
            run_id=current.run_id,
            workflow_id=current.workflow_id,
            source_ref=current.source_ref,
            reinforcement=current.reinforcement + incoming.reinforcement,
            created_at=current.created_at,
            updated_at=now,
        )
        with self._connect() as db:
            db.execute(
                """
                UPDATE memory_items
                SET metadata = ?, reinforcement = ?, updated_at = ?
                WHERE id = ? AND status = 'active'
                """,
                (
                    json.dumps(reinforced.metadata, ensure_ascii=False, sort_keys=True),
                    reinforced.reinforcement,
                    reinforced.updated_at,
                    reinforced.id,
                ),
            )
            self._record_history(db, reinforced, action="reinforce", relation="duplicate")
        return reinforced


def _item_row(item: MemoryItem) -> tuple[Any, ...]:
    return (
        item.id,
        item.kind,
        item.text,
        item.scope,
        json.dumps(item.metadata, ensure_ascii=False, sort_keys=True),
        item.user_id,
        item.agent_id,
        item.run_id,
        item.workflow_id,
        item.source_ref,
        item.reinforcement,
        item.created_at,
        item.updated_at,
    )


def _row_to_item(row: sqlite3.Row) -> MemoryItem | None:
    if row is None:
        return None
    return MemoryItem(
        id=str(row["id"]),
        kind=str(row["kind"]),
        text=str(row["text"]),
        scope=str(row["scope"]),
        metadata=_load_json_object(row["metadata"]),
        user_id=str(row["user_id"] or ""),
        agent_id=str(row["agent_id"] or ""),
        run_id=str(row["run_id"] or ""),
        workflow_id=str(row["workflow_id"] or ""),
        source_ref=str(row["source_ref"] or ""),
        reinforcement=int(row["reinforcement"] or 1),
        created_at=str(row["created_at"] or ""),
        updated_at=str(row["updated_at"] or ""),
    )


def _load_json_object(raw: Any) -> dict[str, Any]:
    if not raw:
        return {}
    try:
        payload = json.loads(str(raw))
    except json.JSONDecodeError:
        return {}
    return payload if isinstance(payload, dict) else {}


def _filter_sql(query: MemoryQuery) -> str:
    clauses: list[str] = []
    if query.kinds:
        clauses.append(f"kind IN ({','.join('?' for _ in query.kinds)})")
    for column in ("scope", "user_id", "agent_id", "run_id", "workflow_id"):
        if getattr(query, column):
            clauses.append(f"{column} = ?")
    return "AND " + " AND ".join(clauses) if clauses else ""


def _filter_values(query: MemoryQuery) -> tuple[str, ...]:
    values: list[str] = [str(kind) for kind in query.kinds]
    for column in ("scope", "user_id", "agent_id", "run_id", "workflow_id"):
        value = getattr(query, column)
        if value:
            values.append(str(value))
    return tuple(values)


def _score(query_tokens: set[str], item: MemoryItem) -> float:
    if not query_tokens:
        return 0.01 * item.reinforcement
    item_tokens = _tokens(" ".join([item.kind, item.scope, item.text, json.dumps(item.metadata, ensure_ascii=False)]))
    if not item_tokens:
        return 0.0
    overlap = query_tokens.intersection(item_tokens)
    if not overlap:
        return 0.0
    coverage = len(overlap) / len(query_tokens)
    density = len(overlap) / len(item_tokens)
    reinforcement_boost = min(item.reinforcement, 20) * 0.01
    return coverage + density * 0.25 + reinforcement_boost


def _tokens(value: str) -> set[str]:
    return {match.group(0).lower() for match in re.finditer(r"[A-Za-z][A-Za-z0-9_\-]*|[\u4e00-\u9fff]+", value)}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _clean(value: str) -> str:
    return str(value or "").strip()


def _clean_text(value: str | None) -> str:
    text = str(value or "").strip()
    if not text:
        raise ValueError("Memory text cannot be empty.")
    return text


def _identity_text(value: str) -> str:
    return " ".join(str(value or "").casefold().split())
