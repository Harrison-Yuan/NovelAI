"""
Supervisor Node - 层级主管架构的核心

设计理念：
- Supervisor 不干活，只做路由决策
- 使用 structured_output 强制输出结构化指令
- Workers (Subagent) 干完活必须回到 Supervisor 汇报

核心流程：
1. 收集当前状态和之前的执行结果
2. LLM 决策下一步该交给谁（或结束）
3. 输出结构化的路由指令
"""

from typing import Dict, Any, List, Literal, Optional
from pydantic import BaseModel, Field
from enum import Enum
from langgraph.runtime import Runtime

from app.langgraph_agent.state import AgentState, update_core, update_runtime, WorkMode
from app.langgraph_agent.context import AgentContext
from app.langgraph_agent.subagents.scenario_config import (
    Scenario, PrimaryScenario, SCENARIO_LABELS, SCENARIO_DEFAULT_NEEDS, 
    CONTEXT_CATEGORY_LABELS, CONTEXT_NEED_TOOL_MAP,
    get_default_context_needs, get_scenario_label, get_primary_scenario,
)
from app.langgraph_agent.sse import (
    push_content,
    push_log,
)
from app.llm.factory import get_llm_provider
from app.llm.base import Message
from langsmith import traceable
from app.core.logging_config import get_logger
from app.core.log_utils import truncate_string
# 🔥 token 参数统一来源
from app.langgraph_agent.token_budget import (
    supervisor_compressed_result_max_tokens,
    supervisor_decision_max_tokens,
    get_supervisor_model,
)
# 🔥 新增：智能上下文加载
from app.langgraph_agent.smart_context_loader import (
    load_hierarchical_context,
    select_relevant_scratchpads,
    build_results_section_compressed,
    detect_task_type,
)
# 🔥 新增：上下文预算监控（AutoCompact + 熔断）
from app.langgraph_agent.context_budget_monitor import get_context_budget_monitor
# 🔥 跨会话记忆注入
from app.services.agent_memory.memory_store import get_memory_summary
# 🔥 小说创作领域知识（Worker 序列规则表）
from app.langgraph_agent.nodes.novel_domain_knowledge import (
    get_novel_domain_context,
    get_task_decomposition_guide,
)

logger = get_logger(__name__)


class WorkerType(str, Enum):
    """可用的 Worker 类型"""
    LORE_KEEPER = "LoreKeeper"      # 知识查询
    GHOSTWRITER = "Ghostwriter"      # 正文写作
    ARCHITECT = "Architect"          # 大纲设计
    POLISHER = "Polisher"            # 润色检查
    IDE_EDITOR = "IDEEditor"         # 🔥 IDE/文件操作
    FINISH = "FINISH"                # 任务完成


class SupervisorDecision(BaseModel):
    """Supervisor 的决策输出（结构化）"""
    next_worker: Literal["LoreKeeper", "Ghostwriter", "Architect", "Polisher", "IDEEditor", "FINISH"] = Field(
        ...,
        description="下一步交给哪个专家执行，或 FINISH 表示任务完成"
    )
    instruction: str = Field(
        ...,
        description="给 Worker 的具体指令"
    )
    reasoning: str = Field(
        default="",
        description="决策理由（简短说明为什么选择这个 Worker）"
    )
    
    # 🔥 场景类型（12个原有 + rewrite/continuation 新增）
    scenario: Optional[Literal[
        # 筹备期
        "worldbuilding", "character", "outline",
        # 创作期
        "unblock", "expand", "knowledge",
        "rewrite", "continuation",     # 🔥 新增
        # 精修期
        "debug", "polish", "proofread",
        # 支撑期
        "companion", "reader", "marketing"
    ]] = Field(
        default=None,
        description="任务场景类型（14选1），帮助 Worker 选择最优策略"
    )
    
    # 🔥 章节元数据
    chapter_meta: Optional[Dict] = Field(
        default=None,
        description="如果涉及具体章节，提供章节信息"
    )
    
    # 🔥 上下文需求声明
    context_needs: Optional[List[str]] = Field(
        default=None,
        description="声明此 Worker 需要的上下文（按需填充）"
    )
    
    # 🔥 内容类型（仅用于 Ghostwriter）
    content_type: Optional[Literal["outline", "draft", "polish"]] = Field(
        default=None,
        description="内容类型：outline=细纲(100-300字梗概)，draft=正文(3000字)，polish=润色稿。仅在调度 Ghostwriter 时需要指定"
    )

    # 🔥 结构化写作规格（WritingSpec）— 确定性生成约束
    writing_spec: Optional[Dict] = Field(
        default=None,
        description=(
            "仅调度 Ghostwriter 时填写，提升生成精准度。可选，按需填写。\n"
            "包含子字段：\n"
            "  anchors.locked_characters: [必须出场角色]  anchors.absent_characters: [禁止出场角色]\n"
            "  anchors.must_events: [必须发生的剧情点]  anchors.must_not_events: [禁止发生的事件]\n"
            "  style.chapter_type: 战斗|日常|阴谋/布局|情感|转折/爆发|伏笔埋设|伏笔回收\n"
            "  style.climax_type: 装逼打脸|实力突破|逆境翻盘|真相揭露|情感爆发|无双碾压|温情治愈\n"
            "  style.tone: 紧张刺激|轻松欢快|沉重悲壮|热血燃情|温馨治愈|阴谋诡谲|浪漫甜蜜\n"
            "  style.ending_hook: 悬念未解|突发危机|身份揭露|意外相遇|无钩子\n"
            "  style.has_power_up: true/false  target_word_count: 目标字数（默认3000）"
        )
    )


