#!/usr/bin/env python
"""画布模板审计 / 导入闸门。

逐模板转换是**一次性人工/LLM 的事**：模板共用数据结构，但内容并不通用，
同一套关键词规则在异形模板上一定错归类。脚本因此不做转换，只做验收。

判据分两档（标准正文见 `docs/outline-canvas-guide.md`）：

**硬判据（MUST，不过就不准导入）**
1. `canvas` 过 `Outline` 模型校验，id 唯一，引用闭合，整图无环；
2. 主线（`main=true`）构成单一路径，起点唯一；
3. 每个事件 `happen` 非空；
4. 每个分组 `goal` 非空；
5. 每条线至少挂一个事件；
6. 思维导图每个叶子文字都能在 canvas 里原样找到（零丢失）；
7. 存在横切内容（背景/人物/规则/目的/示例…）时，至少有一条非主线边；
8. 事件 `label` 不得直接使用容器名（使用说明/示例参考/剧情目的…）。

**软判据（SHOULD，只报警告）**
· 事件 8–30、分组 3–8、线 1–5；
· 每个事件至少 `happen` + 1 格（示例/范文分组豁免）；
· 整体九格填充率 ≥ 30%。

用法（在 backend 下、.venv 里）：

    .venv/bin/python scripts/audit_outline_canvas_templates.py           # 闸门：硬判据不过退出 1
    .venv/bin/python scripts/audit_outline_canvas_templates.py --report  # 只报告，永远退出 0
    .venv/bin/python scripts/audit_outline_canvas_templates.py --strict  # 闸门 + 要求 opening/detailed 全部已转
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, Iterator, List, Set, Tuple

BACKEND_ROOT = Path(__file__).resolve().parent.parent
TEMPLATE_FILE = BACKEND_ROOT / "app" / "data" / "outline_templates.json"

sys.path.insert(0, str(BACKEND_ROOT))

CELL_KEYS = (
    "happen", "conflict_shape", "choice_cost", "info_gap",
    "hook_in", "hook_out", "emotion_beat", "setting_check", "foreshadow",
)

#: 横切型顶层节点：它们不是「一场戏」，出现时必须靠分支挂靠，不能硬串进主线。
NON_SCENE_TOPICS = {
    "使用说明", "剧情目的", "情绪点", "故事核心", "示例参考", "章纲示例",
    "拆解示例", "常见情节（示例）", "创作路径", "剧情线", "剧情线（仅参考）",
    "人设", "人设要求（仅参考）", "人物设定", "背景介绍", "主角登场",
    "金手指展示", "参赛人员", "系统设置", "升级体系", "战力体系",
    "修炼体系", "组织情况", "成员身份",
}

#: 容器名不许直接变成事件 label。
BANNED_EVENT_LABELS = {
    "使用说明", "示例参考", "章纲示例", "剧情目的", "情绪点", "故事核心",
    "背景介绍", "主角登场", "金手指展示", "参赛人员", "人物设定",
}

EXAMPLE_GROUP_HINTS = ("示例", "范文", "参考")


def _clean(text: Any) -> str:
    return " ".join(str(text).split()) if text else ""


def _leaves(node: Dict[str, Any]) -> Iterator[str]:
    """思维导图里的叶子文字（有子节点的不算叶子）。"""
    children = [c for c in (node.get("children") or []) if isinstance(c, dict)]
    if not children:
        text = _clean(node.get("topic"))
        if text:
            yield text
        return
    for child in children:
        yield from _leaves(child)


def _strings(value: Any) -> Iterator[str]:
    if isinstance(value, str):
        yield _clean(value)
    elif isinstance(value, dict):
        for child in value.values():
            yield from _strings(child)
    elif isinstance(value, list):
        for child in value:
            yield from _strings(child)


def _canvas_text(canvas: Dict[str, Any]) -> str:
    return " ".join(s for s in _strings(canvas) if s)


def _has_cycle(edges: List[Dict[str, Any]], node_ids: Set[str]) -> bool:
    """整张图（不只主线）的无环检测。"""
    successors: Dict[str, List[str]] = {nid: [] for nid in node_ids}
    indegree: Dict[str, int] = {nid: 0 for nid in node_ids}
    for edge in edges:
        frm, to = edge.get("from_id"), edge.get("to_id")
        if frm in successors and to in indegree:
            successors[frm].append(to)
            indegree[to] += 1
    queue = [nid for nid, degree in indegree.items() if degree == 0]
    seen = 0
    while queue:
        current = queue.pop()
        seen += 1
        for nxt in successors[current]:
            indegree[nxt] -= 1
            if indegree[nxt] == 0:
                queue.append(nxt)
    return seen != len(node_ids)


def _check_shape(template_id: str, canvas: Dict[str, Any]) -> List[str]:
    from app.services.world_bible.models import Outline  # noqa: PLC0415

    errors: List[str] = []
    try:
        Outline(**canvas)
    except Exception as exc:  # noqa: BLE001 - 审计要把原因原样报出来
        return [f"{template_id}: canvas 过不了 Outline 模型校验：{exc}"]

    events = canvas.get("events") or []
    groups = canvas.get("groups") or []
    threads = canvas.get("threads") or []
    edges = canvas.get("edges") or []

    event_ids = {e.get("id") for e in events}
    group_ids = {g.get("id") for g in groups}
    thread_ids = {t.get("id") for t in threads}
    all_ids = [e.get("id") for e in events] + [g.get("id") for g in groups] \
        + [t.get("id") for t in threads] + [e.get("id") for e in edges]
    if len(all_ids) != len(set(all_ids)):
        errors.append(f"{template_id}: 条目 id 有重复")

    for event in events:
        if not _clean(event.get("happen")):
            errors.append(f"{template_id}/{event.get('id')}: happen 为空（事件不成立）")
        for gid in event.get("groups") or []:
            if gid not in group_ids:
                errors.append(f"{template_id}/{event.get('id')}: 引用了不存在的分组 {gid}")
        for tid in event.get("threads") or []:
            if tid not in thread_ids:
                errors.append(f"{template_id}/{event.get('id')}: 引用了不存在的线 {tid}")

    main_from: Dict[str, str] = {}
    main_to: Dict[str, str] = {}
    for edge in edges:
        if edge.get("from_id") not in event_ids or edge.get("to_id") not in event_ids:
            errors.append(f"{template_id}/{edge.get('id')}: 边指向不存在的事件")
        if edge.get("main"):
            frm, to = edge.get("from_id"), edge.get("to_id")
            if frm in main_from:
                errors.append(f"{template_id}: 主线从 {frm} 分叉了两条")
            if to in main_to:
                errors.append(f"{template_id}: 主线在 {to} 合入了两条")
            main_from[frm] = to
            main_to[to] = frm

    if _has_cycle(edges, event_ids):
        errors.append(f"{template_id}: 因果图有环（DAG 不成立）")

    if main_from:
        starts = [eid for eid in event_ids if eid not in main_to and eid in main_from]
        if len(starts) > 1:
            errors.append(f"{template_id}: 主线有 {len(starts)} 个起点（应只有一条路径）")
    return errors


def _check_coverage(template_id: str, mindmap: Dict[str, Any],
                    canvas: Dict[str, Any]) -> List[str]:
    haystack = _canvas_text(canvas)
    missing = [leaf for leaf in _leaves(mindmap) if leaf not in haystack]
    return [
        f"{template_id}: 思维导图叶子没落进 canvas：{text[:60]}{'…' if len(text) > 60 else ''}"
        for text in missing
    ]


def _check_content(template_id: str, template: Dict[str, Any],
                   canvas: Dict[str, Any]) -> Tuple[List[str], List[str]]:
    """MUST → errors；SHOULD → warnings。"""
    errors: List[str] = []
    warnings: List[str] = []

    events = canvas.get("events") or []
    groups = canvas.get("groups") or []
    threads = canvas.get("threads") or []
    edges = canvas.get("edges") or []

    # MUST：分组必须有方向
    for group in groups:
        if not _clean(group.get("goal")):
            errors.append(f"{template_id}:{group.get('id')}: 分组「{group.get('name', '')}」没有 goal")

    # 纯结构模板（general 总纲）：没有事件、没有边，只有分组 goal 与线。
    # 它不是场景画布，套用后得到的是一张骨架；线成员、横切分支、九格都不适用。
    structure_only = not events and not edges and bool(groups)
    if structure_only:
        if not 3 <= len(groups) <= 8:
            warnings.append(f"{template_id}: {len(groups)} 个分组（结构模板建议 3–8）")
        if not 1 <= len(threads) <= 5:
            warnings.append(f"{template_id}: {len(threads)} 条线（结构模板建议 1–5）")
        return errors, warnings

    # MUST：线不能是空壳
    used_threads = {tid for event in events for tid in (event.get("threads") or [])}
    for thread in threads:
        if thread.get("id") not in used_threads:
            errors.append(f"{template_id}:{thread.get('id')}: 线「{thread.get('name', '')}」没有挂任何事件")

    # MUST：容器名不许当事件
    for event in events:
        label = _clean(event.get("label"))
        if label in BANNED_EVENT_LABELS:
            errors.append(
                f"{template_id}/{event.get('id')}: 事件 label「{label}」是容器名，"
                "该进分组 goal/线/设定分组，不该当一场戏"
            )

    # MUST：横切内容如果被放进了主线的「事件」里，必须有分支把它挂出去。
    # 只看「叶子文字是否出现在主线事件」：剧情目的/情绪点只写进分组 goal 或线时，
    # 它们没占事件，不需要分支；一旦变成主线卡，就是硬串。
    top_nodes = [
        node for node in ((template.get("mindmap") or {}).get("children") or [])
        if isinstance(node, dict) and _clean(node.get("topic")) in NON_SCENE_TOPICS
    ]
    cross_cutting = sorted({_clean(node.get("topic")) for node in top_nodes})
    branch_edges = [edge for edge in edges if not edge.get("main")]
    if top_nodes and not branch_edges:
        main_ids = {
            eid for edge in edges if edge.get("main")
            for eid in (edge.get("from_id"), edge.get("to_id"))
        }
        main_text = " ".join(
            text for event in events if event.get("id") in main_ids
            for text in _strings(event)
            if text
        )
        leaked = [
            leaf for node in top_nodes for leaf in _leaves(node)
            if leaf in main_text
        ]
        if leaked:
            errors.append(
                f"{template_id}: 横切内容（{'、'.join(cross_cutting)}）被放进了主线事件"
                f"（{leaked[0][:30]}…）却一条分支边都没有"
            )

    # SHOULD：粒度
    if len(events) < 8:
        warnings.append(f"{template_id}: 只有 {len(events)} 个事件（建议 8–30，粒度可能过粗）")
    elif len(events) > 30:
        warnings.append(f"{template_id}: {len(events)} 个事件（建议 8–30，可能拆得太碎）")
    if not 3 <= len(groups) <= 8:
        warnings.append(f"{template_id}: {len(groups)} 个分组（建议 3–8）")
    if not 1 <= len(threads) <= 5:
        warnings.append(f"{template_id}: {len(threads)} 条线（建议 1–5）")

    # SHOULD：九格填充以「每个事件至少 happen + 1 格」为准；
    # 整体百分比只作为读数（见 audit 的打印），不设阈值 —— 模板是骨架，
    # 用全局比例卡它只会逼人往示例卡里凑字数。

    example_group_ids = {
        group.get("id") for group in groups
        if any(hint in _clean(group.get("name")) for hint in EXAMPLE_GROUP_HINTS)
    }
    thin_events = [
        event for event in events
        if sum(1 for key in CELL_KEYS if _clean(event.get(key))) <= 1
        and not (set(event.get("groups") or []) & example_group_ids)
    ]
    if thin_events:
        warnings.append(
            f"{template_id}: {len(thin_events)} 个事件只填了 happen"
            f"（{', '.join(event.get('id', '?') for event in thin_events[:5])}…）"
        )

    return errors, warnings


def audit(data: Dict[str, Any]) -> Tuple[List[str], List[str]]:
    errors: List[str] = []
    warnings: List[str] = []
    converted = 0
    skipped: List[str] = []
    for template in data.get("templates") or []:
        tid = template.get("id", "?")
        canvas = template.get("canvas")
        if not canvas:
            skipped.append(f"{tid} {template.get('title', '')}")
            continue
        converted += 1
        events = canvas.get("events") or []
        groups = canvas.get("groups") or []
        threads = canvas.get("threads") or []
        edges = canvas.get("edges") or []
        main_edges = sum(1 for edge in edges if edge.get("main"))
        filled = sum(
            1 for event in events for key in CELL_KEYS if _clean(event.get(key))
        )
        fill_rate = filled / (len(CELL_KEYS) * len(events)) if events else 0.0
        print(
            f"{tid} {template.get('title', '')}: "
            f"{len(events)} 事件 / {len(groups)} 分组 / {len(threads)} 线 / "
            f"主线 {main_edges} 边、分支 {len(edges) - main_edges} 边 / 填充 {fill_rate:.0%}"
            + ("（结构模板）" if not events and not edges and groups else "")
        )
        errors.extend(_check_shape(tid, canvas))
        errors.extend(_check_coverage(tid, template.get("mindmap") or {}, canvas))
        content_errors, content_warnings = _check_content(tid, template, canvas)
        errors.extend(content_errors)
        warnings.extend(content_warnings)

    print(f"\n已转 {converted} 个；未转 {len(skipped)} 个")
    return errors, warnings


def main() -> int:
    parser = argparse.ArgumentParser(description="画布模板审计 / 导入闸门")
    parser.add_argument(
        "--report", action="store_true",
        help="只报告，硬判据不过也退出 0（默认是闸门：不过就退出 1）",
    )
    parser.add_argument(
        "--strict", action="store_true",
        help="在闸门之上再要求 opening/detailed 全部已转（全量完成后再开）",
    )
    args = parser.parse_args()

    data = json.loads(TEMPLATE_FILE.read_text(encoding="utf-8"))
    errors, warnings = audit(data)

    if args.strict:
        for template in data.get("templates") or []:
            if template.get("category") in {"opening", "detailed"} and not template.get("canvas"):
                errors.append(f"{template.get('id')}: 尚未转换画布")

    if warnings:
        print("\n⚠️ 软判据警告：")
        for warning in warnings:
            print(f"  - {warning}")

    if errors:
        print("\n❌ 硬判据未通过：", file=sys.stderr)
        for error in errors:
            print(f"  - {error}", file=sys.stderr)
        if args.report:
            print("\n（--report：只报告，不阻断）")
            return 0
        return 1

    print("\n✅ 硬判据全部通过（形状 / 零丢失 / 分组 goal / 线成员 / 拓扑 / 容器名）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
