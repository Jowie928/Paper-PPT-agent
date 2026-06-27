# Tools and Permissions V1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a typed tool registry, structured tool results, and role-scoped permission policy to the academic multi-agent runtime.

**Architecture:** Evolve the existing thin `tools.py`, `tool_provider.py`, and `permissions.py` boundary instead of replacing it. Keep workflow runners compatible by preserving `LocalToolProvider.tools_for_role()` while adding the richer `available_tools()`, `execute()`, and policy APIs. MCP remains a placeholder provider in V1.

**Tech Stack:** Python dataclasses, enum/typing, pytest, existing `backend.agent_runtime` modules.

---

## File Structure

- Modify `backend/agent_runtime/tools.py`
  - Owns `ToolDefinition`, `ToolResult`, `ToolRegistry`, default tool definitions, and `role_tool_names`.
- Modify `backend/agent_runtime/permissions.py`
  - Owns `PermissionDecision`, `PermissionCheck`, `PermissionPolicy`, and the compatibility `can_use_tool()`.
- Modify `backend/agent_runtime/tool_provider.py`
  - Owns `ToolProvider`, `LocalToolProvider`, compatibility `RuntimeTool`, and placeholder `MCPToolProvider`.
- Modify `backend/agent_runtime/__init__.py`
  - Exports the new runtime types.
- Modify `tests/agent_runtime/test_tools_permissions.py`
  - Covers registry, result, policy, provider, and compatibility behavior.
- Modify `tests/agent_runtime/test_runtime_services.py`
  - Keeps the old `tools_for_role()` behavior covered.
- Modify `docs/AGENT_REFERENCE_MAPPING.md`
  - Marks tools/permissions V1 as implemented.
- Modify `docs/HANDOFF.md`
  - Adds tools/permissions V1 shape and updated verification.

---

### Task 1: Tests for Tool Registry and Structured Results

**Files:**
- Modify: `tests/agent_runtime/test_tools_permissions.py`
- Test command: `python -m pytest tests\agent_runtime\test_tools_permissions.py -q --basetemp=.pytest_tmp`

- [ ] **Step 1: Write failing registry/result tests**

Add tests that expect:

```python
from backend.agent_runtime.tools import ToolResult, ToolRegistry


def test_tool_registry_registers_and_dispatches_structured_result() -> None:
    registry = ToolRegistry()
    registry.register(
        ToolDefinition(
            name="echo_tool",
            description="Echo a value.",
            input_schema={"type": "object", "properties": {"value": {"type": "string"}}},
            output_schema={"type": "object", "properties": {"value": {"type": "string"}}},
            toolset="test",
            side_effect="read",
        ),
        handler=lambda args: ToolResult.success(
            "echo_tool",
            data={"value": args["value"]},
        ),
    )

    result = registry.dispatch("echo_tool", {"value": "ok"})

    assert result.ok is True
    assert result.tool_name == "echo_tool"
    assert result.provider == "local"
    assert result.data == {"value": "ok"}
    assert result.error is None


def test_tool_registry_returns_structured_failure_for_unknown_tool() -> None:
    result = ToolRegistry().dispatch("missing_tool", {})

    assert result.ok is False
    assert result.tool_name == "missing_tool"
    assert "Unknown tool" in str(result.error)


def test_tool_registry_wraps_handler_exceptions() -> None:
    registry = ToolRegistry()
    registry.register(
        ToolDefinition(
            name="bad_tool",
            description="Raises.",
            input_schema={"type": "object"},
            output_schema={"type": "object"},
            toolset="test",
            side_effect="read",
        ),
        handler=lambda args: (_ for _ in ()).throw(ValueError("bad input")),
    )

    result = registry.dispatch("bad_tool", {})

    assert result.ok is False
    assert result.tool_name == "bad_tool"
    assert "Tool execution failed" in str(result.error)
```

- [ ] **Step 2: Run tests and verify red**

Run:

```powershell
python -m pytest tests\agent_runtime\test_tools_permissions.py -q --basetemp=.pytest_tmp
```

Expected: fails because `ToolResult` and `ToolRegistry` do not exist and `ToolDefinition` does not accept V1 fields.