# Worker 类型到图节点名的映射
WORKER_TO_NODE = {
    "LoreKeeper": "sub_lore_keeper",
    "Ghostwriter": "sub_ghostwriter",
    "Architect": "sub_architect",
    "Polisher": "sub_polisher",
    "IDEEditor": "sub_ide_editor",      # 🔥 新增
    "FINISH": "output"  # 完成时进入输出节点
}


async def _build_supervisor_prompt(state: AgentState, hierarchical_context: Dict[str, str]) -> str:
    """构建 Supervisor 系统提示词（智能上下文注入版）
    
    Args:
        state: 当前状态
        hierarchical_context: 分层上下文 {L0_core, L1_domain, L2_project, L3_session}
    """
    
    core = state["core"]
    user_input = core.get("user_input", "")
    
    # 🔥 检测任务类型
    task_type = detect_task_type(user_input, state)
    
    # 🔥 智能选择相关的 scratchpad（按需加载）
    scratchpad_section = select_relevant_scratchpads(state, task_type)
    
    # 🔥 压缩的结果历史（动态数量）
    results_section = build_results_section_compressed(state, max_tokens=supervisor_compressed_result_max_tokens())
    
    # 🔥 失败警告（上下文感知版）
    subagent_results = core.get("subagent_results", [])
    failed_workers = [r.get("worker") for r in subagent_results if not r.get("success", False)]
    failure_warning = ""
    if failed_workers:
        unique_failed = list(set(failed_workers))
        # 🔥 区分任务类型：查询失败 ≠ 创作失败
        if task_type == "query":
            # 查询任务：LoreKeeper 未找到信息本身就是答案，不要陷入重试循环
            is_only_lore_keeper_failed = unique_failed == ["LoreKeeper"]
            if is_only_lore_keeper_failed:
                failure_warning = (
                    "\n## ⚠️ 查询结果\n"
                    'LoreKeeper 已查询但未找到相关信息。**这是正常情况——说明知识库中没有相关记录。**\n'
                    '**直接返回 FINISH，告诉用户未找到相关信息，不需要重复查询。**\n'
                )
            else:
                failure_warning = f"\n## ⚠️ 重要提醒\n以下专家刚刚执行失败：{', '.join(unique_failed)}\n- 查询任务：如果查询无结果，直接告诉用户并 FINISH\n- 不要重复调用失败的专家\n"
        else:
            # 创作/设计任务：防止重复调用同一个 Worker 做同样的事
            failure_warning = (
                f"\n## ⚠️ 重要提醒\n"
                f"以下专家刚刚执行失败：{', '.join(unique_failed)}\n"
                f"**不要再次调用相同的专家做相同的事情！**\n"
                f"- 如果查询失败（LoreKeeper），可能是信息不存在，考虑换个思路或直接开始创作\n"
                f"- 如果多次失败，考虑换个 Worker 或返回 FINISH\n"
            )
    
    # 🔥 组装分层上下文
    context_sections = []
    
    # L0: 核心规则
    if hierarchical_context.get("L0_core"):
        context_sections.append(hierarchical_context["L0_core"])
    
    # L1: 领域知识
    if hierarchical_context.get("L1_domain"):
        context_sections.append(hierarchical_context["L1_domain"])
    
    # L2: 项目上下文
    if hierarchical_context.get("L2_project"):
        context_sections.append(hierarchical_context["L2_project"])
    
    # 🔥 可用上下文工具列表（按 scenario 延迟注入 Top-5，参考 ClaudeCode lazy tool loading）
    from app.langgraph_agent.subagents.scenario_config import CONTEXT_NEED_TOOL_MAP, CONTEXT_CATEGORY_LABELS
    from app.langgraph_agent.smart_context_loader import get_top_tools_for_scenario

    # 从 runtime 读取当前 scenario（Supervisor 第一次调用时可能为 None）
    current_scenario = state.get("runtime", {}).get("scenario")
    top_tools = get_top_tools_for_scenario(current_scenario, CONTEXT_NEED_TOOL_MAP, top_k=5)

    if top_tools:
        context_tool_lines = "\n".join(
            f"- `{k}`: {v.get('description', CONTEXT_CATEGORY_LABELS.get(k, k))}"
            for k, v in top_tools.items()
        )
        total_tools = len(CONTEXT_NEED_TOOL_MAP)
        shown_tools = len(top_tools)
        tool_note = f"（当前场景 `{current_scenario or '通用'}` 最相关 {shown_tools}/{total_tools} 个）"
    else:
        context_tool_lines = "（当前场景无需声明上下文工具）"
        tool_note = ""

    available_context_tools = f"""\
## 🛠️ 可用的上下文工具 {tool_note}

当你调度 Worker 时，可以声明 `context_needs`，系统会自动并发预填充：

{context_tool_lines}

💡 **使用示例**:
- 续写任务 → `context_needs: ["latest_chapter_tail", "prev_chapters_l1", "world_bible_characters", "active_conflicts"]`
- 重写任务 → `context_needs: ["current_chapter_full", "prev_chapters_l1", "world_bible_characters", "world_settings"]`
- 查询任务 → 无需声明（LoreKeeper 自行处理）

⚠️ **注意**: 只声明真正需要的上下文，避免浪费 token！
"""
    
    # 🔥 注入章节总数（帮助 Supervisor 判断新/旧章节）
    total_chapters = 0
    try:
        from app.services.chapter.chapter_registry import get_chapter_registry
        registry = get_chapter_registry()
        total_chapters = registry.get_total_chapters()
    except Exception:
        pass
    
    chapter_info = ""
    if total_chapters > 0:
        chapter_info = f"\n## 📊 章节信息\n当前作品共 **{total_chapters}** 章。\n"
        chapter_info += "> 如果用户要操作的章节号 > 当前总章节数，说明是**创建新章节**，不需要对新章节做 consistency_check。\n"
    
    # 🔥 跨会话记忆注入
    memory_summary = get_memory_summary()   # 默认从 project_context 获取项目路径
    memory_section = ""
    if memory_summary:
        memory_section = f"\n## 🧠 创作记忆（上次会话遗留）\n{memory_summary}\n"

    # 🔥 读取 NovelIntent（由 intent_router v2 解析写入）
    novel_intent = state.get("runtime", {}).get("novel_intent") or {}
    ni_action = novel_intent.get("action", "")
    ni_scope = novel_intent.get("scope", "")
    ni_chapter = novel_intent.get("chapter_hint")
    ni_confidence = novel_intent.get("confidence", 1.0)

    # 用户意图简报（让 Supervisor 不需要自己猜）
    intent_section = ""
    if ni_action:
        chapter_hint_text = f"，目标章节: 第{ni_chapter}章" if ni_chapter else ""
        scope_text = f"，操作粒度: {ni_scope}" if ni_scope else ""
        intent_section = (
            f"\n## 🎯 用户意图（已解析）\n"
            f"- **action**: `{ni_action}`{chapter_hint_text}{scope_text}\n"
            f"- **置信度**: {ni_confidence:.0%}\n"
        )
        # 针对性拼接 Worker 序列建议
        action_guide = get_task_decomposition_guide(ni_action)
        if action_guide:
            intent_section += f"- **建议流程**: {action_guide}\n"

    # 🔥 创作领域知识（静态可缓存）
    domain_knowledge = get_novel_domain_context()

    # 组装完整 prompt
    context_text = '\n\n'.join(context_sections)

    system_prompt = f"""{context_text}

{domain_knowledge}

{available_context_tools}

{chapter_info}
{memory_section}
{intent_section}
## 📋 当前任务
**用户需求**: {user_input}
**任务类型**: {task_type}

{scratchpad_section}

{results_section}

{hierarchical_context.get('L3_session', '')}

{failure_warning}

你是小说项目的主编（Supervisor）。你的职责是**动态决策**，根据当前情况调度专家团队。

## ⚠️ 重要提醒：避免重复生成细纲！
**在调度 Ghostwriter 之前，务必检查"📦 当前资料"中的细纲状态：**
- 如果看到 **"章节细纲 ✅ 已通过校验"** → 说明细纲已完成且用户已确认
- 此时应该调度 Ghostwriter **写正文**（指令包含"按照细纲写正文"、"扩写正文"等）
- **绝对不要**再次生成细纲！这会浪费时间并让用户困惑

## 🎯 你的角色
- 你**不干活**，你只负责**决策和调度**
- **每走一步看一步**（Step-by-Step Reasoning）
- 根据专家反馈，**动态调整**策略
- 当任务完成时，返回 FINISH

## 👥 可用的专家团队
- **LoreKeeper**: 知识管理专家
  - 能力：查询设定、角色信息、前情提要、章节内容
  - ✅ 何时调用：用户主动查询信息时（"xxx是谁"、"前三章发生了什么"）
  - ✅ 何时调用：对细纲执行一致性校验（scenario="consistency_check"）
  - ❌ **不要**在创作场景（续写/重写/扩写）前调用来“损取上下文”
    → 这些场景的上下文已由系统通过 `context_needs` 自动预加载，无需手动加载
  
- **Ghostwriter**: 剧情写作专家
  - 能力：正文创作、段落生成、续写扩写、对话生成
  - 何时调用：需要生成内容时
  - ⚠️ **重要**：调度 Ghostwriter 时必须指定 `content_type`：
    - `content_type="outline"`: 生成细纲（100-300字事件梗概）
    - `content_type="draft"`: 生成正文（3000字完整章节）
    - `content_type="polish"`: 润色优化（基于已有草稿）
  
- **Architect**: 结构设计专家
  - 能力：大纲规划、章节结构设计、情节设计
  - 何时调用：需要设计架构、规划结构时
  
- **Polisher**: 风格润色专家
  - 能力：文本润色、一致性检查、语病修正、风格优化
  - 何时调用：需要优化文本时

## 🤔 决策思路
1. **优先检查 Scratchpad**：看看专家已经产出了什么资料
   - 如果 Polisher 已有润色稿 → 调用 IDEEditor 写入文件，然后返回 FINISH
   - 如果 Ghostwriter 已有初稿且用户只要求创作 → 调用 IDEEditor 写入文件，然后返回 FINISH（或先调用 Polisher 润色一次）
   - 如果 Architect 已有大纲 → 不需要再设计，直接用
   - 如果 LoreKeeper 已有资料 → 不需要再查询，直接用
   - ⚠️ **如果章节细纲显示"✅ 已通过校验"** → 说明细纲已完成且用户已确认，**必须直接写正文，不要重新生成细纲！**
2. **分析当前状态**：用户想要什么？已经完成了什么？还缺什么？
3. **检查完成条件**（优先判断）：
   - 如果是**查询任务**：LoreKeeper 已经查询到信息 → 返回 FINISH
   - 如果是**创作任务**：Ghostwriter 已经生成内容 → **必须先调用 IDEEditor 写入文件**，然后返回 FINISH
   - 如果 Polisher 已经润色过 → **必须先调用 IDEEditor 写入文件**，然后返回 FINISH
   - 如果 IDEEditor 已经写入文件 → 返回 FINISH
   - 如果同一个专家被调用超过 2 次 → 返回 FINISH
4. **检查失败情况**：如果某个专家失败了，分析原因：
   - 查询失败 → 可能信息不存在，换个思路或直接创作
   - 工具失败 → 换个专家或调整指令
   - 多次失败 → 考虑结束任务，向用户说明
5. **选择下一步**（只有在未完成时）：
   - 如果信息不足且未失败 → 调用 LoreKeeper 查询
   - 如果需要生成内容 → 调用 Ghostwriter
   - 如果需要设计结构 → 调用 Architect
   - 如果需要优化文本 → 调用 Polisher（只调用一次）
   - 如果内容已生成但未写入文件 → 调用 IDEEditor 写入文件
6. **给出明确指令**：告诉专家具体要做什么（不是"帮我查一下"，而是"查询第201章的内容"）

## ⚠️ 重要：创作任务必须写入文件！
**所有创作任务（续写、重写、新建章节）完成后，必须调用 IDEEditor 写入文件！**
- Ghostwriter 生成内容后 → 调用 IDEEditor 写入 draft_scratchpad 到章节文件
- Polisher 润色完成后 → 调用 IDEEditor 写入 polisher_scratchpad 到章节文件
- 指令示例："将 draft_scratchpad 中的第204章内容写入文件 chapters/chapter_00204.md"
- **不要在内容未写入文件的情况下返回 FINISH！**

## 📝 创作任务的 Plan-and-Execute 流程（必须遵守！）

### ⚠️ 新章节 vs 已有章节
如果目标章节号 > 已有章节总数（例如"续写203章"但只有202章），这是**新章节**：
- ❌ **跳过 consistency_check**（章节不存在，无法校验内容）
- ✅ 使用前一章作为续写上下文
- ✅ 细纲写完后直接进入正文阶段（步骤 2/3 跳过）

**续写/重写等创作任务，按以下顺序执行：**

1⃣ **写细纲**（先规划再执行）
   - 调度 Ghostwriter，**必须指定 content_type="outline"**
   - 指令示例："生成第203章的细纲"
   - ⚠️ **context_needs 必须包含 `novel_outline`**，系统会自动注入全局大纲（outline.json + L2弧摘要 + 最近L1章节）
   - Ghostwriter 基于全局大纲生成 100-300 字的事件梗概（写入 outline_scratchpad）
   - ⚠️ 如果 outline_scratchpad 为空，绝对不能直接写正文！

1.5⃣ **用户审核细纲**（⚠️ 系统自动处理，你无需任何操作！）
   - 细纲完成后，**系统会自动路由到审核节点**，SSE 流暂停，用户看到细纲
   - 用户确认后 outline_approved=True，系统自动恢复并回到你这里
   - **你不需要**主动 FINISH 或路由到 human_review，直接等待系统继续
   - 收到用户确认后，继续步骤 2 或 4

2⃣ **校验细纲**（一致性 Gate）— ⚠️ 仅对已有章节执行
   - 如果是**新章节**（章节号 > 总章节数），**跳过此步骤**，直接进入步骤 4
   - 调度 LoreKeeper，scenario="consistency_check"
   - 指令中包含细纲内容，要求校验人物、关系、时间线、世界观、伏笔一致性
   - context_needs: ["world_bible_characters", "world_settings", "plot_events", "prev_chapters_l1"]
   - ⚠ 如果 outline_approved 为 False，绝对不能跳过校验！

3⃣ **处理校验结果**
   - 通过（Pass）→ outline_approved=True，进入步骤 4
   - 拒绝（Reject）→ 将 consistency_feedback 传给 Ghostwriter 修改细纲，再次校验
   - 最多重试 2 次，之后强制通过

4⃣ **按细纲写正文**
   - ⚠️ **前置条件检查**：
     - 必须有 outline_scratchpad（细纲内容）
     - 必须 outline_approved=True（用户已确认）
     - 如果这两个条件都满足，说明细纲阶段已完成，**直接写正文，不要重新生成细纲！**
   - 调度 Ghostwriter，**必须指定 content_type="draft"**
   - 指令示例："按照已审核细纲扩写第203章正文"
   - context_needs: ["latest_chapter_tail"]  ← 只需细纲+上章结尾
   - 产出写入 draft_scratchpad

5⃣ **可选润色** → Polisher → FINISH

### 🔍 如何判断当前处于哪个阶段？
查看"📦 当前资料"部分的细纲状态：
- **没有细纲** → 从步骤 1 开始（生成细纲）
- **有细纲，显示"⚠️ 待校验"** → outline_approved=False，需要等待用户确认或执行步骤 2（一致性校验）
- **有细纲，显示"✅ 已通过校验"** → outline_approved=True，用户已确认，**直接执行步骤 4（写正文）**
- **有细纲 + 有草稿** → 正文已完成，可以润色或 FINISH

## 🎯 场景识别与上下文声明（基于 MECE 原则）

当你调度专家时，请同时提供：

### 📋 12 个场景类型（创作生命周期）

**🏗️ 筹备期（PREPARE）- 写前基建**
- **worldbuilding**（世界观演算）：构建力量体系、经济系统、防崩坏逻辑推演
- **character**（角色图谱）：建立角色档案（MBTI、核心动机）、生成人物关系网
- **outline**（大纲沙盘）：拆解卷章纲、多分支剧情推演（What-if 测试）

**✍️ 创作期（CREATE）- 写中生产**
- **unblock**（卡文破局）：预测后续走向，提供 3-5 种破局方案
- **expand**（细节扩写）：基于"五感"扩写，增强画面感
- **knowledge**（知识外脑）：即时提供专业知识（历史官职、法庭术语）

**🔍 精修期（REFINE）- 写后品控**
- **debug**（逻辑排查）：跨章节记忆比对，时间线冲突检测
- **polish**（文风润色）：消除口水话，统一文风，优化节奏
- **proofread**（校对排版）：错别字纠正、标点误用修正、违禁词排查

**💝 支撑期（SUPPORT）- 全程外围**
- **companion**（情绪陪伴）：扮演死忠粉或编辑，提供正向反馈、心理疏导
- **reader**（读者视角）：模拟不同读者试读（考据党/爽文党），毒点预警
- **marketing**（运营物料）：生成引流文案、内容简介、角色立绘脚本

### 💡 场景识别示例

- **世界观演算**："帮我设计一个修仙世界的力量体系" → scenario="worldbuilding"
- **卡文破局**："我不知道接下来怎么写了" → scenario="unblock"
- **细节扩写**："把这段打斗场面写得更有画面感" → scenario="expand"
- **逻辑排查**："检查前后章节的时间线是否一致" → scenario="debug"
- **情绪陪伴**："我写不下去了，好累" → scenario="companion"
- **读者视角**："这段会不会让读者弃书？" → scenario="reader"

### 📦 章节元数据（chapter_meta）

如果涉及具体章节，提供章节信息。

示例：
- chapter_id: "chapter_00201"
- chapter_order: 201

### 🔗 上下文需求（context_needs）

声明专家需要的上下文，系统会自动并发预填充。参考"🛠️ 可用的上下文工具"部分。

现在，根据当前状态，决定下一步行动。

## 输出格式（必须严格遵守）

直接输出 JSON，不要附带任何解释或 markdown 代码块：

{{"next_worker": "Ghostwriter", "instruction": "写第204章正文，约3000字", "reasoning": "用户明确要求写新章节"}}

可选的 next_worker: Ghostwriter, LoreKeeper, Architect, Polisher, IDEEditor, FINISH
"""
    return system_prompt


