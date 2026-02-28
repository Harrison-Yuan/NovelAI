"""
Ghostwriter 子图定义 - 直出模式 + 字数检查

拓扑：draft → check_word_count → [retry_draft] → output

🔥 设计理念：
- 同模型自评效果有限（质量评分不可靠）
- 只做字数检查：如果字数严重不足（<60%），重试1次
- 质量把控交给 human_review（用户审核细纲）和 Polisher（可选润色）
"""

from langgraph.graph import StateGraph, END, START
from app.langgraph_agent.subagents.states import GhostwriterState
from app.langgraph_agent.subagents.ghostwriter.nodes import (
    draft_node, output_node
)
from app.core.logging_config import get_logger

logger = get_logger(__name__)


def should_retry_draft(state: GhostwriterState) -> str:
    """检查字数是否需要重试"""
    import re
    draft = state.get("draft", "")
    target_word_count = state.get("target_word_count", 3000)
    iteration = state.get("iteration", 0)
    max_iterations = 2  # 最多重试1次（总共2轮）
    
    # 统计中文字数
    chinese_chars = re.findall(r'[\u4e00-\u9fff]', draft)
    actual_word_count = len(chinese_chars)
    
    # 如果字数严重不足（<60%）且未达最大迭代次数，重试
    if actual_word_count < target_word_count * 0.6 and iteration < max_iterations:
        logger.warning(f"⚠️ 字数不足 {actual_word_count}/{target_word_count}，重试第 {iteration} 次")
        return "draft"  # 重新生成
    else:
        logger.info(f"✅ 字数检查通过或已达最大重试次数，输出结果")
        return "output"


def create_ghostwriter_graph():
    """创建 Ghostwriter 子图 - 直出模式 + 字数检查"""
    builder = StateGraph(GhostwriterState)

    builder.add_node("draft", draft_node)
    builder.add_node("output", output_node)

    builder.add_edge(START, "draft")
    builder.add_conditional_edges(
        "draft",
        should_retry_draft,
        {
            "draft": "draft",  # 字数不足，重试
            "output": "output"  # 字数OK或已重试，输出
        }
    )
    builder.add_edge("output", END)

    compiled = builder.compile()
    logger.info("✅ Ghostwriter 子图创建完成 (直出+字数检查: draft → check → output)")
    return compiled


_ghostwriter_graph = None


def get_ghostwriter_graph():
    """获取 Ghostwriter 子图实例（单例）"""
    global _ghostwriter_graph
    if _ghostwriter_graph is None:
        _ghostwriter_graph = create_ghostwriter_graph()
    return _ghostwriter_graph
