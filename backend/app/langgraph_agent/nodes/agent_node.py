"""单核 Agent 节点 - 工具使用循环 (Tool-Use Loop)

对标 Cursor/Claude Code: 单 LLM + 工具调用循环
- 无 intent_router，无 Supervisor，无 Worker 子图
- LLM 自主决定何时调用什么工具
- System Prompt 中已注入项目上下文，无需预填充
"""
import json
import time
import asyncio
from typing import Dict, Any, Optional, List

from app.llm.factory import get_llm_provider
from app.llm.base import Message
from app.langgraph_agent.state import AgentState, update_core, update_runtime
from app.langgraph_agent.token_budget import get_supervisor_model, get_worker_model
from app.tools.registry import get_tool_registry
from app.tools.atomic.ask_user_tool import set_ask_user_callback
from app.langgraph_agent.sse import push_content
from app.langgraph_agent.message_compactor import compact_or_handoff, truncate_tool_result, reset_compactor_state, get_compactor_state
from app.core.logging_config import get_logger

logger = get_logger(__name__)

# 最大工具调用轮次
MAX_TOOL_ROUNDS = 20

# 🔥 System Prompt 由 Prompt Registry 统一管理
# 模板位置: prompt_registry/prompts/agent/agent_system.yaml
# 内容: 角色定义 + 工具描述 + 路径规则 + Writing Rules（自动注入）
# 动态上下文（章节/记忆/剧情阶段）通过 _build_dynamic_context 注入 user turn
# 实现前缀缓存与集中管理的平衡


def _build_dynamic_context(state: AgentState, context_needs: Optional[list[str]] = None) -> str:
    """构建动态上下文（每次请求变化的部分，放在 user turn 中）

    包含：章节信息 / 当前上下文 / 会话记忆 / 长期记忆 / 叙事追踪
    与 static system prompt 分离，确保 DeepSeek 前缀缓存命中

    通过 Prompt Registry 的 build_context_sections 构建，
    确保上下文段可注册、可插拔、且有 ContextPolicy 控制。

    🔥 Intent-Aware: 当 Intent Parser 提供了 context_needs 时，
    只加载需要的上下文段，避免不必要的 token 消耗。无 filter 时全量加载。

    Args:
        state: AgentState
        context_needs: Intent Parser 输出的上下文需求标签，
            只加载匹配的 section。None 表示全量加载。

    Returns:
        拼接后的上下文文本
    """
    from app.prompt_registry import build_context_sections

    # context_needs → section_id 映射
    NEED_TO_SECTION = {
        "chapter_latest": "chapter_context",
        "character_state": "character_state",
        "plot_phase": "plot_phase",
        "recent_summaries": "recent_summaries",
        "outline_context": "outline_context",
        "session_history": "session_memory",
        "memory_context": "long_term_memory",
    }

    if context_needs:
        # Intent 驱动：只加载命中的上下文段
        optional = list(set(
            NEED_TO_SECTION[n] for n in context_needs
            if n in NEED_TO_SECTION
        ))
    else:
        # 无 Intent 时全量加载（向后兼容）
        optional = [
            "chapter_context",
            "character_state",
            "plot_phase",
            "recent_summaries",
            "outline_context",
            "current_context",
            "session_memory",
            "long_term_memory",
        ]

    context_text, _section_map, _dropped = build_context_sections(
        state=state,
        optional_sections=optional,
    )
    return context_text if context_text else ""


def _build_system_prompt(state: AgentState) -> str:
    """构建 System Prompt — 通过 Prompt Registry 渲染

    使用 PromptRegistry.render("agent.system", state) 生成完整 system prompt。
    Registry 负责：
    1. 从 templates/prompts/agent/agent_system.yaml 加载模板
    2. 自动注入 WritingRuleEngine 激活的规则
    3. 按 ContextPolicy 注入上下文段

    🔥 缓存策略：agent_system.yaml 不含动态上下文段，
    因此 rendered.content 在相同条件下可命中 DeepSeek 前缀缓存。
    """
    from app.prompt_registry import get_prompt_registry

    try:
        registry = get_prompt_registry()
        result = registry.render("agent.system", state)
        if result.warnings:
            logger.debug(f"System Prompt 渲染警告: {result.warnings}")
        return result.content
    except KeyError as e:
        logger.warning(f"PromptAsset 未注册，使用回退 prompt: {e}")
        return _fallback_system_prompt(state)
    except Exception as e:
        logger.error(f"System Prompt 渲染失败: {e}")
        return _fallback_system_prompt(state)


