#!/usr/bin/env python3
"""轨迹分析脚本 — Lakeview 轻量版（对齐 trae-agent lake_view 的语义标签思想）

读取 Agent 会话事件流（.novelai/agent/events/{session_id}.jsonl），
派生轨迹后输出人类可读的执行报告；兼容旧轨迹 JSON 文件。

事件流是唯一事实源（对齐 dsh「模型可见即已记录」）：
- 会话事件流 append-only 落盘，trajectory 是其派生视图
- LLM 请求/响应、工具调用、对话消息全部可从事件流重建

功能：
1. 概要：session / 模型 / 成败 / 耗时 / token
2. 步骤时间线：LLM 决策链 + 工具执行交错，带规则语义标签
3. 工具统计：调用次数 / 失败清单 / 耗时 TOP
4. Token 统计：总消耗 / 缓存命中率
5. prompt 指纹：每一发是哪版 system / 哪几段进了视野（改动前后能不能对比，看这一栏）

语义标签用规则映射（零 LLM 成本、确定性）——trae 用独立 LLM 打标签，
此处以工具名映射等价标签，避免每次分析产生额外 API 成本。

用法：
    python scripts/analyze_trajectory.py <events.jsonl | trajectory.json> [--timeline N]
"""
import sys
import json
import argparse
from collections import Counter
from pathlib import Path

# 让脚本可在仓库任意位置运行
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# 工具 → 语义标签（规则映射，对齐 trae lake_view 标签思想）
TOOL_TAGS = {
    "read_file": "📖 阅读",
    "glob": "📖 阅读",
    "grep": "📖 阅读",
    "search": "🔎 检索",
    "extract_chapter_l1": "🔎 检索",
    "write_file": "✍️ 写作",
    "edit_file": "✍️ 写作",
    "json_edit": "✍️ 写作",
    "deslop_chapter": "🔍 审查",
    "analyze_structure": "🔍 审查",
    "scan_market": "📊 分析",
    "write_short_story": "🚀 流程",
    "reverse_import": "🛠️ 维护",
    "task_done": "🏁 完成",
}


def load_trajectory(path: Path) -> dict:
    """加载轨迹数据：事件流（.jsonl）派生 / 旧轨迹 JSON 兼容"""
    # 事件流：每行一条事件 → 派生 trajectory
    first_line = path.read_text(encoding="utf-8").splitlines()
    if first_line and first_line[0].strip():
        try:
            first = json.loads(first_line[0])
            if isinstance(first, dict) and "type" in first:
                from app.langgraph_agent.event_log import SessionEventLog
                return SessionEventLog(path, path.stem).trajectory()
        except json.JSONDecodeError:
            pass
    # 旧轨迹 JSON 文件（历史数据兼容）
    return json.loads(path.read_text(encoding="utf-8"))


def print_summary(data: dict, path: Path) -> None:
    print("=" * 70)
    print("Agent 轨迹报告")
    print("=" * 70)
    print(f"  文件:     {path}")
    print(f"  会话:     {data.get('session_id', '?')}")
    print(f"  任务:     {(data.get('task') or '?')[:80]}")
    print(f"  模型:     {data.get('model', '?')}")
    print(f"  结果:     {'✅ 成功' if data.get('success') else '❌ 失败/未完成'}")
    print(f"  工具调用: {data.get('tool_call_count', 0)} 次")
    interactions = data.get("llm_interactions", [])
    print(f"  LLM 调用: {len(interactions)} 次")
    steps = data.get("agent_steps", [])
    print(f"  工具步骤: {len(steps)} 次")
    final = data.get("final_result") or ""
    if final:
        print(f"  最终结果: {final[:100]}{'…' if len(final) > 100 else ''}")


