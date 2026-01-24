"""
Intent Router Node - 入口意图路由

职责：
1. 识别用户意图类型 (chat/query/creation)
2. 路由到对应的处理节点

意图类型：
- chat: 纯对话（问候、闲聊、通用问答）→ output (直接输出)
- query: 查询类（查询设定、角色、章节内容）→ sub_lore_keeper
- creation: 创作类（续写、生成、设计大纲）→ planner
"""

from typing import Dict, Any, Literal
from langgraph.runtime import Runtime

from app.langgraph_agent.state import AgentState, update_core, update_runtime
from app.langgraph_agent.context import AgentContext
from app.core.logging_config import get_logger

logger = get_logger(__name__)


# 创作类关键词
CREATION_KEYWORDS = [
    "续写", "生成", "写", "创作", "帮我写", "重写", "改写",
    "设计大纲", "规划", "构思", "大纲", "草稿",
    "第一章", "第二章", "第三章", "第四章", "第五章",
    "第六章", "第七章", "第八章", "第九章", "第十章",
    "新章节", "新角色", "润色", "扩写"
]

# 查询类关键词
QUERY_KEYWORDS = [
    "谁是", "是谁", "什么是", "哪个", "有哪些",
    "查询", "告诉我", "介绍", "描述",
    "这个人物", "这个角色", "这个设定",
    "第几章", "章节内容", "剧情",
    "关系", "背景", "信息"
]

# 对话类关键词
CHAT_KEYWORDS = [
    "你好", "你是谁", "怎么用", "帮助", "help",
    "谢谢", "再见", "你能做什么", "功能"
]


def classify_intent(user_input: str, context: Dict = None) -> Literal["chat", "query", "creation"]:
    """
    分类用户意图
    
    Args:
        user_input: 用户输入文本
        context: 上下文信息
        
    Returns:
        意图类型: "chat" | "query" | "creation"
    """
    text = user_input.lower().strip()
    
    # 1. 检查创作类（优先级最高）
    for kw in CREATION_KEYWORDS:
        if kw in text:
            logger.info(f"🎨 [Intent] 检测到创作意图: {kw}")
            return "creation"
    
    # 2. 检查查询类
    for kw in QUERY_KEYWORDS:
        if kw in text:
            logger.info(f"🔍 [Intent] 检测到查询意图: {kw}")
            return "query"
    
    # 3. 检查对话类
    for kw in CHAT_KEYWORDS:
        if kw in text:
            logger.info(f"💬 [Intent] 检测到对话意图: {kw}")
            return "chat"
    
    # 4. 默认：根据长度和上下文判断
    if len(text) < 20:
        # 短文本倾向于对话
        logger.info(f"💬 [Intent] 短文本，默认对话意图")
        return "chat"
    else:
        # 长文本倾向于创作
        logger.info(f"🎨 [Intent] 长文本，默认创作意图")
        return "creation"


async def intent_router_node(
    state: AgentState,
    runtime: Runtime[AgentContext]
) -> Dict[str, Any]:
    """
    Intent Router Node - 入口意图路由节点
    
    Args:
        state: 当前状态
        runtime: 运行时上下文
        
    Returns:
        更新后的状态，包含 intent 字段
    """
    logger.info("🚦 Intent Router Node: 识别用户意图...")
    
    core = state["core"]
    user_input = core["user_input"]
    novel_context = core.get("novel_context", {})
    
    # 分类意图
    intent = classify_intent(user_input, novel_context)
    
    logger.info(f"🎯 意图识别结果: {intent}")
    
    # 更新状态
    updated_state = update_runtime(state,
        intent=intent
    )
    
    return updated_state


def get_next_node(state: AgentState) -> str:
    """
    根据意图返回下一个节点名称
    
    用于 graph 的条件边
    
    Returns:
        "output" | "sub_lore_keeper" | "planner"
    """
    runtime = state.get("runtime", {})
    intent = runtime.get("intent", "chat")
    
    route_map = {
        "chat": "output",  # 纯对话直接到 output 节点
        "query": "sub_lore_keeper",
        "creation": "planner"
    }
    
    next_node = route_map.get(intent, "output")
    logger.info(f"🔀 路由到: {next_node}")
    
    return next_node

