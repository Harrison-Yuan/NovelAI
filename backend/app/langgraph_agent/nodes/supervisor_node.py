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

from app.langgraph_agent.state import AgentState, update_core, update_runtime
from app.langgraph_agent.context import AgentContext
from app.langgraph_agent.mode_manager import ModeManager
from app.langgraph_agent.state import WorkMode
from app.langgraph_agent.sse import (
    push_stream,
    push_status,
    push_thought
)
from app.llm.factory import get_llm_provider
from app.llm.base import Message
from app.core.logging_config import get_logger
from app.core.log_utils import truncate_string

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


# Worker 类型到图节点名的映射
WORKER_TO_NODE = {
    "LoreKeeper": "sub_lore_keeper",
    "Ghostwriter": "sub_ghostwriter",
    "Architect": "sub_architect",
    "Polisher": "sub_polisher",
    "FINISH": "output"  # 完成时进入输出节点
}


def _build_supervisor_prompt(state: AgentState) -> str:
    """构建 Supervisor 系统提示词（动态决策版）"""
    
    core = state["core"]
    user_input = core.get("user_input", "")
    subagent_results = core.get("subagent_results", [])
    supervisor_history = core.get("supervisor_history", [])
    
    # 🔥 新增：Scratchpad 数据感知
    lore_scratchpad = core.get("lore_scratchpad", "")
    architect_scratchpad = core.get("architect_scratchpad", "")
    draft_scratchpad = core.get("draft_scratchpad", "")
    polisher_scratchpad = core.get("polisher_scratchpad", "")
    
    # 已完成的结果摘要
    results_section = ""
    failed_workers = []  # 🔥 记录失败的 Worker
    if subagent_results:
        results_section = "\n## 已完成的工作\n"
        for i, result in enumerate(subagent_results[-5:], 1):  # 只取最近5个
            worker = result.get("worker", "Unknown")
            success = result.get("success", False)
            status = "✅" if success else "❌"
            summary = truncate_string(str(result.get("summary", "")), 100)
            error = result.get("error", "")
            
            results_section += f"{i}. [{worker}] {status} {summary}\n"
            if not success and error:
                results_section += f"   错误: {truncate_string(error, 80)}\n"
                failed_workers.append(worker)
    
    # 🔥 新增：Scratchpad 数据摘要
    scratchpad_section = "\n## 📦 当前 Scratchpad 数据（专家已产出的资料）\n"
    scratchpad_items = []
    
    if lore_scratchpad and len(lore_scratchpad.strip()) > 0:
        word_count = len(lore_scratchpad)
        preview = truncate_string(lore_scratchpad, 100)
        scratchpad_items.append(f"- **LoreKeeper 资料**: ✅ 已有 {word_count} 字设定资料\n  预览: {preview}")
    else:
        scratchpad_items.append("- **LoreKeeper 资料**: （空）")
    
    if architect_scratchpad and len(architect_scratchpad.strip()) > 0:
        word_count = len(architect_scratchpad)
        # 尝试统计 Beat 数量
        beat_count = architect_scratchpad.count("Beat") + architect_scratchpad.count("节拍")
        preview = truncate_string(architect_scratchpad, 100)
        scratchpad_items.append(f"- **Architect 大纲**: ✅ 已有结构设计 {word_count} 字{f'（约 {beat_count} 个节拍）' if beat_count > 0 else ''}\n  预览: {preview}")
    else:
        scratchpad_items.append("- **Architect 大纲**: （空）")
    
    if draft_scratchpad and len(draft_scratchpad.strip()) > 0:
        word_count = len(draft_scratchpad)
        preview = truncate_string(draft_scratchpad, 100)
        scratchpad_items.append(f"- **Ghostwriter 初稿**: ✅ 已有初稿 {word_count} 字\n  预览: {preview}")
    else:
        scratchpad_items.append("- **Ghostwriter 初稿**: （空）")
    
    if polisher_scratchpad and len(polisher_scratchpad.strip()) > 0:
        word_count = len(polisher_scratchpad)
        preview = truncate_string(polisher_scratchpad, 100)
        scratchpad_items.append(f"- **Polisher 润色稿**: ✅ 已有润色稿 {word_count} 字\n  预览: {preview}")
    else:
        scratchpad_items.append("- **Polisher 润色稿**: （空）")
    
    scratchpad_section += "\n".join(scratchpad_items)
    scratchpad_section += "\n\n💡 **决策提示**：\n"
    scratchpad_section += "- 如果 LoreKeeper 已有资料 → 不需要再查询，直接使用\n"
    scratchpad_section += "- 如果 Architect 已有大纲 → 可以直接调用 Ghostwriter 创作\n"
    scratchpad_section += "- 如果 Ghostwriter 已有初稿 → 可以调用 Polisher 润色或直接返回 FINISH\n"
    scratchpad_section += "- 如果 Polisher 已有润色稿 → 必须返回 FINISH（不要重复润色）\n"
    
    # 决策历史
    history_section = ""
    if supervisor_history:
        history_section = "\n## 你的决策历史\n"
        for i, decision in enumerate(supervisor_history[-3:], 1):  # 只取最近3个
            worker = decision.get("worker", "Unknown")
            reasoning = decision.get("reasoning", "")
            history_section += f"{i}. 调度了 {worker}: {reasoning}\n"
    
    # 🔥 失败警告
    failure_warning = ""
    if failed_workers:
        unique_failed = list(set(failed_workers))
        failure_warning = f"\n## ⚠️ 重要提醒\n以下专家刚刚执行失败：{', '.join(unique_failed)}\n**不要再次调用相同的专家做相同的事情！**\n- 如果查询失败，可能是信息不存在，考虑换个思路或直接开始创作\n- 如果多次失败，考虑返回 FINISH 并向用户说明情况\n"
    
    system_prompt = f"""你是小说项目的主编（Supervisor）。你的职责是**动态决策**，根据当前情况调度专家团队。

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

## 📋 用户需求
{user_input}
{scratchpad_section}
{results_section}
{history_section}
{failure_warning}

## 🤔 决策思路
1. **优先检查 Scratchpad**：看看专家已经产出了什么资料
   - 如果 Polisher 已有润色稿 → 必须返回 FINISH
   - 如果 Ghostwriter 已有初稿且用户只要求创作 → 可以返回 FINISH 或调用 Polisher 一次
   - 如果 Architect 已有大纲 → 不需要再设计，直接用
   - 如果 LoreKeeper 已有资料 → 不需要再查询，直接用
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

## ⚠️ 注意事项
- 每次只派一个专家，等结果返回后再决定下一步
- **如果专家失败了，不要重复调用！换个专家或调整策略**
- 如果同一个专家连续失败2次，必须换其他专家或返回 FINISH
- **如果同一个专家已经被调用2次或以上，必须返回 FINISH**（防止死循环）
- 不要重复做已经完成的工作
- 给专家的指令要**具体、明确、可执行**
- 如果查询不到信息，不要一直查询，可以直接开始创作
- **查询任务：LoreKeeper 查询成功后立即返回 FINISH**
- **创作任务：Ghostwriter 生成内容后，最多润色一次就返回 FINISH**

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
        await ModeManager.transition_to(WorkMode.EXECUTION, "Supervisor 开始动态决策")
    
    # 构建消息
    system_prompt = _build_supervisor_prompt(state)
    
    messages = [
        Message(role="system", content=system_prompt),
        Message(role="user", content="请根据当前状态，决定下一步行动。")
    ]
    
    # 获取 LLM
    model = core.get("novel_context", {}).get("model", "deepseek")
    llm = get_llm_provider(model)
    
    # 推送状态
    await push_status("deciding", "🤵 Supervisor 正在决策...")
    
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
            "timestamp": datetime.now().isoformat()
        })
        
        # 推送决策信息
        await push_stream("Supervisor", f"\n📋 **调度**: {decision.next_worker}\n")
        if decision.reasoning:
            await push_stream("Supervisor", f"💭 {decision.reasoning}\n")
        
        # 检查是否完成
        if decision.next_worker == "FINISH":
            logger.info("✅ Supervisor 判断任务已完成")
            await push_stream("Supervisor", "\n\n✅ **任务执行完成**，正在准备结果审核...\n")
            
            updated_state = update_core(state,
                supervisor_history=supervisor_history,
                mode="completed"
            )
            updated_state = update_runtime(updated_state,
                supervisor_decision="FINISH",
                current_subagent=None
            )
            return updated_state
        
        # 更新状态
        updated_state = update_core(state,
            worker_instruction=decision.instruction,
            supervisor_history=supervisor_history
        )
        updated_state = update_runtime(updated_state,
            supervisor_decision=decision.next_worker,
            current_worker=decision.next_worker,
            current_subagent=WORKER_TO_NODE.get(decision.next_worker, "output")
        )
        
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
                    reasoning=args.get("reasoning", "")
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
        logger.error(f"❌ Supervisor 决策调用失败: {e}", exc_info=True)
        return SupervisorDecision(
            next_worker="FINISH",
            instruction=f"决策调用失败: {str(e)}",
            reasoning="异常"
        )


def route_supervisor(state: AgentState) -> str:
    """
    Supervisor 路由函数
    
    根据 Supervisor 的决策返回下一个节点
    
    🔥 智能路由：如果有创作结果（draft 或 polished），强制进入 human_review
    
    Returns:
        节点名称
    """
    runtime = state.get("runtime", {})
    core = state.get("core", {})
    decision = runtime.get("supervisor_decision", "FINISH")
    
    # 🔥 如果决策是 FINISH，检查是否有创作结果需要审核
    if decision == "FINISH":
        draft_scratchpad = core.get("draft_scratchpad", "")
        polisher_scratchpad = core.get("polisher_scratchpad", "")
        
        # 如果有创作内容，强制进入 human_review（需要写入数据库）
        if draft_scratchpad or polisher_scratchpad:
            logger.info(f"🔄 检测到创作结果（draft: {len(draft_scratchpad)} 字, polished: {len(polisher_scratchpad)} 字），重定向到 human_review")
            return "human_review"
        
        # 纯查询任务，直接输出
        logger.info("✅ 纯查询任务，直接输出")
        return "output"
    
    # 映射到图节点
    node = WORKER_TO_NODE.get(decision, "output")
    
    logger.info(f"🔀 Supervisor 路由: {decision} → {node}")
    
    return node
