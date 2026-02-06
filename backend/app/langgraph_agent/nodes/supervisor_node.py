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
from app.langgraph_agent.sse_helper import (
    push_content,
    push_status,
    push_sse_event,
    push_task_progress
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
    "FINISH": "human_review_result"  # 完成时进入结果审核
}


def _build_supervisor_prompt(state: AgentState) -> str:
    """构建 Supervisor 系统提示词"""
    
    core = state["core"]
    high_level_plan = core.get("high_level_plan", [])
    subagent_results = core.get("subagent_results", [])
    current_step_index = core.get("current_step_index", 0)
    
    # 计划摘要
    plan_section = ""
    if high_level_plan:
        plan_section = "\n## 用户批准的执行计划\n"
        for i, step in enumerate(high_level_plan):
            status = "✅" if i < current_step_index else ("⏳" if i == current_step_index else "⬜")
            step_type = step.get("type", "unknown")
            description = step.get("description", step.get("objective", ""))
            plan_section += f"{status} {i+1}. [{step_type}] {description}\n"
    
    # 已完成的结果摘要
    results_section = ""
    if subagent_results:
        results_section = "\n## 已完成的工作\n"
        for i, result in enumerate(subagent_results[-5:], 1):  # 只取最近5个
            worker = result.get("worker", "Unknown")
            success = "✅" if result.get("success", False) else "❌"
            summary = truncate_string(str(result.get("summary", "")), 100)
            results_section += f"{i}. [{worker}] {success} {summary}\n"
    
    system_prompt = f"""你是小说项目的主编（Supervisor）。你的职责是调度专家团队完成用户的任务。

## 你的角色
- 你**不干活**，你只负责**决策和调度**
- 根据当前进度，决定下一步交给哪个专家
- 当任务全部完成时，返回 FINISH

## 可用的专家团队
- **LoreKeeper**: 知识管理专家。负责查询设定、角色信息、前情提要、章节内容。需要获取信息时调用。
- **Ghostwriter**: 剧情写作专家。负责正文创作、段落生成、续写扩写。需要生成内容时调用。
- **Architect**: 结构设计专家。负责大纲规划、章节结构设计。需要设计架构时调用。
- **Polisher**: 风格润色专家。负责文本润色、一致性检查、语病修正。需要优化文本时调用。
{plan_section}
{results_section}
## 决策规则
1. 按计划顺序推进，但可以根据实际情况灵活调整
2. 如果需要先了解上下文，先调用 LoreKeeper
3. 如果所有计划步骤都已完成，返回 FINISH
4. 每次只派一个专家，等结果返回后再决定下一步

现在，根据当前状态，决定下一步行动。
"""
    return system_prompt


