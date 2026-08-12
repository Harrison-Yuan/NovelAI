"""
上下文裁剪池 — L1工作台 + L2压缩池 + 交接机制

三阶流水线（2026 最佳实践）：

L1 工作台（原始数据窗口）
  保留 system + user + 最近 L1_KEEP_ROUNDS 轮完整工具交互。
  超出窗口的轮次被"滑出" → 进入 L2 压缩队列。

L2 压缩池（轻量 LLM 蒸馏）
  收集从 L1 滑出的工具结果和对话，用 Flash 模型异步蒸馏为 kv 状态。
  结果（compressed_state）随时注入回 L1 的 System Prompt。
  成本：每次压缩 ~200-500 input tokens → 50-100 output tokens。

交接机制（断点存档/重启）
  当 token 用量 > HANDOFF_TOKEN_RATIO 或轮次 > HANDOFF_ROUND_THRESHOLD 时:
    1. 调用 LLM 生成 handoff 协议（任务进度 + 已获取信息 + 下一步）
    2. 清空 messages，注入 handoff 作为 user context
    3. 重置轮次计数，Agent 以"新实例"继续执行
"""

import asyncio
import json
from typing import List, Dict, Any, Optional, Tuple
from app.core.logging_config import get_logger

logger = get_logger(__name__)

# ═══════════════════════════════════════════════════════════
# 配置常量
# ═══════════════════════════════════════════════════════════

L1_KEEP_ROUNDS = 4           # L1 工作台保留最近 N 轮
L1_TOKEN_RATIO = 0.5         # 🔥 仅当消息量达到上下文窗口 50% 时才允许 L1 滑出（防止短对话被过早压缩）
L2_EVICT_BUFFER_MIN = 2      # 累积 N 个被驱逐轮次后触发 L2 压缩
HANDOFF_TOKEN_RATIO = 0.85   # 触发交接的 token 比例
HANDOFF_ROUND_THRESHOLD = 15  # 触发交接的轮次阈值
TOOL_RESULT_MAX_CHARS = 4000  # 单条工具结果截断长度
COMPRESSED_STATE_MAX_CHARS = 800  # L2 压缩状态注入上限


# ═══════════════════════════════════════════════════════════
# 消息角色访问（兼容 dict 和 LLMMessage）
# ═══════════════════════════════════════════════════════════

def _role(msg) -> Optional[str]:
    if isinstance(msg, dict):
        return msg.get("role")
    return getattr(msg, "role", None)


def _content_str(msg) -> str:
    if isinstance(msg, dict):
        c = msg.get("content", "")
        return c if isinstance(c, str) else str(c)
    return str(getattr(msg, "content", ""))


def _tool_calls(msg):
    if isinstance(msg, dict):
        return msg.get("tool_calls")
    return getattr(msg, "tool_calls", None)


def _make_msg(role: str, content: str, tool_call_id: str = None) -> dict:
    """创建兼容 dict 的消息"""
    msg = {"role": role, "content": content}
    if tool_call_id:
        msg["tool_call_id"] = tool_call_id
    return msg


# ═══════════════════════════════════════════════════════════
# Token 估算
# ═══════════════════════════════════════════════════════════

def estimate_tokens(text: str) -> int:
    if not text:
        return 0
    try:
        import tiktoken
        enc = tiktoken.get_encoding("cl100k_base")
        return len(enc.encode(text))
    except Exception:
        cn = sum(1 for c in text if '\u4e00' <= c <= '\u9fff')
        return cn + (len(text) - cn) // 4


def _msg_tokens(msg) -> int:
    t = estimate_tokens(_content_str(msg))
    tcs = _tool_calls(msg)
    if tcs:
        for tc in tcs:
            f = tc.get("function", {}) if isinstance(tc, dict) else getattr(tc, "function", None)
            if f:
                name = f.get("name", "") if isinstance(f, dict) else getattr(f, "name", "")
                args = f.get("arguments", "") if isinstance(f, dict) else getattr(f, "arguments", "")
                t += estimate_tokens(name) + estimate_tokens(args)
    return t


def estimate_messages_tokens(messages: list) -> int:
    return sum(_msg_tokens(m) for m in messages) + len(messages) * 4


