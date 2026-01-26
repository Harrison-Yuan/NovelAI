"""
Planner Node - 总战略规划节点

职责：
1. 接收用户请求
2. 评估任务复杂度
3. 生成高层战略计划（high_level_plan）
4. **不涉及具体工具调用**，只规划"做什么"

输出：
- high_level_plan: 高层步骤列表
- 每个步骤包含：step_id, description, type, objective

注意：
- Planner 是总战略规划，输出 What to do
- Subagent 负责战术规划和执行，实现 How to do + Do it
"""

from typing import Dict, Any
from langgraph.runtime import Runtime

from app.langgraph_agent.state import AgentState, update_core
from app.langgraph_agent.context import AgentContext
# 🔥 三流架构：只使用 plan_generated 事件，不推送 status 和 mode_change
from app.core.logging_config import get_logger
from app.llm.factory import get_llm_provider
from app.llm.base import Message

logger = get_logger(__name__)


def assess_complexity(request: str, context: Dict = None) -> str:
    """
    评估任务复杂度
    
    Returns:
        "simple" | "medium" | "complex"
    """
    request_lower = request.lower()
    
    # 🔥 高优先级复杂任务标志（即使短文本也是复杂任务）
    high_priority_complex = [
        "重写" in request,
        "重构" in request,
        "续写" in request,
        "生成第" in request or "写第" in request,  # 生成第X章
        "帮我写" in request,
        "创作" in request,
    ]
    
    # 其他复杂任务标志
    complex_indicators = [
        ("续写" in request or "生成" in request) and ("章节" in request or "内容" in request),
        "多章节" in request or "批量" in request,
        "大纲" in request and "设计" in request,
        len(request) > 300,  # 长请求通常复杂
    ]
    
    # 简单任务标志
    simple_indicators = [
        "查询" in request or "介绍" in request or "是谁" in request,
        "润色" in request and "重写" not in request,
        "统计" in request,
        "什么是" in request or "如何" in request,
        len(request) < 20 and not any(high_priority_complex),  # 🔥 非常短的请求，且不是高优先级复杂任务
    ]
    
    # 🔥 判断逻辑：高优先级复杂任务优先
    if any(high_priority_complex):
        return "complex"
    elif any(complex_indicators):
        return "complex"
    elif any(simple_indicators):
        return "simple"
    else:
        return "medium"



async def planner_node(
    state: AgentState,
    runtime: Runtime[AgentContext]
) -> Dict[str, Any]:
    """
    Planner Node - 总战略规划节点
    
    流程：
    1. 推送"正在分析"状态
    2. 评估任务复杂度
    3. 简单任务：直接生成单步计划
    4. 复杂任务：推送"正在生成计划"状态，使用 LLM 进行战略规划
    5. 输出高层计划（high_level_plan）
    
    Args:
        state: 当前状态
        runtime: 运行时上下文
        
    Returns:
        更新后的状态，包含 high_level_plan
    """
    logger.info("📋 Planner Node: 开始总战略规划...")
    
    core = state["core"]
    user_input = core["user_input"]
    session_id = core["session_id"]
    novel_context = core.get("novel_context", {})
    
    # 🔥 推送"正在分析"状态，改善用户体验
    from app.langgraph_agent.sse_helper import push_status
    await push_status("analyzing", "🤔 正在分析您的请求...")
    
    # 1. 评估任务复杂度
    complexity = assess_complexity(user_input, novel_context)
    logger.info(f"📊 任务复杂度: {complexity}")
    
    # 2. 根据复杂度选择规划策略
    if complexity == "simple":
        # 简单任务：直接生成单步计划
        high_level_plan = await _create_simple_plan(user_input, novel_context)
    else:
        # 复杂任务：使用 LLM 进行战略规划
        # 🔥 推送"正在生成计划"状态
        await push_status("planning", "📋 正在生成执行计划...")
        
        high_level_plan = await _create_strategic_plan(
            user_input, 
            novel_context,
            complexity
        )
    
    logger.info(f"✅ 规划完成，共 {len(high_level_plan)} 个高层步骤")
    
    # 🔥 3. 推送计划到前端（三流架构 - Plan Stream）
    from app.langgraph_agent.sse_helper import push_plan_generated
    
    logger.info(f"📤 [PLANNER] 准备推送计划到前端")
    logger.info(f"📤 [PLANNER] 计划步骤数: {len(high_level_plan)}")
    logger.info(f"📤 [PLANNER] 计划内容: {high_level_plan}")
    
    await push_plan_generated(
        plan=high_level_plan,
        reasoning=f"根据任务复杂度 {complexity}，制定了 {len(high_level_plan)} 个步骤的执行计划"
    )
    
    logger.info(f"✅ [PLANNER] 计划已推送到SSE队列")
    
    # 🔥 4. 清除状态提示（计划已生成，不再需要显示"正在生成计划"）
    await push_status("plan_ready", "")  # 空消息表示清除状态
    
    # 5. 更新状态，标记等待用户批准
    updated_state = update_core(state,
        high_level_plan=high_level_plan,
        current_step_index=0,
        mode="awaiting_approval"  # 🔥 新模式：等待用户批准计划
    )
    
    return updated_state


