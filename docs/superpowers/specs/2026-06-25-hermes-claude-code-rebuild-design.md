# Hermes/Claude Code 参考式重构设计

## 状态

本设计记录已经过方向确认，当前阶段只定义重构边界、参考来源和目标架构。进入实现前，需要先写 implementation plan，再从干净基线开始执行。

## 背景

当前 `main` 相对 `origin/main` 已经 ahead 35 个提交，包含 project memory、Codex multi-agent workflow、artifact store、runner、前端默认入口和相关测试。这些修改里有有价值的经验，但整体架构已经变得不够清晰。

确认的干净基线是：

- `origin/main`: `66c19e7d1339ef8c601622e0093a483f0b52f23c`
- 当前 `HEAD`: `c59b1cc9bbaf22485ac5084ea9741c22f3b9385a`
- `merge-base(origin/main, HEAD)`: `66c19e7d1339ef8c601622e0093a483f0b52f23c`

因此正式重构应从 `origin/main` 新开干净 worktree 或分支。当前 `main` 保留为参考实现，不直接继续在其上重构。

## 参考来源

### Hermes Agent

本地参考路径：`D:\agent-reference\hermes-agent`

Hermes 是 MIT 许可，可以作为架构参考，也可在后续必要时吸收少量代码，但本次设计优先采用参考式重写。

重点参考：

- 多 agent topology。
- `delegate_task` 子 agent 模式。
- 父/子 session 关系。
- tool registry 和 toolsets。
- subagent 并发、暂停、中断和生命周期事件。
- observability hooks。
- skills/plugins 的组织方式。

不参考或暂不引入：

- CLI/TUI/gateway/messaging 产品形态。
- cron、desktop、website、Telegram/Slack/WhatsApp 等平台能力。
- Hermes 全仓库目录结构。

### Claude Code

本地参考路径：`D:\agent-reference\claude-code-2.1.88`

Claude Code 包许可证为 Anthropic all rights reserved，只能作为架构参考，不能拷贝实现代码。

重点参考：

- agent harness。
- 统一 `Tool` 契约。
- tool orchestration 和并发控制。
- permission rule、ask/allow/deny、interactive permission queue。
- session memory、memdir、agent memory、memory snapshot 分层。
- system prompt section registry。
- runtime prompt injection。

重点源结构参考：

- `../src/Tool.ts`
- `../src/services/tools/toolOrchestration.ts`
- `../src/tools/AgentTool/AgentTool.tsx`
- `../src/tools/AgentTool/runAgent.ts`
- `../src/utils/permissions/permissions.ts`
- `../src/hooks/toolPermission/PermissionContext.ts`
- `../src/utils/systemPrompt.ts`
- `../src/constants/systemPromptSections.ts`
- `../src/context.ts`
- `../src/services/SessionMemory/sessionMemory.ts`
- `../src/memdir/memdir.ts`
- `../src/tools/AgentTool/agentMemory.ts`

## 核心判断

目标不是把 Paper-PPT Agent 改成 Hermes fork，也不是模仿 Claude Code 的完整终端产品。

目标是：

```text
Paper-PPT Agent
  = Hermes-style multi-agent topology
  + Claude-Code-style harness/tool/permission/memory/prompt layers
  + Paper-PPT-specific workflow/artifact/export
```

## 重构策略

采用 clean rebuild with preserved reference：

1. 从 `origin/main` 新开干净 worktree。
2. 当前 `main` 仅作为参考实现和测试样本。
3. 重新设计并实现底座边界。
4. 有选择地迁移当前 `main` 中的 artifact contract、runner 经验、orchestrator 测试和 UI 行为。
5. 不把当前 `backend/orchestrator/multi_agent_*` 原样作为最终结构。

建议 worktree：

```bash
git worktree add .worktrees/hermes-rebuild origin/main
```

## 设计原则

### 可以重，但必须有理由

允许引入较重的架构边界，但每个边界必须满足至少一个条件：

- Hermes 或 Claude Code 都证明这是稳定平台能力。
- Paper-PPT 当前 workflow 已经有真实调用点。
- 如果不独立成模块，会导致权限、安全、prompt、memory、tool 执行或多 agent 生命周期混在一起。
- 后续扩展多 agent 时会反复复用。

### 不能空壳先行

设计文档可以描述完整目标形态，但代码不提前创建大量无调用点目录。

第一阶段可以保留概念边界，但只实现当前 workflow 需要的接口和模块。

### 产品 workflow 优先

Agent 底座服务 Paper-PPT，不反过来让 Paper-PPT 变成通用 agent 平台 demo。

论文解析、研究、分镜、SVG 生成、视觉审查、PPTX 导出、模板系统和前端工作台是产品主线，不能被通用 agent 平台复杂度吞掉。

## 目标架构

### Agent 底座

第一阶段建议形成 `backend/agent_runtime/`，根据真实需求逐步扩展。

核心边界：

- `task`: `AgentTask`、`AgentResult`、`AgentRole`、`AgentRunContext`。
- `harness`: 单个 agent 的运行控制，负责 prompt assembly、tool list、permission context、memory context 和 event stream。
- `tools`: tool definition、tool registry、tool execution、tool result。
- `permissions`: ask/allow/deny、rule matching、stage scoped permission、headless denial。
- `prompts`: prompt sections、runtime injection、role prompt assembly。
- `memory`: session memory、project memory、agent memory snapshot。
- `events`: normalized event stream，供后端进度和前端展示复用。

注意：第一阶段不需要把这些都拆成目录。可以先用少量文件承载清晰接口，等代码量和调用点增长后再拆目录。

### Paper-PPT workflow

Paper-PPT 业务放在 `backend/workflows/paper_ppt/` 或等价边界中。

