#!/usr/bin/env python3
"""
LangSmith 诊断工具 — 拉取最近一次 Agent 对话 trace 并自动分析 (v3 单核架构)

运行方式：
  1. 正常执行一次 Agent 对话（通过前端或 API）
  2. cd backend && .venv/bin/python tests/diagnose_last_run.py

架构 (v3):
  START → agent_node (单LLM + 工具使用循环) → output → END
  工具: glob / grep / read_file / write_file / search / ask_user

输出：
  - trace 整体耗时 / session_id
  - 每个 span 的耗时 + 状态（成功/失败/异常）
  - 自动识别问题：Agent 状态 failed、工具调用报错、LLM 超时、
    达到最大工具轮次、工具调用过多/过少、耗时异常
"""

import os
import json
import sys
from pathlib import Path
from dataclasses import dataclass, field
from typing import List, Optional

# 显式加载 backend/.env
from dotenv import load_dotenv
_ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(_ENV_PATH)


# ---------------------------------- helpers ----------------------------------
def _section(t: str) -> None:
    print(f"\n{'─'*60}\n  {t}\n{'─'*60}")


@dataclass
class SpanSummary:
    name: str
    duration_ms: float = 0
    status: str = "ok"          # ok | error | timeout | empty
    error_msg: str = ""
    input_summary: str = ""     # 关键输入参数
    output_summary: str = ""    # 关键输出结果
    children: List["SpanSummary"] = field(default_factory=list)


# ============================================================================
# step 1: 从 LangSmith 拉最近一次 trace
# ============================================================================
def fetch_latest_trace(project: str = "ainovel-backend") -> dict:
    """拉取项目最新一条运行的 trace"""
    from langsmith import Client
    client = Client()

    # 获取最近的 runs（根级别，按时间倒序）
    try:
        runs = list(client.list_runs(
            project_name=project,
            is_root=True,
            limit=3,
        ))
    except Exception:
        # fallback: is_root 可能不被旧 SDK 支持
        runs = list(client.list_runs(
            project_name=project,
            limit=5,
        ))
        # 手动过滤根 runs
        runs = [r for r in runs if getattr(r, 'parent_run_id', None) is None]

    if not runs:
        print("⚠️ 未找到任何 trace。请先执行一次 Agent 对话。")
        return {}

    # 取最新一条
    runs.sort(key=lambda r: str(r.start_time) if r.start_time else "", reverse=True)
    latest = runs[0]
    trace_id = str(latest.trace_id) if hasattr(latest, 'trace_id') else str(latest.id)

    # 拉取此 trace 下所有子 spans
    # 🔥 不使用 LangSmith API filter（反斜杠转义在不同SDK版本下不稳定）
    # 改为拉取最近 50 条 runs 后在 Python 侧按 trace_id 过滤
    try:
        all_spans = list(client.list_runs(project_name=project, limit=50))
        all_spans = [r for r in all_spans if str(getattr(r, 'trace_id', '')) == trace_id]
    except Exception:
        all_spans = [latest]  # 降级：只显示根 span

    return {
        "trace_id": trace_id,
        "trace_url": f"https://smith.langchain.com/trace/{trace_id}",
        "start_time": str(latest.start_time) if hasattr(latest, 'start_time') else "?",
        "total_duration_ms": _extract_duration(latest),
        "spans": _build_span_tree(all_spans, trace_id),
    }


# ============================================================================
# step 2: 解析 span tree
# ============================================================================
def _extract_duration(run) -> float:
    """提取总耗时 ms"""
    try:
        end = run.end_time
        start = run.start_time
        if end and start:
            return (end - start).total_seconds() * 1000
    except Exception:
        pass
    return 0


