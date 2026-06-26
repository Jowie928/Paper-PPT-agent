from __future__ import annotations

from backend.agent_runtime.workflow import WorkflowDefinition, WorkflowRegistry, WorkflowStep


def build_academic_workflow_registry() -> WorkflowRegistry:
    registry = WorkflowRegistry()
    for workflow in (
        WorkflowDefinition(
            workflow_id="paper_to_ppt",
            display_name="Paper to PPT",
            intent_tags=("ppt", "slides", "幻灯片", "答辩", "presentation"),
            description="Convert an academic paper into a slide deck.",
            steps=(
                WorkflowStep("research", "research"),
                WorkflowStep("planning", "planning"),
                WorkflowStep("slide_build", "slide"),
                WorkflowStep("review", "review"),
                WorkflowStep("export", "export"),
            ),
        ),
        WorkflowDefinition(
            workflow_id="paper_summary",
            display_name="Paper Summary",
            intent_tags=("summary", "summarize", "总结", "贡献", "方法"),
            description="Summarize a paper's problem, method, evidence, and contribution.",
            steps=(
                WorkflowStep("research", "research"),
                WorkflowStep("writing", "writing"),
                WorkflowStep("review", "review"),
            ),
        ),
        WorkflowDefinition(
            workflow_id="literature_review",
            display_name="Literature Review",
            intent_tags=("literature", "related work", "相关工作", "文献"),
            description="Find and synthesize related work around a paper topic.",
            steps=(
                WorkflowStep("retrieval", "retrieval"),
                WorkflowStep("research", "research"),
                WorkflowStep("writing", "writing"),
                WorkflowStep("review", "review"),
            ),
        ),
        WorkflowDefinition(
            workflow_id="paper_qa",
            display_name="Paper Q&A",
            intent_tags=("qa", "question", "answer", "回答", "问题", "实验"),
            description="Answer focused questions grounded in the paper.",
            steps=(
                WorkflowStep("retrieval", "retrieval", optional=True),
                WorkflowStep("research", "research"),
                WorkflowStep("answer", "writing"),
                WorkflowStep("review", "review"),
            ),
        ),
    ):
        registry.register(workflow)
    return registry