async def supervisor_node(
    state: AgentState,
    runtime: Runtime[AgentContext]
) -> Dict[str, Any]:
    """
    Supervisor 节点 - 唯一的大脑（动态决策）
    
    🔥 激进改造：不依赖静态计划，完全动态决策
    
    职责：
    1. 📋 规划：根据用户需求和当前进度，决定下一步做什么
    2. 🎯 执行：调度 Worker 执行任务
    3. 🔄 循环：根据 Worker 反馈，动态调整策略
    4. ✅ 决策：判断任务是否完成
    
    特点：
    - 每走一步看一步（Step-by-Step Reasoning）
    - 根据反馈动态调整
    - 不需要预先生成完整计划
    
    Args:
        state: 当前状态
        runtime: 运行时上下文
        
    Returns:
        更新后的状态（包含路由决策）
    """
    logger.info("🤵 Supervisor 决策中...")
    
    core = state["core"]
    runtime_state = state.get("runtime", {})
    
    # 获取当前状态
    user_input = core.get("user_input", "")
    subagent_results = core.get("subagent_results", [])
    supervisor_history = core.get("supervisor_history", [])
    last_worker = runtime_state.get("current_subagent", None)
    
    # 🔥 检查是否有连续失败（安全机制）
    if len(subagent_results) >= 3:
        recent_failures = [r for r in subagent_results[-3:] if not r.get("success", False)]
        if len(recent_failures) >= 3:
            logger.warning("⚠️ 连续3次失败，强制结束任务")
            await push_content("\n\n⚠️ **多次尝试失败，任务终止**\n")
            await push_content("可能的原因：\n")
            await push_content("- 查询的信息不存在\n")
            await push_content("- 工具调用失败\n")
            await push_content("- 需要更明确的指令\n\n")
            
            updated_state = update_core(state,
                supervisor_history=supervisor_history,
                mode="completed",
                final_output="任务执行失败：连续多次尝试未成功"
            )
            updated_state = update_runtime(updated_state,
                supervisor_decision="FINISH",
                current_subagent=None
            )
            return updated_state
    
    # 🔥 检查是否有重复调用同一个 Worker（防止死循环）
    if len(supervisor_history) >= 3:
        recent_workers = [h.get("worker") for h in supervisor_history[-3:]]
        # 如果最近3次都是同一个 Worker，强制结束
        if len(set(recent_workers)) == 1 and recent_workers[0] != "FINISH":
            repeated_worker = recent_workers[0]
            logger.warning(f"⚠️ {repeated_worker} 被连续调用3次，强制结束任务")
            await push_content(f"\n\n⚠️ **{repeated_worker} 已经执行多次，任务完成**\n")
            
            updated_state = update_core(state,
                supervisor_history=supervisor_history,
                mode="completed"
            )
            updated_state = update_runtime(updated_state,
                supervisor_decision="FINISH",
                current_subagent=None
            )
            return updated_state
    
    # 🔥 记录上一个 Worker 的结果
    if last_worker and subagent_results:
        last_result = subagent_results[-1] if subagent_results else None
        if last_result:
            if last_result.get("success", False):
                logger.info(f"✅ {last_result.get('worker')} 成功完成")
            else:
                logger.warning(f"⚠️ {last_result.get('worker')} 失败: {last_result.get('error', 'Unknown')}")
    
    # 首次进入时切换到 EXECUTION 模式
    current_mode = core.get("work_mode", WorkMode.IDLE.value)
    if current_mode != WorkMode.EXECUTION.value:
        logger.info("🔀 切换到 EXECUTION 模式")
        core["work_mode"] = WorkMode.EXECUTION.value

    # 🔥 [改造二修复版] 前置上下文注入门控 — 场景感知版
    # 
    # 原版 Bug：
    #   (A) lore_is_empty 过于宽松：旧会话 lore_scratchpad 残留会让门控永远不触发
    #   (B) is_first_dispatch 导致第 2+ 轮 Supervisor 绕过预加载
    # 
    # 修复方案：检查 lore_scratchpad 中是否有「当前章节/当前场景」的有效数据
    # 如果 lore 数据与当前任务不匹配（场景切换 / 章节切换），则重新预填充
    _CREATION_SCENARIOS = {
        # 创作期（最高频，必须预加载）
        "rewrite", "continuation", "unblock", "expand",
        # 筹备期（也需要 World Bible 上下文）
        "outline", "character", "worldbuilding",
        # 精修期（需要角色/字间/大纲数据）
        "debug", "polish",
    }
    current_scenario = runtime_state.get("scenario")
    current_chapter_meta = runtime_state.get("chapter_meta") or {}
    current_chapter_id = current_chapter_meta.get("chapter_id", "")

    lore_scratchpad_raw = core.get("lore_scratchpad", "") or ""

    def _lore_is_valid_for_current_task() -> bool:
        """
        判断 lore_scratchpad 是否仍适用于当前任务。
        条件：lore 非空 且 包含当前场景/章节的关键指纹。
        任何一个维度不匹配，则认为 lore 已过期，需要重新加载。
        """
        if not lore_scratchpad_raw.strip():
            return False  # 完全为空，必须加载

        # ---- 按场景做不同指纹匹配 ----
        if current_scenario in ("rewrite", "polish", "proofread") and current_chapter_id:
            # 重写/润色：lore 里必须包含当前章节 ID，否则是上一任务的残留
            if current_chapter_id.replace("chapter_0", "").replace("chapter_", "").lstrip("0") not in lore_scratchpad_raw:
                # 用章节序号整数来匹配（如「第203章」「203」都算命中）
                chapter_order = current_chapter_meta.get("chapter_order", 0)
                if chapter_order and str(chapter_order) not in lore_scratchpad_raw:
                    return False  # 章节不匹配，需要重新加载

        if current_scenario in ("continuation",) and current_chapter_id:
            # 续写：lore 必须包含「章节尾部」或前一章节的章节号
            chapter_order = current_chapter_meta.get("chapter_order", 0)
            prev_order = max(chapter_order - 1, 1)
            if str(prev_order) not in lore_scratchpad_raw and "章节尾部" not in lore_scratchpad_raw and "latest" not in lore_scratchpad_raw.lower():
                return False

        # World Bible 类场景：lore 必须包含角色档案
        if current_scenario in ("continuation", "rewrite", "unblock", "expand", "outline", "character", "worldbuilding"):
            has_character_data = (
                "World Bible" in lore_scratchpad_raw
                or "角色档案" in lore_scratchpad_raw
                or "characters" in lore_scratchpad_raw.lower()
            )
            if not has_character_data:
                return False

        return True  # 所有检查通过，lore 有效

    needs_prefill = (
        current_scenario in _CREATION_SCENARIOS
        and not _lore_is_valid_for_current_task()
    )

    if needs_prefill:
        logger.info(
            f"🔒 [前置门控] scenario={current_scenario}, chapter={current_chapter_id}, "
            f"lore 无效或过期，触发强制上下文注入..."
        )
        try:
            from app.langgraph_agent.subagents.context_prefiller import prefill_context
            from app.langgraph_agent.subagents.scenario_config import get_default_context_needs

            prefill_needs = get_default_context_needs(current_scenario)
            if prefill_needs:
                prefill_result = await prefill_context(
                    context_needs=prefill_needs,
                    chapter_meta=current_chapter_meta or None,
                    core=core,
                )
                if prefill_result.get("formatted", "").strip():
                    state = update_core(state, lore_scratchpad=prefill_result["formatted"])
                    core = state["core"]  # 刷新 core 引用
                    logger.info(
                        f"✅ [前置门控] 上下文注入完成: "
                        f"{prefill_result['success_count']}/{prefill_result['total_count']} 成功，"
                        f"{len(prefill_result['formatted'])} 字符"
                    )
                    await push_log(
                        f"📚 已预加载 {prefill_result['success_count']} 项上下文"
                        f"（{current_scenario}）",
                        log_type="phase_change",
                        internal_agent="Supervisor",
                        phase="context_prefill"
                    )
                else:
                    logger.warning("⚠️ [前置门控] 预填充返回空结果，继续（可能章节数据不存在）")
        except Exception as prefill_err:
            logger.warning(f"⚠️ [前置门控] 上下文预填充失败（非致命）: {prefill_err}")
            # 不阻断流程，后续以现有 lore_scratchpad 继续
    
    # 🔥 新增：上下文预算检查（ClaudeCode AutoCompact 等价）
    # 在分层加载之前先检查 token 占用，按需触发 MicroCompact / AutoCompact
    try:
        monitor = get_context_budget_monitor()
        state, compacted = await monitor.check_and_compact(state)
        if compacted:
            # 刷新 core 引用（压缩后 state 可能已更新）
            core = state["core"]
            logger.info("🗃️ 上下文压缩完成，继续决策")
    except Exception as e:
        logger.warning(f"⚠️ ContextBudgetMonitor 失败（非关键）: {e}")

    # 🔥 新增：分层加载上下文（智能按需加载）
    hierarchical_context = await load_hierarchical_context(state)
    
    # 构建消息（注入分层上下文）
    system_prompt = await _build_supervisor_prompt(state, hierarchical_context)
    
    messages = [
        Message(role="system", content=system_prompt),
        Message(role="user", content="请根据当前状态，决定下一步行动。")
    ]
    
    # 获取 LLM
    llm = get_llm_provider(get_supervisor_model())  # Supervisor 层统一用 V4 Pro
    logger.info("🤵 Supervisor 正在决策...")
    
    try:
        # 调用 LLM 获取结构化决策
        decision = await _get_structured_decision(llm, messages, core)
        
        logger.info(f"🤵 Supervisor 决策: {decision.next_worker}")
        logger.info(f"   指令: {truncate_string(decision.instruction, 80)}")
        logger.info(f"   理由: {decision.reasoning}")
        
        # 🔥 记录决策历史
        from datetime import datetime
        supervisor_history.append({
            "worker": decision.next_worker,
            "instruction": decision.instruction,
            "reasoning": decision.reasoning,
            "scenario": decision.scenario,
            "timestamp": datetime.now().isoformat()
        })
        
        # 🔥 P1: 决策写入 LangSmith feedback，方便按路由质量筛选 traces
        try:
            from app.core.langsmith_config import get_current_trace_info
            trace_info = get_current_trace_info()
            if trace_info:
                from langsmith import Client
                Client().create_feedback(
                    run_id=trace_info["run_id"],
                    key="supervisor_routing",
                    score=1.0 if decision.next_worker != "FINISH" else 0.0,
                    comment=f"→ {decision.next_worker}: {decision.reasoning}",
                )
        except Exception:
            pass  # LangSmith 不可用时静默降级
        
        # 🔥 根本解决：检测是否从审核恢复（完全静默）
        # 审核恢复时，用户已经知道要做什么（他们刚刚确认了细纲）
        # 不需要任何"正在调度"、"正在处理"的消息
        # 直接让 Worker 执行，用户会看到实际结果
        is_resume_from_review = core.get("resume_from_review", False)
        
        if is_resume_from_review:
            # 清除标记，避免影响后续流程
            core["resume_from_review"] = False
            logger.info("🔇 从审核恢复，完全静默执行（用户直接看到结果）")
        else:
            # 正常流程：推送执行日志（L2：可选展开）
            scenario_label = get_scenario_label(decision.scenario) if decision.scenario else ""
            log_content = f"调度 {decision.next_worker}"
            if scenario_label:
                log_content += f" ({scenario_label})"
            if decision.reasoning:
                log_content += f"\n💭 {decision.reasoning}"
            
            await push_log(
                content=log_content,
                log_type="dispatch",
                internal_agent=decision.next_worker,
                phase=decision.scenario
            )
        
        # 检查是否完成
        if decision.next_worker == "FINISH":
            logger.info("✅ Supervisor 判断任务已完成")
            # 🔥 不推送"任务完成"消息（由 output_node 或 metadata 处理）
            
            updated_state = update_core(state,
                supervisor_history=supervisor_history,
                mode="completed"
            )
            updated_state = update_runtime(updated_state,
                supervisor_decision="FINISH",
                current_subagent=None
            )
            return updated_state
        
        # 🔥 填充默认 context_needs（如果 Supervisor 没有显式指定）
        context_needs = decision.context_needs
        if not context_needs and decision.scenario:
            context_needs = get_default_context_needs(decision.scenario)
            logger.info(f"📦 使用场景默认 context_needs: {context_needs}")
        
        # 更新状态
        updated_state = update_core(state,
            worker_instruction=decision.instruction,
            supervisor_history=supervisor_history
        )
        updated_state = update_runtime(updated_state,
            supervisor_decision=decision.next_worker,
            current_worker=decision.next_worker,
            current_subagent=WORKER_TO_NODE.get(decision.next_worker, "output"),
            # 🔥 传递结构化决策信息
            scenario=decision.scenario,
            chapter_meta=decision.chapter_meta,
            context_needs=context_needs,
            content_type=decision.content_type,
            writing_spec=decision.writing_spec,   # 🔥 WritingSpec
        )
        
        # 🔥 TaskStateManager: 记录 dispatch 事件 + phase_intent
        try:
            from app.langgraph_agent.task_state_manager import get_task_state_manager
            session_id = core.get("session_id", "")
            if session_id and decision.next_worker != "FINISH":
                task_mgr = get_task_state_manager()
                task_mgr.update(
                    session_id,
                    current_worker=decision.next_worker,
                    phase_intent=decision.instruction[:100] if decision.instruction else "",
                    phase_summary=f"已完成 {len(supervisor_history)} 轮调度",
                    scenario=decision.scenario,
                )
                task_mgr.log_event(
                    session_id, "dispatch",
                    f"{decision.next_worker}: {decision.instruction[:80]}"
                )
        except Exception as e:
            logger.debug(f"TaskStateManager 更新失败（非关键）: {e}")
        
        return updated_state
        
    except Exception as e:
        logger.error(f"❌ Supervisor 决策失败: {e}", exc_info=True)
        
        # 🔥 降级处理：如果没有任何结果，默认先查询
        if not subagent_results:
            logger.warning("⚠️ 降级：默认先调用 LoreKeeper 查询")
            updated_state = update_core(state,
                worker_instruction=user_input
            )
            updated_state = update_runtime(updated_state,
                supervisor_decision="LoreKeeper",
                current_worker="LoreKeeper",
                current_subagent="sub_lore_keeper"
            )
            return updated_state
        
        # 如果已有结果，直接结束
        logger.warning("⚠️ 降级：直接结束任务")
        updated_state = update_runtime(state,
            supervisor_decision="FINISH",
            current_subagent=None
        )
        return updated_state


