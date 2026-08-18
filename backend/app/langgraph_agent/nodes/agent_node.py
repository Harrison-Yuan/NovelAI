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

import httpx

from app.llm.factory import get_llm_provider
from app.llm.base import Message
from app.langgraph_agent.state import AgentState, update_core
from app.langgraph_agent.token_budget import get_worker_model
from app.tools.registry import get_tool_registry
from app.langgraph_agent.sse import push_content, push_thought
from app.langgraph_agent.message_compactor import (
    compact_or_handoff,
    reset_compactor_state,
    truncate_tool_result,
)
from app.langgraph_agent.cancellation_manager import get_cancellation_manager
from app.langgraph_agent.event_log import set_current_event_log
from app.tools.loop_guard import set_current_guard, LoopGuardState
from app.core.logging_config import get_logger

logger = get_logger(__name__)

# 最大工具调用轮次（安全网，非主出口——主出口是 task_done 显式完成 / 最终回答）
MAX_TOOL_ROUNDS = 20

# 🔥 会话 Token 预算（累计 input+output）：熔断异常长任务，防成本失控。
# 正常创作任务（8-15 轮 × 约 40K/轮）远达不到；仅兜底异常循环。
# 对齐 2026 业界实践：轮次上限不够精确，token/时间预算是更硬的成本熔断。
TOKEN_BUDGET = 500_000

# 🔥 空转防护上限：LLM 连续"无工具调用且无内容输出"的引导次数。
# 超过后自动终止（Loop Engineering 分层退出：无进展检测 > 硬性轮次上限）
NO_PROGRESS_LIMIT = 2

# 🔥 System Prompt 由 Prompt Registry 统一管理
# 模板位置: prompt_registry/prompts/agent/agent_system.yaml
# 内容: 角色定义 + 工具描述 + 路径规则 + Writing Rules（自动注入）
# 动态上下文（章节/记忆/剧情阶段）通过 _build_dynamic_context 注入 user turn
# 实现前缀缓存与集中管理的平衡


def _build_dynamic_context(state: AgentState) -> str:
    """构建动态上下文（每次请求变化的部分，放在 user turn 中）

    只注入最小锚点（用户当前打开的章节 + 作品类型），让 LLM 知道
    "小说写到哪"。其余信息（L1 摘要/大纲/角色状态/叙事追踪/创作记忆）
    一律按需读取——对齐 Claude Code/trae：干净上下文 + LLM 用工具
    按需拉取，避免业务状态淹没对话本身。
    """
    from app.prompt_registry import build_context_sections

    optional = ["current_context"]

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
    2. 按 ContextPolicy 注入上下文段（写作规则/参考改为 LLM 按需 read_file 拉取）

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
        "- deslop_chapter(chapter_order): AI 味自检清单(疑似AI味用词/弱化副词/章末总结体/书面语)\n"
        "- reverse_import(chapter_range): 逆向导入已有章节\n"
        "- scan_market(...): 扫榜分析市场趋势\n"
        "- write_short_story(...): 触发短篇写作流程\n"
        "- analyze_structure(chapter_range): 跨章节聚合分析\n"
        "- task_done(summary): 完成后调用,宣告本轮结束\n\n"
        "[数据优先级] L1 > L2 > 原文。创作/续写才读原文,且只读尾部。\n\n"
        "[输出约束] 禁止在回复中使用任何表情符号、emoji、颜文字。仅使用纯文本表达。\n\n"
        "[最短路径] 核心指标是轮次数,不是工具调用数。\n\n"
        "[推荐流程]\n"
        "新书: read_file(refs/writing-workflow.md) → Phase1→5\n"
        "续写: read_file(tracking/context.md)+角色状态 → 正文 → deslop_chapter → edit修复\n"
        "大修: read原文 → deslop_chapter → edit逐个修复 → 再自审\n"
        "写作规则/参考: 按需 read_file(rules/xxx.json) / read_file(refs/xxx.md)\n"
        "写完后必须: deslop_chapter自检 + write_file+extract_chapter_l1同一轮"
    )

    return static


def _tools_to_openai_schema() -> list:
    """将已注册的工具转为 OpenAI function calling schema

    🔥 注册表即事实源：直接遍历 registry.list_tools()，不再硬编码工具白名单。
    新增工具经 loader.auto_load_tools() 注册后自动暴露给 LLM，无需改动本文件。
    """
    registry = get_tool_registry()
    return [tool.to_schema() for tool in registry.list_tools() if tool.function]


def _tools_signature(registry) -> str:
    """工具集签名：工具名/描述/参数任一变化都会改变签名（用于缓存失效判断）"""
    import hashlib
    parts = [
        f"{t.name}|{t.description}|"
        f"{','.join(f'{p.name}:{p.type.value}:{p.required}' for p in t.parameters)}"
        for t in registry.list_tools()
    ]
    return hashlib.sha1("\n".join(sorted(parts)).encode("utf-8")).hexdigest()


# 🔥 Prompt Caching: 工具 Schema 预计算（静态时每次请求完全相同，命中前缀缓存）。
# 注册表变化（新增/修改工具）时签名失效自动重建，兼顾缓存收益与动态扩展。
_TOOL_SCHEMA_CACHE: Dict[str, Any] = {"signature": None, "schemas": []}