def print_timeline(data: dict, max_steps: int) -> None:
    """步骤时间线：LLM 决策 + 工具执行交错"""
    print("\n" + "-" * 70)
    print("步骤时间线（LLM 决策链 + 工具执行）")
    print("-" * 70)

    steps = data.get("agent_steps", [])
    for s in steps[:max_steps]:
        num = s.get("step_number", "?")
        state = s.get("state", "?")
        ts = (s.get("timestamp") or "")[11:19]
        calls = s.get("tool_calls") or []
        results = s.get("tool_results") or []
        for call, res in zip(calls, results):
            name = call.get("name", "?")
            tag = TOOL_TAGS.get(name, "⚙️ 其他")
            dur = res.get("duration_ms")
            dur_txt = f"{dur:.0f}ms" if isinstance(dur, (int, float)) else "?"
            ok_txt = "✅" if res.get("success") else "❌"
            result = (res.get("result") or "")[:60].replace("\n", " ")
            err = (res.get("error") or "")[:60]
            print(f"  #{num:>2} [{ts}] {tag} {name}")
            print(f"        {ok_txt} {dur_txt} | {result or err}")
        if s.get("error"):
            print(f"  #{num:>2} [ERROR] {s['error'][:100]}")

    # 展示 LLM 交互摘要（轮次 + 是否调用工具）
    interactions = data.get("llm_interactions", [])
    if interactions and not steps:
        print("  （无工具步骤，纯对话/查询）")
    for i, it in enumerate(interactions[:max_steps]):
        resp = it.get("response", {})
        tcs = resp.get("tool_calls") or []
        tool_names = ", ".join(tc.get("name", "?") for tc in tcs) if tcs else "无"
        content = (resp.get("content") or "")[:50].replace("\n", " ")
        print(f"  LLM#{i + 1}: 工具[{tool_names}] | {content}")


def print_tool_stats(data: dict) -> None:
    """工具调用统计 + 失败清单"""
    print("\n" + "-" * 70)
    print("工具统计")
    print("-" * 70)
    counter = Counter()
    failures = []
    durations = {}

    for s in data.get("agent_steps", []):
        for res in s.get("tool_results") or []:
            name = res.get("name", "?")
            counter[name] += 1
            if not res.get("success"):
                failures.append((name, (res.get("error") or "")[:80]))
            dur = res.get("duration_ms")
            if isinstance(dur, (int, float)):
                durations.setdefault(name, []).append(dur)

    for name, count in counter.most_common():
        durs = durations.get(name, [])
        avg = f"{sum(durs) / len(durs):.0f}ms" if durs else "-"
        print(f"  {name:<20} ×{count:<4} 平均耗时 {avg}")

    if failures:
        print("\n  ❌ 失败调用:")
        for name, err in failures[:10]:
            print(f"    - {name}: {err}")

    if not counter:
        print("  （无工具调用）")


def print_token_stats(data: dict) -> None:
    """Token 统计 + 缓存命中率"""
    print("\n" + "-" * 70)
    print("Token 统计")
    print("-" * 70)
    prompt = completion = hit = miss = 0
    for it in data.get("llm_interactions", []):
        usage = (it.get("response") or {}).get("usage") or {}
        prompt += usage.get("prompt_tokens") or 0
        completion += usage.get("completion_tokens") or 0
        hit += usage.get("cache_hit_tokens") or 0
        miss += usage.get("cache_miss_tokens") or 0
    total = prompt + completion
    rate = hit / (hit + miss) * 100 if (hit + miss) > 0 else 0
    print(f"  总 token: {total:,}（prompt {prompt:,} + completion {completion:,}）")
    if hit + miss > 0:
        print(f"  缓存命中: {hit:,} / {hit + miss:,}（{rate:.1f}%）")