def _fallback_system_prompt(state: AgentState) -> str:
    """回退 System Prompt（当 Registry 不可用时）

    保持与原有 _STATIC_SYSTEM_PROMPT 相同的内容，
    确保升级过程中不中断服务。
    """
    static = (
        "你是一个写网文的 AI 助手。核心原则：每轮工具循环=一次API调用，用最少轮次完成任务。\n\n"
        "[思考] 调用工具前想三件事(控制在80字内): 当前任务/调哪个工具为什么/还需几轮。\n\n"
        "[预算] 共 20 轮。简单查询 1-3 轮,创作 8-15 轮,复杂 15-20 轮。"
        "剩余≤3轮时停止收集,直接输出。20轮内完不成的,最后回复须包含:已完成内容+还需用户做什么。\n\n"
        "[工具]\n"
        "- read_file(path, offset, limit): 读文件。L1 JSON 自动解析为摘要\n"
        "- write_file(path, content): 全量覆盖写入\n"
        "- edit_file(path, old_string, new_string): 精准替换(old_string必须唯一匹配)\n"
        "- glob(pattern, path): 按模式查找文件。文件名用5位零填充: `chapter_00195*`\n"
        "- grep(pattern, glob_pattern): 文本搜索\n"
        "- search(query): 语义搜索角色/事件/世界观\n"
        "- extract_chapter_l1(chapter_order): 提取章节 L1 摘要\n"
        "- deslop_chapter(chapter_order): 检测章节AI写作痕迹\n"
        "- reverse_import(chapter_range): 逆向导入已有章节\n"
        "- scan_market(...): 扫榜分析市场趋势\n"
        "- write_short_story(...): 触发短篇写作流程\n"
        "- analyze_structure(chapter_range): 跨章节聚合分析\n"
        "- ask_user(question, content, options): 向用户确认\n\n"
        "[数据优先级] L1 > L2 > 原文。创作/续写才读原文,且只读尾部。\n\n"
        "[输出约束] 禁止在回复中使用任何表情符号、emoji、颜文字。仅使用纯文本表达。\n\n"
        "[最短路径] 核心指标是轮次数,不是工具调用数。\n\n"
        "[推荐流程]\n"
        "新书: read_file(writing-workflow.md) → Phase1→5\n"
        "续写: read_file(tracking/context.md)+角色状态 → 正文 → deslop_chapter → edit修复\n"
        "大修: read原文 → deslop_chapter → edit逐个修复 → 再自审\n"
        "写完后必须: deslop_chapter自检 + write_file+extract_chapter_l1同一轮"
    )

    # 注入 Writing Rules
    try:
        from app.langgraph_agent.writing_rule_engine import get_writing_rule_engine
        from app.novel_services.chapter_utils import get_total_chapters
        from app.services.project.project_context import project_context

        core = state.get("core", {})
        novel_context = core.get("novel_context", {}) or {}
        phase = core.get("current_phase", "execution_loop")
        genre = novel_context.get("novel_genre", "")
        tension = core.get("tension_level", 0)
        chapter_num = 0
        pp = project_context.get_project_path()
        if pp:
            chapter_num = get_total_chapters(pp) + 1

        engine = get_writing_rule_engine()
        rules_text = engine.get_active_rules(
            phase=phase, chapter_num=chapter_num,
            genre=genre, tension_level=tension,
        )
        if rules_text:
            return static + "\n\n# 网文写作规则\n\n" + rules_text
    except Exception:
        pass

    return static


def _select_model_by_intent(task_type: str) -> str:
    """根据 Intent Parser 的 task_type 选择模型

    🔥 2026 最佳实践：由结构化意图驱动模型选择，
    取代旧的 keyword 匹配逻辑。task_type 来自 Intent Parser 输出。

    Pro 模型（质量优先）：涉及创作的 task_type
    Flash 模型（速度优先）：查询/分析类
    """
    creative_types = {
        "chapter_write", "chapter_rewrite", "chapter_edit",
        "chapter_continue", "short_story", "reverse_import",
    }
    if task_type in creative_types:
        return get_supervisor_model()
    return get_worker_model()


def _select_model(instruction: str, intent: Optional[Dict[str, Any]] = None) -> str:
    """选择模型：Intent Parser 优先，keyword 降级

    Args:
        instruction: 用户输入（降级时使用）
        intent: Intent Parser 输出的结构化意图（优先使用）

    Returns:
        模型名称
    """
    if intent and intent.get("task_type"):
        return _select_model_by_intent(intent["task_type"])
    # 降级：无 Intent 时用 keyword 匹配（向后兼容）
    creative_keywords = ["续写", "重写", "写", "润色", "生成", "创作", "修改", "改", "扩写"]
    if any(kw in instruction for kw in creative_keywords):
        return get_supervisor_model()
    return get_worker_model()


def _tools_to_openai_schema() -> list:
    """将已注册的原子工具转为 OpenAI function calling schema（惰性初始化）"""
    registry = get_tool_registry()
    atomic_names = {"glob", "grep", "read_file", "write_file", "edit_file", "search", "extract_chapter_l1", "ask_user", "deslop_chapter", "reverse_import", "scan_market", "write_short_story", "analyze_structure"}
    schemas = []
    for name in atomic_names:
        tool = registry.get(name)
        if tool:
            schemas.append(tool.to_schema())
    return schemas


# 🔥 Prompt Caching: 工具 Schema 预计算（静态，每次请求完全相同）
# stream_chat_with_tools 的 tools 参数也会被 DeepSeek 前缀缓存
_TOOL_SCHEMAS: list = []

def _get_tool_schemas() -> list:
    """获取工具 Schema（首次调用时初始化，后续复用静态缓存）"""
    global _TOOL_SCHEMAS
    if _TOOL_SCHEMAS:
        return _TOOL_SCHEMAS
    _TOOL_SCHEMAS = _tools_to_openai_schema()
    if _TOOL_SCHEMAS:
        logger.info(f"🔧 工具 Schema 已初始化: {len(_TOOL_SCHEMAS)} 个工具")
    return _TOOL_SCHEMAS


