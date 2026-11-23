"""文风层：这本书的"调子"是什么，以及最近有没有偏离它。

只有一个产地：`baseline`（投影）。它**不写盘、不调模型、不改稿** ——
这三件事由封条钉住（`tests/test_style_baseline.py` 的 S 组），理由记在
`docs/creation-scenarios.md` §6.12：文风是品味判断，品味判断今天没有误报率数据，
而一次不该发生的改写比一次没发生的检查贵得多。
"""

from app.services.style.baseline import (
    METRICS,
    STEPS,
    ChapterStyle,
    StyleBaseline,
    StyleDrift,
    baseline_to_prompt,
    chapter_metrics,
    compute_style_baseline_from_chapters,
    drift_line,
    drift_phrase,
    drifts_for_chapter,
    style_snapshot,
    tone_sentence,
)

__all__ = [
    "METRICS",
    "STEPS",
    "ChapterStyle",
    "StyleBaseline",
    "StyleDrift",
    "baseline_to_prompt",
    "chapter_metrics",
    "compute_style_baseline_from_chapters",
    "drift_line",
    "drift_phrase",
    "drifts_for_chapter",
    "style_snapshot",
    "tone_sentence",
]