固定角色：

- `Researcher`: 提取论文事实、外部研究、图表素材。
- `Storyboarder`: 生成 deck plan、slide specs、叙事结构。
- `SlideBuilder`: 单页 SVG 和 notes。
- `Reviewer`: 审查事实、布局、视觉质量和合约符合度。
- `Reviser`: 按 reviewer 问题定向返工。
- `Exporter`: 确定性后处理和 PPTX 导出。

关键原则：

- 后端 workflow 是控制平面。
- Agent 是执行单元。
- Agent 不能自行决定全局阶段推进。
- 所有阶段交接通过 artifact contract，而不是只靠自然语言日志。

### Artifact contract

保留并重设结构化 artifact 思路，但不要照搬当前 `multi_agent/` 实现。

第一阶段至少需要：

- `run_state.json`
- `events.jsonl`
- `research/findings.json`
- `storyboard/deck_plan.json`
- `storyboard/slide_specs.json`
- `slides/slide_XXX/slide.svg`
- `slides/slide_XXX/notes.md`
- `reviews/slide_XXX_round_N.json`
- `agent_report.json`

导出仍以确定性 `finalize/export` 为准，不让 agent 直接产出最终 PPTX。

## Prompt 分层

参考 Claude Code 的 section registry 和 runtime injection，Paper-PPT 的 prompt 应分层：

1. System base: 全局行为边界。
2. Product rules: Paper-PPT 任务原则。
3. Role instructions: Researcher/Storyboarder/Builder/Reviewer/Reviser。
4. Tool instructions: 当前角色可用工具及限制。
5. Memory context: 项目记忆、用户偏好、历史失败。
6. Artifact contract: 必须写入的文件和 schema。
7. Runtime injection: 当前 slide、当前 revision、用户反馈、错误摘要。

这样避免把所有内容拼成一个巨大 prompt。

## Permission 和 tool 边界

不同角色拿不同工具集：

- Researcher: read source、search、extract、optional web。
- Storyboarder: read research artifacts、write storyboard artifacts。
- SlideBuilder: read storyboard/design/template、write slide SVG/notes。
- Reviewer: read slide/research/storyboard、write review JSON，不写 slide。
- Reviser: read review、write specified slide。
- Exporter: 不走 LLM agent，调用确定性后端代码。

默认策略：

- headless agent 不允许交互式权限请求。
- 子 agent 不能获得父 agent 没有的工具。
- Reviewer 默认无写 SVG 权限。
- Exporter 不暴露给 agent。
- 危险 shell/file 操作必须被拒绝或由后端确定性执行。

## Memory 边界

参考 Claude Code 的分层方式，结合当前项目需求：

- Session memory: 当前生成任务内的阶段摘要和失败修复记录。
- Project memory: 跨任务的项目偏好、模板偏好、常见问题。
- Agent memory: 按角色保存经验，例如 Builder 常见 SVG 错误、Reviewer 常见审查标准。
- Handoff: 只给人和下一个对话用，不进入复杂 memory 系统。

第一阶段优先实现 session/project memory 的接口。Agent memory snapshot 可以只设计，不立即实现。

## Handoff

Handoff 必须轻量。

第一阶段只使用：

```text
docs/HANDOFF.md
```

固定结构：

```text
# Handoff

## Current Goal
## Current Baseline
## Decisions
## Active Files
## Open Questions
## Next Step
```

不创建 `agent_core/handoff/`，不做 JSONL 事件库，不自动维护。需要切换对话时，手动更新这个文件即可。

## Frontend 影响

前端继续围绕生成任务和进度展示，而不是暴露完整 agent 平台。

需要展示：

- 当前 workflow 阶段。
- 当前 active agent role。
- 每页 build/review/revise 状态。
- 风险页和 reviewer 结论。
- 失败时的可恢复信息。

不需要第一阶段展示：

- 通用 agent 管理 UI。
- 任意 agent 创建器。
- Hermes/Claude Code 式完整 TUI 功能。

## 测试策略

第一阶段用 fake runner 保证可测试，不依赖真实 Claude/Codex 登录态。

重点测试：

- Agent task contract。
- Prompt section assembly。
- Permission rule matching。
- Tool registry 和 role toolset。
- Artifact schema validation。
- Paper-PPT workflow happy path。
- Reviewer fail -> Reviser -> Reviewer retry。
- 超过返工上限后的 risk export。
- Handoff 文档存在并包含当前决策。

## 非目标

第一阶段不做：

- 直接 fork Hermes。
- 拷贝 Claude Code 实现代码。
- 通用 agent 平台。
- 任意用户自定义 agent DAG。
- CLI/TUI/gateway/messaging/cron。
- 自动 handoff 系统。
- 完整 agent memory snapshot。
- 删除当前 `main` 上已有修改。

## 迁移顺序

建议实施顺序：

1. 创建干净 worktree。
2. 写轻量 `docs/HANDOFF.md`。
3. 建立最小 agent runtime contract。
4. 建立 prompt section assembly。
5. 建立 tool registry 和 role toolset。
6. 建立 permission context。
7. 建立 Paper-PPT artifact store。
8. 建立 fixed-role Paper-PPT orchestrator。
9. 接 fake runner 测试。
10. 接 Codex/Claude runner adapter。
11. 接后端 generate endpoint。
12. 接前端进度展示。

## 成功标准

- 从 `origin/main` 干净基线可以完成一次 paper-to-PPT workflow 重构。
- 架构能解释每个重模块为什么存在。
- Agent role、tool、permission、prompt、memory、artifact 不再混在一个大 orchestrator 里。
- 当前 `main` 的有价值经验被保留为测试或设计输入。
- handoff 足够轻，切换对话时可以快速恢复上下文。
