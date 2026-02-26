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
    Scenario, SCENARIO_LABELS, SCENARIO_DEFAULT_NEEDS, CONTEXT_CATEGORY_LABELS,
    CONTEXT_NEED_TOOL_MAP,
    get_default_context_needs, get_scenario_label,
)
from app.langgraph_agent.sse import (
    push_stream,
    push_status,
    push_thought,
    push_artifact
)
from app.llm.factory import get_llm_provider
from app.llm.base import Message
from app.core.logging_config import get_logger
from app.core.log_utils import truncate_string
# 🔥 新增：智能上下文加载
from app.langgraph_agent.smart_context_loader import (
    load_hierarchical_context,
    select_relevant_scratchpads,
    build_results_section_compressed,
    detect_task_type,
)

logger = get_logger(__name__)


class WorkerType(str, Enum):
    """可用的 Worker 类型"""
    LORE_KEEPER = "LoreKeeper"      # 知识查询
    GHOSTWRITER = "Ghostwriter"      # 正文写作
    ARCHITECT = "Architect"          # 大纲设计
    POLISHER = "Polisher"            # 润色检查
    FINISH = "FINISH"                # 任务完成


class SupervisorDecision(BaseModel):
    """Supervisor 的决策输出（结构化）"""
    next_worker: Literal["LoreKeeper", "Ghostwriter", "Architect", "Polisher", "FINISH"] = Field(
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
    # 🔥 新增：场景类型
    scenario: Optional[str] = Field(
        default=None,
        description="任务场景类型，帮助 Worker 选择最优策略"
    )
    # 🔥 新增：章节元数据
    chapter_meta: Optional[Dict] = Field(
        default=None,
        description="如果涉及具体章节，提供章节信息"
    )
    # 🔥 新增：上下文需求声明
    context_needs: Optional[List[str]] = Field(
        default=None,
        description="声明此 Worker 需要的上下文（按需填充）"
    )


# Worker 类型到图节点名的映射
WORKER_TO_NODE = {
    "LoreKeeper": "sub_lore_keeper",
    "Ghostwriter": "sub_ghostwriter",
    "Architect": "sub_architect",
    "Polisher": "sub_polisher",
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
    results_section = build_results_section_compressed(state, max_tokens=1200)
    
    # 🔥 失败警告
    subagent_results = core.get("subagent_results", [])
    failed_workers = [r.get("worker") for r in subagent_results if not r.get("success", False)]
    failure_warning = ""
    if failed_workers:
        unique_failed = list(set(failed_workers))
        failure_warning = f"\n## ⚠️ 重要提醒\n以下专家刚刚执行失败：{', '.join(unique_failed)}\n**不要再次调用相同的专家做相同的事情！**\n- 如果查询失败，可能是信息不存在，考虑换个思路或直接开始创作\n- 如果多次失败，考虑返回 FINISH 并向用户说明情况\n"
    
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
    
    # 🔥 可用上下文工具列表（动态生成，与 CONTEXT_NEED_TOOL_MAP 保持同步）
    from app.langgraph_agent.subagents.scenario_config import CONTEXT_NEED_TOOL_MAP, CONTEXT_CATEGORY_LABELS
    context_tool_lines = "\n".join(
        f"- `{k}`: {v.get('description', CONTEXT_CATEGORY_LABELS.get(k, k))}"
        for k, v in CONTEXT_NEED_TOOL_MAP.items()
    )
    available_context_tools = f"""\
## 🛠️ 可用的上下文工具

当你调度 Worker 时，可以声明 `context_needs`，系统会自动并发预填充：

{context_tool_lines}

💡 **使用示例**:
- 续写任务 → `context_needs: ["latest_chapter_tail", "continuation_context", "character_states", "active_conflicts"]`
- 重写任务 → `context_needs: ["current_chapter_l1", "prev_chapters_l1", "character_states", "active_conflicts"]`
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
    
    # 组装完整 prompt
    context_text = '\n\n'.join(context_sections)
    
    system_prompt = f"""{context_text}

{available_context_tools}

{chapter_info}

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
  - 何时调用：需要获取信息、了解上下文时
  
- **Ghostwriter**: 剧情写作专家
  - 能力：正文创作、段落生成、续写扩写、对话生成
  - 何时调用：需要生成内容时
  
- **Architect**: 结构设计专家
  - 能力：大纲规划、章节结构设计、情节设计
  - 何时调用：需要设计架构、规划结构时
  
- **Polisher**: 风格润色专家
  - 能力：文本润色、一致性检查、语病修正、风格优化
  - 何时调用：需要优化文本时

## 🤔 决策思路
1. **优先检查 Scratchpad**：看看专家已经产出了什么资料
   - 如果 Polisher 已有润色稿 → 必须返回 FINISH
   - 如果 Ghostwriter 已有初稿且用户只要求创作 → 可以返回 FINISH 或调用 Polisher 一次
   - 如果 Architect 已有大纲 → 不需要再设计，直接用
   - 如果 LoreKeeper 已有资料 → 不需要再查询，直接用
   - ⚠️ **如果章节细纲显示"✅ 已通过校验"** → 说明细纲已完成且用户已确认，**必须直接写正文，不要重新生成细纲！**
2. **分析当前状态**：用户想要什么？已经完成了什么？还缺什么？
3. **检查完成条件**（优先判断）：
   - 如果是**查询任务**：LoreKeeper 已经查询到信息 → 返回 FINISH
   - 如果是**创作任务**：Ghostwriter 已经生成内容 → 返回 FINISH（或调用 Polisher 润色一次）
   - 如果 Polisher 已经润色过 → 返回 FINISH（不要重复润色）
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
6. **给出明确指令**：告诉专家具体要做什么（不是"帮我查一下"，而是"查询第201章的内容"）

## 📝 创作任务的 Plan-and-Execute 流程（必须遵守！）

### ⚠️ 新章节 vs 已有章节
如果目标章节号 > 已有章节总数（例如"续写203章"但只有202章），这是**新章节**：
- ❌ **跳过 consistency_check**（章节不存在，无法校验内容）
- ✅ 使用前一章作为续写上下文
- ✅ 细纲写完后直接进入正文阶段（步骤 2/3 跳过）

**续写/重写等创作任务，按以下顺序执行：**

1⃣ **写细纲**（先规划再执行）
   - 调度 Ghostwriter，指令中必须包含「细纲」关键词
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
   - context_needs: ["character_states", "world_settings", "plot_events", "prev_chapters_l1"]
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
   - 调度 Ghostwriter，指令中包含「按照已审核细纲扩写正文」或「根据细纲写正文」
   - context_needs: ["latest_chapter_tail"]  ← 只需细纲+上章结尾
   - 产出写入 draft_scratchpad

5⃣ **可选润色** → Polisher → FINISH

### 🔍 如何判断当前处于哪个阶段？
查看"📦 当前资料"部分的细纲状态：
- **没有细纲** → 从步骤 1 开始（生成细纲）
- **有细纲，显示"⚠️ 待校验"** → outline_approved=False，需要等待用户确认或执行步骤 2（一致性校验）
- **有细纲，显示"✅ 已通过校验"** → outline_approved=True，用户已确认，**直接执行步骤 4（写正文）**
- **有细纲 + 有草稿** → 正文已完成，可以润色或 FINISH

## 🎯 场景识别与上下文声明
当你调度专家时，请同时提供：
- **scenario**（场景类型）：帮助专家选择最优策略
  - rewrite: 重写指定章节
  - continuation: 续写下一章/段
  - new_novel: 从零开始创建小说
  - inspiration: 提供创意灵感
  - outline_design: 设计/调整大纲
  - entity_query: 查角色/地点/物品
  - relation_query: 查人物关系
  - plot_query: 查事件/伏笔/冲突
  - polish: 润色优化
  - consistency_check: 一致性检查
  - general: 其他

- **chapter_meta**（章节信息）：如果涉及具体章节，提供 `chapter_id` 和 `chapter_order`
  - 例：{{"chapter_id": "chapter_00201", "chapter_order": 201}}

- **context_needs**（上下文需求）：声明专家需要的上下文，系统会自动并发预填充
  - current_chapter_l1: 当前章节摘要
  - prev_chapters_l1: 前文摘要
  - character_states: 角色状态
  - world_settings: 世界设定
  - continuation_context: 续写上下文
  - plot_summary: 情节进展
  - plot_events: 伏笔与冲突
  - active_conflicts: 活跃矛盾冲突线（⭐ 创作必备）
  - character_relationships: 角色关系网

💡 场景示例：
- 重写第201章 → scenario="rewrite", chapter_meta={{chapter_order: 201}}, context_needs=["current_chapter_l1", "prev_chapters_l1", "character_states", "active_conflicts"]
- 续写 → scenario="continuation", context_needs=["latest_chapter_tail", "continuation_context", "character_states", "active_conflicts"]
- 查询张三的设定 → scenario="entity_query" (无需 context_needs，LoreKeeper 自行处理)

现在，根据当前状态，决定下一步行动。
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
            await push_stream("Supervisor", "\n\n⚠️ **多次尝试失败，任务终止**\n")
            await push_stream("Supervisor", "可能的原因：\n")
            await push_stream("Supervisor", "- 查询的信息不存在\n")
            await push_stream("Supervisor", "- 工具调用失败\n")
            await push_stream("Supervisor", "- 需要更明确的指令\n\n")
            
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
            await push_stream("Supervisor", f"\n\n⚠️ **{repeated_worker} 已经执行多次，任务完成**\n")
            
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
        # 推送模式切换状态
        await push_status("Supervisor", "开始动态决策", phase="execution")
        core["work_mode"] = WorkMode.EXECUTION.value
    
    # 🔥 新增：分层加载上下文（智能按需加载）
    hierarchical_context = await load_hierarchical_context(state)
    
    # 构建消息（注入分层上下文）
    system_prompt = await _build_supervisor_prompt(state, hierarchical_context)
    
    messages = [
        Message(role="system", content=system_prompt),
        Message(role="user", content="请根据当前状态，决定下一步行动。")
    ]
    
    # 获取 LLM
    model = core.get("novel_context", {}).get("model", "deepseek")
    llm = get_llm_provider(model)
    
    # 推送状态
    await push_status("Supervisor", "🤵 Supervisor 正在决策...")
    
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
        
        # 推送决策信息
        scenario_label = get_scenario_label(decision.scenario) if decision.scenario else ""
        await push_stream("Supervisor", f"\n📋 **调度**: {decision.next_worker}")
        if scenario_label:
            await push_stream("Supervisor", f" ({scenario_label})")
        await push_stream("Supervisor", "\n")
        if decision.reasoning:
            await push_stream("Supervisor", f"💭 {decision.reasoning}\n")
        
        # 检查是否完成
        if decision.next_worker == "FINISH":
            logger.info("✅ Supervisor 判断任务已完成")
            await push_stream("Supervisor", "\n\n✅ **任务执行完成**，正在准备结果...\n")
            
            # 🔥 自动写入章节文件（如果有创作内容）
            write_result = await _auto_write_chapter_on_finish(state, decision)
            if write_result:
                await push_stream("Supervisor", write_result["message"])
            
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


async def _get_structured_decision(llm, messages: List[Message], core: Dict[str, Any]) -> SupervisorDecision:
    """
    获取结构化决策
    
    使用 Function Calling 获取稳健的结构化输出
    """
    # 定义 function calling 的工具
    decision_tool = {
        "type": "function",
        "function": {
            "name": "route_to_worker",
            "description": "决定下一步交给哪个专家执行",
            "parameters": {
                "type": "object",
                "properties": {
                    "next_worker": {
                        "type": "string",
                        "enum": ["LoreKeeper", "Ghostwriter", "Architect", "Polisher", "FINISH"],
                        "description": "下一步交给哪个专家，或 FINISH 表示任务完成"
                    },
                    "instruction": {
                        "type": "string",
                        "description": "给专家的具体指令，要求明确、可执行"
                    },
                    "reasoning": {
                        "type": "string",
                        "description": "为什么选择这个专家（一句话）"
                    },
                    "scenario": {
                        "type": "string",
                        "enum": ["rewrite", "continuation", "new_novel", "inspiration", "outline_design",
                                 "entity_query", "relation_query", "plot_query", "polish", "consistency_check", "general"],
                        "description": "任务场景类型，帮助 Worker 选择最优策略"
                    },
                    "chapter_meta": {
                        "type": "object",
                        "properties": {
                            "chapter_id": {"type": "string", "description": "章节ID，如 chapter_00201"},
                            "chapter_order": {"type": "integer", "description": "章节序号，如 201"}
                        },
                        "description": "如果涉及具体章节，提供章节信息"
                    },
                    "context_needs": {
                        "type": "array",
                        "items": {
                            "type": "string",
                            # 🔥 动态生成 enum，与 CONTEXT_NEED_TOOL_MAP 保持同步（单一数据源）
                            "enum": list(CONTEXT_NEED_TOOL_MAP.keys())
                        },
                        "description": "声明此 Worker 需要的上下文（系统会自动并发预填充）"
                    }
                },
                "required": ["next_worker", "instruction"]
            }
        }
    }
    
    try:
        # 使用 chat_with_tools 调用
        response = await llm.chat_with_tools(
            messages=messages,
            tools=[decision_tool],
            temperature=0.3,
            max_tokens=500
        )
        
        # 检查是否有 tool_calls
        if response.tool_calls and len(response.tool_calls) > 0:
            tool_call = response.tool_calls[0]
            if tool_call.name == "route_to_worker":
                args = tool_call.arguments
                return SupervisorDecision(
                    next_worker=args.get("next_worker", "FINISH"),
                    instruction=args.get("instruction", ""),
                    reasoning=args.get("reasoning", ""),
                    scenario=args.get("scenario"),
                    chapter_meta=args.get("chapter_meta"),
                    context_needs=args.get("context_needs"),
                )
        
        # 如果没有 tool_calls，尝试从 content 解析 JSON（兼容降级）
        if response.content:
            import json
            import re
            json_match = re.search(r'\{[^{}]*\}', response.content, re.DOTALL)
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
        
        # 都失败了，返回默认
        logger.warning(f"⚠️ 无法解析 Supervisor 决策，返回 FINISH")
        return SupervisorDecision(
            next_worker="FINISH",
            instruction="无法解析决策，结束任务",
            reasoning="解析失败"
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


async def _auto_write_chapter_on_finish(state: AgentState, decision: SupervisorDecision) -> str:
    """
    🔥 FINISH 时自动写入章节文件
    
    检查 draft_scratchpad / polisher_scratchpad 中的创作内容，
    自动调用 write_chapter 工具写入文件。
    
    Returns:
        写入结果消息（展示给用户），无写入时返回空字符串
    """
    core = state["core"]
    runtime = state.get("runtime", {})
    
    # 🔥 只有创作场景才自动写入章节（分析报告、查询结果等不写入）
    WRITE_SCENARIOS = {"rewrite", "continuation", "new_novel"}
    # 从 supervisor_history 中提取最近使用的场景
    supervisor_history = core.get("supervisor_history", [])
    scenarios_used = {h.get("scenario") for h in supervisor_history if h.get("scenario")}
    
    # 如果所有使用的场景都不是创作场景，跳过写入
    if scenarios_used and not scenarios_used.intersection(WRITE_SCENARIOS):
        logger.info(f"⏭️ 跳过自动写入：场景 {scenarios_used} 不属于创作任务")
        return None
    
    # 确定写入内容（优先润色稿，其次初稿）
    polisher_scratchpad = core.get("polisher_scratchpad", "")
    draft_scratchpad = core.get("draft_scratchpad", "")
    
    content = polisher_scratchpad.strip() if polisher_scratchpad else draft_scratchpad.strip()
    if not content:
        return None
    
    # 确定 chapter_id
    chapter_id = None
    chapter_meta = decision.chapter_meta or runtime.get("chapter_meta")
    if chapter_meta and isinstance(chapter_meta, dict):
        chapter_id = chapter_meta.get("chapter_id")
        if not chapter_id and chapter_meta.get("chapter_order"):
            chapter_id = f"chapter_{int(chapter_meta['chapter_order']):05d}"
    
    # 从 subagent_results 中尝试提取 chapter_id
    if not chapter_id:
        for result in reversed(core.get("subagent_results", [])):
            r = result.get("result", {})
            if isinstance(r, dict) and r.get("chapter_id"):
                chapter_id = r["chapter_id"]
                break
    
    if not chapter_id:
        logger.warning("⚠️ FINISH 时有创作内容但无法确定 chapter_id，跳过自动写入")
        return {"message": "\n⚠️ 无法确定章节ID，内容未自动写入文件。请手动保存。\n"}
    
    # 调用 write_chapter 工具
    try:
        from app.tools.chapter.chapter_tools import _write_chapter_fn
        
        source = "polisher" if polisher_scratchpad.strip() else "ghostwriter"
        result = await _write_chapter_fn(
            chapter_id=chapter_id,
            content=content
        )
        
        if result.success:
            logger.info(f"💾 自动写入成功: {result.message}")
            
            # 🔥 推送 artifact 事件通知前端刷新章节
            action = "create" if "创建" in result.message else "update"
            await push_artifact(
                agent="Supervisor",
                content=f"章节 {chapter_id} 已写入",
                artifact_type="chapter_written",
                artifact_id=chapter_id
            )
            logger.info(f"📡 已推送 chapter_written artifact: chapter_id={chapter_id}, action={action}")
            
            return {
                "message": f"\n{result.message}\n",
                "chapter_written": {
                    "chapter_id": chapter_id,
                    "action": action,
                    "source": source
                }
            }
        else:
            logger.error(f"❌ 自动写入失败: {result.error}")
            return {"message": f"\n❌ 写入失败: {result.error}\n"}
    except Exception as e:
        logger.error(f"❌ 自动写入异常: {e}", exc_info=True)
        return {"message": f"\n❌ 写入异常: {str(e)}\n"}
