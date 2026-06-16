"""
Intent Router Node - 入口意图路由（升级版 v2）

架构升级：
- v1: 粗分类（chat/query/creation 三选一）
- v2: 结构化意图解析（NovelIntent，15个 action + scope + confidence）

关键改进：
1. NovelIntent 结构体传入 runtime，Supervisor 有精确信息做决策
2. confidence < 0.7 时主动问用户，不强行猜
3. intent="chat" 的快速路径保持不变（不付 Supervisor 成本）
4. "查询" 简化路由：character_query/plot_query → sub_lore_keeper（跳过 Supervisor）
"""

import json
import re
from dataclasses import dataclass, asdict
from typing import Dict, Any, Literal, Optional
from langgraph.runtime import Runtime

from app.langgraph_agent.state import AgentState, update_core, update_runtime
from app.langgraph_agent.context import AgentContext
from app.core.logging_config import get_logger
from app.llm.factory import get_llm_provider
from app.langgraph_agent.token_budget import get_supervisor_model, get_worker_model
from app.llm.base import Message
from app.langgraph_agent.prompt_builder import create_novel_intent_prompt, create_intent_classifier_prompt
from app.langgraph_agent.sse import push_content
from langsmith import traceable

logger = get_logger(__name__)

# 查询类 action：跳过 Supervisor，直接进 LoreKeeper
_DIRECT_LORE_ACTIONS = {"character_query", "plot_query", "consistency_check"}

# 不需要创作 Worker 的 action：Supervisor 自己回答或输出
_CHAT_ACTIONS = {"chat", "feedback_request", "format_export"}

# 🔥 [改造一] action → scenario 确定性映射表
# 用规则层替代让 LLM "猜" scenario，确保调度链路可靠
_ACTION_TO_SCENARIO: Dict[str, str] = {
    # 创作期
    "continue_writing":    "continuation",   # 续写新章节
    "rewrite_section":     "rewrite",         # 重写已有章节
    "rewrite_chapter":     "rewrite",
    "generate_outline":    "outline",         # 大纲设计
    "style_polish":        "polish",          # 文风润色
    "expand_content":      "expand",          # 细节扩写
    "unblock":             "unblock",         # 卡文破局
    # 查询类
    "character_query":     "knowledge",
    "plot_query":          "knowledge",
    "consistency_check":   "debug",
    # 筹备期
    "worldbuilding":       "worldbuilding",
    "character_design":    "character",
    # 支撑期
    "chat":                "companion",
    "feedback_request":    "companion",
    "marketing":           "marketing",
}


@dataclass
class NovelIntent:
    """结构化用户意图（15 个精细 action + 置信度）"""
    action: str = "other"
    scope: str = "chapter"
    chapter_hint: Optional[int] = None
    needs_context: bool = True
    confidence: float = 1.0
    clarification_question: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _parse_novel_intent(response_text: str) -> Optional[NovelIntent]:
    """解析 LLM 返回的 JSON → NovelIntent"""
    # 提取 JSON 块
    json_match = re.search(r'\{[^{}]+\}', response_text, re.DOTALL)
    if not json_match:
        return None
    try:
        data = json.loads(json_match.group())
        return NovelIntent(
            action=data.get("action", "other"),
            scope=data.get("scope", "chapter"),
            # 🔥 Bug 修复：LLM 返回的 chapter_hint 可能是字符串（如 "204"）而非整数
            # dataclass 不会自动强转，必须在此层就转为 int
            chapter_hint=(
                int(data["chapter_hint"])
                if data.get("chapter_hint") is not None
                else None
            ),
            needs_context=bool(data.get("needs_context", True)),
            confidence=float(data.get("confidence", 0.8)),
            clarification_question=data.get("clarification_question"),
        )
    except (json.JSONDecodeError, TypeError, ValueError) as e:
        logger.warning(f"⚠️ 解析 NovelIntent 失败: {e} | 原文: {response_text[:100]}")
        return None


def _fallback_novel_intent(user_input: str) -> NovelIntent:
    """降级：关键词匹配兜底"""
    text = user_input.lower()
    if any(kw in text for kw in ["你好", "谢谢", "怎么用", "帮助", "再见"]):
        return NovelIntent(action="chat", confidence=0.9)
    if any(kw in text for kw in ["角色", "人物", "主角", "性格"]):
        return NovelIntent(action="character_query", confidence=0.7)
    if any(kw in text for kw in ["续写", "继续写", "接着写", "下一章"]):
        return NovelIntent(action="continue_writing", scope="chapter", confidence=0.75)
    if any(kw in text for kw in ["重写", "改写", "修改", "改一下"]):
        return NovelIntent(action="rewrite_section", confidence=0.65, clarification_question="请问是重写哪个章节或段落？")
    if any(kw in text for kw in ["大纲", "细纲", "梗概"]):
        return NovelIntent(action="generate_outline", confidence=0.8)
    if any(kw in text for kw in ["润色", "文笔", "语言", "优化"]):
        return NovelIntent(action="style_polish", confidence=0.8)
    # 默认：中等置信度进入创作流
    return NovelIntent(action="continue_writing", confidence=0.5, clarification_question="请问您希望我做什么？续写、重写、还是其他？")


