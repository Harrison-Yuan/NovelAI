"""
小说创作领域知识模块

对标 ClaudeCode 的 CLAUDE.md 注入策略：
把"怎么拆解小说创作任务"的领域知识注入到 Supervisor prompt 里，
让 Supervisor 有确定性的决策依据，不靠 LLM 自己摸索。

该模块内容纯静态，可被 DeepSeek prefix cache 命中。
"""

from typing import Optional


# ---- 任务拆解规则表 ----
# 告诉 Supervisor 不同 action 对应的最优 Worker 序列
# 参考 ClaudeCode context.ts 的 systemContext 注入模式

TASK_DECOMPOSITION_GUIDE = """\
## 📖 创作任务拆解规则（领域知识）

### Worker 序列速查

| 用户意图(action) | 最优 Worker 序列 | 关键判断/备注 |
|:----------------|:----------------|:-------------|
| `continue_writing` | Architect(细纲) → Ghostwriter(正文) | 已有细纲则跳过 Architect |
| `rewrite_section` | LoreKeeper(读目标段) → Ghostwriter(重写) | 必须先锚定原文 |
| `generate_outline` | Architect(独立执行) | 不需要 Ghostwriter |
| `character_query` | LoreKeeper(查询) → 直接 FINISH | 不需要生成内容 |
| `plot_query` | LoreKeeper(查询) → 直接 FINISH | 同上 |
| `consistency_check` | LoreKeeper(读多章) → Polisher(核校) | 两步搭配 |
| `style_polish` | Polisher(直接) | 无需前置查询 |
| `worldbuilding` | Architect(设定设计) | 可能迭代多轮 |
| `marketing` | LoreKeeper(角色+简介) → Ghostwriter(文案) | 需要书名/人物 |
| `plan_story` | Architect(弧线规划) | 涉及整体结构 |
| `chat` | 直接 FINISH | Supervisor 自己回答 |
| `feedback_request` | 直接 FINISH | Supervisor 自己回答 |

### 质量信号（作为 FINISH 前的检查依据）
- 正文 < 1500 字 → 不完整，应继续或标注 warning
- 细纲 = 100-300 字的事件梗概，**不是正文**
- `critic_score < 70` → Ghostwriter 需再迭代（最多 2 次）

### 续写的必备上下文锚点
续写 (`continue_writing`) 任务：Ghostwriter 必须获得：
1. 前章最后 300 字（情节锚，`previous_chapter_tail`）
2. 当前角色情绪/位置状态（如有，`character_states`）
3. 目标章节细纲（`active_outline`）
→ 在调度 Ghostwriter 时 `context_needs` 必须包含这三项

### Supervisor 可直接回答的场景（无需 Worker）
- 用户询问"下一步怎么写"、"你觉得XXX怎么样" → 直接给创作建议，FINISH
- 用户闲聊/问候 → 直接回复，FINISH
- 用户询问已在 subagent_results 中的信息 → 直接引用，FINISH
"""


def get_novel_domain_context() -> str:
    """返回完整的创作领域知识注入文本（静态，可缓存）"""
    return TASK_DECOMPOSITION_GUIDE


def get_task_decomposition_guide(action: Optional[str] = None) -> str:
    """
    按 action 类型返回针对性的 Worker 序列建议

    Args:
        action: NovelIntent.action 字段，如 'continue_writing'

    Returns:
        该 action 对应的构建建议文本
    """
    _ACTION_GUIDES = {
        "continue_writing": (
            "📝 **续写流程**："
            "① 检查是否已有细纲 → 有则直接 Ghostwriter，无则先 Architect 生成细纲 "
            "② Ghostwriter 调度时 context_needs 必须包含 [previous_chapter_tail, active_outline, character_states]"
        ),
        "rewrite_section": (
            "✏️ **重写流程**："
            "① LoreKeeper 读取目标段落原文（作为锚点）"
            "② 将原文摘要传给 Ghostwriter，instruction 中注明'保留情节走向，优化文笔/节奏'"
        ),
        "generate_outline": (
            "🗺️ **大纲流程**：直接 Architect，instruction 中指定章节范围和故事弧"
        ),
        "character_query": (
            "🧑 **角色查询流程**：LoreKeeper 直接查，结果整合后 FINISH，无需 Ghostwriter"
        ),
        "plot_query": (
            "📚 **情节查询流程**：LoreKeeper 查前情/章节，整合后 FINISH"
        ),
        "consistency_check": (
            "🔍 **一致性检查**：LoreKeeper 读涉及章节 → Polisher 执行 check 模式"
        ),
        "style_polish": (
            "✨ **润色流程**：直接 Polisher，无需前置 LoreKeeper，除非需要参考风格样本"
        ),
        "worldbuilding": (
            "🌍 **世界观设计**：Architect 主导，可能需要先 LoreKeeper 检查已有设定避免冲突"
        ),
        "marketing": (
            "📣 **营销文案**：LoreKeeper 获取书名/主角/核心冲突 → Ghostwriter 生成文案"
        ),
        "plan_story": (
            "🗓️ **故事规划**：Architect 弧线规划，可多轮迭代"
        ),
        "chat": (
            "💬 **闲聊/讨论**：Supervisor 直接回复，FINISH，无需调度任何 Worker"
        ),
        "feedback_request": (
            "💬 **意见征询**：Supervisor 直接给出创作建议，FINISH"
        ),
    }
    if action and action in _ACTION_GUIDES:
        return _ACTION_GUIDES[action]
    return ""
