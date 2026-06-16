"""
用户意图分类器
用于判断用户输入的意图类型，辅助 Checkpoint 读档决策

采用混合策略：
1. 关键字匹配（快速路径）：处理明确的指令
2. LLM 判断（智能路径）：处理模糊的输入，考虑上下文

⚠️ 注意：本文件是关键词匹配的**允许例外**
- 仅用于简单的用户交互指令（"继续"、"取消"、"好的"）
- 这些是明确的、单一的、无歧义的指令
- 不用于任务类型判断（细纲/正文/续写/重写等）
- 详见：backend/docs/AGENT_BEST_PRACTICES.md
"""

import re
from typing import Literal, Optional, Dict, Any

from app.core.logging_config import get_logger
from app.llm.factory import get_llm_provider
from app.langgraph_agent.token_budget import get_supervisor_model
from app.llm.base import Message

logger = get_logger(__name__)

IntentType = Literal[
    "continue",      # 继续执行
    "status",        # 询问进度
    "cancel",        # 取消任务
    "new_task",      # 新任务
    "approve",       # 批准计划
    "reject",        # 拒绝计划
    "modify",        # 修改计划
    "skip",          # 跳过当前步骤
    "unknown"        # 未知意图
]


def classify_user_intent(user_input: str, context: Optional[Dict[str, Any]] = None) -> IntentType:
    """
    分类用户意图（混合策略：关键字 + LLM）
    
    Args:
        user_input: 用户输入文本
        context: 对话上下文（可选）
            - mode: 当前模式 (planning/executing/idle)
            - current_step: 当前步骤索引
            - total_steps: 总步骤数
            - last_assistant_message: 上一轮助手消息
            - plan_summary: 计划摘要
        
    Returns:
        IntentType: 意图类型
    """
    if not user_input:
        return "unknown"
    
    # 转小写并去除空格
    text = user_input.lower().strip()
    
    # ========== 快速路径：关键字匹配（明确指令） ==========
    
    # 1. 继续执行（非常明确的指令）
    continue_patterns = [
        r'^继续$',
        r'^好的?$',
        r'^ok$',
        r'^yes$',
        r'^是的?$',
        r'^开始$',
        r'^执行$',
        r'^go$',
        r'^start$',
    ]
    if any(re.search(pattern, text) for pattern in continue_patterns):
        logger.info(f"🎯 意图分类 [关键字]: continue - {user_input[:30]}")
        return "continue"
    
    # 2. 批准计划（明确的批准词）
    approve_patterns = [
        r'^同意$',
        r'^批准$',
        r'^可以$',
        r'^没问题$',
        r'^就这样$',
        r'^按这个来$',
        r'^approve$',
        r'^agree$',
    ]
    if any(re.search(pattern, text) for pattern in approve_patterns):
        logger.info(f"🎯 意图分类 [关键字]: approve - {user_input[:30]}")
        return "approve"
    
    # 3. 拒绝计划（明确的拒绝词）
    reject_patterns = [
        r'^不行$',
        r'^拒绝$',
        r'^不同意$',
        r'^不要$',
        r'^算了$',
        r'^reject$',
        r'^no$',
    ]
    if any(re.search(pattern, text) for pattern in reject_patterns):
        logger.info(f"🎯 意图分类 [关键字]: reject - {user_input[:30]}")
        return "reject"
    
    # 4. 取消任务（明确的取消词）
    cancel_patterns = [
        r'^取消$',
        r'^停止$',
        r'^中止$',
        r'^暂停$',
        r'^cancel$',
        r'^stop$',
        r'^abort$',
        r'^pause$',
    ]
    if any(re.search(pattern, text) for pattern in cancel_patterns):
        logger.info(f"🎯 意图分类 [关键字]: cancel - {user_input[:30]}")
        return "cancel"
    
    # 5. 询问进度（明确的状态查询）
    status_patterns = [
        r'进度',
        r'到哪了',
        r'完成了吗',
        r'执行.*情况',
        r'状态',
        r'怎么样了',
        r'status',
        r'progress',
    ]
    if any(re.search(pattern, text) for pattern in status_patterns):
        logger.info(f"🎯 意图分类 [关键字]: status - {user_input[:30]}")
        return "status"
    
    # ========== 智能路径：LLM 判断（模糊输入） ==========
    
    # 如果有上下文信息，使用 LLM 进行智能判断
    if context:
        try:
            intent = _classify_with_llm(user_input, context)
            logger.info(f"🎯 意图分类 [LLM]: {intent} - {user_input[:30]}")
            return intent
        except Exception as e:
            logger.warning(f"⚠️ LLM 意图分类失败，回退到规则匹配: {e}")
    
    # ========== 回退路径：宽松的关键字匹配 ==========
    
    # 6. 修改计划
    modify_patterns = [
        r'修改',
        r'调整',
        r'改成',
        r'换成',
        r'改为',
        r'应该',
        r'建议',
        r'modify',
        r'change',
        r'adjust',
    ]
    if any(re.search(pattern, text) for pattern in modify_patterns):
        logger.info(f"🎯 意图分类 [关键字]: modify - {user_input[:30]}")
        return "modify"
    
    # 7. 跳过
    skip_patterns = [
        r'跳过',
        r'略过',
        r'下一个',
        r'下一步',
        r'skip',
        r'next',
    ]
    if any(re.search(pattern, text) for pattern in skip_patterns):
        logger.info(f"🎯 意图分类 [关键字]: skip - {user_input[:30]}")
        return "skip"
    
    # 8. 新任务（包含明确的任务关键词）
    task_keywords = [
        '生成', '创建', '写', '修改', '优化', '润色', '扩写', '续写',
        '帮我', '请', '能不能', '可以',
        'generate', 'create', 'write', 'modify', 'optimize'
    ]
    if any(keyword in text for keyword in task_keywords):
        logger.info(f"🎯 意图分类 [关键字]: new_task - {user_input[:30]}")
        return "new_task"
    
    # 9. 未知意图
    logger.info(f"🎯 意图分类 [关键字]: unknown - {user_input[:30]}")
    return "unknown"


