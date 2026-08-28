"""unified diff 计算（对齐 DeepSeek Harness tool-fs/diff.ts 的 computeHunkDiffs）

用途：
- edit_file / write_file 每次写入前，对 before/after 生成 unified diff（3 行上下文），
  随 tool/result.meta.diffs 持久化到会话事件流——回放时逐字复现 diff 卡片。
- diff 文本超长时截断（对齐 TOOL_RESULT_MAX_CHARS 量级），避免事件流膨胀。
"""
from __future__ import annotations

import difflib
from typing import Dict

# diff 文本截断上限（字符），对齐工具结果截断量级
MAX_DIFF_CHARS = 4000


def compute_unified_diff(old_text: str, new_text: str, label: str = "file") -> str:
    """计算 unified diff（3 行上下文）；无变化返回空串"""
    if old_text == new_text:
        return ""
    diff_lines = difflib.unified_diff(
        old_text.splitlines(),
        new_text.splitlines(),
        fromfile=f"a/{label}",
        tofile=f"b/{label}",
        lineterm="",
        n=3,
    )
    diff = "\n".join(diff_lines)
    return diff[:MAX_DIFF_CHARS]


def diff_stats(diff: str) -> Dict[str, int]:
    """diff 统计：新增/删除行数（排除 +++/--- 头）"""
    added = 0
    removed = 0
    for line in (diff or "").splitlines():
        if line.startswith("+++") or line.startswith("---"):
            continue
        if line.startswith("+"):
            added += 1
        elif line.startswith("-"):
            removed += 1
    return {"added": added, "removed": removed}