def estimate_messages_tokens_hybrid(messages: list, baseline_msg_count: Optional[int] = None) -> int:
    """混合记账：API 权威基线 + 新增部分估算（对齐 Codex history.rs get_total_token_usage）

    核心思想：模型实际看到的上下文 = 最后一次 API 响应的 prompt_tokens（服务端权威值，
    已包含全部历史），无需每轮对全量消息跑 tiktoken 重算。只需估算「自上次 API 响应
    之后新增的消息」。

    Args:
        messages: 当前消息链
        baseline_msg_count: 上次 API 响应时的消息条数（None/越界 → 全量估算兜底）

    Returns:
        当前上下文估算 token 数
    """
    # 无基线（首轮）→ 全量估算
    if not baseline_msg_count or baseline_msg_count <= 0 or baseline_msg_count >= len(messages):
        return estimate_messages_tokens(messages)

    # 权威基线：最后一次 API 响应的 prompt_tokens
    try:
        from app.llm.token_tracker import get_token_tracker, get_current_session
        sid = get_current_session()
        last_prompt = get_token_tracker().get_stats(sid).last_prompt_tokens if sid else 0
    except Exception:
        last_prompt = 0

    # 基线不可用（尚未有任何 API 响应 / 被压缩重置）→ 全量估算
    if last_prompt <= 0:
        return estimate_messages_tokens(messages)

    # 新增部分 = 基线之后的消息（上一轮 LLM 响应后追加的 assistant 声明/tool 结果等）
    delta = estimate_messages_tokens(messages[baseline_msg_count:])
    return last_prompt + delta


def _reset_api_baseline():
    """重置混合记账权威基线（交接/L2 压缩后调用）

    交接与 L2 压缩都会发起额外的 LLM 请求（handoff / 摘要生成），
    这些"小请求"的 prompt_tokens 会覆盖 last_prompt_tokens 权威值——
    若不清零，下一轮混合记账会错误地用压缩请求的 prompt_tokens 当基线。
    """
    try:
        from app.llm.token_tracker import get_token_tracker, get_current_session
        sid = get_current_session()
        if sid:
            get_token_tracker().reset_last_prompt(sid)
    except Exception:
        pass


# ═══════════════════════════════════════════════════════════
# 轮次识别
# ═══════════════════════════════════════════════════════════

def _find_rounds(messages: list) -> List[Tuple[int, int]]:
    """找到所有工具交互轮次: [(start_idx, end_idx), ...]"""
    rounds = []
    i = 0
    while i < len(messages):
        m = messages[i]
        if _role(m) == "assistant" and _tool_calls(m):
            start = i
            i += 1
            while i < len(messages) and _role(messages[i]) == "tool":
                i += 1
            rounds.append((start, i))
        else:
            i += 1
    return rounds


def _round_text(messages: list, start: int, end: int, max_chars: int = 800) -> str:
    """提取一轮交互的文本摘要（用于 L2 压缩）"""
    parts = []
    total = 0
    for i in range(start, end):
        m = messages[i]
        role = _role(m)
        content = _content_str(m)
        if content:
            truncated = content[:300]  # 每条最多取 300 字符
            parts.append(f"[{role}] {truncated}")
            total += len(truncated)
            if total > max_chars:
                parts.append("...(已截断)")
                break
    return "\n".join(parts)


# ═══════════════════════════════════════════════════════════
# L2 压缩池 — 轻量 LLM 蒸馏
# ═══════════════════════════════════════════════════════════

_L2_SUMMARY_PROMPT = """你是上下文压缩器。将以下 Agent 工具调用历史提炼为简洁的 "进度状态"。

输出格式（纯文本，不超过 150 字）：
已完成: <一句话描述做了什么>
已获信息: <关键发现/具体数据，用分号分隔；务必保留搜索结果中的章节号、文件名、角色名等具体锚点>
当前状态: <当前进度或阻塞点>

重要：
- "已获信息" 必须包含具体的锚点信息（如章节号、文件名、搜索关键词等），
  不能只说"已读取章节"而要说"已读取第12章，角色A在调查事件B",
  后续 Agent 需要靠这些信息继续工作。
- 推断语气（如"可能是""看起来"） → 标明 [推断]"""


