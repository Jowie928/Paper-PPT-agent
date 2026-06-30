from __future__ import annotations

from backend.agent_runtime.agents import AgentDefinition, AgentRegistry
from backend.agent_runtime.task import AgentRole


def build_academic_agent_registry() -> AgentRegistry:
    registry = AgentRegistry()
    for agent in (
        AgentDefinition(
            "coordinator",
            AgentRole.COORDINATOR,
            "Coordinator Agent",
            capabilities=("intent_routing", "workflow_selection"),
        ),
        AgentDefinition(
            "research",
            AgentRole.RESEARCHER,
            "Research Agent",
            capabilities=("paper_reading", "finding_extraction", "summarization"),
            tool_names=("read_source", "write_research"),
        ),
        AgentDefinition(
            "planning",
            AgentRole.STORYBOARDER,
            "Planning Agent",
            capabilities=("outline_planning", "storyboarding", "argument_structure"),
            tool_names=("read_research", "write_storyboard"),
        ),
        AgentDefinition(
            "slide",
            AgentRole.SLIDE_BUILDER,
            "Slide Agent",
            capabilities=("svg_authoring", "speaker_notes"),
            tool_names=("read_storyboard", "write_slide_svg", "write_notes"),
        ),
        AgentDefinition(
            "writing",
            AgentRole.WRITER,
            "Writing Agent",
            capabilities=("academic_summary", "literature_review_writing"),
        ),
        AgentDefinition(
            "answer",
            AgentRole.ANSWERER,
            "Answer Agent",
            capabilities=("paper_question_answering", "grounded_answer_writing"),
            tool_names=("read_research", "read_retrieval_notes", "write_answer"),
        ),
        AgentDefinition(
            "review",
            AgentRole.REVIEWER,
            "Review Agent",
            capabilities=("quality_review", "consistency_check"),
            tool_names=("read_slide_svg", "read_research", "write_review"),
        ),
        AgentDefinition(
            "retrieval",
            AgentRole.RETRIEVAL,
            "Retrieval Agent",
            capabilities=("paper_search", "citation_lookup"),
        ),
        AgentDefinition(
            "export",
            AgentRole.EXPORTER,
            "Export Agent",
            capabilities=("artifact_export", "pptx_export"),
        ),
    ):
        registry.register(agent)
    return registry
