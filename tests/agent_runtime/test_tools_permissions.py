from backend.agent_runtime.permissions import PermissionDecision, PermissionPolicy, can_use_tool
from backend.agent_runtime.task import AgentRole
from backend.agent_runtime.tool_provider import LocalToolProvider, MCPToolProvider
from backend.agent_runtime.tools import ToolDefinition, ToolRegistry, ToolResult, role_tool_names


def test_role_tool_names_are_scoped() -> None:
    assert "write_slide_svg" in role_tool_names(AgentRole.SLIDE_BUILDER)
    assert "write_slide_svg" not in role_tool_names(AgentRole.REVIEWER)
    assert "write_review" in role_tool_names(AgentRole.REVIEWER)


def test_permission_denies_unscoped_tool() -> None:
    decision = can_use_tool(AgentRole.REVIEWER, "write_slide_svg")

    assert decision == PermissionDecision.DENY


def test_permission_allows_scoped_tool() -> None:
    decision = can_use_tool(AgentRole.STORYBOARDER, "write_storyboard")

    assert decision == PermissionDecision.ALLOW


def test_tool_definition_to_schema() -> None:
    tool = ToolDefinition(
        name="write_review",
        description="Write a slide review.",
        input_schema={"type": "object", "properties": {"slide_id": {"type": "integer"}}},
        output_schema={"type": "object", "properties": {"path": {"type": "string"}}},
        toolset="review",
        side_effect="write",
        artifact_kinds=("review",),
    )

    schema = tool.to_schema()

    assert schema["name"] == "write_review"
    assert schema["description"] == "Write a slide review."
    assert schema["input_schema"]["type"] == "object"
    assert schema["output_schema"]["type"] == "object"
    assert schema["provider"] == "local"
    assert schema["toolset"] == "review"
    assert schema["side_effect"] == "write"
    assert schema["artifact_kinds"] == ["review"]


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