def _get_tool_schemas() -> list:
    """获取工具 Schema（签名缓存：注册表变化时自动重建）"""
    registry = get_tool_registry()
    sig = _tools_signature(registry)
    cache = _TOOL_SCHEMA_CACHE
    if cache["signature"] != sig or not cache["schemas"]:
        cache["signature"] = sig
        cache["schemas"] = _tools_to_openai_schema()
        logger.info(f"🔧 工具 Schema 已构建: {len(cache['schemas'])} 个工具")
    return cache["schemas"]


def _sanitize_messages_for_api(messages: List[Any]) -> List[Any]:
    """清理消息链中的非法条目，防 DeepSeek 400（孤儿 tool 消息 / 空 tool_call_id / 未配对 tool_calls）

    DeepSeek 严格要求：
    1. role=tool 消息的 tool_call_id 必须非空且匹配链内某条 assistant 声明的 tool_calls id
    2. assistant 声明 tool_calls 后必须紧跟对应的 tool 响应消息（不允许插入其他角色）
    3. tool_call_id 不允许为空字符串

    以下场景会产生非法条目，导致下一轮调用 400：
    1. 流式解析时 tool_call 的 id 缺失（DeepSeek 某些响应首 chunk 不带 id）
    2. 从 content 恢复 fake tool_calls 后 id 与结构化声明不一致
    3. 取消/中断后 assistant tool_calls 未被工具响应
    4. L1 滑出切断了工具轮次（assistant 被驱逐但 tool 消息残留）

    三遍扫描：声明登记 → 过滤孤儿 tool 消息 → 剥离 assistant 中无法配对的 tool_calls。
    """
    def _role(m):
        return m.get("role", "") if isinstance(m, dict) else getattr(m, "role", "")

    def _tool_calls(m):
        return m.get("tool_calls") if isinstance(m, dict) else getattr(m, "tool_calls", None)

    def _tc_id(tc):
        return tc.get("id") if isinstance(tc, dict) else getattr(tc, "id", "")

    # Pass 1: 收集所有 assistant 声明的非空 tool_call id
    declared_ids: set = set()
    for m in messages:
        if _role(m) == "assistant":
            for tc in (_tool_calls(m) or []):
                cid = _tc_id(tc)
                if cid:
                    declared_ids.add(cid)

    # Pass 2: 过滤 tool 消息（仅保留 id 非空且被声明过的）
    kept_tool_ids: set = set()
    sanitized: List[Any] = []
    for m in messages:
        if _role(m) == "tool":
            tc_id = m.get("tool_call_id", "") if isinstance(m, dict) else getattr(m, "tool_call_id", "")
            if tc_id and tc_id in declared_ids:
                kept_tool_ids.add(tc_id)
                sanitized.append(m)
            else:
                logger.warning(f"🧹 清理孤儿 tool 消息: tool_call_id={tc_id!r}（防 DeepSeek 400）")
        else:
            sanitized.append(m)

    # Pass 3: 剥离 assistant 中无法配对的 tool_calls（空 id / 无 tool 响应 → 降为纯文本）
    changed = len(sanitized) != len(messages)
    for i, m in enumerate(sanitized):
        if _role(m) != "assistant":
            continue
        tcs = _tool_calls(m)
        if not tcs:
            continue
        valid_tcs = [tc for tc in tcs if _tc_id(tc) and _tc_id(tc) in kept_tool_ids]
        if len(valid_tcs) != len(tcs):
            changed = True
            if valid_tcs:
                m["tool_calls"] = valid_tcs
            else:
                m.pop("tool_calls", None)  # 降为纯文本 assistant 消息
    if changed:
        logger.warning(f"🧹 消息链已净化: {len(messages)} → {len(sanitized)} 条")
    return sanitized


def _get_session_event_log(session_id: str):
    """惰性获取会话事件流（基于当前项目路径；未打开项目时返回 None）

    🔥 事件流是会话的唯一事实源（对齐 dsh「模型可见即已记录」）：
    LLM 请求/响应、工具调用、对话消息、轮次边界全部追加到
    events/{session_id}.jsonl，conversation_history / trajectory 均为派生视图。
    """
    try:
        from app.services.project.project_context import project_context
        from app.langgraph_agent.event_log import open_session_event_log

        pp = project_context.get_project_path()
        if not pp:
            return None
        return open_session_event_log(pp, session_id)
    except Exception as e:
        logger.debug(f"会话事件流初始化失败: {e}")
        return None


async def _execute_tool(tool_name: str, arguments: dict) -> str:
    """执行工具并返回格式化结果

    🔥 统一走 registry.execute()：恢复审批检查 + 工具执行追踪（tracing）。
    之前直接 tool.execute() 绕过了 registry 的审批/追踪层，导致
    approval_required 与工具执行统计失效。
    """
    registry = get_tool_registry()
    if not registry.get(tool_name):
        available = ", ".join(sorted(t.name for t in registry.list_tools()))
        return f"错误: 工具 '{tool_name}' 不存在，可用工具: [{available}]"

    try:
        result = await registry.execute(tool_name, arguments)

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
                # 🔥 完整透传：正常章节（≤8000 字符）不截断，完整进入对话历史。
                # 历史中的原文信息完整 → LLM 可直接复用（配合 [历史复用] 规则），
                # 减少重复读取。仅超大内容对称截断兜底，防止单条消息过大。
                if clen > 8000:
                    half = 4000
                    head = content[:half]
                    tail = content[-half:]
                    lines.append(
                        f"{head}\n\n... [中间省略 {clen - 8000} 字符] ...\n\n{tail}"
                    )
                else:
                    lines.append(content)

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
        "task_done": lambda a: "🏁 任务完成",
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