async def _create_simple_plan(
    user_input: str, 
    context: Dict[str, Any]
) -> list:
    """
    创建简单任务的计划（单步骤）
    
    Args:
        user_input: 用户输入
        context: 上下文
        
    Returns:
        单步骤的 high_level_plan
    """
    # 简单任务通常是查询类
    plan = [
        {
            "step_id": "1",
            "description": user_input[:100],
            "type": "query",  # query/generation/editing/consistency
            "objective": user_input,
        }
    ]
    
    logger.info(f"📝 简单计划: {plan[0]['type']} - {plan[0]['description']}")
    return plan


async def _create_strategic_plan(
    user_input: str,
    context: Dict[str, Any],
    complexity: str
) -> list:
    """
    创建战略计划（使用 LLM 直接规划 What to do）
    
    职责：
    - 只规划"做什么"（What），不规划"怎么做"（How）
    - 输出高层步骤，每个步骤由对应的 Subagent 负责战术规划和执行
    
    Args:
        user_input: 用户输入
        context: 上下文
        complexity: 复杂度
        
    Returns:
        多步骤的 high_level_plan
    """
    model = context.get("model", "deepseek")
    llm = get_llm_provider(model)
    
    logger.info(f"🧠 使用 {model} 进行战略规划...")
    
    # 构建 prompt
    strategic_prompt = f"""你是一个战略规划专家。分析用户请求，制定高层执行计划。

用户请求：{user_input}

上下文信息：
- 作品ID: {context.get('work_id', '未知')}
- 当前章节: {context.get('current_chapter', '未知')}

**规划原则：**
1. 只规划"做什么"（What），不规划"怎么做"（How）
2. 每个步骤应该是一个独立的高层目标
3. 步骤类型：query（查询）、generation（生成）、editing（编辑）、consistency（一致性检查）

**输出格式（JSON）：**
{{
  "plan": [
    {{
      "step_id": "1",
      "description": "步骤描述",
      "type": "query|generation|editing|consistency",
      "objective": "具体目标"
    }}
  ]
}}

示例：
用户请求："续写第10章"
输出：
{{
  "plan": [
    {{"step_id": "1", "description": "查询第9章内容", "type": "query", "objective": "获取前文衔接"}},
    {{"step_id": "2", "description": "查询主要角色状态", "type": "query", "objective": "确保角色一致性"}},
    {{"step_id": "3", "description": "生成第10章内容", "type": "generation", "objective": "创作2000字章节"}},
    {{"step_id": "4", "description": "检查剧情连贯性", "type": "consistency", "objective": "验证前后文一致"}}
  ]
}}
```

现在请为上述用户请求制定战略计划。"""

    try:
        # 调用 LLM
        messages = [Message(role="user", content=strategic_prompt)]
        logger.info("🤖 调用 LLM 进行战略规划...")
        response = await llm.chat(messages)
        
        # 🔥 修复：提取 LLM 响应的文本内容
        if hasattr(response, 'content'):
            response_text = response.content
        else:
            response_text = str(response)
        
        logger.info(f"📄 LLM 响应长度: {len(response_text)} 字符")
        
        # 解析 JSON
        import json
        import re
        
        # 提取 JSON
        json_match = re.search(r'```json\s*(\{.*?\})\s*```', response_text, re.DOTALL)
        if json_match:
            result = json.loads(json_match.group(1))
            high_level_plan = result.get("plan", [])
            
            if high_level_plan:
                logger.info(f"📝 战略计划: {len(high_level_plan)} 步骤")
                return high_level_plan
        
        # 解析失败，降级为简单计划
        logger.warning("⚠️ LLM 规划结果解析失败，降级为简单计划")
        return await _create_simple_plan(user_input, context)
        
    except Exception as e:
        logger.error(f"❌ 战略规划失败: {e}", exc_info=True)
        # 降级为简单计划
        return await _create_simple_plan(user_input, context)
