from backend.agent_runtime.permissions import PermissionDecision, can_use_tool
from backend.agent_runtime.task import AgentRole
from backend.agent_runtime.tools import ToolDefinition, role_tool_names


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
    )

    schema = tool.to_schema()

    assert schema["name"] == "write_review"
    assert schema["description"] == "Write a slide review."
    assert schema["input_schema"]["type"] == "object"