def _classify_with_llm(user_input: str, context: Dict[str, Any]) -> IntentType:
    """
    使用 LLM 进行意图分类（同步版本，用于快速判断）
    
    Args:
        user_input: 用户输入
        context: 对话上下文
        
    Returns:
        IntentType: 意图类型
    """
    mode = context.get('mode', 'unknown')
    current_step = context.get('current_step', 0)
    total_steps = context.get('total_steps', 0)
    last_message = context.get('last_assistant_message', '')
    plan_summary = context.get('plan_summary', '')
    
    # 构建上下文描述
    context_desc = f"当前模式: {mode}"
    if mode == 'executing':
        context_desc += f"\n执行进度: 第 {current_step}/{total_steps} 步"
    if plan_summary:
        context_desc += f"\n计划摘要: {plan_summary[:100]}..."
    if last_message:
        context_desc += f"\n上一轮助手消息: {last_message[:200]}..."
    
    prompt = f"""你是一个意图分类助手。根据对话上下文和用户输入，判断用户的真实意图。

**对话上下文：**
{context_desc}

**用户输入：**
{user_input}

**意图类型定义：**
- approve: 批准/同意当前计划或操作（例如："好"、"可以"、"同意"、"就这样"）
- reject: 拒绝/反对当前计划（例如："不行"、"不同意"、"算了"）
- continue: 继续执行当前任务（例如："继续"、"开始"、"执行"）
- cancel: 取消当前任务（例如："取消"、"停止"、"中止"）
- status: 询问进度或状态（例如："进度如何"、"到哪了"、"完成了吗"）
- modify: 修改计划（例如："改成..."、"调整为..."、"换成..."）
- skip: 跳过当前步骤（例如："跳过"、"下一步"）
- new_task: 提出新的任务（例如："帮我写..."、"生成..."、"创建..."）
- unknown: 无法判断

**判断规则：**
1. 如果用户在看到计划后重复原任务描述，应理解为 approve（批准计划）
2. 如果用户在执行中重复原任务，应理解为 continue（继续执行）
3. 优先考虑上下文，而不是字面意思

请只返回一个意图类型（小写英文），不要有任何解释或标点符号。"""
    
    try:
        # 使用快速模型进行判断（使用 deepseek）
        # 🔥 使用同步方式调用，避免在非 async 函数中使用 await
        import asyncio
        
        async def _async_classify():
            llm = get_llm_provider(get_supervisor_model())  # Supervisor 层统一用 V4 Pro
            messages = [Message(role="user", content=prompt)]
            response = await llm.chat(messages)
            
            # 提取响应内容
            if hasattr(response, 'content'):
                return response.content.strip().lower()
            else:
                return str(response).strip().lower()
        
        # 在事件循环中运行
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                # 如果已经在事件循环中，创建任务
                import concurrent.futures
                with concurrent.futures.ThreadPoolExecutor() as executor:
                    future = executor.submit(asyncio.run, _async_classify())
                    intent = future.result(timeout=5)
            else:
                # 如果没有运行的事件循环，直接运行
                intent = loop.run_until_complete(_async_classify())
        except RuntimeError:
            # 如果没有事件循环，创建新的
            intent = asyncio.run(_async_classify())
        
        # 验证返回的意图类型
        valid_intents = ["approve", "reject", "continue", "cancel", "status", "modify", "skip", "new_task", "unknown"]
        if intent in valid_intents:
            return intent
        else:
            logger.warning(f"⚠️ LLM 返回了无效的意图类型: {intent}")
            return "unknown"
    
    except Exception as e:
        logger.error(f"❌ LLM 意图分类失败: {e}")
        raise


def is_continuation_intent(user_input: str) -> bool:
    """
    判断是否是继续执行的意图（简化版）
    
    Args:
        user_input: 用户输入
        
    Returns:
        bool: 是否是继续意图
    """
    intent = classify_user_intent(user_input)
    return intent in ["continue", "approve"]


def is_interruption_intent(user_input: str) -> bool:
    """
    判断是否是打断执行的意图
    
    Args:
        user_input: 用户输入
        
    Returns:
        bool: 是否是打断意图
    """
    intent = classify_user_intent(user_input)
    return intent in ["cancel", "reject", "new_task"]