async def parse_novel_intent(
    user_input: str,
    novel_context: Optional[Dict[str, Any]] = None,
) -> NovelIntent:
    """
    结构化意图解析（v2 核心函数）

    Args:
        user_input: 用户输入
        novel_context: 小说上下文（current_chapter, novel_genre 等）

    Returns:
        NovelIntent 对象
    """
    logger.info(f"🧠 [v2] 解析用户意图: '{user_input[:60]}'")

    llm = get_llm_provider(get_supervisor_model())  # Supervisor 层统一用 V4 Pro
    messages = create_novel_intent_prompt(user_input, novel_context)

    try:
        response = await llm.chat(messages)
        response_text = response.content.strip() if hasattr(response, "content") else str(response).strip()
        intent = _parse_novel_intent(response_text)

        if intent is None:
            logger.warning("⚠️ JSON 解析失败，降级到关键词匹配")
            intent = _fallback_novel_intent(user_input)

        logger.info(
            f"✅ 意图解析: action={intent.action}, scope={intent.scope}, "
            f"confidence={intent.confidence:.2f}, "
            f"chapter={intent.chapter_hint}"
        )
        return intent

    except Exception as e:
        logger.error(f"❌ 意图解析 LLM 调用失败: {e}")
        return _fallback_novel_intent(user_input)


def _novel_intent_to_legacy_intent(
    intent: NovelIntent,
) -> Literal["chat", "query", "creation"]:
    """将 NovelIntent 映射到旧版三分类（用于路由条件边，不影响路由逻辑）"""
    if intent.action in _CHAT_ACTIONS:
        return "chat"
    if intent.action in _DIRECT_LORE_ACTIONS:
        return "query"
    return "creation"