def _get_written_chapter_files(tool_calls_log: list) -> list:
    """从工具调用日志中提取本轮写入/编辑过的章节文件（相对路径，去重）"""
    files = []
    for tc in tool_calls_log:
        if tc.get("name") not in ("write_file", "edit_file"):
            continue
        fp = tc.get("args", {}).get("file_path", "")
        if "chapters/chapter_" in fp and fp not in files:
            files.append(fp)
    return files


def _verify_chapter_files(files: list) -> list:
    """校验章节文件是否存在且非空，返回未通过校验的文件列表"""
    from pathlib import Path
    from app.services.project.project_context import project_context

    pp = project_context.get_project_path()
    if not pp:
        return files
    project_root = Path(pp).resolve()
    missing = []
    for fp in files:
        resolved = (project_root / fp).resolve()
        try:
            resolved.relative_to(project_root)
        except ValueError:
            missing.append(fp)
            continue
        if not resolved.exists() or not resolved.read_text(encoding="utf-8").strip():
            missing.append(fp)
    return missing


def _build_tool_reflection(tool_name: str, error_text: str) -> str:
    """构建工具失败反思消息（对齐 trae-agent 的 REFLECTING 步骤）

    以 ⚠️[reflection] 前缀标记，_build_conversation_history 会过滤该前缀，
    反思只作用于当前工具循环，不污染跨轮对话历史。
    """
    first_line = (error_text or "").strip().split('\n')[0][:200]
    return (
        f"⚠️[reflection] 工具 {tool_name} 执行失败：{first_line}\n"
        "请分析失败原因后选择修正动作：\n"
        "1. 参数问题 → 修正参数后重试\n"
        "2. 资源不存在 → 先用 read_file/glob 确认正确路径\n"
        "3. 状态冲突 → 读取目标文件确认当前内容后再操作\n"
        "不要重复完全相同的失败调用。"
    )


def _extract_phase_conclusion(content: str) -> str:
    """从 LLM 的 tool_calls 消息 content 中提取该轮【阶段结论】

    格式约定（见 agent_system prompt [输出] 段）：
        【阶段结论】查询了什么数据；得到什么结果；当前进展；下一步动作。

    只认最后的标记段；无标记返回空串（前端改用工具动作+结果兜底展示，
    避免出现"本轮思考完成"这类无信息占位）。
    """
    if not content:
        return ""
    marker = "阶段结论"
    pos = content.rfind(marker)
    if pos < 0:
        return ""
    tail = content[pos + len(marker):]
    # 去掉【】与冒号等装饰符
    tail = tail.lstrip("【】:：。 ").strip()
    return tail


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


async def _self_review(llm, final_output: str, user_input: str) -> None:
    """🔥 多视角审查：规则覆盖4个维度（对标 oh-story 审查系统）

    维度1: AI 味自检 (规则，免费)
    维度2: 逻辑一致度 (LLM，100 tokens)
    维度3: 结构完整性 (规则，免费)  ← P8新增
    维度4: 节奏检测 (规则，免费)    ← P8新增
    """
    if len(final_output) < 200:
        return

    issues_found = []
    try:
        # ─── 维度1: AI 味自检 (已有) ───
        from app.tools.knowledge.deslop_tool import _scan_ai_patterns
        scan = _scan_ai_patterns(final_output)
        if scan["total_issues"] > 0:
            high = scan["severity_counts"]["high"]
            if high > 0:
                issues_found.append(f"AI味: {scan['summary']}")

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
# conversation_history 构建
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
    tool_calls_log: Optional[list] = None,
) -> list:
    """构建对话历史：用户输入 + 实质 assistant 回答 + 工具执行摘要

    🔥 2026 最佳实践（对齐 Claude Code）——根治"工具结果污染对话历史"：
    - 工具轮次的中间消息（assistant 的思考+tool_calls / tool 完整结果 / 过渡文本）
      **不进入历史**：reasoning 与调用格式对下一轮对话无语义价值，且占大量 token，
      稀释关键对话信息 → 答非所问。剥离后消息链无 tool_calls → 无 DeepSeek 400 风险。
    - 工具执行痕迹用一行摘要替代（工具名 + 结果摘要），保留"本轮做了什么"的关键信息；
      工具细节按需重读（对齐 refs/rules 按需读取原则），不全文驻留历史。
    - 仅保留：user 输入 + assistant 实质性回答（_is_substantive 过滤过渡文本）。
    """
    new_history = list(conversation_history)
    new_history.append({"role": "user", "content": user_input})

    for msg in this_turn_messages:
        if isinstance(msg, dict):
            role = msg.get("role", "user")
            content = msg.get("content", "")
            has_tool_calls = bool(msg.get("tool_calls"))
        else:
            role = getattr(msg, "role", "user")
            content = getattr(msg, "content", "")
            has_tool_calls = bool(getattr(msg, "tool_calls", None))
        # 仅保留 assistant 实质性回答（无 tool_calls、内容非过渡性、非反思信号）
        if role == "assistant" and not has_tool_calls and _is_substantive(content):
            if content.startswith("⚠️[reflection]"):
                continue  # 反思消息是工具循环内部信号，不进跨轮历史
            new_history.append(_normalize_message(msg))
        # user / tool / assistant(工具轮+思考) / 过渡文本 → 不进入历史

    # 工具执行摘要（保留"做了什么"的关键痕迹）
    if tool_calls_log:
        for tc in tool_calls_log:
            summary = (tc.get("summary") or "执行完成")[:120]
            new_history.append({
                "role": "assistant",
                "content": f"⚙️ 工具 {tc.get('name', '?')}: {summary}",
            })

    return new_history


