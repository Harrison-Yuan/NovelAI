"""文风基线 —— 这本书的"调子"与最近有没有偏离它（投影，不落盘）

**基线的定义**：把最近若干章的正文重新量一遍，量出来的那条带。不是"上次分析说过一次"，
也不是某份 `style_baseline.json`。所以作者改掉那几章，漂移自动消失，无 TTL、无人销账
（与 `quality.debt` 同一条取向，律一）。改造前 `style_features` 有生产者、**零消费者**
（`structure_analysis_tool.py:73,90` 取出来塞进 dict，四个分析函数没有一个碰它）——
那正是"产出质量：不像我"这个痛点没人能治的原因。

**两类信号，可信度不同，所以用法不同**：

· 甲族·数值（章长 / 段落均长 / 句子均长 / 短句占比）——从**正文现算**，零模型、零成本、
  完全可重算。这一族出报警。
· 乙族·枚举（pov / perspective / tone / pace）——来自 L1 的 `style_features`，是模型标的
  离散步。只有**真的测到**的章才参与（`None` 与空串不算），且众数要在样本里过半支持才当基线。
  这一族也出报警，但产地必须先不许拿默认值伪装测量（`extraction_models.StyleFeatures`
  的字段默认已改成 `None`）——否则"没提取到"会被读成"这本书是热血中节奏"。

**宁缺勿假**（§6.10 的教训在这里更贵：一次不该发生的改写比一次没发生的检查贵得多）：
一条漂移要同时过三道门 —— ① 样本够（基线章数 ≥ 8）；② **连续** 3 章同侧越界（单章偏离
多半是作者有意为之：打戏、回忆章、视角切换）；③ 越界幅度 ≥ 带宽外沿的 25%（碰出带边缘
不算）。三道门任何一道不过就闭嘴。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple, Union

from app.core.entitlements import check_feature
from app.core.logging_config import get_logger
from app.services.chapter.chapter_text import (
    body_of,
    collapse_ws,
    count_words,
    split_paragraphs,
)

logger = get_logger(__name__)

# 基线参照窗口：往前数这么多章。再多读的是"上一本书的尾巴"（作者的风格本身会慢慢走），
# 再少则一条带里容不下一章打戏造成的正常起伏。
BASELINE_SAMPLE_CHAPTERS = 20

# "当前"取最后这几章，并且**绝不与基线重叠**：拿自己当自己的参照，漂移恒不成立。
DRIFT_TAIL_CHAPTERS = 3

# 样本不足时不谈基线：3 章的书里"章长突然翻倍"通常就是作者刚写了一章大场面。
MIN_BASELINE_CHAPTERS = 8

# 分位带取 P10–P90（宽）。窄带（P25–P75）会把正常起伏判成漂移——误报的代价是作者
# 从此无视这条提示。
BAND_LOW_Q = 10.0
BAND_HIGH_Q = 90.0

# 越界幅度门槛：还要超出外沿这么多比例才算"偏离"，碰一下边缘不算。
MIN_EXCURSION = 0.25

# 枚举众数要有的支持度（占"有值的样本章"的比例）。不到半数就当作这本书本来在几种
# 调子之间摆动，不报。
ENUM_MIN_SUPPORT = 0.5

# 注入条数上限；超出只报数量（与 quality_debt 同一条纪律：被压掉的量要说出口）。
MAX_ITEMS_IN_PROMPT = 3


# ═══════════════════════════════════════════════
# 甲族·数值特征（尺子在这一块，读数只在一处）
# ═══════════════════════════════════════════════

# 句末标点即断句（中文没有空格，按标点切是唯一稳的尺子）。引号内的句末标点也算断——
# 粗，但基线量的是"整章的起伏"，一句话归属谁不改变长度分布。
_SENT_END = re.compile(r"[。！？!?…]+")

_SHORT_SENTENCE_CHARS = 8
"""短句的门限：≤ 8 字算短句。这一族的"节奏感"最直观的机械对应物。"""


@dataclass(frozen=True)
class Metric:
    """一个可量、可比、可重算的数值特征。加一个键就注册一个，封条钉住不许有孤儿。"""

    key: str
    label: str
    high_word: str
    low_word: str
    unit: str = ""
    percent: bool = False


METRICS: Tuple[Metric, ...] = (
    Metric("chapter_length", "章长", "偏长", "偏短", "字"),
    Metric("avg_para_chars", "段落均长", "段落偏长", "段落偏碎", "字"),
    Metric("avg_sentence_chars", "句子均长", "句子偏长", "句子偏短", "字"),
    Metric("short_sentence_ratio", "短句占比", "短句偏多（更急）", "短句偏少（更绵密）", percent=True),
)


def chapter_metrics(body: str) -> Dict[str, float]:
    """一章正文 → 数值特征。吃的是**不含 H1 的 body**（与 ¶N 寻址、提案 diff、
    质量投影同一份文本）；标题行的有无不该改变这本书的"调子"。"""
    text = body or ""
    if not text.strip():
        return {}

    chars = float(count_words(text))  # 沿用全系统唯一的字数口径，不另起一把尺子
    paragraphs = split_paragraphs(text)
    para_count = len(paragraphs)
    sentences = [s for s in _SENT_END.split(text) if collapse_ws(s)]
    sent_lengths = [float(len(collapse_ws(s))) for s in sentences]

    metrics: Dict[str, float] = {}
    metrics["chapter_length"] = chars
    metrics["avg_para_chars"] = chars / para_count if para_count else chars
    if sent_lengths:
        metrics["avg_sentence_chars"] = sum(sent_lengths) / len(sent_lengths)
        short = sum(1 for length in sent_lengths if length <= _SHORT_SENTENCE_CHARS)
        metrics["short_sentence_ratio"] = short / len(sent_lengths)
    return metrics


# ═══════════════════════════════════════════════
# 乙族·枚举（只认"测到的"，不许默认值冒充测量）
# ═══════════════════════════════════════════════

STEPS: Tuple[Tuple[str, str], ...] = (
    ("pov", "叙事人称"),
    ("perspective", "叙事视角"),
    ("tone", "情感基调"),
    ("pace", "叙事节奏"),
)
"""`focus`（描写侧重）刻意不在这里：它是多值且每章都不同的一族，"众数"对它没有意义，
拿它报警就是误报。"""


# ═══════════════════════════════════════════════
# 判据
# ═══════════════════════════════════════════════


@dataclass(frozen=True)
class ChapterStyle:
    """一章的量出来的样子。order 是叙事位置（只用于排序，不进存储）。"""

    chapter_no: int
    order: int
    metrics: Dict[str, float] = field(default_factory=dict)
    steps: Dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class StyleDrift:
    """一条漂移：某个特征上，最后这几章不在那条带里。"""

    kind: str  # "metric" | "step"
    key: str
    label: str
    chapters: Tuple[int, ...]
    high: bool = True
    band_low: float = 0.0
    band_high: float = 0.0
    baseline_center: float = 0.0
    current_center: float = 0.0
    baseline_step: str = ""
    current_step: str = ""

    @property
    def excursion(self) -> float:
        """越界幅度（相对带外沿的比例）。metric 才有；step 恒 1.0（枚举没有幅度）。"""
        if self.kind == "step":
            return 1.0
        border = self.band_high if self.high else self.band_low
        if border <= 0:
            return 1.0
        return abs(self.current_center - border) / border


@dataclass(frozen=True)
class StyleBaseline:
    ready: bool
    reason: str = ""
    sample_chapters: int = 0
    tail_chapters: int = 0
    centers: Dict[str, float] = field(default_factory=dict)
    bands: Dict[str, Tuple[float, float]] = field(default_factory=dict)
    modes: Dict[str, str] = field(default_factory=dict)
    drifts: Tuple[StyleDrift, ...] = ()

    @property
    def drifted(self) -> bool:
        return bool(self.drifts)


def _percentile(sorted_values: Sequence[float], q: float) -> float:
    if not sorted_values:
        return 0.0
    idx = int(round((q / 100.0) * (len(sorted_values) - 1)))
    return sorted_values[max(0, min(len(sorted_values) - 1, idx))]


def _median(values: Sequence[float]) -> float:
    ordered = sorted(values)
    if not ordered:
        return 0.0
    mid = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) / 2


def compute_style_baseline_from_chapters(
    samples: Sequence[ChapterStyle],
) -> StyleBaseline:
    """章清单 → 基线 + 漂移。纯函数：不落盘、不调模型、与输入顺序无关。

    **基线与"当前"不许重叠**：按 order 排序后，最后 `DRIFT_TAIL_CHAPTERS` 章是被检查的
    那几章，其余才是参照。混在一起，漂移要么恒成立要么永不成立——后者尤其阴，因为它
    看起来一切正常。
    """
    ordered = sorted(
        (c for c in samples if c.metrics or c.steps),
        key=lambda c: (c.order, c.chapter_no),
    )
    if len(ordered) <= DRIFT_TAIL_CHAPTERS:
        return StyleBaseline(
            ready=False,
            reason=f"样本只有 {len(ordered)} 章，不足以谈基线",
            sample_chapters=len(ordered),
        )

    tail = ordered[-DRIFT_TAIL_CHAPTERS:]
    base = ordered[:-DRIFT_TAIL_CHAPTERS]
    if len(base) < MIN_BASELINE_CHAPTERS:
        return StyleBaseline(
            ready=False,
            reason=f"基线只有 {len(base)} 章（要满 {MIN_BASELINE_CHAPTERS} 章才报漂移）",
            sample_chapters=len(base),
            tail_chapters=len(tail),
        )

    centers: Dict[str, float] = {}
    bands: Dict[str, Tuple[float, float]] = {}
    drifts: List[StyleDrift] = []
    tail_ids = tuple(c.chapter_no for c in tail)

    for metric in METRICS:
        values = [c.metrics[metric.key] for c in base if metric.key in c.metrics]
        current = [c.metrics[metric.key] for c in tail if metric.key in c.metrics]
        if len(values) < MIN_BASELINE_CHAPTERS or len(current) < len(tail):
            continue  # 这一族缺读数就当没这条判据，不许拿半截样本出警报
        ordered_values = sorted(values)
        low = _percentile(ordered_values, BAND_LOW_Q)
        high = _percentile(ordered_values, BAND_HIGH_Q)
        center = _median(values)
        centers[metric.key] = center
        bands[metric.key] = (low, high)

        above = [v for v in current if v > high]
        below = [v for v in current if v < low]
        if len(above) == len(current):
            is_high = True
        elif len(below) == len(current):
            is_high = False
        else:
            continue  # 有章落在带里、或忽长忽短：那是起伏，不是漂移
        now = _median(current)

        if high - low > 1e-9:
            border = high if is_high else low
            # 有分布就按"越出外沿多少"量：擦过边沿不算偏离。
            need = border * (1.0 + MIN_EXCURSION) if is_high else border * (1.0 - MIN_EXCURSION)
            if (is_high and now < need) or (not is_high and now > need):
                continue
        elif is_high:
            # 带零宽（样本章恰好等量）：没有分布就谈不上"越界"，只能相对那条中线量，
            # 且门槛加倍 —— 宁可漏报，不许在这种读数上报警。
            if now < center * (1.0 + 2 * MIN_EXCURSION):
                continue
        else:
            if now > center * (1.0 - 2 * MIN_EXCURSION):
                continue

        drifts.append(
            StyleDrift(
                kind="metric",
                key=metric.key,
                label=metric.label,
                chapters=tail_ids,
                high=is_high,
                band_low=low,
                band_high=high,
                baseline_center=center,
                current_center=now,
            )
        )

    modes: Dict[str, str] = {}
    for key, label in STEPS:
        voted = [c.steps[key] for c in base if key in c.steps]
        if not voted:
            continue  # 参照集里没人测到：这一族没有基线，也不许伪造一条
        top, hits = _mode(voted)
        if hits / len(voted) < ENUM_MIN_SUPPORT:
            continue  # 众数不过半：这本书本来就在几种调子之间摆，不报
        modes[key] = top  # 基线描述照旧给模型 —— 它与"尾巴有没有变"是两件事

        current = [c.steps.get(key, "") for c in tail]
        if len([v for v in current if v]) < len(tail):
            continue  # 尾巴有章没测到：那是"不知道"，不是"换了调子"
        if len(set(current)) == 1 and current[0] != top:
            drifts.append(
                StyleDrift(
                    kind="step",
                    key=key,
                    label=label,
                    chapters=tail_ids,
                    baseline_step=top,
                    current_step=current[0],
                )
            )

    drifts.sort(key=lambda d: (-d.excursion, d.key))
    return StyleBaseline(
        ready=True,
        sample_chapters=len(base),
        tail_chapters=len(tail),
        centers=centers,
        bands=bands,
        modes=modes,
        drifts=tuple(drifts),
    )


def _mode(values: Sequence[str]) -> Tuple[str, int]:
    counts: Dict[str, int] = {}
    for value in values:
        counts[value] = counts.get(value, 0) + 1
    return max(counts.items(), key=lambda kv: (kv[1], kv[0]))


# ═══════════════════════════════════════════════
# 读盘（清单与 order 取自 l1_coverage.list_chapter_files —— 全系统唯一口径）
# ═══════════════════════════════════════════════


def style_snapshot(
    project_path: Union[str, Path, None],
    *,
    sample_chapters: int = BASELINE_SAMPLE_CHAPTERS,
) -> StyleBaseline:
    """最近 (sample + tail) 章现量一遍。读不到正文的章跳过 —— 基线不许因为一个坏文件
    对整个作者失声。"""
    check_feature("文风基线测量")

    from app.services.chapter.chapter_identity import parse_id
    from app.services.summary.l1_coverage import list_chapter_files

    if not project_path:
        return StyleBaseline(ready=False, reason="没打开书", sample_chapters=0)

    path = Path(project_path)
    window = max(sample_chapters, MIN_BASELINE_CHAPTERS) + DRIFT_TAIL_CHAPTERS
    chapters = sorted(list_chapter_files(path), key=lambda c: c["order"])[-window:]

    steps_by_no = _steps_by_chapter(path, chapters)
    samples: List[ChapterStyle] = []
    for ch in chapters:
        try:
            text = ch["path"].read_text(encoding="utf-8")
        except OSError as e:
            logger.warning(f"⚠️ 文风基线跳过一章（读不出正文）: {ch['id']}, {e}")
            continue
        chapter_no = ch["chapter_no"] if ch.get("chapter_no") is not None else parse_id(ch["id"])
        if chapter_no is None:
            continue
        metrics = chapter_metrics(body_of(text))
        steps = steps_by_no.get(chapter_no, {})
        if not metrics and not steps:
            continue
        samples.append(
            ChapterStyle(chapter_no=chapter_no, order=ch["order"], metrics=metrics, steps=steps)
        )
    return compute_style_baseline_from_chapters(samples)


def _steps_by_chapter(path: Path, chapters: Sequence[Dict]) -> Dict[int, Dict[str, str]]:
    """从 L1 取 `style_features`，只留**真测到**的那些字段。

    两种落盘形状都得认（历史上有扁平与 `l1_data` 包裹两代）；认不出来的就当没测到。
    """
    from app.services.summary.l1_index_store import L1IndexStore

    store = L1IndexStore(path)
    out: Dict[int, Dict[str, str]] = {}
    for ch in chapters:
        chapter_no = ch.get("chapter_no")
        if chapter_no is None:
            continue
        try:
            raw = store.get_l1(ch["id"])
        except Exception as e:  # L1 读不出只影响乙族，甲族照样量
            logger.debug(f"文风基线读 L1 失败（忽略枚举族）: {ch['id']}, {e}")
            continue
        steps = _steps_from_l1(raw)
        if steps:
            out[chapter_no] = steps
    return out


def _steps_from_l1(raw: Optional[Dict]) -> Dict[str, str]:
    if not isinstance(raw, dict):
        return {}
    inner = raw.get("l1_data") if isinstance(raw.get("l1_data"), dict) else raw
    style = inner.get("style_features")
    if not isinstance(style, dict):
        return {}
    out: Dict[str, str] = {}
    for key, _label in STEPS:
        value = style.get(key)
        if isinstance(value, str) and value.strip():
            out[key] = value.strip()
    return out


def drifts_for_chapter(baseline: StyleBaseline, chapter_no: int) -> List[StyleDrift]:
    """刚写完的这一章有没有踩在某条漂移里（作者可见的那一条 notice 用它）。"""
    return [d for d in baseline.drifts if chapter_no in d.chapters]


# ═══════════════════════════════════════════════
# 文案
# ═══════════════════════════════════════════════


def _fmt(metric_key: str, value: float) -> str:
    metric = next((m for m in METRICS if m.key == metric_key), None)
    if metric is None:
        return f"{value:.0f}"
    if metric.percent:
        return f"{value * 100:.0f}%"
    return f"{value:.0f}{metric.unit}"


def drift_phrase(drift: StyleDrift) -> str:
    """一行说清：哪个特征、原来在哪条带里、现在到哪儿了、往哪边偏（不带项目符号）。

    少了"原来在哪条带里"，模型只能猜该往回收多少；作者也一样。
    """
    if drift.kind == "step":
        return (
            f"{drift.label}：这本书一直是{drift.baseline_step}，"
            f"最后 {len(drift.chapters)} 章都成了{drift.current_step}"
        )
    metric = next((m for m in METRICS if m.key == drift.key), None)
    word = (
        (metric.high_word if drift.high else metric.low_word)
        if metric
        else ("偏多" if drift.high else "偏少")
    )
    return (
        f"{drift.label}：基线 {_fmt(drift.key, drift.band_low)}–"
        f"{_fmt(drift.key, drift.band_high)}（中位 {_fmt(drift.key, drift.baseline_center)}），"
        f"最后 {len(drift.chapters)} 章都在 {_fmt(drift.key, drift.current_center)} 上下，{word}"
    )


def drift_line(drift: StyleDrift) -> str:
    return f"- {drift_phrase(drift)}"


def tone_sentence(baseline: StyleBaseline) -> str:
    """给模型的一句话："这本书的调子"。这是基线常驻的价值 —— 没漂移它也有用。"""
    parts = [f"{m.label}中位 {_fmt(m.key, baseline.centers[m.key])}" for m in METRICS
             if m.key in baseline.centers]
    for key, label in STEPS:
        if key in baseline.modes:
            parts.append(f"{label}{baseline.modes[key]}")
    if not parts:
        return ""
    return "这本书的调子：" + "、".join(parts) + "。"


def baseline_to_prompt(
    baseline: StyleBaseline, limit: int = MAX_ITEMS_IN_PROMPT
) -> str:
    """基线 → 注入续写上下文的那段话。样本不足返回空串（零 token）。"""
    if not baseline.ready:
        return ""

    lines: List[str] = ["## 文风基线（按现稿重算，不是印象）"]
    tone = tone_sentence(baseline)
    if tone:
        lines.append(tone)

    if baseline.drifts:
        shown = baseline.drifts[:limit]
        lines.append(f"最近 {baseline.tail_chapters} 章偏离了这条基线：")
        lines.extend(drift_line(d) for d in shown)
        left = len(baseline.drifts) - len(shown)
        if left > 0:
            lines.append(f"- 另有 {left} 项同类偏离未列出")

    lines.append(
        "往后的续写可以贴着这条线走；**已经落盘的章节不要为对齐基线去重写** —— "
        "打戏、回忆章、视角切换本来就该变调子，那是作者的意思，不是漂移。"
    )
    return "\n".join(lines) + "\n"