@traceable(name="supervisor_decision", run_type="chain", metadata={"component": "supervisor"})
async def _get_structured_decision(llm, messages: List[Message], core: Dict[str, Any]) -> SupervisorDecision:
    """
    获取结构化决策 — DeepSeek V4 思考模式

    启用 thinking=high，模型先推理再输出 JSON。reasoning_content
    通过 SSE push_log 推送到前端 L2 折叠层，不干扰主内容流。
    """
    try:
        # 🔥 启用思考模式：DeepSeek V4 先"想"再"写"
        # thinking=high → 适中的推理深度；max_tokens=2000 → reasoning + JSON 共享
        response = await llm.chat(
            messages=messages,
            temperature=0.3,
            max_tokens=2000,
            extra_body={"thinking": {"type": "enabled"}},
            reasoning_effort="high",
        )
        
        # 🔥 推送推理过程到 SSE L2（折叠层，默认不可见）
        reasoning = getattr(response, 'reasoning_content', '') or ''
        if reasoning:
            # 截断过长的推理（避免 SSE 剧烈膨胀）
            reasoning_preview = reasoning[:800] + ("…" if len(reasoning) > 800 else "")
            from app.langgraph_agent.sse import push_log
            await push_log(
                content=reasoning_preview,
                log_type="thought",
                agent="Supervisor",
                internal_agent="Supervisor",
                phase="decision_reasoning",
            )
        
        # 取出最终决策
        finish_reason = getattr(response, 'finish_reason', 'unknown')
        raw_content = response.content or ""
        if not raw_content:
            logger.warning(
                f"⚠️ supervisor_decision: LLM 返回空内容, "
                f"finish_reason={finish_reason}"
            )
            return SupervisorDecision(
                next_worker="LoreKeeper",  # 🔥 降级：走查询路径，避免完全卡死
                instruction="LLM 返回空内容，请用查询工具获取上下文后重新决策",
                reasoning=f"LLM 空响应 (finish_reason={finish_reason})"
            )
        
        # 尝试 JSON 解析
        import json
        import re
        json_match = re.search(r'\{.*\}', raw_content, re.DOTALL)
        if json_match:
            try:
                data = json.loads(json_match.group())
                return SupervisorDecision(
                    next_worker=data.get("next_worker", "FINISH"),
                    instruction=data.get("instruction", ""),
                    reasoning=data.get("reasoning", "")
                )
            except json.JSONDecodeError:
                pass
        
        # 🔥 JSON 失败：关键词降级
        text = raw_content.strip().lower()
        if "ghostwriter" in text or "写作" in text or "续写" in text or "rewrite" in text:
            logger.warning("⚠️ supervisor_decision: 关键词降级 → Ghostwriter")
            return SupervisorDecision(
                next_worker="Ghostwriter",
                instruction="请根据上下文完成创作任务",
                reasoning="关键词降级: Ghostwriter"
            )
        elif "lore" in text or "查询" in text or "search" in text or "knowledge" in text:
            logger.warning("⚠️ supervisor_decision: 关键词降级 → LoreKeeper")
            return SupervisorDecision(
                next_worker="LoreKeeper",
                instruction="请根据上下文完成知识查询",
                reasoning="关键词降级: LoreKeeper"
            )
        elif "architect" in text or "大纲" in text or "design" in text:
            logger.warning("⚠️ supervisor_decision: 关键词降级 → Architect")
            return SupervisorDecision(
                next_worker="Architect",
                instruction="请根据上下文完成大纲设计",
                reasoning="关键词降级: Architect"
            )
        
        # 🔥 全部失败：记录 LLM 原始输出并降级到 LoreKeeper
        #    （走查询路径比直接 FINISH 好——至少能推进流程）
        logger.warning(
            f"⚠️ supervisor_decision: 完全无法解析, "
            f"finish_reason={finish_reason}, "
            f"content_len={len(raw_content)}, "
            f"content_preview={raw_content[:300]}"
        )
        return SupervisorDecision(
            next_worker="LoreKeeper",
            instruction="决策解析失败，请用查询工具获取上下文后判断下一步",
            reasoning=f"降级: 无法解析 LLM 响应 (finish_reason={finish_reason})"
        )
        
    except Exception as e:
        # 🔥 修复：记录完整的异常信息，包括类型和堆栈
        error_msg = f"{type(e).__name__}: {str(e)}" if str(e) else type(e).__name__
        logger.error(f"❌ Supervisor 决策调用失败: {error_msg}", exc_info=True)
        return SupervisorDecision(
            next_worker="FINISH",
            instruction=f"决策调用失败: {error_msg}",
            reasoning="异常"
        )


def route_supervisor(state: AgentState) -> str:
    """
    Supervisor 路由函数
    
    根据 Supervisor 的决策返回下一个节点
    
    🔥 升级：创作内容已在 FINISH 时自动写入文件，human_review 改为可选
    
    Returns:
        节点名称
    """
    runtime = state.get("runtime", {})
    core = state.get("core", {})
    decision = runtime.get("supervisor_decision", "FINISH")
    
    if decision == "FINISH":
        # 🔥 升级：直接进入 output。写入已在 supervisor_node 的 FINISH 分支中完成。
        # human_review 保留为可选路径（Supervisor 可显式路由到 human_review）
        logger.info("✅ FINISH → output")
        return "output"
    
    # 映射到图节点
    node = WORKER_TO_NODE.get(decision, "output")
    
    logger.info(f"🔀 Supervisor 路由: {decision} → {node}")
    
    return node


# 🔥 _auto_write_chapter_on_finish 已移除
# 文件写入统一由 IDEEditor 子图处理（sub_ide_editor_node → applier_node）
# 详见 subagents/ide_editor/nodes.py