async def agent_node(state: AgentState, runtime,
                     initial_messages: Optional[List] = None) -> dict:
    """单核 Agent 节点 - 工具使用循环

    流程: System Prompt → LLM 决策(text/tool_call) → 工具执行 → 循环 → 完成
    2026 最佳实践（对齐 Claude Code/Cursor）：
    - 无中断机制——agent 需向用户确认时直接输出问题文本作为最终回答
      （进入 conversation_history），用户下轮回复后自然继续。
    - 多轮上下文由 conversation_history 承载，checkpoint 持久化。

    Args:
        state: Agent 状态
        runtime: Runtime 实例（暂未使用）
        initial_messages: 保留参数（兼容），不再使用。
    """
    from app.langgraph_agent.message_store import MessageStore

    core = state["core"]
    user_input = core.get("user_input", "")
    session_id = core.get("session_id", "")

    logger.info(f"🆕 agent_node 执行: input='{user_input[:50]}'")

    conversation_history = core.get("conversation_history", [])

    # 🔥 空转防护计数（连续"无输出无工具"轮数，跨循环轮累加）
    guard_count = 0

    # 🔥 不做意图/延续识别，统一使用 Flash 模型——完整对话历史已让 LLM
    # 自己理解任务（对齐 Cursor/Claude Code：完整消息链 + LLM 自主判断）。
    model = get_worker_model()
    logger.info(f"🤖 Agent 模型: {model}")
    llm = get_llm_provider(model)

    # 🔥 会话运行上下文（统一生命周期，对齐 dsh Context）：
    # 优先复用 runtime 传入的 RunContext（event_log/loop_guard 已绑定 contextvar）；
    # 独立调用（测试 / 未来 subagent 直调）时自建并手动清理。
    # LLM 交互（llm/request + llm/response）由 LLM 客户端层统一埋点，
    # 工具执行（tool/call + tool/result）由 registry.execute 统一埋点，
    # 本节点只记录轮次生命周期（turn/start）。对话消息（user/assistant）
    # 由 ws_agent → project_context 统一写入事件流，不重复记录。
    # 轨迹（trajectory）作为事件流的派生视图，不再维护独立轨迹文件。
    from app.langgraph_agent.run_context import get_run_context

    ctx = get_run_context()
    _owns_ctx = False
    if ctx is not None:
        event_log = ctx.event_log
        # loop_guard 已由 RunContext.__aenter__ 绑定，无需重复设置
    else:
        event_log = _get_session_event_log(session_id)
        set_current_event_log(event_log)
        set_current_guard(LoopGuardState())
        _owns_ctx = True

    if event_log:
        event_log.record_turn_start(user_input, model=model)

    # 构建消息
    static_system = _build_system_prompt(state)
    # 动态上下文全量加载（位于 history 之后，不破坏前缀缓存）
    dynamic_context = _build_dynamic_context(state)

    # 🔥 统一消息构建：conversation_history 承载多轮上下文（含 agent 上轮的
    # 文本提问），用户回复作为 🔴 当前指令注入 → 动态上下文/锚点实时刷新。
    from app.llm.prompt_cache_utils import build_messages_for_deepseek

    messages = build_messages_for_deepseek(
        static_system=static_system,
        dynamic_user_context=dynamic_context,
        user_input=user_input,
        history=conversation_history,
    )

    # 🔥 使用预计算的静态工具 Schema（与 static system 一样进缓存）
    tool_schemas = _get_tool_schemas()

    # 🔥 消息链下沉：MessageStore 统一管理（统一 dict + 配对原子化，防链断裂）。
    # 循环内不再散落 append，链完整性由 store 的原子方法保证。
    store = MessageStore()
    store.reset(messages)

    # 4. 工具使用循环
    final_output = ""
    tool_calls_made = 0
    _wrote_chapter = False  # 🔥 自审反思：标记是否写入过章节
    budget_exhausted = False  # 🔥 Token 预算熔断标志（只注入一次提醒）
    
    # 🔥 工具调用日志（用于注入摘要到 conversation_history，不展示给用户）
    tool_calls_log: List[Dict[str, Any]] = []

    # 🔥 重置压缩器状态（新会话从零开始）
    reset_compactor_state()

    # 🔥 记录本轮消息起始位置，用于提取原始 assistant/tool 消息
    msg_count_before = len(store)

    # 🔥 混合记账基线：上次 LLM API 响应时的消息数（首轮 None → 全量估算）。
    # 每轮 LLM 调用前更新为当前消息数，下一轮 compact_or_handoff 用它做
    # "权威 prompt_tokens + 新增消息估算"（对齐 Codex，避免每轮全量重算）。
    api_baseline_msg_count = None

    for round_num in range(MAX_TOOL_ROUNDS):
        logger.info(f"🔄 Tool loop round {round_num + 1}/{MAX_TOOL_ROUNDS}, messages={len(store)}")
        # 🔥 轮次警告：剩余 ≤3 轮时提醒 LLM 规划产出
        remaining = MAX_TOOL_ROUNDS - round_num
        if remaining <= 3:
            await push_content(f"\n*⏳ 剩余 {remaining} 轮工具调用。请停止收集信息，直接产出结果。*\n")

        # 🔥 上下文预算管理：L1 滑出 + L2 压缩 + 交接检查（对全量视图操作）
        messages = store.get_all()
        messages, was_handoff = await compact_or_handoff(
            messages, model, user_input, baseline_msg_count=api_baseline_msg_count
        )
        # 🔥 消息链合法性防御：清理孤儿 tool / 空 tool_call_id / 未配对 tool_calls（防 DeepSeek 400）
        messages = _sanitize_messages_for_api(messages)
        # 压缩 / 净化结果回写 → store 始终持有"当前链"
        store.reset(messages)
        if was_handoff:
            # 交接重置了消息链 → 基线失效，下一轮全量估算重建
            api_baseline_msg_count = None
            await push_content(f"\n*🔄 交接完成：Agent 上下文已重置*\n")

        # 🔥 Token 预算熔断：会话累计 token 达上限 → 提醒 LLM 直接收尾（只触发一次）。
        # 对齐 2026 业界实践：轮次上限 + token 预算双保险，防长任务成本失控。
        if session_id and not budget_exhausted:
            from app.llm.token_tracker import get_token_tracker
            used = get_token_tracker().get_stats(session_id).total_tokens
            if used >= TOKEN_BUDGET:
                budget_exhausted = True
                logger.warning(f"⏰ Token 预算耗尽: session={session_id}, total={used}")
                await push_content("\n*⏰ Token 预算已耗尽，请停止工具调用，直接产出结果。*\n")
                store.append({
                    "role": "user",
                    "content": (
                        "⚠️ 会话 Token 预算已耗尽。请立即停止调用工具，直接输出最终结果；"
                        "若任务已完成，请调用 task_done 收尾。"
                    ),
                })
                continue

        # 🔥 推理文本缓冲区：整段累积，超长或 content 开始时 flush。
        # 阈值 100 字：兼顾流式实时性与思考卡片不碎片化。
        reasoning_buffer = ""
        REASONING_FLUSH_CHARS = 100

        try:
            logger.info(f"🤖 Calling LLM round {round_num + 1}...")
            # 🔥 混合记账基线：本次请求的消息数（LLM 响应后由 token_tracker
            # 记录权威 prompt_tokens，下一轮以它为基线估算新增部分）。
            api_baseline_msg_count = len(store)
            stream = llm.stream_chat_with_tools(
                messages=store.get_all(),
                tools=tool_schemas,
                # 🔥 创作任务正文长（一章 2000-4000 字 ≈ 4000-8000 token），
                # max_tokens 不足会截断正文输出（表现为思考完 content 为空）
                max_tokens=8000,
                # 🔥 对齐 trae/Claude Code 的 Agent 待遇：DeepSeek V4 对复杂 Agent
                # 请求推荐 reasoning_effort=max（思考质量更高、决策导向更强）
                reasoning_effort="max",
                thinking={"type": "enabled"},
            )

            async for chunk in stream:
                # 🔥 应用层取消检查：每 chunk 检测，提前终止 LLM 流（配合 task.cancel 传输层）
                if get_cancellation_manager().is_cancelled(session_id):
                    logger.info(f"⏹️ LLM 流取消: session={session_id}, round={round_num + 1}")
                    await stream.aclose()
                    response = llm._stream_result
                    break

                if chunk.startswith("#reasoning"):
                    reasoning_text = chunk[10:]
                    reasoning_buffer += reasoning_text
                    # 仅当累积到较大阈值时 flush（保证流式实时性，同时避免碎片化）
                    if len(reasoning_buffer) >= REASONING_FLUSH_CHARS:
                        await push_thought(reasoning_buffer, is_streaming=True, round=round_num + 1)
                        reasoning_buffer = ""
                elif chunk.startswith("#content"):
                    # content 开始 → flush 剩余推理文本（独立 thought 通道）
                    if reasoning_buffer:
                        await push_thought(reasoning_buffer, is_streaming=True, round=round_num + 1)
                        reasoning_buffer = ""
                    # 🔥 流式推送正文 chunk（此前攒到 round_content 不推 → 非流式）。
                    # 工具轮次的过渡文本与最终回答均实时逐字推送（对齐 Claude Code）。
                    # round 归属到本轮思考步骤：前端可展示「思考 → 阶段回复」交错节奏。
                    await push_content(chunk[8:], is_streaming=True, round=round_num + 1)

            if get_cancellation_manager().is_cancelled(session_id):
                logger.info(f"⏹️ 本轮已取消: session={session_id}")
                break

            # 🔥 轮末 flush：流结束后残留的推理文本（< 阈值未触发流式、或最后一段）
            # 必须补发，否则短推理的工具轮在界面上完全没有思考卡片（思考轮次缺失根因）
            if reasoning_buffer:
                await push_thought(reasoning_buffer, is_streaming=True, round=round_num + 1)
                reasoning_buffer = ""

            response = llm._stream_result

        except Exception as e:
            logger.error(f"LLM 调用失败: {e}")
            # 🔥 透传 API 响应体（400 根因定位：孤儿 tool / 空 tool_call_id / 上下文超限）
            if isinstance(e, httpx.HTTPStatusError):
                logger.error(f"   API 响应: {(e.response.text or '')[:500]}")
            await push_content(f"\n❌ 处理失败: {e}\n")
            if event_log:
                event_log.record_turn_end(status="failed", final_output=f"处理失败: {e}")
            if _owns_ctx:
                # 独立调用自建上下文 → 手动清理；RunContext 模式由 __aexit__ 统一清理
                set_current_event_log(None)
                set_current_guard(None)
            return update_core(state, final_output=f"处理失败: {e}", status="failed",
                              conversation_history=list(conversation_history) + [{"role": "user", "content": user_input}])

        # 解析响应
        if response.tool_calls:
            # 🔥 task_done 显式完成信号（对齐 trae-agent 的 TaskDoneTool）：
            # 任务完成 = LLM 主动声明，而非隐式"无工具调用即完成"。
            if any(tc.name == "task_done" for tc in response.tool_calls):
                clean_text = (response.content or "").strip()
                if not clean_text:
                    for tc in response.tool_calls:
                        if tc.name == "task_done":
                            clean_text = (tc.arguments.get("summary") or "").strip()
                            break

                # 🔥 产物校验（对齐 trae-agent _is_task_completed）：task_done 声明完成时，
                # 若本轮写过章节，必须校验章节文件实际落盘且非空——防止"声称完成但文件未写入"。
                written_files = _get_written_chapter_files(tool_calls_log)
                if written_files:
                    missing = _verify_chapter_files(written_files)
                    if missing:
                        logger.warning(f"⚠️ task_done 产物校验未通过: {missing}")
                        store.append({
                            "role": "user",
                            "content": (
                                f"⚠️ 你声明任务完成，但以下章节文件不存在或内容为空：{', '.join(missing)}\n"
                                "请先重新写入这些章节文件（write_file），确认落盘成功后再调用 task_done。"
                            ),
                        })
                        continue  # 不 break，继续工具循环修正

                if clean_text:
                    final_output = (final_output + "\n\n" + clean_text).strip() if final_output else clean_text
                    store.append({"role": "assistant", "content": clean_text})
                logger.info(f"✅ task_done 显式完成: round={round_num + 1}, 输出={len(clean_text)}字")
                break

            # 🔥 正文已流式推送（主循环每 chunk push_content）。
            # 此处仅累计 final_output——用 response.content（净化版）供历史/审计，
            # 避免流式原始 chunk 的虚构 XML 污染。
            display_text = (response.content or "").strip()
            if display_text:
                final_output = (final_output + "\n\n" + display_text).strip() if final_output else display_text

            tool_calls_for_api = []
            for tc in response.tool_calls:
                # task_done 不进消息链（无配对 tool 消息，避免孤儿 tool_call）
                if tc.name == "task_done":
                    continue
                args_str = json.dumps(tc.arguments, ensure_ascii=False)
                tool_calls_for_api.append({
                    "id": tc.id,
                    "type": "function",
                    "function": {"name": tc.name, "arguments": args_str},
                })
            assistant_content = response.content or ""
            # 🔥 该轮阶段性结论：LLM 在 tool_calls 消息 content 中按【阶段结论】标记输出
            # （查询了什么 → 得到什么结果 → 进展到哪 → 下一步做什么）
            round_conclusion = _extract_phase_conclusion(assistant_content)
            if round_conclusion:
                logger.info(f"📌 阶段结论(round {round_num + 1}): {round_conclusion[:80]}")
            # 🔥 原子化配对：assistant 声明 tool_calls（含 reasoning_content 回传）
            store.append_assistant_tool_round(
                assistant_content,
                tool_calls_for_api,
                getattr(response, "reasoning_content", "") or "",
            )

            # 🔥 2026 最短路径：同轮工具并行执行（asyncio.gather 减少总延迟）
            parallel_tasks = []  # (index, tool_name, tool_args, tc_id)
            for i, tc in enumerate(response.tool_calls):
                parallel_tasks.append((i, tc.name, tc.arguments, tc.id))

            if parallel_tasks:
                # 🔥 取消检查：取消后不再执行工具（避免残留副作用）
                if get_cancellation_manager().is_cancelled(session_id):
                    logger.info(f"⏹️ 取消后跳过工具执行: session={session_id}")
                    break

                # 并行执行所有工具（asyncio.gather 减少总延迟）
                results = await asyncio.gather(*[
                    _execute_tool(name, args)
                    for _, name, args, _ in parallel_tasks
                ], return_exceptions=True)

                # 🔥 本轮工具结果之后的注入消息（反思/警告）统一收集，全部 tool 响应
                # 追加完毕后再 extend——严禁插入在 tool 消息之间！
                # DeepSeek 要求 assistant(tool_calls) 块后必须紧跟其全部 tool 响应，
                # 中间插入其他角色消息会破坏配对，导致下一轮 400。
                round_injections: List[Any] = []
                # 🔥 本轮执行的工具（阶段结论）：每轮结束即时推送，归属本轮思考步骤
                round_called_tools: List[Dict[str, Any]] = []

                # 按序处理结果（推 log + 追加到 messages）
                for (idx, tool_name, tool_args, tc_id), result in zip(parallel_tasks, results):
                    if isinstance(result, Exception):
                        result_text = f"工具执行异常: {result}"
                    else:
                        result_text = result

                    result_summary = _format_result_summary(result_text)
                    # 🔥 工具结果入链前统一截断（对齐 Codex Output Truncation：
                    # 工具输出入历史即截断，保留头尾 + 警告标记，防单条结果撑爆上下文）。
                    # 阈值 = 章节全文透传上限(8000) + 摘要配额(4000)：只兜底异常超大
                    # 结果（如超大 grep/错误堆栈），正常 ≤8000 章节仍完整进入历史供复用。
                    result_text = truncate_tool_result(
                        result_text, max_chars=8000 + 4000
                    )
                    # 🔥 原子化配对：tool 响应（tool_call_id 匹配上一条 assistant 声明）
                    store.append_tool_result(tc_id, result_text)

                    # 🔥 工具失败反思（对齐 trae-agent REFLECTING 状态）：失败时注入
                    # 反思消息（失败原因 + 修正方向），引导下一轮 LLM 修正而非盲目重试。
                    # 反思消息以 ⚠️[reflection] 前缀标记，构建历史时过滤，不污染跨轮上下文。
                    if isinstance(result, Exception) or result_text.startswith(("错误:", "工具执行异常")):
                        round_injections.append({
                            "role": "assistant",
                            "content": _build_tool_reflection(tool_name, result_text),
                        })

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
                                        round_injections.append({
                                            "role": "user",
                                            "content": f"⚠️ 你写入的 {fp} 缺少 # 标题。请立即用 edit_file 修正。",
                                        })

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
                    # 🔥 本轮工具即时收集（阶段结论按轮推送，不再攒到 run 结束）
                    round_called_tools.append({
                        "name": tool_name,
                        "args": {k: v for k, v in tool_args.items()
                                 if k in ("file_path", "question", "query", "chapter_id")},
                        "success": not isinstance(result, Exception),
                        "summary": _format_result_summary(result_text),
                    })

            # 🔥 本轮全部 tool 响应已追加完毕 → 统一注入反思/警告（严禁插入 tool 消息之间）
            if round_injections:
                store.extend(round_injections)

            # 🔥 补发本轮 called_tools + 阶段性结论：归属本轮思考步骤（前端 ThoughtBlock 展示）
            if round_called_tools:
                await push_content(
                    "", is_streaming=False,
                    called_tools=round_called_tools,
                    round=round_num + 1,
                    conclusion=round_conclusion or None,
                )

            # 🔥 工具执行完 → 继续下一轮 LLM 决策（无中断机制，agent 确认问题
            # 通过文本回答进入对话流，用户下轮回复后自然继续）
            continue

        # 纯文本响应（无 tool_calls）→ 内容已流式推送（主循环每 chunk push_content）。
        clean_text = (response.content or "").strip()

        # 🔥 空转防护：LLM 无工具调用且无内容输出时，不允许静默结束
        # （否则表现为 "Agent 完成: 0 字"）。引导 LLM 输出或调用 task_done 显式完成，
        # guard_count 上限防死循环（对齐 trae 的显式完成 + Loop Engineering 分层退出）。
        if not clean_text:
            guard_count += 1
            if guard_count > NO_PROGRESS_LIMIT:
                clean_text = "⚠️ 任务未能产生有效输出（连续多轮空转），已自动终止。请重新描述需求或检查上下文。"
                await push_content(clean_text)
                store.append({"role": "assistant", "content": clean_text})
                final_output = clean_text
                break
            store.append({
                "role": "user",
                "content": (
                    "⚠️ 你上一轮既没有调用工具也没有输出正文。请立即：\n"
                    "1. 若任务已完成 → 输出结果，并调用 task_done 声明完成\n"
                    "2. 若需要更多信息 → 调用工具继续执行\n"
                    "3. 若无法继续 → 明确说明原因"
                ),
            })
            continue

        # 正常最终回答：累计 final_output + 进历史（供下一轮指代绑定）
        final_output = (final_output + "\n\n" + clean_text).strip() if final_output else clean_text
        store.append({"role": "assistant", "content": clean_text})
        # 🔥 called_tools 已按轮即时推送（阶段结论归属各轮），此处不再攒批补发
        break
    else:
        logger.warning(f"达到最大工具调用轮次 {MAX_TOOL_ROUNDS}，强制截断")
        # 🔥 2026 最佳实践：轮次耗尽时输出「部分完成 + 下一步」标记
        # 不关工具（避免 LLM 混乱），只引导输出已完成和下一步
        try:
            store.append({
                "role": "user",
                "content": (
                    f"你已经达到了工具调用轮次上限（{MAX_TOOL_ROUNDS} 轮），任务可能未完全完成。\n"
                    f"请输出一次完整的最终回答，包含以下两部分：\n"
                    f"1. **已完成的内容**：你已经成功完成了哪些工作（如有产出，告知用户文件路径）\n"
                    f"2. **未完成/需要继续的内容**：还需要做什么才能完成任务，以及用户如何继续（如需用户决策，直接以文本提问）\n"
                    f"不要恐慌，部分完成是正常的。如实告诉用户当前进展即可。"
                ),
            })
            # 🟢 允许 LLM 以文本提问方式请用户决定是否继续（无 ask_user 工具）
            stream = llm.stream_chat_with_tools(
                messages=store.get_all(),
                tools=tool_schemas,
                max_tokens=2000,
                # 🔥 与主循环一致：Agent 待遇（reasoning_effort=max）
                reasoning_effort="max",
                thinking={"type": "enabled"},
            )
            _reasoning_buf = ""
            async for chunk in stream:
                if chunk.startswith("#content"):
                    if _reasoning_buf:
                        await push_thought(_reasoning_buf, round=MAX_TOOL_ROUNDS + 1)
                        _reasoning_buf = ""
                    await push_content(chunk[8:], is_streaming=True, round=MAX_TOOL_ROUNDS + 1)
                elif chunk.startswith("#reasoning"):
                    _reasoning_buf += chunk[10:]
                    if len(_reasoning_buf) >= REASONING_FLUSH_CHARS:
                        await push_thought(_reasoning_buf, round=MAX_TOOL_ROUNDS + 1)
                        _reasoning_buf = ""
            if _reasoning_buf:
                await push_thought(_reasoning_buf, round=MAX_TOOL_ROUNDS + 1)
            response = llm._stream_result
            final_output = response.content if hasattr(response, 'content') else str(response)
            # 🔥 轮次耗尽响应同样 append → 进入 conversation_history，
            # 否则下一轮 LLM 看不到自己提议的"下一步"（如"需要我继续执行 reverse_import 吗"）。
            if final_output and final_output.strip():
                store.append({"role": "assistant", "content": final_output})
        except Exception:
            final_output = f"任务已完成部分内容，但达到工具调用上限（{MAX_TOOL_ROUNDS}轮）。您可以继续描述需求，Agent 将在下一轮继续执行。"
            await push_content(f"\n{final_output}\n")

    logger.info(f"✅ Agent 完成: {len(final_output)} 字, {tool_calls_made} 次工具调用")

    # 🔥 会话事件流：记录轮次结束（status/final_output）。
    # 对话消息（assistant）由 ws_agent → project_context 统一写入事件流，
    # 这里只补轮次生命周期，不重复记录 assistant/message。
    if event_log:
        event_log.record_turn_end(status="completed", final_output=final_output)

    if _owns_ctx:
        # 独立调用自建上下文 → 手动清理；RunContext 模式由 __aexit__ 统一清理
        set_current_event_log(None)
        set_current_guard(None)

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
                audit_line = f"🔍 最终审计: {final_audit.summary}"
                await push_content(audit_line)
                # 🔥 审计结果进入消息链 → 下一轮 LLM 可关联（用户"修复这两个低级问题"
                # 等指代）。只推给前端不 append 的话，锚点提取不到 → 答非所问。
                store.append({"role": "assistant", "content": audit_line})
                for issue in final_audit.high_issues[:2]:
                    issue_line = f"  ⚠️ [{issue.dimension.value}] {issue.summary}"
                    await push_content(issue_line)
                    store.append({"role": "assistant", "content": issue_line})
            elif final_audit.issues:
                audit_line = f"✅ 质量检查: {final_audit.summary}"
                await push_content(audit_line)
                # 🔥 同上：审计摘要进历史（含问题数量与维度），供用户指代时绑定
                store.append({"role": "assistant", "content": audit_line})
        except Exception as e:
            logger.debug(f"最终审计失败: {e}")

    # 🔥 净化对话历史（工具轮中间消息 → 摘要替代，避免污染下一轮上下文）
    from app.langgraph_agent.message_compactor import estimate_tokens as _est_tokens
    this_turn_msgs = store.get_all()[msg_count_before:]
    new_history = _build_conversation_history(
        conversation_history, user_input, this_turn_msgs,
        tool_calls_log=tool_calls_log,
    )

    # 🔥 历史压缩阈值：对齐模型上下文窗口的 50%（而非固定 5000 token）。
    # 只有历史真正逼近上下文上限时才蒸馏为摘要，短对话的消息链完整透传，
    # 保证「LLM 知道发生了什么」。
    # 🔥 V4 全系 1M 上下文：移除 128K 残留上限，阈值随窗口放宽（与 compactor 一致）。
    try:
        from app.core.llm_config import llm_config
        MAX_HISTORY_TOKENS = int(llm_config.get_context_length(model) * 0.5)
    except Exception:
        MAX_HISTORY_TOKENS = 32_000  # 兜底（128K 窗口的 25%）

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
        # 🔥 保留最后一段完整消息链：从最后一个非 tool 消息起保留，
        # 确保 tool 消息必有配对的 assistant(tool_calls)，避免压缩截断产生
        # 孤儿 tool 消息导致 DeepSeek API 400（官方要求 tool 轮次消息链完整）。
        keep_from = len(new_history)
        for i in range(len(new_history) - 1, -1, -1):
            if new_history[i].get("role") != "tool":
                keep_from = i
                break
        old_entries = new_history[:keep_from]
        new_history = new_history[keep_from:]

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



