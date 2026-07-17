"""
延续对话检测 — 2026 最佳实践

在 Intent Parser 之前运行的轻量检测器。
判断用户输入是否为上一轮 Agent 输出的延续（如选择方案、追问细节），
而不是一个独立的新任务。

工作原理：
1. 扫描 conversation_history 中最后一条 assistant 消息
2. 检查用户输入是否满足延续模式（短文本 + 选择/追问/确认等关键词）
3. 如果匹配，解析出具体的延续类型和对应的上下文
4. agent_node 据此跳过 Intent Parser，直接注入已解析的上下文
"""

import re
from typing import Optional, List, Dict, Any

from app.core.logging_config import get_logger

logger = get_logger(__name__)


class Continuation:
    """延续对话解析结果"""
    def __init__(
        self,
        ctype: str,
        resolved: str,
        task_type: str,
        summary: str,
        context_needs: Optional[List[str]] = None,
        last_assistant_content: str = "",
    ):
        self.type = ctype          # "choice" | "refinement" | "confirmation"
        self.resolved = resolved   # 已解析的上下文描述
        self.task_type = task_type  # 映射到的 task_type
        self.summary = summary      # 意图摘要
        self.context_needs = context_needs or []
        self.last_assistant_content = last_assistant_content

    def __repr__(self) -> str:
        return f"Continuation(type={self.type}, resolved={self.resolved})"


# ─── 延续模式定义 ───

# 选择模式：用户选择方案/选项
_SELECTION_PATTERNS = [
    re.compile(r'^方案\s*[A-Za-z\d一二三四五六七八九十]'),
    re.compile(r'^[A]\s*方案'),
    re.compile(r'^选\s*方案\s*[A-Za-z\d一二三四五六七八九十]'),
    re.compile(r'^第\s*\d+\s*个'),
    re.compile(r'^选\s*第\s*\d+\s*个'),
    re.compile(r'^\d+\s*[\.、)]'),
]

# ─── 延续检测逻辑 ───

def _find_last_assistant_message(conversation_history: list) -> Optional[str]:
    """从对话历史中找到最后一条 assistant 消息的 content"""
    for msg in reversed(conversation_history):
        if msg.get("role") == "assistant":
            content = msg.get("content", "")
            if content and len(content) > 20:
                return content
    return None


def _has_suggestions(content: str) -> bool:
    """检测 assistant 消息中是否包含方案/推荐/建议"""
    keywords = ["方案", "推荐", "建议", "选项", "选择"]
    return any(kw in content for kw in keywords)


def _match_selection(user_input: str, last_content: str) -> Optional[Continuation]:
    """检测用户是否在从上一轮的推荐中选择"""
    for pattern in _SELECTION_PATTERNS:
        if pattern.search(user_input):
            # 从用户输入中提取选择标识（比如"方案A"→"方案A"）
            match_text = user_input.strip()[:20]

            # 从 last_content 中找到对应的方案内容
            resolved_snippet = _resolve_choice_in_context(match_text, last_content)

            return Continuation(
                ctype="choice",
                resolved=f"用户从推荐中选择: {match_text}",
                task_type="chapter_write",
                summary=f"执行用户选择的方案: {match_text}（基于上一轮的推荐）",
                context_needs=["session_history", "chapter_latest", "recent_summaries"],
                last_assistant_content=last_content,
            )
    return None


def _resolve_choice_in_context(choice_text: str, context: str) -> str:
    """在上下文中寻找选择对应的具体内容"""
    # 在上下文中查找包含选择文本的行
    for line in context.split('\n'):
        if choice_text in line:
            return line.strip()[:200]
    return choice_text


def detect_continuation(
    user_input: str,
    conversation_history: list,
) -> Optional[Continuation]:
    """
    检测用户输入是否为延续对话

    Args:
        user_input: 用户当前输入
        conversation_history: 对话历史

    Returns:
        如果检测到延续，返回 Continuation；否则返回 None
    """
    if not user_input or not conversation_history:
        return None

    user_input = user_input.strip()

    # 只处理短输入（延续性对话通常是短文本）
    if len(user_input) > 50:
        return None

    # 获取上一条 assistant 消息
    last_content = _find_last_assistant_message(conversation_history)
    if not last_content:
        return None

    # 上一条消息本身没有建议时，不触发延续检测
    if not _has_suggestions(last_content):
        return None

    # 选择模式检测
    result = _match_selection(user_input, last_content)
    if result:
        logger.info(f"🔄 检测到延续对话: {result}")
        return result

    return None


def resolve_continuation_input(user_input: str, continuation: Continuation) -> str:
    """解析延续对话的增强输入文本"""
    if not continuation:
        return user_input

    parts = []
    parts.append(f"🎯 任务: {continuation.summary}")
    parts.append("")

    # 注入上一轮推荐的内容摘要，让 LLM 直接知道上下文
    if continuation.last_assistant_content:
        summary = _summarize_context(continuation.last_assistant_content)
        parts.append(f"[上一轮推荐摘要]\n{summary}")
        parts.append("")

    parts.append(f"用户输入: {user_input}")

    return "\n".join(parts)


def _summarize_context(context: str, max_chars: int = 300) -> str:
    """提取上下文的关键信息"""
    lines = context.split('\n')
    meaningful = [l.strip() for l in lines if l.strip() and len(l.strip()) > 10]
    text = '\n'.join(meaningful)
    if len(text) > max_chars:
        return text[:max_chars] + "..."
    return text
