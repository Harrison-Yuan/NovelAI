"""
Architect 子图节点 - Linear Chain

增强版节点：
- analyze_node: 需求分析 + 任务类型识别 + 从 lore_context 提取角色
- design_node: 模板化 Beat Sheet 输出 + 角色设定注入
"""

from typing import Dict, Any

from app.langgraph_agent.subagents.states import ArchitectState
from app.langgraph_agent.subagents.architect.prompts import ANALYSIS_PROMPT, ARCHITECT_SYSTEM_PROMPT
from app.langgraph_agent.sse import push_content, push_metadata, push_log
from app.langgraph_agent.token_budget import (
    architect_analyze_max_tokens,
    architect_design_max_tokens,
    get_worker_model,
)
from app.llm.factory import get_llm_provider
from app.llm.base import Message
from app.core.logging_config import get_logger

logger = get_logger(__name__)


def _extract_role_context(lore_context: str) -> str:
    """从 lore_context 中提取角色信息，注入到设计 prompt 中"""
    if not lore_context or len(lore_context) < 20:
        return ""

    # 截取合理长度避免 prompt 过长
    truncated = lore_context[:3000] if len(lore_context) > 3000 else lore_context
    return f"""
## 参考角色/设定资料
以下是从知识库中获取的相关资料，请在设计时确保与之一致：

{truncated}
"""


async def analyze_node(state: ArchitectState) -> Dict[str, Any]:
    """
    分析节点：理解 Supervisor 指令，提取任务需求

    增强：
    1. 从 lore_context 提取关键角色/设定
    2. 识别任务类型（总纲/卷纲/细纲/节奏分析）
    3. 输出结构化的分析结果供 design_node 使用
    """
    instruction = state.get("instruction", "")
    lore_context = state.get("lore_context", "")
    novel_context = state.get("novel_context", {})

    logger.info(f"🏗️ Architect [analyze]: {instruction[:80]}...")
    await push_log("正在分析创作需求，识别任务类型...", log_type="thought", internal_agent="Architect")

    llm = get_llm_provider(get_worker_model())  # Worker 层统一用 V4 Flash

    # 构建分析 prompt，注入 lore_context
    lore_summary = lore_context[:2000] if lore_context else "（暂无前置资料）"
    analysis_prompt = ANALYSIS_PROMPT.format(
        instruction=instruction,
        lore_context=lore_summary
    )

    messages = [
        Message(role="system", content="你是一个精准的创作需求分析助手。请用 Markdown 格式输出分析结果。"),
        Message(role="user", content=analysis_prompt)
    ]

    try:
        response = await llm.chat(messages, temperature=0.3, max_tokens=architect_analyze_max_tokens())
        analysis = response.content.strip()
        logger.info(f"✅ Architect [analyze] 完成，{len(analysis)} 字符")
        await push_log(f"需求分析完成", log_type="thought", internal_agent="Architect")
        return {"analysis": analysis}
    except Exception as e:
        logger.error(f"❌ Architect [analyze] 失败: {e}")
        return {"analysis": f"分析失败（{str(e)[:100]}），将使用默认模板设计。"}


async def design_node(state: ArchitectState) -> Dict[str, Any]:
    """
    设计节点：根据分析结果生成结构设计

    增强：
    1. 根据 analysis 中的任务类型使用对应 prompt 模板
    2. 在 ARCHITECT_SYSTEM_PROMPT 中注入角色设定
    3. 细纲输出包含 Beat 编号、情绪标记、预估字数、冲突类型
    4. 网文专属：检查爽点密度
    """
    from app.langgraph_agent.sse import push_content, push_metadata, push_log
    
    instruction = state.get("instruction", "")
    analysis = state.get("analysis", "")
    lore_context = state.get("lore_context", "")
    novel_context = state.get("novel_context", {})

    logger.info(f"🏗️ Architect [design]: 正在设计结构...")
    await push_log("正在设计章节结构和情节节拍...", log_type="thought", internal_agent="Architect")

    llm = get_llm_provider(get_worker_model())  # Worker 层统一用 V4 Flash

    # 注入角色上下文到 system prompt
    role_context = _extract_role_context(lore_context)
    system_prompt = ARCHITECT_SYSTEM_PROMPT.format(role_context=role_context)

    design_prompt = f"""请根据以下需求分析，生成完整的结构设计。

## 原始指令
{instruction}

## 需求分析结果
{analysis}

请按照你的专业能力和输出格式要求，生成结构设计方案。
要点：
- 每个 Beat 必须标注情绪标记和预估字数
- 确保整体结构有起伏（不要平铺直叙）
- 如果涉及多章，每章之间要有衔接说明
- 检查爽点密度（平均 2000 字一个爽点）"""

    messages = [
        Message(role="system", content=system_prompt),
        Message(role="user", content=design_prompt)
    ]

    try:
        response = await llm.chat(messages, temperature=0.7, max_tokens=architect_design_max_tokens())
        design = response.content.strip()
        logger.info(f"✅ Architect [design] 完成，{len(design)} 字符")
        
        # 🔥 流式推送设计结果
        await push_content(f"\n\n🏗️ **结构设计完成**\n\n")
        await push_content(f"{design}\n\n")
        
        await push_log(f"结构设计完成，{len(design)} 字符", log_type="thought", internal_agent="Architect")
        return {"final_result": design}
    except Exception as e:
        logger.error(f"❌ Architect [design] 失败: {e}")
        return {"final_result": f"设计失败: {str(e)}"}
