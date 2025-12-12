"""
Cognee 记忆管理节点

检索和存储长期记忆
"""

import asyncio
from typing import Dict, Any
from datetime import datetime
from app.core.logging_config import get_logger
from app.langgraph_agent.state import AgentState
# 使用 Cognee 的函数式 API
from app.services import cognee_client

logger = get_logger(__name__)


async def retrieve_cognee_memory_node(state: AgentState) -> Dict[str, Any]:
    """
    从 Cognee 检索相关记忆
    
    在 check_context 之后执行
    
    Args:
        state: Agent 状态
        
    Returns:
        更新的状态字段
    """
    logger.info("🧠 开始从 Cognee 检索记忆")
    
    user_id = state.get("user_id")
    work_id = state.get("current_work_id")
    user_input = state.get("user_input")
    thoughts = state.get("thoughts", [])
    
    cognee_context = {
        "preferences": [],
        "relevant_conversations": [],
        "relevant_decisions": []
    }
    
    try:
        cognee_client = CogneeClient()
        
        # 并行检索多种记忆
        preferences_task = cognee_client.search_memory(
            user_id=user_id,
            query="用户偏好",
            memory_type="user_preference",
            top_k=5
        )
        
        conversations_task = None
        decisions_task = None
        
        if work_id:
            conversations_task = cognee_client.search_memory(
                user_id=user_id,
                work_id=work_id,
                query=user_input,
                memory_type="conversation_summary",
                top_k=3
            )
            
            decisions_task = cognee_client.search_memory(
                user_id=user_id,
                work_id=work_id,
                query=user_input,
                memory_type="decision",
                top_k=3
            )
        
        # 等待所有任务完成
        results = await asyncio.gather(
            preferences_task,
            conversations_task if conversations_task else asyncio.sleep(0),
            decisions_task if decisions_task else asyncio.sleep(0),
            return_exceptions=True
        )
        
        # 处理结果
        if not isinstance(results[0], Exception):
            cognee_context["preferences"] = results[0] or []
        
        if conversations_task and not isinstance(results[1], Exception):
            cognee_context["relevant_conversations"] = results[1] or []
        
        if decisions_task and not isinstance(results[2], Exception):
            cognee_context["relevant_decisions"] = results[2] or []
        
        # 记录检索结果
        thoughts.append(
            f"Cognee 检索: {len(cognee_context['preferences'])} 偏好, "
            f"{len(cognee_context['relevant_conversations'])} 对话, "
            f"{len(cognee_context['relevant_decisions'])} 决策"
        )
        
        logger.info(f"✅ Cognee 检索完成")
        
    except Exception as e:
        logger.error(f"Cognee 检索失败: {e}")
        thoughts.append(f"⚠️ Cognee 检索失败: {str(e)}")
    
    return {
        "cognee_context": cognee_context,
        "thoughts": thoughts
    }


async def store_cognee_memory_node(state: AgentState) -> Dict[str, Any]:
    """
    将对话摘要存入 Cognee
    
    在 stream_output 之后执行
    
    Args:
        state: Agent 状态
        
    Returns:
        更新的状态字段
    """
    logger.info("💾 开始存储对话到 Cognee")
    
    user_id = state.get("user_id")
    work_id = state.get("current_work_id")
    thoughts = state.get("thoughts", [])
    
    try:
        # 提取对话摘要
        summary = extract_conversation_summary(state)
        
        # 存入 Cognee（使用函数式 API）
        await cognee_client.add_memory_entry(
            user_id=user_id,
            work_id=work_id,
            text=summary,  # 修正：content → text
            kind="conversation_summary",  # 修正：memory_type → kind
            metadata={
                "timestamp": datetime.now().isoformat(),
                "intent": state.get("intent"),
                "tasks_completed": len(state.get("tasks", [])),
                "tools_used": [task.get("tool_name") for task in state.get("tasks", [])]
            }
        )
        
        thoughts.append("✅ 对话摘要已存入 Cognee")
        logger.info("✅ 对话存储完成")
        
        return {
            "cognee_stored": True,
            "thoughts": thoughts
        }
        
    except Exception as e:
        logger.error(f"Cognee 存储失败: {e}")
        thoughts.append(f"⚠️ Cognee 存储失败: {str(e)}")
        
        return {
            "cognee_stored": False,
            "thoughts": thoughts
        }


def extract_conversation_summary(state: AgentState) -> str:
    """
    提取对话摘要
    
    Args:
        state: Agent 状态
        
    Returns:
        对话摘要文本
    """
    user_input = state.get("user_input", "")
    final_output = state.get("final_output", "")
    intent = state.get("intent", "")
    
    # 提取关键信息
    slots = state.get("slots", {})
    resolved_params = state.get("resolved_params", {})
    
    # 构建摘要
    summary_parts = [
        f"用户询问: {user_input}",
        f"意图: {intent}" if intent else "",
    ]
    
    # 添加涉及的章节和角色
    if "chapter_reference" in slots:
        summary_parts.append(f"涉及章节: {slots['chapter_reference']}")
    
    if "character_name" in slots:
        summary_parts.append(f"涉及角色: {slots['character_name']}")
    
    # 添加回答摘要
    if final_output:
        summary_parts.append(f"回答摘要: {final_output[:200]}...")
    
    return "\n".join(filter(None, summary_parts))
