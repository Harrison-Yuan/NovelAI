#!/usr/bin/env python
"""审计画布模板（不生成任何东西）。

逐模板转换是**一次性人工/LLM 的事**：模板共用数据结构，但内容并不通用，
同一套关键词规则在异形模板上一定错归类。脚本因此退到两件确定的事：

1. **形状**：现存 `canvas` 能不能通过 `Outline` 模型校验，引用是否悬空，
   主线（`main=true`）是否仍是单一路径；
2. **零丢失**：思维导图里每个**叶子节点**的文字，必须能在 `canvas` 的某个格子里
   原样找到。找不到就是转换时丢了信息 —— 这正是上一版批量转换的病。

用法（在 backend 下、.venv 里）：

    .venv/bin/python scripts/audit_outline_canvas_templates.py
    .venv/bin/python scripts/audit_outline_canvas_templates.py --strict
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, Iterator, List

BACKEND_ROOT = Path(__file__).resolve().parent.parent
TEMPLATE_FILE = BACKEND_ROOT / "app" / "data" / "outline_templates.json"

sys.path.insert(0, str(BACKEND_ROOT))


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

    if main_from:
        starts = [eid for eid in event_ids if eid not in main_to and eid in main_from]
        if len(starts) > 1:
            errors.append(f"{template_id}: 主线有 {len(starts)} 个起点（应只有一条路径）")
        # 环检测
        for start in starts:
            seen = set()
            cursor: Any = start
            while cursor is not None:
                if cursor in seen:
                    errors.append(f"{template_id}: 主线成环（{start} 起）")
                    break
                seen.add(cursor)
                cursor = main_from.get(cursor)
                if cursor is not None and cursor not in main_from:
                    break
    return errors


def _check_coverage(template_id: str, mindmap: Dict[str, Any],
                    canvas: Dict[str, Any]) -> List[str]:
    haystack = _canvas_text(canvas)
    missing = [leaf for leaf in _leaves(mindmap) if leaf not in haystack]
    return [
        f"{template_id}: 思维导图叶子没落进 canvas：{text[:60]}{'…' if len(text) > 60 else ''}"
        for text in missing
    ]


def audit(data: Dict[str, Any]) -> List[str]:
    errors: List[str] = []
    converted = 0
    skipped: List[str] = []
    for template in data.get("templates") or []:
        tid = template.get("id", "?")
        canvas = template.get("canvas")
        if not canvas:
            skipped.append(f"{tid} {template.get('title', '')}")
            continue
        converted += 1
        mindmap = template.get("mindmap") or {}
        errors.extend(_check_shape(tid, canvas))
        errors.extend(_check_coverage(tid, mindmap, canvas))
        events = canvas.get("events") or []
        groups = canvas.get("groups") or []
        threads = canvas.get("threads") or []
        edges = canvas.get("edges") or []
        main_edges = sum(1 for edge in edges if edge.get("main"))
        print(f"{tid} {template.get('title', '')}: "
              f"{len(events)} 事件 / {len(groups)} 分组 / {len(threads)} 线 / "
              f"主线 {main_edges} 边、分支 {len(edges) - main_edges} 边")

    print(f"\n已转 {converted} 个；未转 {len(skipped)} 个")
    for line in skipped:
        print(f"  · {line}")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="审计画布模板（形状 + 零丢失）")
    parser.add_argument(
        "--strict",
        action="store_true",
        help="有任何一个模板未转也判失败（全量完成后再开）",
    )
    args = parser.parse_args()

    data = json.loads(TEMPLATE_FILE.read_text(encoding="utf-8"))
    errors = audit(data)

    if args.strict:
        for template in data.get("templates") or []:
            if template.get("category") in {"opening", "detailed"} and not template.get("canvas"):
                errors.append(f"{template.get('id')}: 尚未转换画布")

    if errors:
        print("\n❌ 审计失败：", file=sys.stderr)
        for error in errors:
            print(f"  - {error}", file=sys.stderr)
        return 1

    print("\n✅ 审计通过：形状合法，思维导图叶子零丢失")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