def print_prompt_stamps(data: dict) -> None:
    """prompt 指纹分布：这一会话里的每一发请求分别是**哪版 prompt** 打的。

    为什么需要这个读者：`prompt` 进了事件流之后，如果没有一处把它念出来，
    那这一格就又变成"有产地、零消费者"——本仓点过名的那族病。有了这一栏，
    改一句 prompt 之后"作者体感变好了吗"第一次可以按版本切分，而不是拿
    一整段会话（前后混着两版 system）说"上线了，感觉更顺"。

    四档 origin 各自分开数，**不许合并成"未知"**：
    · `registry` — 正常渲染的主 Agent 那一支
    · `delegated` — 子运行那一支（面向作者的对话准则对它全是误导，所以是另一版模板）
    · `fallback` — 渲染失败发了硬编码回退（这是事故，不是"版本未知"）
    · `unrecorded` — 埋点之前的旧会话，或压根不在 agent 运行内

    ⚠️ 射程边界（真数据跑出来才发现的，别把它读成"这次会话没发请求"）：这里数的是
    `trajectory()["llm_interactions"]`，而那条视图**只收配上响应的请求**。
    取消、超窗重试那类"发出去没回话"的请求带着号，却不在这份视图里 ——
    它们没产生任何行为，按"改动前后对比"算本来就该排除；但要说清楚，
    不然零交互时念出来的"没有 LLM 请求记录"是一句假话。
    """
    print("\n" + "-" * 70)
    print("prompt 指纹")
    print("-" * 70)
    interactions = data.get("llm_interactions", []) or []
    origins: Counter = Counter()
    systems: Counter = Counter()
    bodies: Counter = Counter()
    sections: Counter = Counter()
    dropped: Counter = Counter()
    for it in interactions:
        stamp = it.get("prompt") or {}
        origin = str(stamp.get("origin") or "unrecorded")
        origins[origin] += 1
        if origin == "unrecorded":
            continue
        systems[str(stamp.get("system") or "?")] += 1
        for name in stamp.get("bodies") or []:
            bodies[str(name)] += 1
        for name in stamp.get("sections") or []:
            sections[str(name)] += 1
        for name in stamp.get("dropped") or []:
            dropped[str(name)] += 1

    if not interactions:
        print("  （这一份折叠视图里没有一条「配上响应的」LLM 请求，见上面那段射程边界）")
        return
    for origin, count in origins.most_common():
        note = {
            "registry": "正常渲染",
            "delegated": "子运行那一支模板",
            "fallback": "❌ 渲染失败，发的是硬编码回退",
            "unrecorded": "埋点之前的旧会话 / 不在 agent 运行内",
        }.get(origin, "")
        print(f"  {origin:<11} ×{count:<4} {note}")
    for system, count in systems.most_common():
        print(f"  system    {system:<28} ×{count}")
    if bodies:
        print("  能力正文  " + "、".join(f"{k}×{v}" for k, v in bodies.most_common()))
    if sections:
        print("  注入段    " + "、".join(f"{k}×{v}" for k, v in sections.most_common()))
    if dropped:
        print("  声明了却没渲染出来：" + "、".join(f"{k}×{v}" for k, v in dropped.most_common()))
    if origins.get("unrecorded"):
        print(f"  ⚠️ 其中 {origins['unrecorded']} 发没有指纹——它们不能参与"
              "「改动前后对比」，把它们算进任何一侧都会把结论稀释成猜测。")


def main() -> None:
    parser = argparse.ArgumentParser(description="轨迹分析脚本（Lakeview 轻量版）")
    parser.add_argument("file", help="轨迹 JSON 文件路径")
    parser.add_argument("--timeline", type=int, default=50, help="时间线显示的最大步骤数")
    args = parser.parse_args()

    path = Path(args.file)
    if not path.exists():
        print(f"❌ 轨迹文件不存在: {path}")
        sys.exit(1)

    data = load_trajectory(path)
    print_summary(data, path)
    print_timeline(data, args.timeline)
    print_tool_stats(data)
    print_token_stats(data)
    print_prompt_stamps(data)
    print("\n" + "=" * 70)


if __name__ == "__main__":
    main()