async def _execute_tool(tool_name: str, arguments: dict) -> str:
    """执行工具并返回格式化结果"""
    registry = get_tool_registry()
    tool = registry.get(tool_name)
    if not tool:
        return f"错误: 工具 '{tool_name}' 不存在"

    try:
        result = await tool.execute(**arguments)

        # 🔥 2026 最佳实践：类型化错误码 → 精准错误消息
        if not result.success:
            from app.tools.base import ErrorCode
            code_hint = {
                "NOT_FOUND": "（资源不存在）",
                "INVALID_INPUT": "（参数无效）",
                "PERMISSION_DENIED": "（无权限）",
                "CONFLICT": "（状态冲突）",
                "TIMEOUT": "（超时）",
                "PROJECT_CLOSED": "（未打开项目）",
            }
            hint = code_hint.get(result.error_code.value, "")
            return f"错误: {result.error}{hint}"

        lines = [result.message or ""]

        # 🔥 2026 最佳实践：数据分级标签
        grade_tag = {
            "fresh": "",
            "cached": " [缓存]",
            "estimated": " [估算]",
            "stale": " [⚠️ 过时]",
            "empty": " [空]",
        }.get(result.grade.value, "")

        if grade_tag and not lines[0].endswith(grade_tag):
            lines[0] = lines[0] + grade_tag

        data = result.data or {}

        # 🔥 结构化 matches（grep/glob 等返回的详细匹配结果）
        # 校验：有 output_schema 的工具 data 结构一定正确
        if isinstance(data, dict):
            matches = data.get("matches")
            if matches and isinstance(matches, list) and len(matches) > 0:
                lines.append("")
                for i, m in enumerate(matches[:20]):
                    if isinstance(m, dict):
                        parts = []
                        if m.get("file"):
                            parts.append(m["file"])
                        if m.get("line"):
                            parts.append(f"L{m['line']}")
                        header = ":".join(parts) if parts else f"#{i+1}"
                        lines.append(f"  {header}: {m.get('content', '')}")
                    else:
                        lines.append(f"  [{i+1}] {m}")

            # 🔥 结构化 results（search 工具返回的结果列表）
            search_results = data.get("results")
            if search_results and isinstance(search_results, list) and len(search_results) > 0:
                _apply_result_grading(search_results)
                lines.append("")
                for i, r in enumerate(search_results[:10]):
                    if isinstance(r, dict):
                        title = r.get("title", r.get("text", ""))
                        score = r.get("score", "")
                        grade_tag_local = f" {r.get('grade_label', '')}" if r.get('grade_label') else ""
                        lines.append(f"  [{i+1}] {title} (相关度: {score}){grade_tag_local}")
                    else:
                        lines.append(f"  [{i+1}] {r}")

            content = data.get("content", "")
            if content and isinstance(content, str) and content.strip():
                clen = len(content)
                if clen > 3000:
                    head = content[:1500]
                    tail = content[-1500:]
                    lines.append(f"{head}\n\n... [中间省略 {clen - 3000} 字符] ...\n\n{tail}")
                else:
                    lines.append(truncate_tool_result(content))

        return "\n".join(lines)
    except Exception as e:
        return f"工具执行异常: {e}"


# ═══════════════════════════════════════════════════════════
# 工具日志格式化（用户可读的工具调用和结果展示）
# ═══════════════════════════════════════════════════════════

def _format_tool_display(tool_name: str, args: dict) -> str:
    """将工具调用格式化为用户可读的展示文本"""
    displays = {
        "read_file": lambda a: f"📖 读文件: {a.get('file_path', '?')}",
        "write_file": lambda a: f"✏️ 写文件: {a.get('file_path', '?')} ({len(a.get('content', ''))} 字符)",
        "glob": lambda a: f"🔍 查找文件: {a.get('pattern', '?')}",
        "grep": lambda a: f"🔎 搜索文本: \"{_trunc(a.get('pattern', ''), 40)}\"",
        "search": lambda a: f"🧠 语义搜索: \"{_trunc(a.get('query', ''), 50)}\"",
        "ask_user": lambda a: f"💬 请求确认: {_trunc(a.get('question', ''), 40)}",
    }
    fn = displays.get(tool_name)
    return fn(args) if fn else f"🔧 {tool_name}"


def _format_result_summary(result_text: str) -> str:
    """从工具结果中提取一行摘要"""
    if not result_text or result_text.startswith("错误"):
        return ""
    for line in result_text.split("\n"):
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            return _trunc(stripped, 100)
    return ""


def _trunc(s: str, n: int) -> str:
    return s[:n-1] + "…" if len(s) > n else s


def _apply_result_grading(results: list) -> None:
    """对搜索结果按时间距离标注使用建议（三段分级）"""
    try:
        from app.services.project.project_context import project_context
        from app.novel_services.chapter_utils import get_total_chapters
        from app.services.search.search_result_grader import grade_search_results
        
        project_path = project_context.get_project_path()
        if not project_path:
            return
        current = get_total_chapters(project_path)
        if current <= 0:
            return
        grade_search_results(results, current)
    except Exception:
        pass


def _is_substantive(text: str) -> bool:
    """🔥 判断 assistant 消息是否有实质性内容，过滤中间态过渡性噪声

    工具循环中的 intermediate assistant 消息常包含：
    - 过渡性文本："让我先看看..."、"好的，我来查一下"、"根据你的要求..."
    - 无信息量的短句："好的"、"明白了"、"等一下"

    这些文本对后续对话历史无价值，反而污染上下文窗口，应过滤掉。

    Args:
        text: assistant 消息的文本内容

    Returns:
        True 表示有实质内容，应保留；False 表示过渡性噪声，应丢弃
    """
    t = text.strip()
    if not t or len(t) < 8:
        # 极短文本（< 8 字）无实质信息
        return False

    # 过渡性关键词匹配（短文本 + 特定句式 = 过渡性文本）
    transitional_starters = [
        "让我", "我先", "好的", "我来",
        "让我看看", "让我分析", "让我查",
        "我来看", "我来查", "我理解",
        "正在", "开始", "首先",
        "根据你的", "根据您", "按照你",
        "明白了", "知道了", "等一下",
    ]
    if len(t) < 50 and any(t.startswith(p) for p in transitional_starters):
        return False

    # 纯过渡性短句（快速结束语）
    quick_endings = ["好的", "明白", "收到", "OK", "ok", "好~", "好的~"]
    if t in quick_endings or t.rstrip("～~。.!！") in quick_endings:
        return False

    return True


def _build_task_anchor(user_input: str, intent: Optional[Dict[str, Any]] = None) -> str:
    """🔥 构建任务锚点消息

    在工具循环中周期性注入，防止 LLM 注意力漂移丢失原始任务。
    对标 Cursor 的 task state re-injection 和 Claude Code 的 context refresh。
    每条锚点 ~30 tokens，成本极低。

    使用原始用户输入而非 Intent summary，因为 1:1 对话历史已提供完整上下文。
    统一使用"可参考"措辞，因为工具结果中的信息对当前任务可能有价值。
    """
    return (
        "🎯 当前任务（专注于此，可参考工具结果中的已有信息）：\n"
        f"  {user_input[:300]}"
    )


