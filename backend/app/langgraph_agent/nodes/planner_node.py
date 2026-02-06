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
    
    🔥 三阶段模式：PLANNING 阶段
    
    流程：
    1. 切换到 PLANNING 模式
    2. 评估任务复杂度
    3. 简单任务：直接生成单步计划
    4. 复杂任务：使用 LLM 进行战略规划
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
    
    # 🔥 切换到 PLANNING 模式
    from app.langgraph_agent.mode_manager import ModeManager
    from app.langgraph_agent.state import WorkMode
    await ModeManager.transition_to(WorkMode.PLANNING, "开始分析需求和规划")
    
    # 推送"正在分析"状态
    from app.langgraph_agent.sse_helper import push_status
    await push_status("analyzing", "🤔 正在分析您的请求...")
    
    # 1. 评估任务复杂度
    complexity = assess_complexity(user_input, novel_context)
    logger.info(f"📊 任务复杂度: {complexity}")
    
    # 2. 根据复杂度选择规划策略
    creation_phase = "foundation"  # 默认阶段
    
    if complexity == "simple":
        # 简单任务：直接生成单步计划
        high_level_plan = await _create_simple_plan(user_input, novel_context)
    else:
        # 复杂任务：使用 LLM 进行战略规划
        await push_status("planning", "📋 正在生成执行计划...")
        
        # 🔥 现在返回 (phase, plan) 元组
        creation_phase, high_level_plan = await _create_strategic_plan(
            user_input, 
            novel_context,
            complexity
        )
    
    logger.info(f"✅ 规划完成，共 {len(high_level_plan)} 个高层步骤，阶段: {creation_phase}")
    
    # 3. 推送计划到前端（Plan Stream）
    from app.langgraph_agent.sse_helper import push_plan_generated, push_content
    
    logger.info(f"📤 [PLANNER] 推送计划到前端，步骤数: {len(high_level_plan)}")
    
    # 🔥 推送计划文本摘要给用户
    plan_summary = f"📋 **执行计划** (共 {len(high_level_plan)} 步)\n\n"
    for i, step in enumerate(high_level_plan, 1):
        step_type = step.get("type", "unknown")
        description = step.get("description", step.get("objective", ""))
        plan_summary += f"{i}. **[{step_type}]** {description}\n"
    plan_summary += "\n请确认后开始执行，或告诉我需要调整的地方。\n"
    
    await push_content(plan_summary)
    
    await push_plan_generated(
        plan=high_level_plan,
        reasoning=f"根据任务复杂度 {complexity}，制定了 {len(high_level_plan)} 个步骤的执行计划"
    )
    
    # 4. 清除状态提示
    await push_status("plan_ready", "")
    
    # 🔥 判断是否为爆发期（高频交互模式）
    in_burst_mode = creation_phase == "execution_loop"
    
    # 5. 更新状态，标记等待用户批准
    updated_state = update_core(state,
        high_level_plan=high_level_plan,
        current_step_index=0,
        mode="awaiting_approval",
        work_mode=WorkMode.PLANNING.value,
        phase_summary="已完成需求分析，请审核执行计划",
        # 🔥 Time Slicing 状态
        creation_phase=creation_phase,
        in_burst_mode=in_burst_mode,
        step_execution_status="pending",
        awaiting_resume=False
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
        单步骤的 high_level_plan（增强格式）
    """
    # 简单任务通常是查询类，不需要用户审核
    plan = [
        {
            "step_id": "1",
            "description": user_input[:100],
            "type": "query",  # query/generation/editing/consistency
            "objective": user_input,
            # 🔥 新增：交互控制字段
            "requires_user_review": False,  # 简单查询不需要审核
            "review_reason": None,
            "auto_continue": True,  # 自动继续
            "feedback_level": "silent",  # 静默执行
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
    
    # 🔥 根据最佳实践重写的提示词
    # 参考: Chain of Thought, Few-Shot, 明确任务分解
    strategic_prompt = f"""你是一位专业的任务规划师。你的职责是将复杂任务分解为具体、可执行的步骤序列。

## 用户请求
{user_input}

## 上下文信息
- 作品ID: {context.get('work_id', '未知')}
- 当前章节: {context.get('current_chapter', '未知')}

## 任务分解规则

**请一步一步思考，然后输出计划：**

1. 首先，分析用户真正想要什么
2. 然后，确定需要哪些信息和操作
3. 最后，按逻辑顺序组织步骤

**每个步骤必须：**
- 有明确的输出物（不能只是"分析"或"思考"）
- 可在 10 秒内完成
- 使用正确的步骤类型

**步骤类型说明：**
- `query`: 查询信息（章节内容、角色设定、大纲等）
- `outline`: 设计大纲或结构
- `draft`: 创作正文内容
- `polish`: 润色或检查一致性

## Few-Shot 示例

**示例1**: 用户说"重写第201章"

思考过程：重写章节需要先了解上下文，再设计新大纲，最后写内容。

```json
{{
  "phase": "execution_loop",
  "plan": [
    {{
      "step_id": "1",
      "type": "query",
      "description": "查询第200章和第202章的内容摘要，了解上下文衔接",
      "objective": "获取前后章节信息"
    }},
    {{
      "step_id": "2",
      "type": "query",
      "description": "查询第201章的原始内容",
      "objective": "了解需要重写的内容"
    }},
    {{
      "step_id": "3",
      "type": "query",
      "description": "查询相关角色的设定信息",
      "objective": "确保人物一致性"
    }},
    {{
      "step_id": "4",
      "type": "outline",
      "description": "设计第201章的新大纲结构",
      "objective": "规划重写方向"
    }},
    {{
      "step_id": "5",
      "type": "draft",
      "description": "根据新大纲创作第201章正文",
      "objective": "生成重写内容"
    }},
    {{
      "step_id": "6",
      "type": "polish",
      "description": "检查一致性并润色文本",
      "objective": "优化最终输出"
    }}
  ]
}}
```

**示例2**: 用户说"续写当前章节500字"

```json
{{
  "phase": "execution_loop",
  "plan": [
    {{
      "step_id": "1",
      "type": "query",
      "description": "查询当前章节最后500字作为上下文",
      "objective": "获取续写起点"
    }},
    {{
      "step_id": "2",
      "type": "query",
      "description": "查询章节大纲中接下来的情节点",
      "objective": "确定续写方向"
    }},
    {{
      "step_id": "3",
      "type": "draft",
      "description": "创作续写内容约500字",
      "objective": "生成续写段落"
    }}
  ]
}}
```

## 你的任务

现在，请为用户的请求「{user_input}」创建执行计划。

**先思考**：这个请求需要什么信息？需要什么操作？顺序是什么？

**然后输出 JSON 格式的计划**（只输出 JSON，不要其他内容）：
```json
{{
  "phase": "execution_loop",
  "plan": [...]
}}
```"""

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
        
        # 🔥 增加调试日志
        logger.debug(f"📄 LLM 原始响应:\n{response_text[:500]}...")
        
        # 🔥 改进的 JSON 提取逻辑
        high_level_plan = None
        creation_phase = "execution_loop"
        
        # 方法1: 尝试提取 ```json ... ``` 代码块
        json_match = re.search(r'```json\s*([\s\S]*?)\s*```', response_text)
        if json_match:
            json_str = json_match.group(1).strip()
            logger.debug(f"📄 提取到 JSON 块: {json_str[:200]}...")
            try:
                result = json.loads(json_str)
                high_level_plan = result.get("plan", [])
                creation_phase = result.get("phase", "execution_loop")
            except json.JSONDecodeError as e:
                logger.warning(f"⚠️ JSON 块解析失败: {e}")
        
        # 方法2: 尝试直接找 { 开头到 } 结尾的 JSON
        if not high_level_plan:
            # 找到第一个 { 和最后一个 }
            first_brace = response_text.find('{')
            last_brace = response_text.rfind('}')
            if first_brace != -1 and last_brace != -1 and last_brace > first_brace:
                json_str = response_text[first_brace:last_brace + 1]
                logger.debug(f"📄 尝试直接解析 JSON: {json_str[:200]}...")
                try:
                    result = json.loads(json_str)
                    high_level_plan = result.get("plan", [])
                    creation_phase = result.get("phase", "execution_loop")
                except json.JSONDecodeError as e:
                    logger.warning(f"⚠️ 直接 JSON 解析失败: {e}")
        
        # 成功解析
        if high_level_plan:
            logger.info(f"📝 战略计划: {len(high_level_plan)} 步骤, 阶段: {creation_phase}")
            for i, step in enumerate(high_level_plan, 1):
                logger.info(f"   步骤{i} [{step.get('type')}]: {step.get('description')}")
                logger.info(f"           预估: {step.get('estimated_sec', '?')}s, 需确认: {step.get('awaits_user_confirm', False)}")
            
            # 🔥 返回 (phase, plan) 元组
            return (creation_phase, high_level_plan)
        
        # 解析失败，降级为简单计划
        logger.warning(f"⚠️ LLM 规划结果解析失败，降级为简单计划")
        logger.warning(f"⚠️ LLM 原始响应: {response_text[:300]}...")
        simple_plan = await _create_simple_plan(user_input, context)
        return ("foundation", simple_plan)  # 简单计划默认 foundation 阶段
        
    except Exception as e:
        logger.error(f"❌ 战略规划失败: {e}", exc_info=True)
        # 降级为简单计划
        simple_plan = await _create_simple_plan(user_input, context)
        return ("foundation", simple_plan)
