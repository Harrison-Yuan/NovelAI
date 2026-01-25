"""
用户意图分类器

用于判断用户在计划审批阶段的意图：
- approve: 批准计划
- modify: 修改计划
- reject: 拒绝计划

增强功能：
- 基于上下文的意图识别
- 支持多轮对话
- 自动识别审批状态
"""

from typing import Tuple, Optional, List, Dict, Any
from app.core.logging_config import get_logger

logger = get_logger(__name__)

# 批准关键词
APPROVAL_KEYWORDS = [
    "同意", "批准", "确认", "开始", "执行", "可以", "好的", "ok", "OK",
    "没问题", "就这样", "开始吧", "go", "继续", "行", "好"
]

# 拒绝关键词
REJECTION_KEYWORDS = [
    "拒绝", "不行", "不要", "取消", "重来", "算了", "不满意", "不好",
    "不对", "不是"
]

# 修改指示词
MODIFICATION_INDICATORS = [
    "但是", "不过", "修改", "调整", "改成", "换成", "增加", "删除",
    "第一步", "第二步", "第三步", "第四步", "第五步", "第六步", "第七步", "第八步",
    "步骤", "改为", "替换", "更换", "添加", "去掉", "移除"
]


def classify_user_intent(
    user_input: str,
    context: Optional[Dict[str, Any]] = None
) -> Tuple[str, Optional[str]]:
    """
    快速分类用户意图（基于关键词和上下文）
    
    Args:
        user_input: 用户输入的文本
        context: 上下文信息，包含：
            - mode: 当前模式 (awaiting_approval, planning, execution 等)
            - plan: 当前计划
            - last_action: 上一次操作
    
    Returns:
        (intent_type, modification_request)
        - ("approve", None) - 直接批准
        - ("modify", "修改内容") - 需要修改
        - ("reject", None) - 拒绝
        - ("unclear", None) - 需要 LLM 进一步理解
    """
    text = user_input.lower().strip()
    
    logger.info(f"🔍 [Intent] 分类用户意图: {user_input[:50]}...")
    
    # 🔥 优先检查上下文状态
    if context:
        mode = context.get("mode")
        
        # 如果在等待批准状态，优先识别批准相关意图
        if mode == "awaiting_approval":
            logger.info(f"📋 [Intent] 当前模式: {mode}，优先识别批准意图")
            
            # 检查批准关键词（在审批状态下，阈值更低）
            has_approval = any(kw in text for kw in APPROVAL_KEYWORDS)
            has_rejection = any(kw in text for kw in REJECTION_KEYWORDS)
            has_modification = any(ind in text for ind in MODIFICATION_INDICATORS)
            
            # 在审批状态下的决策逻辑
            if has_rejection:
                logger.info("❌ [Intent] 检测到拒绝意图（审批状态）")
                return ("reject", None)
            
            if has_modification:
                logger.info("✏️ [Intent] 检测到修改意图（审批状态）")
                return ("modify", user_input)
            
            if has_approval:
                logger.info("✅ [Intent] 检测到批准意图（审批状态）")
                return ("approve", None)
            
            # 在审批状态下，如果输入很短且没有明确关键词，可能是简单确认
            if len(text) <= 5 and not has_rejection:
                # 短输入如 "好"、"行"、"嗯" 等，在审批状态下视为批准
                logger.info("✅ [Intent] 短输入在审批状态下视为批准")
                return ("approve", None)
    
    # 1. 检查是否包含修改指示词
    has_modification = any(ind in text for ind in MODIFICATION_INDICATORS)
    
    # 2. 检查批准关键词
    has_approval = any(kw in text for kw in APPROVAL_KEYWORDS)
    
    # 3. 检查拒绝关键词
    has_rejection = any(kw in text for kw in REJECTION_KEYWORDS)
    
    # 4. 决策逻辑（非审批状态）
    if has_rejection:
        logger.info("❌ [Intent] 检测到拒绝意图")
        return ("reject", None)
    
    if has_modification:
        logger.info("✏️ [Intent] 检测到修改意图")
        return ("modify", user_input)
    
    if has_approval:
        logger.info("✅ [Intent] 检测到批准意图")
        return ("approve", None)
    
    # 5. 无法确定
    logger.info("❓ [Intent] 无法确定意图，需要 LLM 辅助")
    return ("unclear", None)


async def llm_understand_intent(
    user_input: str,
    current_plan: List[Dict],
    llm_client
) -> Tuple[str, Optional[List[Dict]], str]:
    """
    使用 LLM 理解复杂的用户意图
    
    Args:
        user_input: 用户输入
        current_plan: 当前计划
        llm_client: LLM 客户端
    
    Returns:
        (intent, modified_plan, response)
        - intent: "approve" | "modify" | "reject" | "question"
        - modified_plan: 修改后的计划（如果是modify）
        - response: 给用户的回复
    """
    logger.info(f"🤖 [Intent LLM] 使用 LLM 理解意图")
    
    # 格式化当前计划
    plan_text = "\n".join([
        f"{i+1}. {step['description']} (类型: {step['type']})"
        for i, step in enumerate(current_plan)
    ])
    
    prompt = f"""你是一个计划审批助手。用户正在审批以下执行计划：

当前计划：
{plan_text}

用户输入：
"{user_input}"

请判断用户的意图并返回 JSON 格式的回复：

如果用户同意计划：
```json
{{
    "intent": "approve",
    "response": "收到，开始执行计划"
}}
```

如果用户要修改计划：
```json
{{
    "intent": "modify",
    "modified_plan": [
        {{"step_id": "1", "description": "...", "type": "...", "objective": "..."}},
        ...
    ],
    "response": "已根据您的要求修改计划，请查看"
}}
```

如果用户拒绝计划：
```json
{{
    "intent": "reject",
    "response": "已取消计划"
}}
```

如果用户在提问：
```json
{{
    "intent": "question",
    "response": "（回答用户的问题）"
}}
```

请只返回 JSON，不要有其他内容。
"""
    
    try:
        from app.llm.base import Message
        
        # 使用 chat 方法而不是 ainvoke
        messages = [Message(role="user", content=prompt)]
        response = await llm_client.chat(messages)
        result = parse_llm_response(response.content)
        
        logger.info(f"🤖 [Intent LLM] 意图: {result['intent']}")
        return (
            result["intent"],
            result.get("modified_plan"),
            result.get("response", "")
        )
    except Exception as e:
        logger.error(f"❌ [Intent LLM] 解析失败: {e}")
        # 默认当作批准
        return ("approve", None, "收到，开始执行计划")


def parse_llm_response(content: str) -> Dict:
    """解析 LLM 返回的 JSON"""
    import json
    import re
    
    # 提取 JSON 部分
    json_match = re.search(r'```json\s*(.*?)\s*```', content, re.DOTALL)
    if json_match:
        json_str = json_match.group(1)
    else:
        # 尝试直接解析
        json_str = content.strip()
    
    return json.loads(json_str)