async def _self_review(llm, final_output: str, user_input: str) -> None:
    """🔥 多视角审查：规则覆盖4个维度（对标 oh-story 审查系统）

    维度1: AI痕迹检测 (规则，免费)
    维度2: 逻辑一致度 (LLM，100 tokens)
    维度3: 结构完整性 (规则，免费)  ← P8新增
    维度4: 节奏检测 (规则，免费)    ← P8新增
    """
    if len(final_output) < 200:
        return

    issues_found = []
    try:
        # ─── 维度1: AI痕迹检测 (已有) ───
        from app.tools.knowledge.deslop_tool import _scan_ai_patterns
        scan = _scan_ai_patterns(final_output)
        if scan["total_issues"] > 0:
            high = scan["severity_counts"]["high"]
            if high > 0:
                issues_found.append(f"AI痕迹: {scan['summary']}")

        # ─── 维度3: 结构完整性 (规则, 免费) ───
        body = final_output.strip()
        # 去掉标题行
        if body.startswith('#'):
            nl = body.find('\n\n')
            if nl > 0:
                body = body[nl+2:]

        # 3a. 检查开头有钩子（非天气/风景/日常开头）
        first_100 = body[:100].strip()
        boring_openings = ["天", "阳光", "风", "雨", "清晨", "傍晚", "街", "房", "窗", "在"]
        has_boring_open = any(first_100.startswith(w) for w in boring_openings)
        if has_boring_open and "一" not in first_100[:3]:  # "一声枪响" = 不是无聊开头
            pass  # 仅记录，不阻断

        # 3b. 检查章尾不是总结式结尾
        last_100 = body[-150:].strip()
        summary_endings = ["终于明白", "终于理解", "一切尽在", "人生就是", "注定", "命运",
                          "这一夜", "这一刻", "从今以后", "他不知道", "更大的风暴"]
        for pattern in summary_endings:
            if pattern in last_100:
                issues_found.append(f"结构: 章尾疑似总结体「{pattern}...」")
                break

        # 3c. 检查对话密度
        total_lines = body.count('\n') + 1
        dialog_lines = sum(1 for line in body.split('\n') if line.strip().startswith(('"', '"', '「', '「')))
        dialog_ratio = (dialog_lines / max(total_lines, 1)) * 100
        if dialog_ratio < 30 and total_lines > 20:
            pass  # 仅记录
        if dialog_ratio > 75 and total_lines > 20:
            issues_found.append(f"结构: 对话密度 {dialog_ratio:.0f}%（>75%可能碎片化）")

        # ─── 维度4: 节奏检测 (规则, 免费) ───
        # 4a. 连续长句检测
        sentences = [s.strip() for s in body.replace('！', '。').replace('？', '。').split('。') if s.strip()]
        long_seq = 0
        max_long_seq = 0
        for s in sentences:
            if len(s) > 25:
                long_seq += 1
                max_long_seq = max(max_long_seq, long_seq)
            else:
                long_seq = 0
        if max_long_seq > 5:
            issues_found.append(f"节奏: 连续 {max_long_seq} 句长句(>25字)，建议插入短句/对话换气")

        # 4b. 连续无对话段落
        lines = body.split('\n')
        no_dialog_seq = 0
        max_no_dialog = 0
        for line in lines:
            stripped = line.strip()
            if stripped and not stripped.startswith(('"', '"', '「', '「')) and '说' not in stripped and '问' not in stripped:
                no_dialog_seq += 1
                max_no_dialog = max(max_no_dialog, no_dialog_seq)
            else:
                no_dialog_seq = 0
        if max_no_dialog > 8:
            issues_found.append(f"节奏: 连续 {max_no_dialog} 行无对话/动作")

        # ─── 汇总规则结果 ───
        if issues_found:
            await push_content(
                f"🔍 结构/节奏审查: {'; '.join(issues_found[:3])}"
            )

        # ─── 维度2: LLM 兜底 (核心一致度) ───
        review_prompt = (
            "用1句话评估这段内容的逻辑一致性(角色行为/时间线/因果链):\n"
            f"{final_output[:1000]}"
        )
        try:
            response = await llm.chat(
                messages=[{"role": "user", "content": review_prompt}],
                max_tokens=100,
            )
            result = (response.content if hasattr(response, 'content') else str(response)).strip()
            if result and "无问题" not in result and "一致" not in result:
                await push_content(f"🔍 逻辑审查: {result}")
        except Exception:
            pass
    except Exception:
        pass


# ═══════════════════════════════════════════════════════════
# conversation_history 构建 — PauseSignal + 正常完成共用
# ═══════════════════════════════════════════════════════════

def _normalize_message(msg) -> dict:
    """将消息统一转为可序列化的 dict"""
    if isinstance(msg, dict):
        return msg
    if hasattr(msg, 'model_dump'):
        d = msg.model_dump(exclude_none=True)
        if hasattr(msg, 'tool_calls') and msg.tool_calls:
            d['tool_calls'] = msg.tool_calls
        return d
    return {"role": getattr(msg, 'role', 'user'), "content": getattr(msg, 'content', '')}


def _build_conversation_history(
    conversation_history: list,
    user_input: str,
    this_turn_messages: list,
) -> list:
    """构建对话历史：追加用户输入 + 本轮原始 assistant/tool 消息

    不压缩 1:1，透传原始消息链（对标 Cursor/Claude Code 实践），
    LLM 通过 role 语义自然理解对话上下文。
    仅 L2 压缩在超 token 预算时做摘要化处理。
    """
    new_history = list(conversation_history)
    new_history.append({"role": "user", "content": user_input})
    for msg in this_turn_messages:
        new_history.append(_normalize_message(msg))
    return new_history


