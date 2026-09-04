"""工具执行与消息净化（2026 重构从 agent_node.py 拆分）

职责：
- execute_tool：统一走 registry.execute()（审批/追踪/E3 Skill 过滤），格式化结果
- sanitize_messages_for_api：清理消息链非法条目，防 DeepSeek 400
- apply_result_grading：搜索结果时间距离分级标注
"""
from typing import Any, List

from app.core.logging_config import get_logger

logger = get_logger(__name__)


def apply_result_grading(results: list) -> None:
    """对搜索结果按时间距离标注使用建议（三段分级）"""
    try:
        from app.services.project.project_context import project_context
        from app.novel_services import chapter_utils
        from app.services.search.search_result_grader import grade_search_results

        project_path = project_context.get_project_path()
        if not project_path:
            return
        chapters = chapter_utils.list_chapters(project_path)
        if not chapters:
            return

        # 结果里带的是不可变 chapter_no，分级要的是读取位置。
        # 在这现算一次 order：位置只存在 chapters.json 的数组下标里，
        # 让索引顺手存一份就是第二次真相。
        order_by_no = {c.chapter_no: c.order for c in chapters}
        for r in results:
            if isinstance(r, dict) and "order" not in r:
                r["order"] = order_by_no.get(r.get("chapter_no"))

        grade_search_results(results, chapters[-1].order)
    except Exception:
        logger.debug("搜索结果分级标注失败（不影响结果返回）", exc_info=True)


async def execute_tool(
    tool_name: str,
    arguments: dict,
    on_result=None,
) -> str:
    """执行工具并返回格式化结果

    🔥 统一走 registry.execute()：恢复审批检查 + 工具执行追踪（tracing）。
    之前直接 tool.execute() 绕过了 registry 的审批/追踪层，导致
    approval_required 与工具执行统计失效。

    Args:
        on_result: 可选回调，成功时收到原始 ToolResult。
            格式化给 LLM 看的字符串**丢掉了 data**，而编排层要判断的
            （这一轮改了哪一章）恰恰在 data 里。以前只能从入参反推文件路径
            再解析编号 —— create_chapter 没有 file_path 参数，反推直接失败，
            于是"通知前端/质量审计"整块静默跳过：AI 说建好了，作者看不见。
            让工具自己声明效果，比让编排层猜它改了什么可靠。
    """
    from app.tools.registry import get_tool_registry

    registry = get_tool_registry()
    if not registry.get(tool_name):
        available = ", ".join(sorted(t.name for t in registry.list_tools()))
        return f"错误: 工具 '{tool_name}' 不存在，可用工具: [{available}]"

    # 🔥 E3 Skill（Consumer）：能力包被禁用时拒绝执行（防绕过注入直接调用）
    from app.tools.skills import get_skill_manager
    skill_mgr = get_skill_manager()
    if not skill_mgr.is_tool_enabled(tool_name):
        skill = skill_mgr.tool_skill(tool_name)
        return f"错误: 工具 '{tool_name}' 属于能力包「{skill}」，该能力包已禁用，无法执行。"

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

        # 🔥 成功结果的结构化效果交给编排层（失败没有效果可声明）
        if on_result is not None:
            try:
                on_result(result)
            except Exception:
                # 回调出错绝不能改变工具本身的结果：LLM 看到的字符串照发
                logger.debug("execute_tool on_result 回调失败", exc_info=True)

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
        #
        # 列表**整条渲染**，不在这里砍第二刀。以前这里写死 `matches[:20]` / `results[:10]`，
        # 而工具自己已经声明了边界（grep 的 max_matches 默认 50、search_chapters 的 limit）
        # —— 渲染层比工具的声明收得更早：模型看到"在 50 处找到匹配"，明细却只有 20 条，
        # 剩下那 30 条**连落盘的机会都没有**，因为 bound_tool_result 拿到的是已经砍过的文本。
        # 体积由 `message_compactor.bound_tool_result` 一处兜：装得下原样进历史，
        # 装不下留头尾并把全文落盘给出可续读路径。第二刀不可恢复、第一刀可恢复，
        # 该只留哪一刀很清楚。
        if isinstance(data, dict):
            matches = data.get("matches")
            if matches and isinstance(matches, list) and len(matches) > 0:
                lines.append("")
                for i, m in enumerate(matches):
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
                apply_result_grading(search_results)
                lines.append("")
                for i, r in enumerate(search_results):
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
                # 与上面两条列表同理，这一刀也应收口到 bound_tool_result：read_file 是
                # 唯一自带分页的工具（offset/limit），所以它被那边豁免，这 8000 就成了
                # 它实际的体积闸门。差别在于它**申报了**：省略标记里写着少了多少字符。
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


def sanitize_messages_for_api(messages: List[Any]) -> List[Any]:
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