async def supervisor_node(
    state: AgentState,
    runtime: Runtime[AgentContext]
) -> Dict[str, Any]:
    """
    Supervisor 节点 - 动态决策下一步
    
    使用 LLM + function calling 输出结构化决策
    
    职责：
    1. 检查上一个 Worker 的执行结果
    2. 根据结果决定是否推进 step_index
    3. 决策下一步交给谁
    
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
    high_level_plan = core.get("high_level_plan", [])
    current_step_index = core.get("current_step_index", 0)
    subagent_results = core.get("subagent_results", [])
    last_worker = runtime_state.get("current_subagent", None)
    
    # 🔥 检查上一个 Worker 的结果，推进 step_index
    if last_worker and subagent_results:
        last_result = subagent_results[-1] if subagent_results else None
        if last_result and last_result.get("success", False):
            # Worker 成功完成，推进到下一步
            current_step_index = last_result.get("step_index", current_step_index) + 1
            logger.info(f"📈 Worker 成功，step_index 推进到 {current_step_index}")
        elif last_result and not last_result.get("success", True):
            # Worker 失败，记录但继续
            logger.warning(f"⚠️ Worker 失败，但继续执行: {last_result.get('error', 'Unknown')}")
            current_step_index = last_result.get("step_index", current_step_index) + 1
    
    # 首次进入时切换到 EXECUTION 模式
    current_mode = core.get("work_mode", WorkMode.IDLE.value)
    if current_mode != WorkMode.EXECUTION.value:
        await ModeManager.transition_to(WorkMode.EXECUTION, "开始执行任务")
    
    # 检查是否应该直接结束（已完成所有步骤）
    if current_step_index >= len(high_level_plan) and high_level_plan:
        logger.info("✅ 所有计划步骤已完成，进入 REVIEW")
        
        await push_content("\n\n✅ **任务执行完成**，正在准备结果审核...\n")
        
        updated_state = update_core(state,
            current_step_index=current_step_index,  # 🔥 保存更新后的 index
            step_execution_status="completed"
        )
        updated_state = update_runtime(updated_state,
            supervisor_decision="FINISH",
            plan_completed=True,
            current_subagent=None  # 清空
        )
        return updated_state
    
    # 构建消息
    system_prompt = _build_supervisor_prompt(state)
    
    # 当前任务描述
    if high_level_plan and current_step_index < len(high_level_plan):
        current_step = high_level_plan[current_step_index]
        task_desc = f"当前需要执行步骤 {current_step_index + 1}: {current_step.get('description', current_step.get('objective', ''))}"
    else:
        task_desc = f"用户原始请求: {core.get('user_input', '')}"
    
    messages = [
        Message(role="system", content=system_prompt),
        Message(role="user", content=task_desc)
    ]
    
    # 获取 LLM
    model = core.get("novel_context", {}).get("model", "deepseek")
    llm = get_llm_provider(model)
    
    # 推送状态
    await push_status("deciding", "Supervisor 正在决策...")
    
    try:
        # 调用 LLM 获取结构化决策
        # 这里使用普通 chat，然后解析 JSON
        # 因为 DeepSeek 支持 function calling 格式
        decision = await _get_structured_decision(llm, messages, core)
        
        logger.info(f"🤵 Supervisor 决策: {decision.next_worker}")
        logger.info(f"   指令: {truncate_string(decision.instruction, 80)}")
        logger.info(f"   理由: {decision.reasoning}")
        
        # 推送决策信息
        await push_content(f"\n📋 **调度**: {decision.next_worker}\n")
        if decision.reasoning:
            await push_content(f"💭 {decision.reasoning}\n")
        
        # 推送进度
        if high_level_plan:
            await push_task_progress(
                step_index=current_step_index,
                step=high_level_plan[current_step_index] if current_step_index < len(high_level_plan) else {},
                total_steps=len(high_level_plan)
            )
        
        # 更新状态
        updated_state = update_core(state,
            current_worker_instruction=decision.instruction
        )
        updated_state = update_runtime(updated_state,
            supervisor_decision=decision.next_worker,
            current_subagent=WORKER_TO_NODE.get(decision.next_worker, "output")
        )
        
        return updated_state
        
    except Exception as e:
        logger.error(f"❌ Supervisor 决策失败: {e}", exc_info=True)
        
        # 降级处理：按计划顺序执行
        if high_level_plan and current_step_index < len(high_level_plan):
            current_step = high_level_plan[current_step_index]
            step_type = current_step.get("type", "query")
            
            # 类型到 Worker 的映射
            type_to_worker = {
                "query": "LoreKeeper",
                "generation": "Ghostwriter",
                "draft": "Ghostwriter",
                "outline": "Architect",
                "consistency": "Polisher",
                "polish": "Polisher"
            }
            fallback_worker = type_to_worker.get(step_type, "LoreKeeper")
            
            logger.warning(f"⚠️ 降级到按计划执行: {fallback_worker}")
            
            updated_state = update_runtime(state,
                supervisor_decision=fallback_worker,
                current_subagent=WORKER_TO_NODE.get(fallback_worker, "sub_lore_keeper")
            )
            return updated_state
        
        # 无计划时直接结束
        updated_state = update_runtime(state,
            supervisor_decision="FINISH",
            plan_completed=True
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
    
    Returns:
        节点名称
    """
    runtime = state.get("runtime", {})
    decision = runtime.get("supervisor_decision", "FINISH")
    
    # 映射到图节点
    node = WORKER_TO_NODE.get(decision, "human_review_result")
    
    logger.info(f"🔀 Supervisor 路由: {decision} → {node}")
    
    return node