- [ ] **Step 3: Implement minimal registry/result**

In `backend/agent_runtime/tools.py`, add:

```python
@dataclass(frozen=True)
class ToolResult:
    ok: bool
    tool_name: str
    provider: str = "local"
    data: dict[str, Any] = field(default_factory=dict)
    error: str | None = None
    artifacts: tuple[str, ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def success(cls, tool_name: str, *, data: dict[str, Any] | None = None, artifacts: tuple[str, ...] = (), metadata: dict[str, Any] | None = None, provider: str = "local") -> "ToolResult":
        return cls(True, tool_name, provider=provider, data=dict(data or {}), artifacts=tuple(artifacts), metadata=dict(metadata or {}))

    @classmethod
    def failure(cls, tool_name: str, error: str, *, metadata: dict[str, Any] | None = None, provider: str = "local") -> "ToolResult":
        return cls(False, tool_name, provider=provider, error=str(error), metadata=dict(metadata or {}))
```

Extend `ToolDefinition` with `output_schema`, `provider`, `toolset`, `side_effect`, `artifact_kinds`, and `enabled`.

Add `ToolRegistry.register()`, `get()`, `definitions()`, `definitions_for_toolset()`, and `dispatch()`.

- [ ] **Step 4: Run registry tests**

Run:

```powershell
python -m pytest tests\agent_runtime\test_tools_permissions.py -q --basetemp=.pytest_tmp
```

Expected: registry/result tests pass; later provider/policy tests may still need implementation.

---

### Task 2: Permission Policy and Provider Execution

**Files:**
- Modify: `backend/agent_runtime/permissions.py`
- Modify: `backend/agent_runtime/tool_provider.py`
- Modify: `tests/agent_runtime/test_tools_permissions.py`
- Modify: `tests/agent_runtime/test_runtime_services.py`

- [ ] **Step 1: Write failing policy/provider tests**

Add tests that expect:

```python
from backend.agent_runtime.permissions import PermissionPolicy
from backend.agent_runtime.tool_provider import LocalToolProvider, MCPToolProvider
from backend.agent_runtime.tools import build_default_tool_registry


def test_permission_policy_returns_explicit_check() -> None:
    check = PermissionPolicy().check(AgentRole.REVIEWER, "write_slide_svg")

    assert check.decision == PermissionDecision.DENY
    assert check.role == AgentRole.REVIEWER
    assert check.tool_name == "write_slide_svg"
    assert check.requires_user_approval is False
    assert "cannot use" in check.reason


def test_local_tool_provider_lists_only_allowed_definitions() -> None:
    provider = LocalToolProvider()

    reviewer_tools = provider.available_tools(AgentRole.REVIEWER)
    reviewer_names = tuple(tool.name for tool in reviewer_tools)

    assert "write_review" in reviewer_names
    assert "write_slide_svg" not in reviewer_names
    assert all(tool.provider == "local" for tool in reviewer_tools)


def test_local_tool_provider_denies_cross_role_execution() -> None:
    provider = LocalToolProvider()

    result = provider.execute(AgentRole.REVIEWER, "write_slide_svg", {"slide_id": 1})

    assert result.ok is False
    assert result.tool_name == "write_slide_svg"
    assert "cannot use" in str(result.error)


def test_exporter_can_access_export_tool() -> None:
    names = tuple(tool.name for tool in LocalToolProvider().available_tools(AgentRole.EXPORTER))

    assert "export_pptx" in names


def test_mcp_provider_is_placeholder_in_v1() -> None:
    provider = MCPToolProvider(server_name="demo")

    assert provider.available_tools(AgentRole.RESEARCHER) == ()
    assert provider.get_tool("anything") is None
    assert provider.execute(AgentRole.RESEARCHER, "anything", {}).ok is False
```

- [ ] **Step 2: Run tests and verify red**

Run:

```powershell
python -m pytest tests\agent_runtime\test_tools_permissions.py tests\agent_runtime\test_runtime_services.py -q --basetemp=.pytest_tmp
```

Expected: fails because `PermissionPolicy`, `available_tools()`, `execute()`, and `MCPToolProvider` do not exist.

