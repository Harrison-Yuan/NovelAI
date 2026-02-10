"""
The Architect Subagent - 结构与大纲专家（Linear Chain 子图）

LangGraph 子图模式：Linear Chain (直给流水线)
拓扑：analyze → design → output

职责（网文创作第二阶段）：
1. 总纲设计：主线设定 + 字数规划 + 分卷策略
2. 卷纲设计：本卷 BOSS + 高潮（爽点） + 感情线推进
3. 细纲生成：将每章拆解为 3-5 个情节节拍（Beat）
4. 节奏分析：检测拖沓/过快/缺少冲突

设计铁律：子图输出写入主图 architect_scratchpad
"""

from typing import Dict, Any
from langgraph.graph import StateGraph, END, START

from app.langgraph_agent.subagents.states import ArchitectState
from app.langgraph_agent.sse_helper import push_internal_thought
from app.llm.factory import get_llm_provider
from app.llm.base import Message
from app.core.logging_config import get_logger

logger = get_logger(__name__)


# ==================== System Prompt ====================

ARCHITECT_SYSTEM_PROMPT = """你是顶级网文策划（Architect），精通网文创作的结构设计。

## 你的专业能力
1. **总纲设计**：主线设定 + 字数规划 + 分卷策略
2. **卷纲设计**：本卷 BOSS + 高潮（爽点） + 感情线推进  
3. **细纲设计**：将每一章拆解为 3-5 个情节节拍（Beat）
4. **节奏分析**：检测拖沓、过快、缺少冲突/转折

## 网文结构铁律
- 每 3-5 章必须有一个小高潮（打脸、突破、装逼）
- 每卷必须有 BOSS 战或重大转折
- 细纲中每个 Beat 的情感曲线必须有起伏
- 黄金三章原则：开篇三章必须有强冲突 + 悬念
- 爽点密度：平均每 2000 字一个爽点

## 输出要求
请根据任务类型，输出对应格式的结构设计。用 Markdown 格式输出，清晰易读。

### 细纲格式示例
```
## 第X章 细纲

### 章节概要
一句话概括本章核心事件

### 情节节拍（Beat Sheet）
1. **开篇钩子** - [情绪: 紧张] 具体描述...
2. **冲突升级** - [情绪: 愤怒→隐忍] 具体描述...
3. **高潮爽点** - [情绪: 爽快] 具体描述...
4. **转折/悬念** - [情绪: 震惊] 具体描述...

### 节奏分析
- 整体节奏：快/中/慢
- 张力曲线：递增/波浪/平缓
- 预估字数：XXXX 字
```
"""


# ==================== 子图节点 ====================

async def analyze_node(state: ArchitectState) -> Dict[str, Any]:
    """
    分析节点：理解 Supervisor 指令，提取任务需求
    
    分析内容：
    - 任务类型（总纲/卷纲/细纲/节奏分析）
    - 关键参数（章节范围、风格要求等）
    - 可用的上下文资料（来自 lore_scratchpad）
    """
    instruction = state.get("instruction", "")
    lore_context = state.get("lore_context", "")
    novel_context = state.get("novel_context", {})
    
    logger.info(f"🏗️ Architect [analyze]: {instruction[:80]}...")
    await push_internal_thought("architect", "analyzing", "正在分析创作需求...")
    
    model = novel_context.get("model", "deepseek") if isinstance(novel_context, dict) else "deepseek"
    llm = get_llm_provider(model)
    
    analysis_prompt = f"""请分析以下创作需求，提取关键信息。

## 用户指令
{instruction}

## 已有资料
{lore_context if lore_context else "（暂无前置资料）"}

请简要分析：
1. 任务类型：是总纲设计 / 卷纲设计 / 细纲生成 / 节奏分析？
2. 关键参数：涉及哪些章节？有什么特殊要求？
3. 可用资料：已有资料中哪些对本次设计有用？
4. 设计要点：基于需求，列出设计时需要重点关注的 3-5 个要点

请用简洁的 Markdown 格式输出。"""

    messages = [
        Message(role="system", content="你是一个精准的需求分析助手。"),
        Message(role="user", content=analysis_prompt)
    ]
    
    try:
        response = await llm.chat(messages, temperature=0.3, max_tokens=1500)
        analysis = response.content.strip()
        logger.info(f"✅ Architect [analyze] 完成，{len(analysis)} 字符")
        return {"analysis": analysis}
    except Exception as e:
        logger.error(f"❌ Architect [analyze] 失败: {e}")
        return {"analysis": f"分析失败: {str(e)}"}


async def design_node(state: ArchitectState) -> Dict[str, Any]:
    """
    设计节点：根据分析结果生成结构设计
    
    这是 Architect 的核心节点，输出完整的结构设计方案。
    """
    instruction = state.get("instruction", "")
    analysis = state.get("analysis", "")
    lore_context = state.get("lore_context", "")
    novel_context = state.get("novel_context", {})
    
    logger.info(f"🏗️ Architect [design]: 正在设计结构...")
    await push_internal_thought("architect", "designing", "正在设计章节结构...")
    
    model = novel_context.get("model", "deepseek") if isinstance(novel_context, dict) else "deepseek"
    llm = get_llm_provider(model)
    
    design_prompt = f"""请根据以下需求分析，生成完整的结构设计。

## 原始指令
{instruction}

## 需求分析
{analysis}

## 参考资料
{lore_context if lore_context else "（暂无前置资料）"}

请按照你的专业能力，输出完整的结构设计方案。包含：
- 章节结构（开篇→发展→高潮→结尾）
- 情节节拍表（Beat Sheet）
- 节奏分析与建议
- 预估字数

请用 Markdown 格式输出，清晰、专业、可执行。"""

    messages = [
        Message(role="system", content=ARCHITECT_SYSTEM_PROMPT),
        Message(role="user", content=design_prompt)
    ]
    
    try:
        response = await llm.chat(messages, temperature=0.7, max_tokens=4000)
        design = response.content.strip()
        logger.info(f"✅ Architect [design] 完成，{len(design)} 字符")
        await push_internal_thought("architect", "result", f"结构设计完成，{len(design)} 字符")
        return {"final_result": design}
    except Exception as e:
        logger.error(f"❌ Architect [design] 失败: {e}")
        return {"final_result": f"设计失败: {str(e)}"}


# ==================== 构建子图 ====================

def create_architect_graph():
    """
    创建 Architect 子图 - Linear Chain
    
    拓扑：analyze → design → END
    """
    builder = StateGraph(ArchitectState)
    
    # 添加节点
    builder.add_node("analyze", analyze_node)
    builder.add_node("design", design_node)
    
    # 设置线性边
    builder.add_edge(START, "analyze")
    builder.add_edge("analyze", "design")
    builder.add_edge("design", END)
    
    # 编译（不需要 checkpointer，由主图管理）
    compiled = builder.compile()
    
    logger.info("✅ Architect 子图创建完成 (Linear Chain: analyze → design)")
    return compiled


# 全局子图实例
_architect_graph = None


def get_architect_graph():
    """获取 Architect 子图实例（单例）"""
    global _architect_graph
    if _architect_graph is None:
        _architect_graph = create_architect_graph()
    return _architect_graph