async def agent_node(state: AgentState, runtime,
                     initial_messages: Optional[List] = None) -> dict:
    """单核 Agent 节点 - 工具使用循环

    流程: System Prompt → LLM 决策(text/tool_call) → 工具执行 → 循环 → 完成
    当 ask_user 工具被调用时，返回 PauseSignal（由 Runtime 处理暂停/恢复）。
    不再依赖 LangGraph interrupt()。

    Args:
        state: Agent 状态
        runtime: Runtime 实例（暂未使用）
        initial_messages: 中断恢复时的初始消息列表。
                          PauseSignal 从中断点保存的完整消息，
                          恢复时由 Runtime 传入，跳过 build_messages_for_deepseek。
    """
    from app.llm.base import Message as LLMMessage
    from app.langgraph_agent.runtime import PauseSignal

    core = state["core"]
    user_input = core.get("user_input", "")
    session_id = core.get("session_id", "")

    # 🔥 日志：确认恢复路径
    is_recovery = initial_messages is not None
    if is_recovery:
        logger.info(f"🔄 agent_node 恢复模式: {len(initial_messages)} 条消息, input='{user_input[:50]}'")
    else:
        logger.info(f"🆕 agent_node 正常模式: input='{user_input[:50]}'")

    conversation_history = core.get("conversation_history", [])

    # 0. 🔥 延续性检测：判断用户输入是否为上一轮输出的延续（如选择方案）
    # 2026 最佳实践：在 Intent Parser 之前，先判断是否是延续性对话，
    # 避免将"方案A"这种选择解析为独立的新任务。
    from app.langgraph_agent.nodes.continuation import (
        detect_continuation,
        resolve_continuation_input,
    )
    continuation = detect_continuation(user_input, conversation_history)
    if continuation:
        # 延续对话：跳过 Intent Parser，直接从历史上下文中解析意图
        logger.info(f"🔄 延续对话: {continuation.type} → {continuation.resolved}")
        core["intent"] = {
            "task_type": continuation.task_type,
            "target_chapter": None,
            "complexity": "simple",
            "tone": "",
            "context_needs": continuation.context_needs or [],
            "summary": continuation.summary,
            "warnings": [],
            "confidence": 0.9,
        }
        # 使用解析后的输入（已注入历史上下文）
        enriched_user_input = resolve_continuation_input(user_input, continuation)
    else:
        # 1. 🔥 Intent Parser（轻量启发式，零 LLM 调用）
        # 只用于模型选择 + 上下文段加载，主 LLM 自己理解对话
        from app.langgraph_agent.intent_parser import parse_intent
        intent = parse_intent(user_input, state)
        core["intent"] = {
            "task_type": intent.task_type,
            "target_chapter": intent.target_chapter,
            "complexity": intent.complexity,
            "tone": intent.tone,
            "context_needs": intent.context_needs,
            "summary": intent.summary,
            "warnings": intent.warnings,
            "confidence": intent.confidence,
        }
        if intent.warnings:
            for w in intent.warnings:
                await push_content(f"\n*⚠️ {w}*\n")
        logger.info(f"🧠 Intent: {intent.task_type} | {intent.complexity} | needs={intent.context_needs}")
        enriched_user_input = user_input

    # 2. 根据意图选择模型
    model = _select_model(user_input, intent=core["intent"])
    logger.info(f"🤖 Agent 模型: {model} (task_type={core['intent']['task_type']})")
    llm = get_llm_provider(model)

    # 3. 构建消息
    static_system = _build_system_prompt(state)
    # Intent-aware: 只加载 context_needs 需要的上下文段
    dynamic_context = _build_dynamic_context(state, core["intent"].get("context_needs"))

    # 🔥 消息构建：支持两种模式
    #   1. 正常模式：通过 build_messages_for_deepseek 构建（含 system/context/history）
    #   2. 恢复模式：用 PauseSignal 保存的完整消息列表 + 追加新用户输入
    if initial_messages:
        # 恢复模式：使用中断前的完整消息列表
        messages = list(initial_messages)
        # 追加用户对 ask_user 的回复（自然延续对话流，不需要任务锚定）
        messages.append(LLMMessage(role="user", content=user_input))
        logger.info(f"🔄 恢复模式: 从 {len(initial_messages)} 条消息恢复，追加新输入")
        # 恢复模式不需要 conversation_history（已包含在 initial_messages 中）
    else:
        # 正常模式：使用 build_messages_for_deepseek
        from app.llm.prompt_cache_utils import build_messages_for_deepseek

        # 🔥 多轮对话：传入上一轮对话历史（2026最佳实践：checkpoint 恢复上下文）
        messages = build_messages_for_deepseek(
            static_system=static_system,
            dynamic_user_context=dynamic_context,
            user_input=enriched_user_input,
            history=conversation_history,
        )

    # 🔥 使用预计算的静态工具 Schema（与 static system 一样进缓存）
    tool_schemas = _get_tool_schemas()

    # 4. 工具使用循环
    final_output = ""
    tool_calls_made = 0
    _wrote_chapter = False  # 🔥 自审反思：标记是否写入过章节
    
    # 🔥 工具调用日志（用于注入摘要到 conversation_history，不展示给用户）
    tool_calls_log: List[Dict[str, Any]] = []
    
    # 🔥 2026 最佳实践：周期性任务锚点，防止工具循环中的注意力漂移
    # 问题：经过 5+ 轮工具调用后，LLM 对原始任务的注意力被工具结果完全淹没
    # 方案：每 TASK_ANCHOR_INTERVAL 轮注入一条任务锚点消息，重新锚定原始意图
    # 对标：Cursor 的 task state re-injection，Claude Code 的 context refresh
    TASK_ANCHOR_INTERVAL = 4  # 每 4 轮工具调用后重新锚定原始任务

    # 🔥 重置压缩器状态（新会话从零开始）
    reset_compactor_state()

    # 🔥 记录本轮消息起始位置，用于提取原始 assistant/tool 消息
    msg_count_before = len(messages)

    for round_num in range(MAX_TOOL_ROUNDS):
        logger.info(f"🔄 Tool loop round {round_num + 1}/{MAX_TOOL_ROUNDS}, messages={len(messages)}")
        # 🔥 轮次警告：剩余 ≤3 轮时提醒 LLM 规划产出
        remaining = MAX_TOOL_ROUNDS - round_num
        if remaining <= 3:
            await push_content(f"\n*⏳ 剩余 {remaining} 轮工具调用。请停止收集信息，直接产出结果。*\n")

        # 🔥 上下文预算管理：L1 滑出 + L2 压缩 + 交接检查
        messages, was_handoff = await compact_or_handoff(messages, model, user_input)
        if was_handoff:
            await push_content(f"\n*🔄 交接完成：Agent 上下文已重置*\n")
            # 交接后重新锚定任务（携带意图上下文）
            messages.append(LLMMessage(role="user", content=_build_task_anchor(
                user_input, core.get("intent"),
            )))

        # 🔥 周期性任务锚点：每 N 轮工具调用后重新注入（携带意图上下文）
        if tool_calls_made > 0 and tool_calls_made % TASK_ANCHOR_INTERVAL == 0:
            messages.append(LLMMessage(role="user", content=_build_task_anchor(
                user_input, core.get("intent"),
            )))
            logger.info(f"🎯 任务锚点注入: 第 {tool_calls_made} 轮工具调用后")

        # 本轮累积的回答文本（中间回答用 push_log 入时间线，最终回答用 push_content）
        round_content = ""
        # 🔥 推理文本缓冲区：按合理粒度推送，避免逐字分块导致前端格式错乱
        reasoning_buffer = ""

        try:
            logger.info(f"🤖 Calling LLM round {round_num + 1}...")
            stream = llm.stream_chat_with_tools(
                messages=messages,
                tools=tool_schemas,
                max_tokens=4000,
            )

            async for chunk in stream:
                if chunk.startswith("#reasoning"):
                    reasoning_text = chunk[10:]
                    reasoning_buffer += reasoning_text
                    # 缓冲区超过阈值时 flush 推送（保证流式实时性，同时避免碎片化）
                    if len(reasoning_buffer) > 20 or '\n' in reasoning_text:
                        await push_content(f"\n*[思考]{reasoning_buffer}*\n", is_streaming=True)
                        reasoning_buffer = ""
                elif chunk.startswith("#content"):
                    # content 开始 → flush 剩余推理文本
                    if reasoning_buffer:
                        await push_content(f"\n*[思考]{reasoning_buffer}*\n", is_streaming=True)
                        reasoning_buffer = ""
                    round_content += chunk[8:]

            response = llm._stream_result
        except Exception as e:
            logger.error(f"LLM 调用失败: {e}")
            await push_content(f"\n❌ 处理失败: {e}\n")
            return update_core(state, final_output=f"处理失败: {e}", status="failed",
                              conversation_history=list(conversation_history) + [{"role": "user", "content": user_input}])

        # 解析响应
        if response.tool_calls:
            # 🔥 本轮有工具调用 → 将文本回答推入时间线
            # 使用 response.content（已净化），不是 round_content（可能含虚构 XML）
            display_text = (response.content or "").strip()
            if display_text:
                await push_content(display_text)
                # 🔥 累计所有 LLM 输出到 final_output，确保对话历史完整
                final_output = (final_output + "\n\n" + display_text).strip() if final_output else display_text

            tool_calls_for_api = []
            for tc in response.tool_calls:
                args_str = json.dumps(tc.arguments, ensure_ascii=False)
                tool_calls_for_api.append({
                    "id": tc.id,
                    "type": "function",
                    "function": {"name": tc.name, "arguments": args_str},
                })
            # 🔥 当 response.content 为空但有 ask_user 时，
            # 将 ask_user 的参数内容补到 assistant 消息中，
            # 确保 PauseSignal 恢复时 LLM 能看到方向描述等上下文
            assistant_content = response.content or ""
            if not assistant_content:
                for tc in response.tool_calls:
                    if tc.name == "ask_user":
                        ask_text = (tc.arguments.get("content") or
                                    tc.arguments.get("question") or "")
                        if ask_text:
                            assistant_content = ask_text
                            break
            messages.append({
                "role": "assistant",
                "content": assistant_content,
                "tool_calls": tool_calls_for_api,
            })

            # 🔥 2026 最短路径：同轮工具并行执行
            # 将非 ask_user 的工具用 asyncio.gather 并发执行，减少总延迟
            # ask_user 单独串行处理（interrupt 需要暂停执行）
            parallel_tasks = []  # (index, tool_name, tool_args, tc_id)
            for i, tc in enumerate(response.tool_calls):
                if tc.name == "ask_user":
                    continue
                parallel_tasks.append((i, tc.name, tc.arguments, tc.id))

            if parallel_tasks:
                # 并行执行所有非 ask_user 工具
                results = await asyncio.gather(*[
                    _execute_tool(name, args)
                    for _, name, args, _ in parallel_tasks
                ], return_exceptions=True)

                # 按序处理结果（推 log + 追加到 messages）
                for (idx, tool_name, tool_args, tc_id), result in zip(parallel_tasks, results):
                    if isinstance(result, Exception):
                        result_text = f"工具执行异常: {result}"
                    else:
                        result_text = result

                    result_summary = _format_result_summary(result_text)
                    messages.append(LLMMessage(role="tool", content=result_text, tool_call_id=tc_id))

                    # 🔥 输出护栏：章节文件写入后校验格式
                    if tool_name in ("write_file", "edit_file") and not isinstance(result, Exception):
                        if not result_text.startswith("错误:"):  # _execute_tool 成功返回非"错误:"开头
                            fp = tool_args.get("file_path", "")
                            if "chapters/chapter_" in fp:
                                if tool_name == "write_file":
                                    _wrote_chapter = True
                                    # 🔥 SSE 推送 + 追踪文件更新
                                    try:
                                        from pathlib import Path
                                        ch_id = Path(fp).stem if fp else ""
                                        await push_content(
                                            "",
                                            actions=[{"type": "chapter_saved", "chapter_id": ch_id}]
                                        )
                                        logger.info(f"📡 SSE 推送章节写入: {ch_id}")

                                        # 🔥 更新项目追踪文件（P0：零 LLM 调用）
                                        from app.langgraph_agent.tracking_state import get_tracker
                                        from app.services.project.project_context import project_context
                                        pp = project_context.get_project_path()
                                        if pp:
                                            tracker = get_tracker(pp)
                                            # 从写入内容提取元数据
                                            written_content = tool_args.get("content", "")
                                            title_line = written_content.strip().split('\n')[0] if written_content else ""
                                            title = title_line.lstrip('#').strip() if title_line.startswith('#') else Path(fp).stem
                                            word_count = len(written_content.strip())
                                            # 提取章节序号
                                            import re
                                            m = re.search(r'chapter_0*(\d+)', str(fp))
                                            ch_order = int(m.group(1)) if m else 0
                                            # 更新上下文
                                            tracker.update_context(
                                                chapter_title=title,
                                                chapter_file=fp,
                                                summary=f"第{ch_order}章已写入（{word_count}字）",
                                            )
                                            # 追加时间线
                                            tracker.append_timeline(
                                                chapter_order=ch_order,
                                                chapter_title=title,
                                                word_count=word_count,
                                                core_event=f"[Agent写入] 第{ch_order}章",
                                            )
                                            logger.info(f"📝 追踪文件已更新: {ch_id}")
                                    except Exception as e:
                                        logger.error(f"❌ SSE/追踪更新失败: {e}")
                                written = tool_args.get("content", "")
                                if written:
                                    first_line = written.strip().split('\n')[0] if '\n' in written else written.strip()
                                    if not first_line.startswith('#'):
                                        messages.append(LLMMessage(
                                            role="user",
                                            content=f"⚠️ 你写入的 {fp} 缺少 # 标题。请立即用 edit_file 修正。"
                                        ))

                                    # 🔥 质量闭环：自动审计已写入的章节正文
                                    try:
                                        from app.services.quality import audit_text, decide_repair, record_debt
                                        audit = await audit_text(
                                            written,
                                            llm_provider=llm,
                                            skip_logical=(tool_calls_made % 3 != 0),  # 每3次工具调用做1次LLM逻辑检查
                                        )
                                        if not audit.passed and audit.high_issues:
                                            # 有高风险问题 → 推送警告 + 记录债务
                                            await push_content(
                                                f"🔍 质量审计: {audit.summary}",
                                            )
                                            for issue in audit.high_issues[:3]:
                                                await push_content(
                                                    f"  ⚠️ [{issue.dimension.value}] {issue.summary}",
                                                )
                                                record_debt(ch_order, issue)
                                    except Exception as e:
                                        logger.debug(f"质量审计失败: {e}")

                    # 🔥 记录工具调用日志（用于 conversation_history 摘要）
                    content_preview = ""
                    if tool_name in ("write_file", "edit_file") and tool_args.get("content"):
                        raw = tool_args["content"]
                        fc = raw.strip().split('\n')[0] if raw else ""
                        content_preview = fc.lstrip('#').strip()[:60]
                    tool_calls_log.append({
                        "name": tool_name,
                        "args": {k: v for k, v in tool_args.items()
                                 if k in ("file_path", "question", "query", "chapter_id")},
                        "success": not isinstance(result, Exception),
                        "summary": _format_result_summary(result_text),
                        "content_preview": content_preview,
                    })
                    tool_calls_made += 1

            # 串行处理 ask_user（返回 PauseSignal，由 Runtime 处理）
            for tc in response.tool_calls:
                if tc.name != "ask_user":
                    continue
                tool_args = tc.arguments
                content_text = tool_args.get("content", "")
                await push_content(f"\n\n---\n{content_text}\n\n")
                # 🔥 保存 conversation_history（原始消息链，非压缩）
                conversation_history = core.get("conversation_history", [])
                this_turn_msgs = messages[msg_count_before:]
                new_history = _build_conversation_history(
                    conversation_history, user_input, this_turn_msgs,
                )
                state["core"]["conversation_history"] = new_history
                # 🔥 返回 PauseSignal（含完整 messages + 更新后的 state，恢复时重建上下文）
                return PauseSignal(
                    question=tool_args.get("question", ""),
                    content=content_text,
                    options=tool_args.get("options", []),
                    session_id=core.get("session_id", ""),
                    state=dict(state),
                    messages=list(messages),
                )

            continue

        # 纯文本响应 → 推送净化后的内容（response.content 已过 response_cleaner）
        clean_text = (response.content or "").strip()
        if clean_text:
            # 构建 called_tools 数据（不主动展示，供前端开发者模式使用）
            _called_tools_data = None
            if tool_calls_log:
                _called_tools_data = [
                    {"name": tc["name"], "args": tc["args"],
                     "success": tc["success"], "summary": tc["summary"]}
                    for tc in tool_calls_log
                ]
            await push_content(clean_text, is_streaming=False,
                               called_tools=_called_tools_data)
            # 🔥 累计到 final_output（非覆盖，避免丢失前面中间文本）
            final_output = (final_output + "\n\n" + clean_text).strip() if final_output else clean_text
        break
    else:
        logger.warning(f"达到最大工具调用轮次 {MAX_TOOL_ROUNDS}，强制截断")
        # 🔥 2026 最佳实践：轮次耗尽时输出「部分完成 + 下一步」标记
        # 不关工具（避免 LLM 混乱），只引导输出已完成和下一步
        try:
            partial_prompt = LLMMessage(
                role="user",
                content=(
                    f"你已经达到了工具调用轮次上限（{MAX_TOOL_ROUNDS} 轮），任务可能未完全完成。\n"
                    f"请输出一次完整的最终回答，包含以下两部分：\n"
                    f"1. **已完成的内容**：你已经成功完成了哪些工作（如有产出，告知用户文件路径）\n"
                    f"2. **未完成/需要继续的内容**：还需要做什么才能完成任务，用户如何继续（用 ask_user 询问用户是否需要继续）\n"
                    f"不要恐慌，部分完成是正常的。如实告诉用户当前进展即可。"
                )
            )
            messages.append(partial_prompt)
            # 🟢 仍允许 ask_user，方便 LLM 询问用户是否继续
            stream = llm.stream_chat_with_tools(
                messages=messages,
                tools=tool_schemas,
                max_tokens=2000,
            )
            _reasoning_buf = ""
            async for chunk in stream:
                if chunk.startswith("#content"):
                    if _reasoning_buf:
                        await push_content(f"\n*{_reasoning_buf}*\n")
                        _reasoning_buf = ""
                    await push_content(chunk[8:], is_streaming=True)
                elif chunk.startswith("#reasoning"):
                    _reasoning_buf += chunk[10:]
                    if len(_reasoning_buf) > 20 or '\n' in chunk[10:]:
                        await push_content(f"\n*[思考]{_reasoning_buf}*\n")
                        _reasoning_buf = ""
            if _reasoning_buf:
                await push_content(f"\n*[思考]{_reasoning_buf}*\n")
            response = llm._stream_result
            final_output = response.content if hasattr(response, 'content') else str(response)

            # 如果 LLM 请求了 ask_user，就执行它
            if response.tool_calls:
                for tc in response.tool_calls:
                    if tc.name == "ask_user":
                        await push_content(f"\n\n---\n{tc.arguments.get('content', '')}\n\n")
                        final_output += f"\n\n{tc.arguments.get('content', '')}"
        except Exception:
            final_output = f"任务已完成部分内容，但达到工具调用上限（{MAX_TOOL_ROUNDS}轮）。您可以继续描述需求，Agent 将在下一轮继续执行。"
            await push_content(f"\n{final_output}\n")

    logger.info(f"✅ Agent 完成: {len(final_output)} 字, {tool_calls_made} 次工具调用")

    # 🔥 质量闭环：最终输出审计（代替旧的 _self_review）
    if _wrote_chapter and final_output:
        try:
            from app.services.quality import audit_text
            final_audit = await audit_text(
                final_output,
                llm_provider=llm,
                skip_logical=False,
            )
            if not final_audit.passed:
                await push_content(
                    f"🔍 最终审计: {final_audit.summary}",
                )
                for issue in final_audit.high_issues[:2]:
                    await push_content(
                        f"  ⚠️ [{issue.dimension.value}] {issue.summary}",
                    )
            elif final_audit.issues:
                await push_content(
                    f"✅ 质量检查: {final_audit.summary}",
                )
        except Exception as e:
            logger.debug(f"最终审计失败: {e}")

    # 🔥 原始消息链对话历史（透传 assistant/tool 消息，非 1:1 压缩）
    from app.langgraph_agent.message_compactor import estimate_tokens as _est_tokens
    this_turn_msgs = messages[msg_count_before:]
    new_history = _build_conversation_history(
        conversation_history, user_input, this_turn_msgs,
    )

    # 🔥 L2 压缩：超出 token 预算时，用 LLM 蒸馏旧轮次为摘要
    MAX_HISTORY_TOKENS = 5000  # 只保留最近对话的文本摘要（不含工具细节）
    async def _compress_history_to_summary(history: list) -> str:
        """L2 压缩：将旧对话蒸馏为摘要（对齐 compact_or_handoff 的 _l2_compress）"""
        try:
            from app.llm.factory import get_llm_provider
            from app.llm.base import Message as LLMMessage
            from app.llm.response_cleaner import clean as clean_response

            conversation_text = "\n".join(
                f"[{e['role']}] {e['content'][:300]}"
                for e in history
                if e.get("role") in ("user", "assistant")
            )[:2000]

            prompt = (
                "将以下对话历史压缩为 1-2 句话的摘要，"
                "只保留：用户问了什么 + Agent 做了什么 + 关键结果。"
                "不超过 150 字。"
            )
            llm = get_llm_provider("deepseek-v4-flash")
            msgs = [
                LLMMessage(role="system", content=prompt),
                LLMMessage(role="user", content=conversation_text),
            ]
            response = await llm.chat(msgs, max_tokens=200)
            result = clean_response(response.content) if hasattr(response, 'content') else ""
            return result.strip()[:300] if result else ""
        except Exception as e:
            logger.warning(f"L2 历史压缩失败: {e}")
            return ""

    # 检查是否需要压缩
    history_tokens = sum(_est_tokens(e.get("content", "")) for e in new_history) + len(new_history) * 4
    session_summary = ""

    if history_tokens > MAX_HISTORY_TOKENS and len(new_history) > 4:
        # 保留最近 2 条（user+assistant 配对），其余压缩
        keep_count = 2
        old_entries = new_history[:-keep_count]
        new_history = new_history[-keep_count:]

        # 异步压缩（不阻塞返回）
        session_summary = await _compress_history_to_summary(old_entries)
        if session_summary:
            # 将会话摘要前置到 history 头部
            new_history.insert(0, {
                "role": "user",
                "content": f"[之前的对话摘要] {session_summary}"
            })
        else:
            # 🔥 压缩失败 → 保留原始历史（不丢失上下文）
            new_history = old_entries + new_history

    logger.info(
        f"📊 conversation_history: {len(new_history)} 条, "
        f"~{sum(_est_tokens(e.get('content','')) for e in new_history)} tokens, "
        f"摘要: {'✓' if session_summary else '✗'}"
    )

    return update_core(
        state,
        final_output=final_output,
        status="completed",
        current_phase="completed",
        progress_percent=100,
        conversation_history=new_history,
        subagent_results=[{
            "worker": "Agent",
            "success": True,
            "result": final_output,
            "tool_calls": tool_calls_made,
            "summary": final_output[:200],
        }],
    )