async def _l2_compress(evicted_rounds: List[Tuple[str, str]]) -> str:
    """L2 压缩：用轻量 LLM 将驱逐轮次蒸馏为进度状态

    Args:
        evicted_rounds: [(round_summary_text, tool_result_summary), ...]

    Returns:
        压缩后的进度状态文本
    """
    try:
        from app.llm.factory import get_llm_provider
        from app.llm.base import Message as LLMMessage

        # 🔥 拼接被驱逐的内容：同时包含对话摘要和工具结果的具体数据
        # 修复：之前 tool_content 完全被丢弃（用 _ 忽略），
        # 导致 L2 压缩只能看到流程描述，丢失了具体的数据锚点。
        evicted_parts = []
        for i, (summary, tool_content) in enumerate(evicted_rounds):
            part = f"轮次{i+1}:\n{summary}"
            if tool_content:
                # 工具结果截断到 300 字，保留核心数据
                truncated_tool = tool_content[:300]
                part += f"\n[工具结果]: {truncated_tool}"
            evicted_parts.append(part)

        evicted_text = "\n---\n".join(evicted_parts)

        llm = get_llm_provider("deepseek-v4-flash")  # Flash 模型，成本最低
        msgs = [
            LLMMessage(role="system", content=_L2_SUMMARY_PROMPT),
            LLMMessage(role="user", content=evicted_text[:2500]),  # 给工具结果留更多空间
        ]

        response = await llm.chat(msgs, max_tokens=200)
        from app.llm.response_cleaner import clean as clean_response
        result = clean_response(response.content) if hasattr(response, 'content') else ""
        if not result:
            result = str(response).strip()
        logger.info(f"🧠 L2 压缩完成: {len(evicted_text)} → {len(result)} 字符")
        return result[:COMPRESSED_STATE_MAX_CHARS]

    except Exception as e:
        logger.warning(f"L2 压缩失败（降级为文本截断）: {e}")
        # 降级：直接拼接驱逐文本的头部（含工具结果数据锚点）
        fallback_parts = []
        for s, tc in evicted_rounds[:3]:
            anchor = s[:60]
            if tc:
                anchor += f" | 数据: {tc[:60]}"
            fallback_parts.append(anchor)
        fallback = "; ".join(fallback_parts)
        return fallback[:COMPRESSED_STATE_MAX_CHARS]


# ═══════════════════════════════════════════════════════════
# 交接机制 — 断点存档/重启
# ═══════════════════════════════════════════════════════════

_HANDOFF_PROMPT = """你是 Agent 交接协议生成器。当前 Agent 即将达到上下文上限，需要将进度移交给新实例。

请生成交接协议：
## 任务目标
<用户最初想完成什么>

## 已完成进度
<已执行了哪些操作，得到了什么结果>

## 关键发现
<重要信息，新实例必须知道>

## 下一步
<接下来应该做什么>

限制 300 字以内。"""


async def _generate_handoff(
    messages: list,
    compressed_state: str,
    user_input: str,
) -> str:
    """生成交接协议"""
    try:
        from app.llm.factory import get_llm_provider
        from app.llm.base import Message as LLMMessage

        # 提取最近 3 轮交互作为上下文
        rounds = _find_rounds(messages)
        recent_text = ""
        if rounds:
            last = rounds[-1]
            recent_text = "\n".join(
                f"[{_role(messages[i])}] {_content_str(messages[i])[:200]}"
                for i in range(max(0, last[0] - 2), last[1])
            )[:1500]

        context = f"用户任务: {user_input[:200]}\n\nL2压缩状态: {compressed_state}\n\n最近交互:\n{recent_text}"

        llm = get_llm_provider("deepseek-v4-flash")
        msgs = [
            LLMMessage(role="system", content=_HANDOFF_PROMPT),
            LLMMessage(role="user", content=context),
        ]

        response = await llm.chat(msgs, max_tokens=400)
        from app.llm.response_cleaner import clean as clean_response
        handoff = clean_response(response.content) if hasattr(response, 'content') else ""
        if not handoff:
            handoff = str(response).strip()
        logger.info(f"📋 交接协议已生成: {len(handoff)} 字符")
        return handoff

    except Exception as e:
        logger.warning(f"交接协议生成失败（降级）: {e}")
        return f"[交接失败] 用户任务: {user_input[:100]}\nL2状态: {compressed_state[:200]}"


# ═══════════════════════════════════════════════════════════
# 运行时状态（模块级，跟随 agent_node 生命周期）
# ═══════════════════════════════════════════════════════════

class CompactorState:
    """压缩器运行时状态"""
    def __init__(self):
        self.compressed_state: str = ""        # L2 压缩池累积状态
        self.eviction_buffer: List[Tuple[str, str]] = []  # 待 L2 压缩的驱逐轮次
        self.total_rounds: int = 0             # 累计轮次
        self.handoff_count: int = 0            # 已执行交接次数
        self.l2_pending: Optional[asyncio.Task] = None  # 后台 L2 压缩任务


