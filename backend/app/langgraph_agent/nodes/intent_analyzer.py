"""
意图分析节点
分析用户输入的意图，决定下一步行动
"""

from typing import Dict, Any
from app.langgraph_agent.state import AgentState
from app.llm.factory import get_llm_provider
from app.llm.base import Message
from app.core.logging_config import get_logger

logger = get_logger(__name__)


async def analyze_intent_node(state: AgentState) -> Dict[str, Any]:
    """
    分析用户意图节点
    
    识别用户请求的类型：
    - 直接对话/咨询
    - 编辑操作
    - 内容生成
    - 内容分析
    - 复杂任务（需要多步骤）
    
    Args:
        state: 当前状态
        
    Returns:
        更新后的状态
    """
    logger.info("🔍 开始分析用户意图...")
    
    user_input = state.get("user_input", "")
    context = state.get("context", {})
    
    try:
        # 获取 LLM（从上下文中获取模型选择，如果没有则使用默认模型）
        model = context.get('model')  # None 会使用默认模型
        llm = get_llm_provider(model)
        
        # 构建意图分析提示词
        system_prompt = """你是一个智能意图分析助手。分析用户的请求并识别其意图类型。

可能的意图类型：
1. chat - 简单对话/咨询，不需要工具
2. outline - 查询大纲相关（"大纲"、"总纲"、"章节规划"、"列出大纲"、"查看大纲"）
3. search - 查询/搜索章节内容（"xxx章节的内容是什么"、"找到xxx章节"、"搜索章节xxx"）
4. create - 创建新的卷或章节（"创建卷"、"新建章节"、"添加卷"）
5. edit - 编辑现有文本（修改、删除、替换）
6. generate - 生成内容（生成对话、生成描写、续写等）
7. analyze - 分析内容（一致性、节奏等）
8. complex - 复杂任务，需要多个步骤

**重要规则**：
- 如果用户提到"大纲"、"总纲"、"章节规划"、"大纲内容" → 必须是 outline
- 如果用户询问章节内容（"xxx章节的内容是什么"、"xxx章节写了什么"） → 必须是 search
- 如果用户说"创建卷"、"新建卷"、"添加卷"、"创建章节" → 必须是 create
- 如果用户说"生成内容"、"续写"、"写一段" → 才是 generate

请分析用户输入并返回：
- intent: 意图类型
- confidence: 置信度 (0-1)
- reasoning: 判断理由

只返回 JSON 格式，例如：
{"intent": "create", "confidence": 0.95, "reasoning": "用户想要创建一个新卷"}
"""
        
        user_prompt = f"""用户输入: {user_input}

当前上下文:
- 作品ID: {context.get('work_id', '无')}
- 当前章节: {context.get('current_chapter', '无')}
- 选中文本: {context.get('selected_text', '无')[:100] if context.get('selected_text') else '无'}

请分析意图:"""
        
        messages = [
            Message(role="system", content=system_prompt),
            Message(role="user", content=user_prompt)
        ]
        
        # 使用流式调用
        import json
        thinking_chunks = []
        async for chunk in llm.stream_chat(messages, temperature=0.3, max_tokens=200):
            thinking_chunks.append(chunk)
        
        # 解析完整响应
        full_response = "".join(thinking_chunks)
        
        try:
            result = json.loads(full_response.strip())
            intent = result.get("intent", "chat")
            confidence = result.get("confidence", 0.5)
            reasoning = result.get("reasoning", "")
        except json.JSONDecodeError:
            # 如果 JSON 解析失败，使用默认值
            logger.warning("Failed to parse intent analysis response, using defaults")
            intent = "chat"
            confidence = 0.5
            reasoning = "默认为对话模式"
        
        logger.info(f"✅ 意图分析完成: {intent} (confidence: {confidence})")
        
        return {
            "intent": intent,
            "intent_confidence": confidence,
            "llm_response": reasoning,
            "output_chunks": thinking_chunks,  # 用于 SSE 推送思考过程
            "thinking": f"分析用户意图: {reasoning}"
        }
        
    except Exception as e:
        logger.error(f"❌ 意图分析失败: {e}")
        return {
            "intent": "chat",
            "intent_confidence": 0.3,
            "error": f"意图分析失败: {str(e)}"
        }

