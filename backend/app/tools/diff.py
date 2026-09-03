"""unified diff 计算（对齐 DeepSeek Harness tool-fs/diff.ts 的 computeHunkDiffs）

全仓唯一的 diff 算法：章节版本差异（chapter_version_manager.read_diff /
diff_against）与任何"两份文本比一比"的需求都走这里，
避免出现第二套逐行比较逻辑（两套算法迟早算出两种结果）。

不做长度截断：diff 是"读的时候算出来的答案"，截断的答案就是错的答案。
需要控制体积的是消费方（例如给 LLM 的 message 自己裁预览），不是这里。
"""
from __future__ import annotations

import difflib
from typing import Dict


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
    return "\n".join(diff_lines)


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