@traceable(name="intent_router", run_type="chain", metadata={"component": "supervisor"})
async def intent_router_node(
    state: AgentState,
    runtime: Runtime[AgentContext],
) -> Dict[str, Any]:
    """
    Intent Router Node v2 - 结构化意图解析入口

    流程：
    1. 解析 NovelIntent（15 action + confidence）
    2. confidence < 0.7 → 直接向用户澄清，不进入创作流程
    3. chat/feedback → legacy intent = "chat" → output 节点（零成本路径）
    4. character_query/plot_query → legacy intent = "query" → LoreKeeper
    5. 其他创作类 → legacy intent = "creation" → Supervisor（携带 NovelIntent）

    同时加载滑动窗口上下文（与 v1 一致）。
    """
    logger.info("🚦 Intent Router v2: 解析用户意图...")

    core = state["core"]
    user_input = core["user_input"]
    novel_context = core.get("novel_context", {})
    session_id = core.get("session_id", "")

    # ---- 检测 awiting_resume（已有任务在执行，快速分类即可）----
    awaiting_resume = core.get("awaiting_resume", False)
    in_burst_mode = core.get("in_burst_mode", False)

    if awaiting_resume:
        logger.info("🔄 检测到正在执行的任务，快速分类...")
        legacy_intent = await _fast_classify(user_input, novel_context)

        if legacy_intent == "chat":
            logger.info("⏸️ Chat 中断：挂起当前任务")
            s = update_core(state, suspended_for_chat=True, new_user_input=user_input)
            return update_runtime(s, intent="chat")
        elif legacy_intent == "creation":
            return update_runtime(state, intent="resume")
        else:
            if in_burst_mode:
                return update_runtime(state, intent="query")
            return update_runtime(state, intent="resume")

    # ---- 加载滑动窗口上下文 ----
    context_data = {}
    if session_id:
        try:
            from app.langgraph_agent.sliding_window import get_sliding_window_manager
            import time
            manager = get_sliding_window_manager()
            context_messages = await manager.get_context_messages(session_id)
            summary = None
            recent_messages = []
            for msg in context_messages:
                if msg.get("role") == "summary":
                    summary = msg.get("content", "")
                else:
                    recent_messages.append(msg)
            context_data = {
                "compressed_summary": summary,
                "recent_messages": recent_messages,
                "loaded_at": time.time(),
                "message_count": len(recent_messages),
            }
            logger.info(f"📚 滑动窗口上下文: 摘要={bool(summary)}, 消息={len(recent_messages)}条")
        except Exception as e:
            logger.warning(f"⚠️ 滑动窗口加载失败: {e}")

    # ---- v2 核心：结构化意图解析 ----
    novel_intent = await parse_novel_intent(user_input, novel_context)

    # ---- 低置信度：主动澄清，不强行进入创作流程 ----
    if novel_intent.confidence < 0.7 and novel_intent.clarification_question:
        logger.info(f"❓ 置信度 {novel_intent.confidence:.2f} < 0.7，向用户澄清")
        clarification = novel_intent.clarification_question
        # 通过 SSE 推送澄清问题
        try:
            from app.langgraph_agent.sse import get_sse_service
            sse = get_sse_service()
            if sse:
                await sse.push_text_delta(clarification)
        except Exception:
            pass

        # 回退到 chat 路径（等待用户回复）
        updated = update_runtime(state, intent="chat", novel_intent=novel_intent.to_dict())
        return update_core(updated, context_data=context_data)

    # ---- 正常路由 ----
    legacy_intent = _novel_intent_to_legacy_intent(novel_intent)
    logger.info(f"🎯 意图路由: {novel_intent.action} → legacy={legacy_intent}")

    # 🔥 [改造一] 提取结构化 chapter_meta + scenario，写入 runtime state
    # 以 chapter_hint（LLM 已解析的整数章节号）为基础，构建 chapter_meta 供下游全程使用
    chapter_meta = None
    if novel_intent.chapter_hint:
        try:
            chapter_num = int(novel_intent.chapter_hint)
            chapter_meta = {
                "chapter_id": f"chapter_{chapter_num:05d}",
                "chapter_order": chapter_num,
            }
            logger.info(f"📖 [IntentParser] chapter_meta = {chapter_meta}")
        except (TypeError, ValueError) as e:
            logger.warning(f"⚠️ chapter_hint 转换失败: {novel_intent.chapter_hint!r} → {e}")
    elif not novel_intent.chapter_hint:
        # 降级：从用户输入用规则正则提取（LLM 未给出 chapter_hint 时兜底）
        chapter_match = re.search(
            r'第\s*(\d+)\s*章|(?<![\d])(\d{1,4})\s*章|chapter[_\s]*(\d+)',
            user_input, re.IGNORECASE
        )
        if chapter_match:
            num = int(next(g for g in chapter_match.groups() if g is not None))
            chapter_meta = {"chapter_id": f"chapter_{num:05d}", "chapter_order": num}
            logger.info(f"📖 [IntentParser 降级正则] chapter_meta = {chapter_meta}")

    # 将 action 映射到 scenario（确定性规则层）
    scenario = _ACTION_TO_SCENARIO.get(novel_intent.action)
    if not scenario:
        # 无法映射 → 根据 legacy_intent 给默认值
        scenario = {"creation": "continuation", "query": "knowledge", "chat": "companion"}.get(legacy_intent, "companion")
    logger.info(f"🗺️ [IntentParser] scenario = {scenario}（action={novel_intent.action}）")

    updated = update_runtime(
        state,
        intent=legacy_intent,
        novel_intent=novel_intent.to_dict(),
        chapter_meta=chapter_meta,       # 🔥 统一传播 chapter_meta
        scenario=scenario,               # 🔥 确定性 scenario
    )
    updated = update_core(updated, context_data=context_data)
    return updated


async def _fast_classify(
    user_input: str,
    novel_context: Optional[Dict[str, Any]] = None,
) -> Literal["chat", "query", "creation"]:
    """awaiting_resume 时的快速三分类（V4 Flash 足够，仅区分 chat/query/creation）"""
    llm = get_llm_provider(get_worker_model())
    messages = create_intent_classifier_prompt(user_input)
    try:
        response = await llm.chat(messages)
        text = response.content.strip().lower() if hasattr(response, "content") else str(response).strip().lower()
        if "chat" in text:
            return "chat"
        if "query" in text:
            return "query"
        return "creation"
    except Exception:
        return "creation"


def get_next_node(state: AgentState) -> str:
    """
    根据 intent 路由到下一节点

    legacy intent → 节点：
    - chat    → output（直接输出，零成本）
    - query   → sub_lore_keeper（简单查询跳过 Supervisor）
    - creation → supervisor（复杂创作，携带 novel_intent）
    - resume  → （由 graph 处理恢复逻辑）
    """
    runtime = state.get("runtime", {})
    intent = runtime.get("intent", "chat")

    route_map = {
        "chat": "output",
        "query": "sub_lore_keeper",
        "creation": "supervisor",
    }

    next_node = route_map.get(intent, "output")
    logger.info(f"🔀 路由到: {next_node}（intent={intent}）")
    return next_node


# ---- 向后兼容别名 ----
async def classify_intent_with_llm(
    user_input: str,
    context: Optional[Dict[str, Any]] = None,
) -> Literal["chat", "query", "creation"]:
    """v1 兼容函数（供外部调用 fallback 使用）"""
    intent = await parse_novel_intent(user_input, context)
    return _novel_intent_to_legacy_intent(intent)