_compactor_state: Optional[CompactorState] = None


def reset_compactor_state():
    """重置压缩器状态（新会话开始时调用）"""
    global _compactor_state
    _compactor_state = CompactorState()


def get_compactor_state() -> CompactorState:
    global _compactor_state
    if _compactor_state is None:
        _compactor_state = CompactorState()
    return _compactor_state


# ═══════════════════════════════════════════════════════════
# 主入口 — compact_or_handoff
# ═══════════════════════════════════════════════════════════

async def compact_or_handoff(
    messages: list,
    model: str,
    user_input: str = "",
    context_length: Optional[int] = None,
    baseline_msg_count: Optional[int] = None,
) -> Tuple[list, bool]:
    """上下文预算管理的统一入口

    每轮 LLM 调用前执行一次，按顺序检查:
    1. 是否需要交接（token > 85% 且轮次 > 15）
    2. 是否需要 L1 滑出 + L2 压缩（L1 超过窗口）
    3. 工具结果截断

    Args:
        messages: 当前消息列表
        model: 模型名称
        user_input: 用户原始输入（交接时需要）
        context_length: 手动指定上下文窗口
        baseline_msg_count: 混合记账基线（上次 API 响应时的消息条数；
            传 None 则退化为全量估算）

    Returns:
        (压缩后的 messages, 是否执行了交接)
    """
    state = get_compactor_state()

    if not messages:
        state.total_rounds = 0
        return messages, False

    # 获取上下文窗口 — DeepSeek V4 全系 1M token。
    # 🔥 移除旧版 128K 硬上限：V4 官方配置已达 1M，放宽后充分利用长上下文，
    # 减少不必要的 L2 压缩与交接（交接会清空消息链，打断工具循环连续性）。
    if context_length is None:
        try:
            from app.core.llm_config import llm_config
            context_length = llm_config.get_context_length(model)
        except Exception:
            context_length = 128_000  # fallback（仅配置异常时）

    rounds = _find_rounds(messages)
    state.total_rounds = len(rounds)
    # 🔥 混合记账：权威基线 + 新增估算（每轮 API 调用后由调用方传入基线消息数）
    current_tokens = estimate_messages_tokens_hybrid(messages, baseline_msg_count)
    token_ratio = current_tokens / context_length

    # 🔥 上下文估算结果回写 tracker（供前端展示 "上下文占用"）
    try:
        from app.llm.token_tracker import get_token_tracker, get_current_session
        sid = get_current_session()
        if sid:
            get_token_tracker().set_context_estimated(sid, current_tokens)
    except Exception:
        pass

    # ═══════════════════════════════════════════════
    # 检查交接条件
    # ═══════════════════════════════════════════════
    if token_ratio >= HANDOFF_TOKEN_RATIO and state.total_rounds >= HANDOFF_ROUND_THRESHOLD:
        logger.warning(
            f"📋 触发交接: token_ratio={token_ratio:.1%}, rounds={state.total_rounds}"
        )
        handoff = await _generate_handoff(messages, state.compressed_state, user_input)

        # 收集 system + 第一个 user
        new_messages = []
        for m in messages:
            if _role(m) == "system":
                new_messages.append(m)

        # 注入交接协议作为新的 user 消息
        for m in messages:
            if _role(m) == "user" and len([x for x in new_messages if _role(x) == "user"]) == 0:
                handoff_msg = _make_msg(
                    "user",
                    f"[Agent交接协议 #{state.handoff_count + 1}]\n\n{handoff}\n\n---\n之前的上下文已存档。请基于以上协议继续执行任务。"
                )
                new_messages.append(handoff_msg)
                break

        # 保留 L2 压缩状态
        state.compressed_state = ""
        state.eviction_buffer = []
        state.handoff_count += 1

        new_tokens = estimate_messages_tokens(new_messages)
        logger.info(f"📋 交接完成: {current_tokens} → {new_tokens} tokens")
        # 🔥 交接调用了 LLM（生成 handoff 协议），会污染 last_prompt_tokens 基线
        # （小请求的 prompt_tokens 覆盖权威值）→ 重置基线，下一轮退化为全量估算。
        _reset_api_baseline()
        return new_messages, True

    # ═══════════════════════════════════════════════
    # L1 滑出 + L2 压缩（仅超限触发）
    # ═══════════════════════════════════════════════
    # 🔥 必须同时满足「轮次超窗口」和「消息量达上下文窗口 50%」才滑出，
    # 短对话完全透传，不打断消息链。
    if token_ratio >= L1_TOKEN_RATIO and len(rounds) > L1_KEEP_ROUNDS:
        # 需要滑出最旧的轮次
        remove_count = len(rounds) - L1_KEEP_ROUNDS
        remove_idx = set()

        for ri in range(remove_count):
            start, end = rounds[ri]
            # 收集被驱逐的内容 → L2 缓冲
            summary = _round_text(messages, start, end)
            tool_content = ""
            for j in range(start, end):
                if _role(messages[j]) == "tool":
                    tool_content = _content_str(messages[j])[:500]
                    break
            state.eviction_buffer.append((summary, tool_content))

            for j in range(start, end):
                remove_idx.add(j)

        messages = [m for idx, m in enumerate(messages) if idx not in remove_idx]
        logger.info(
            f"🪟 L1 滑出: 驱逐 {remove_count} 轮, "
            f"保留最近 {L1_KEEP_ROUNDS} 轮, "
            f"L2 缓冲: {len(state.eviction_buffer)} 条"
        )

    # ═══════════════════════════════════════════════
    # L2 压缩触发
    # ═══════════════════════════════════════════════
    if len(state.eviction_buffer) >= L2_EVICT_BUFFER_MIN:
        buffer_snapshot = list(state.eviction_buffer)
        state.eviction_buffer = []

        try:
            new_compressed = await _l2_compress(buffer_snapshot)
            if state.compressed_state:
                # 合并新旧状态
                state.compressed_state = f"{state.compressed_state}; {new_compressed}"[:COMPRESSED_STATE_MAX_CHARS]
            else:
                state.compressed_state = new_compressed
        except Exception as e:
            logger.warning(f"L2 压缩异常: {e}")
            state.eviction_buffer = buffer_snapshot  # 恢复缓冲

        # 🔥 L2 压缩调用了 Flash LLM（小请求），污染权威基线 → 重置，
        # 下一轮混合记账退化为全量估算（防用压缩请求的 prompt_tokens 记账）。
        _reset_api_baseline()

    # ═══════════════════════════════════════════════
    # 注入 L2 压缩状态（对齐 Codex「静态前缀 + 可变内容后置」）
    # ═══════════════════════════════════════════════
    # 🔥 关键设计：L2 状态是动态内容，绝不能写进 system 消息——
    # 否则每次压缩后 system 前缀变化，DeepSeek 前缀缓存（prompt_cache_hit）
    # 全部 miss，每次请求全量计价。改为链尾 upsert 单条 user 消息，
    # 保持 system 字节级稳定（前缀缓存命中，命中输入按折扣计费）。
    if state.compressed_state:
        # 🔥 拉取追踪文件上下文（零 LLM 调用，纯文件读取）
        tracking_ctx = ""
        try:
            from app.langgraph_agent.tracking_state import get_tracker
            from app.services.project.project_context import project_context
            pp = project_context.get_project_path()
            if pp:
                tracker = get_tracker(pp)
                tracking_ctx = tracker.build_context_summary()
                if tracking_ctx and tracking_ctx != "（无追踪数据）":
                    tracking_ctx = f"\n## 📍 项目追踪（文件系统恢复）\n{tracking_ctx[:600]}\n"
        except Exception:
            pass

        l2_block = f"## 📦 进度状态（L2压缩池）\n{state.compressed_state}\n{tracking_ctx}"

        # upsert：已有进度消息 → 原位替换；否则链尾追加（仅保留一条，防多轮堆积）
        marker = "## 📦 进度状态（L2压缩池）"
        replaced = False
        for i, m in enumerate(messages):
            if _role(m) == "user" and marker in _content_str(m):
                if isinstance(m, dict):
                    messages[i]["content"] = l2_block
                else:
                    messages[i] = type(m)(role=m.role, content=l2_block)
                replaced = True
                break
        if not replaced:
            messages.append(_make_msg("user", l2_block))

    return messages, False


# ═══════════════════════════════════════════════════════════
# 工具结果截断
# ═══════════════════════════════════════════════════════════

def truncate_tool_result(text: str, max_chars: int = TOOL_RESULT_MAX_CHARS) -> str:
    """截断工具返回结果，保留头尾"""
    if len(text) <= max_chars:
        return text
    half = max_chars // 2
    return f"{text[:half]}\n... [中间 {len(text) - max_chars} 字符已截断] ...\n{text[-half:]}"