def _parse_span(run) -> SpanSummary:
    name = run.name or "unnamed"
    duration = 0
    try:
        if run.end_time and run.start_time:
            duration = (run.end_time - run.start_time).total_seconds() * 1000
    except Exception:
        pass

    error = str(run.error) if getattr(run, 'error', None) else ""
    status = "ok"
    if error:
        if "timeout" in error.lower() or "timed out" in error.lower():
            status = "timeout"
        else:
            status = "error"

    # 提取关键输入
    input_data = getattr(run, 'inputs', {}) or {}
    if isinstance(input_data, dict):
        inp = input_data.get('instruction', '') or input_data.get('user_input', '')
        if inp:
            inp = str(inp)[:100]
    else:
        inp = str(input_data)[:100]

    # 提取关键输出
    output_data = getattr(run, 'outputs', {}) or {}
    if isinstance(output_data, dict):
        # v3: agent_node 输出
        if 'final_output' in output_data:
            fo = str(output_data.get('final_output', ''))
            status = output_data.get('status', '?')
            out = f"status={status} output={len(fo)}chars"
        elif 'status' in output_data:
            out = f"status={output_data.get('status')}"
        elif 'tool_calls' in output_data:
            out = f"{output_data.get('tool_calls')} 次工具调用"
        elif 'final_result' in output_data:
            out = f"final_result ({len(str(output_data.get('final_result', '')))} chars)"
        elif 'draft' in output_data:
            out = f"draft ({len(str(output_data.get('draft', '')))} chars)"
        elif 'score' in output_data:
            out = f"score={output_data.get('score')}"
        elif 'next_worker' in output_data:
            out = f"→ {output_data.get('next_worker')}: {output_data.get('reasoning', '')[:60]}"
        elif 'success_count' in output_data:
            out = f"{output_data.get('success_count')}/{output_data.get('total_count')} 成功"
        else:
            out = str(list(output_data.keys()))[:60] if output_data else "(无)"
    else:
        out = str(output_data)[:80]

    return SpanSummary(
        name=name,
        duration_ms=duration,
        status=status,
        error_msg=error,
        input_summary=inp,
        output_summary=out,
    )


def _build_span_tree(all_runs: list, trace_id: str) -> List[SpanSummary]:
    """构建 span 树（按 parent_run_id 关联）"""
    by_id = {}
    roots = []

    for r in all_runs:
        rid = str(r.id) if r.id else None
        if not rid:
            continue
        span = _parse_span(r)
        by_id[rid] = span

    for r in all_runs:
        rid = str(r.id) if r.id else None
        if not rid:
            continue
        pid = str(r.parent_run_id) if hasattr(r, 'parent_run_id') and r.parent_run_id else None
        if pid and pid in by_id:
            by_id[pid].children.append(by_id[rid])
        elif pid is None:
            roots.append(by_id[rid])

    return roots


# ============================================================================
# step 3: 打印诊断报告
# ============================================================================
def print_diagnosis(trace: dict):
    _section(f"Trace: {trace['trace_url']}")
    print(f"  时间: {trace['start_time']}")
    print(f"  总耗时: {trace['total_duration_ms']:.0f}ms")

    _section("Span Tree")
    # v3: 检测是否有 agent_node span（单核 Agent 架构）
    span_names = [s.name for s in trace["spans"]]
    has_agent = any("agent_node" in n.lower() for n in span_names)
    
    if not trace["spans"]:
        print("  ⚠️ 无任何 span — Agent 在初始化阶段崩溃，未进入图执行")
        # 🔥 尝试读取崩溃日志
        _crash_log = Path("/tmp/ainovel_agent_crash.json")
        if _crash_log.exists():
            try:
                crash = json.loads(_crash_log.read_text())
                print(f"  📋 最近崩溃: {crash.get('stage', '?')}")
                print(f"     session_id: {crash.get('session_id', '?')}")
                print(f"     错误: {crash.get('error', '?')[:200]}")
                print(f"     时间: {crash.get('timestamp', '?')}")
            except Exception:
                print("  ⚠️ 崩溃日志受损")
        _section("自动分析")
        print("  🔴 Agent 初始化崩溃（trace 为空，0ms）")
        print("  可能原因:")
        print("    1. get_agent_graph() 编译失败 — SQLite 连接或 schema 问题")
        print("    2. create_initial_state() 报错 — 查 state.py")
        print("    3. SSEStreamService 初始化失败")
        print(f"  或直接看 LangSmith: {trace['trace_url']}")
        return
    
    if not has_agent:
        print("  ⚠️ 无 agent_node span — 这可能是废弃架构的轨迹或子图单独运行")
        print("     （v3 架构：START → agent_node → output → END）")
    
    _print_tree(trace["spans"], indent=0)

    if not has_agent:
        print("\n  💡 提示: 最近一次真实交互的 Agent 失败请看后端日志")
        print("     grep 'Agent' logs/app_*.log | tail -5")
        return

    _section("自动分析")
    issues = analyze_spans(trace["spans"])
    if issues:
        for i in issues:
            icon = {"error": "🔴", "warning": "🟡", "timeout": "⏱️"}.get(i["level"], "⚠️")
            print(f"  {icon} [{i['span']}] {i['detail']}")
    else:
        print("  ✅ 未发现异常")


