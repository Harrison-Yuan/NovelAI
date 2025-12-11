"""
槽位填充节点

从用户输入中提取参数槽位
"""

from typing import Dict, Any
from app.core.logging_config import get_logger
from app.langgraph_agent.state import AgentState

logger = get_logger(__name__)


async def fill_slots_node(state: AgentState) -> Dict[str, Any]:
    """
    槽位填充节点
    
    参考 Cursor: 工具原子化，只负责提取参数，不负责解析
    
    从用户输入中提取以下槽位:
    - chapter_reference: 章节引用（如"第一章"、"最新章节"）
    - character_name: 人物名称
    - query_type: 查询类型（摘要、人物、关系、事件）
    
    Args:
        state: Agent 状态
        
    Returns:
        更新的状态字段
    """
    logger.info("🔍 开始槽位填充")
    
    user_input = state.get("user_input", "")
    thoughts = state.get("thoughts", [])
    
    # TODO: 使用 LLM 提取槽位
    # 现在先用简单的规则提取
    
    slots = {}
    missing_slots = []
    
    # 简单的章节引用提取
    import re
    
    # 提取章节引用
    chapter_match = re.search(r'(第[一二三四五六七八九十\d]+章|最新章节|上一章|下一章)', user_input)
    if chapter_match:
        slots["chapter_reference"] = chapter_match.group(1)
        thoughts.append(f"提取章节引用: {chapter_match.group(1)}")
    
    # 提取查询类型
    if any(keyword in user_input for keyword in ["讲了什么", "内容", "摘要", "大概"]):
        slots["query_type"] = "摘要"
        thoughts.append("查询类型: 摘要")
    elif any(keyword in user_input for keyword in ["人物", "角色", "谁"]):
        slots["query_type"] = "人物"
        thoughts.append("查询类型: 人物")
    elif any(keyword in user_input for keyword in ["关系", "认识"]):
        slots["query_type"] = "关系"
        thoughts.append("查询类型: 关系")
    elif any(keyword in user_input for keyword in ["事件", "发生", "情节"]):
        slots["query_type"] = "事件"
        thoughts.append("查询类型: 事件")
    
    logger.info(f"✅ 提取槽位: {slots}")
    
    return {
        "slots": slots,
        "missing_slots": missing_slots,
        "thoughts": thoughts
    }