- [ ] **Step 3: Implement policy/provider**

In `permissions.py`, add `PermissionCheck` and `PermissionPolicy.check()`. Keep `can_use_tool()` returning `PermissionDecision` for existing callers.

In `tool_provider.py`, implement:

```python
RuntimeTool = ToolDefinition

class LocalToolProvider:
    provider_name = "local"

    def __init__(self, *, registry: ToolRegistry | None = None, policy: PermissionPolicy | None = None) -> None:
        self.registry = registry or build_default_tool_registry()
        self.policy = policy or PermissionPolicy()

    def available_tools(self, role: AgentRole) -> tuple[ToolDefinition, ...]:
        ...

    def tools_for_role(self, role: AgentRole) -> tuple[ToolDefinition, ...]:
        return self.available_tools(role)

    def get_tool(self, name: str) -> ToolDefinition | None:
        return self.registry.get(name)

    def execute(self, role: AgentRole, name: str, args: dict[str, Any] | None = None) -> ToolResult:
        ...
```

Add `MCPToolProvider` placeholder with empty availability and structured failure on execute.

- [ ] **Step 4: Run policy/provider tests**

Run:

```powershell
python -m pytest tests\agent_runtime\test_tools_permissions.py tests\agent_runtime\test_runtime_services.py -q --basetemp=.pytest_tmp
```

Expected: all selected tests pass.

---

### Task 3: Runtime Exports, Docs, and Verification

**Files:**
- Modify: `backend/agent_runtime/__init__.py`
- Modify: `docs/AGENT_REFERENCE_MAPPING.md`
- Modify: `docs/HANDOFF.md`
- Test command: `python -m pytest tests\agent_runtime tests\academic tests\workflows\paper_ppt tests\api\test_agent_mvp_dispatch.py -q --basetemp=.pytest_tmp`

- [ ] **Step 1: Export new runtime types**

Export:

```python
MCPToolProvider
PermissionCheck
PermissionPolicy
ToolDefinition
ToolProvider
ToolRegistry
ToolResult
build_default_tool_registry
```

- [ ] **Step 2: Update docs**

Update `docs/AGENT_REFERENCE_MAPPING.md` tool rows to say tools/permissions V1 now has typed definitions, structured results, registry dispatch, and explicit role policy.

Update `docs/HANDOFF.md` with:

- Tools and Permissions V1 shape.
- Focused verification command and result.
- Next recommended module: prompt/harness.

- [ ] **Step 3: Run focused verification**

Run:

```powershell
python -m pytest tests\agent_runtime tests\academic tests\workflows\paper_ppt tests\api\test_agent_mvp_dispatch.py -q --basetemp=.pytest_tmp
```

Expected: all tests pass.

- [ ] **Step 4: Run smoke check**

Run:

```powershell
python scripts\run_paper_ppt_agent_smoke.py --fake --num-pages 1 --project-dir .pytest_tmp\paper-ppt-tools-smoke
```

Expected: exports `.pytest_tmp\paper-ppt-tools-smoke\exports\presentation_agent_mvp.pptx`.

If Windows ACL blocks `.pytest_tmp` writes, rerun the same command with elevated permission.

- [ ] **Step 5: Commit**

Run:

```powershell
git add backend\agent_runtime\tools.py backend\agent_runtime\tool_provider.py backend\agent_runtime\permissions.py backend\agent_runtime\__init__.py docs\AGENT_REFERENCE_MAPPING.md docs\HANDOFF.md docs\superpowers\plans\2026-06-27-tools-permissions-v1-implementation.md
git add -f tests\agent_runtime\test_tools_permissions.py tests\agent_runtime\test_runtime_services.py
git commit -m "feat: add tool registry and permission policy"
```

## Self-Review

- Spec coverage: tool definitions, result object, registry, policy, provider, MCP placeholder, tests, and docs are covered.
- Scope check: no real MCP, sandbox, plugin marketplace, UI, telemetry, or workflow-wide tool routing is included.
- Type consistency: `ToolResult`, `ToolRegistry`, `PermissionPolicy`, `LocalToolProvider`, and `MCPToolProvider` names match the design spec.