def _print_tree(spans: List[SpanSummary], indent: int = 0):
    for s in spans:
        bar = "  " * indent
        icon = {"ok": "✅", "error": "❌", "timeout": "⏱️", "empty": "⬜"}.get(s.status, "❓")
        ms = f"{s.duration_ms:.0f}ms" if s.duration_ms else "?ms"

        print(f"{bar}{icon} {s.name} ({ms})")
        if s.status != "ok":
            print(f"{bar}   ⚠️ {s.error_msg[:120]}")
        if s.input_summary:
            print(f"{bar}   in : {s.input_summary[:80]}")
        if s.output_summary:
            print(f"{bar}   out: {s.output_summary[:80]}")

        _print_tree(s.children, indent + 1)


# ============================================================================
# step 4: 自动诊断
# ============================================================================
def analyze_spans(spans: List[SpanSummary], path: str = "") -> list:
    """递归扫描 span tree，自动识别问题（v3 单核架构）"""
    issues = []

    for s in spans:
        full_name = f"{path}/{s.name}" if path else s.name

        # 规则 1: 任何 span 报错
        if s.status == "error":
            issues.append({
                "level": "error",
                "span": full_name,
                "detail": f"执行报错: {s.error_msg[:80]}",
            })

        # 规则 2: LLM 调用超时
        if s.status == "timeout":
            issues.append({
                "level": "timeout",
                "span": full_name,
                "detail": f"疑似 LLM 超时: {s.error_msg[:80]}",
            })

        # 规则 3: Agent 状态为 failed
        if "agent_node" in s.name.lower() and s.output_summary:
            if "status=failed" in s.output_summary:
                issues.append({
                    "level": "error",
                    "span": full_name,
                    "detail": f"Agent 执行失败: {s.output_summary[:80]}",
                })

        # 规则 4: 工具调用数异常（太少可能没干活，太多可能死循环）
        if "agent_node" in s.name.lower() and s.output_summary:
            # output_summary 格式: "status=completed output=XXXchars"
            # 从子节点统计工具调用数
            tool_spans = [c for c in s.children if _is_tool_span(c.name)]
            tool_count = len(tool_spans)
            if tool_count >= 18:
                issues.append({
                    "level": "warning",
                    "span": full_name,
                    "detail": f"工具调用 {tool_count} 次（接近上限 20），可能效率低或循环",
                })
            elif tool_count == 0 and s.output_summary:
                # 如果输出非空但没有工具调用，可能是纯对话 - 正常
                pass

        # 规则 5: 某个 span 耗时 > 30 秒（异常慢）
        if s.duration_ms > 30000:
            issues.append({
                "level": "warning",
                "span": full_name,
                "detail": f"耗时 {s.duration_ms:.0f}ms (>30s)，可能是模型响应慢或 prompt 过长",
            })

        # 规则 6: 工具调用报错
        if _is_tool_span(s.name) and s.status == "error":
            issues.append({
                "level": "error",
                "span": full_name,
                "detail": f"工具 '{s.name}' 执行失败: {s.error_msg[:80]}",
            })

        # 递归子节点
        issues.extend(analyze_spans(s.children, full_name))

    return issues


def _is_tool_span(name: str) -> bool:
    """判断是否是工具调用 span"""
    tool_names = {"glob", "grep", "read_file", "write_file", "search", "ask_user",
                  "search_chapters_semantic", "search_entities_events", "query_graph"}
    name_lower = name.lower()
    return any(t in name_lower for t in tool_names)


# ============================================================================
# main
# ============================================================================
def main():
    print("LangSmith 诊断 — 最近一次 Agent 对话")
    print(f"  项目: {os.environ.get('LANGCHAIN_PROJECT', '?')}")

    trace = fetch_latest_trace()
    if not trace:
        sys.exit(0)

    print_diagnosis(trace)
    print()


if __name__ == "__main__":
    main()
