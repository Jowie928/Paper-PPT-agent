# Memory V2 Light Design

## Goal

Improve the existing memory module without turning it into a vector-memory platform.

The project already has the right memory skeleton:

- `FileMemoryStore` for run/project/user snapshots
- `SQLiteMemoryService` for typed searchable memories
- `MemoryContextBuilder` for bounded prompt injection
- academic and Paper-PPT workflow writes

Memory V2 should make this baseline more useful and easier to explain in interviews.

## Reference Takeaways

### mem0

Use:

- lifecycle model: add, search, get, get_all, update, delete, history
- metadata and identity filters
- explicit update/delete history

Do not use now:

- vector-store provider matrix
- server/client platform layer
- LLM extraction pipeline
- expiration and quota systems

### Akashic

Use:

- typed memory categories
- dedupe/reinforcement idea
- keyword lane as a deterministic fallback
- injection planning with strict character budget
- source references in injected memory

Do not use now:

- sqlite-vec
- embedding hotness scoring
- LLM sufficiency checker
- proactive memory optimizer
- background consolidation loop

## V2 Scope

Implement three small upgrades:

1. **Dedupe and reinforcement on write**
   - Adding the same memory identity and normalized text should reinforce the existing memory instead of creating duplicates.
   - Reinforcement should be visible in `MemoryItem.reinforcement`.
   - History should record a `reinforce` action.

2. **Better deterministic scoring**
   - Keep local token scoring.
   - Score should consider both query coverage and memory density so concise, targeted memories outrank long noisy ones.
   - Reinforcement remains a small boost, not the whole score.

3. **More explainable prompt injection**
   - `MemoryContextBuilder` should use a stable kind priority instead of alphabetical ordering.
   - It should include short source references when present.
   - It must keep the existing character budget behavior.

## Non-Goals

Do not add:

- embeddings
- vector DB
- LLM memory extraction
- LLM-as-judge memory sufficiency
- dashboard/API
- cross-project memory server

## Acceptance Criteria

- Duplicate memory writes reinforce the existing row and preserve history.
- Search ranks concise relevant memory above broad noisy memory.
- Reinforced memories can outrank otherwise equal memories.
- Prompt memory context is ordered by kind priority and includes source references.
- Existing academic demo and regression tests keep passing.
