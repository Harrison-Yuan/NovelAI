"""工艺料的装载账本（`docs/harness-alignment.md` §E6 第二刀）。

一句话：**本轮动笔之前读没读过写作规则，必须由代码知道，并且当场说出来。**

## 为什么要有这个文件

常驻能力正文里那一句是：

    [写作规则] 强制规则文件，创作/修改对应场景时 read_file 加载。

它自称「强制」，而**全仓没有任何一处代码知道这一轮读没读过** `rules/` —— 所以那句话
从来没有背书。实测（7 份会话事件流、`read_file` 血缘去重后 274 次；最初那晚按内容签名
去重时记成 9 份 / 348 次，订正见 `ARCHITECTURE.md` N28）：

- 做了正文级写入的轮次里，只有 **6 / 22 = 27.3%** 在本轮读过任何工艺料；
- 读过的那些轮**全部是先读后写** ⇒ 病灶不在「读得太晚」，在「根本没想起来读」；
- 措辞同源的 `[写作规则] 强制…` 被读 **13 次**，而 `[写作参考] 按需 read_file…` 只被读
  **5 次** ⇒ 「强制」这个词真的在改变行为 —— 正因如此，它不成真时伤害最大：模型会
  以为自己按规则写过，作者听到的就是「已按写作规则检查」。

⇒ 本文件把那句话改成有产地的事实：**写正文时系统在数这一轮读没读过，没读就当场说一句**。

## 三条刻意的设计，不是顺手的选择

**一、状态不新建，从事件流现折。**
`agent_node.py` 里明写着「那份清单是 tool/call + tool/result 的第五种表示，已随投影切换
删除。删掉，不要补回来」。所以这里不挂 RunContext、不加模块级 dict，只把事件流折一遍 ——
与 `capability_tools._active_capability_ids()`（`tests/test_capability_activation.py` 钉它是
「事件流的纯折叠」）同形。代价是每次写正文多扫一遍本轮事件，换来的是**不存在第二份事实**：
崩溃重启、子运行、HTTP 直调都折同一个流，读数不会和真实发生过的事分叉。

**二、口径是「本轮」，不是「本会话」。**
读过的规则正文躺在工具消息里，会被 L1 滑出与 L2 压缩掉；上一轮读过**不代表这一轮模型眼前
还有它**。所以提醒说的是「这一次动笔前读没读」。同理，一轮之内只提醒一次 —— 判据也不新建
状态，而是折 `tool/result` 里本模块那句标记（回执文本自带前缀，运行层按前缀分支是这一层
一贯的做法；旧语义里同族的另一个例子 —— 闸门回执 `PROPOSAL_MARKER` —— 已随 2026-11-10 的
审阅语义翻转删除，见 `chapter_proposal.py` 模块头）。标记若被 4000 字符的结果上限裁掉，
下一处写入会再提醒一次：**多提醒是错得轻的那一边**，宁可重复也不静默。

**三、「哪几份规则适用于这一章」不自己编。**
`rules/*.json` 的 `activation.chapter_range` 本来就是「什么时候该激活」的机器可读表达，
却全仓零读取方（`ARCHITECTURE.md` N6）。这里读它 —— 那是那个字段的**第一个**生产者。
反过来，`injection.target = "system_prompt"` **刻意不接**：把规则正文注进 system 前缀，
每轮多付两千余字，而「该读哪份」这个判断本身正是我们希望模型自己做的动作（替它决定就把
白金降级成了模板）。`activation` 的另外三个维度（`phases` / `genres` / `min_tension`）
仍然零读取方 —— 尤其 `min_tension`，它的生产者（`tension_level` 那一族状态字段）早已整块
删除，接它等于复活一个没有源头的数据（`langgraph_agent/state.py` 记过这条教训）。
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.core.logging_config import get_logger

logger = get_logger(__name__)

#: 走 refs/rules 白名单通道的前缀（与 `file_tools.REFS_DIRS` 的键一致）
CRAFT_PREFIXES = ("refs/", "rules/")

#: 提醒文案的固定起头。它同时是「这一轮已经提醒过没有」的折叠判据 ——
#: 一个字符串两种用途，所以只许由本模块产出（判据 `tests/test_craft_loading_reminder.py` 钉）。
REMINDER_MARK = "本轮还没读过写作规则"

#: `activation.chapter_range` 的形状：只认 "a-b" 与单个整数；别的形状不许猜。
_RANGE_RE = re.compile(r"^\s*(\d+)\s*-\s*(\d+)\s*$")
_SINGLE_RE = re.compile(r"^\s*(\d+)\s*$")


def _paths_in_read_calls(events: List[dict]) -> List[str]:
    """取这些事件里所有 `read_file` 调用的路径（按事件顺序）。"""
    out: List[str] = []
    for e in events:
        if e.get("type") != "tool/call":
            continue
        data = e.get("data") or {}
        if data.get("name") != "read_file":
            continue
        args = data.get("arguments") or {}
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except Exception:  # noqa: BLE001
                args = {}
        if not isinstance(args, dict):
            continue
        # 参数键名是 `file_path`（实测事件流形状）；写成 `path` 会一片空读数 ——
        # 本仓探针就在这种"取错字段"上假阴过一次。
        p = str(args.get("file_path") or args.get("path") or "")
        if p:
            out.append(p)
    return out


def _events_this_turn(events: List[dict]) -> List[dict]:
    """只保留最后一个 `turn/start` 之后的事件。

    为什么按边界切而不是按 `data.turn` 过滤：turn 号是「文件里 turn/start 的条数」
    （见 `event_log.py` 的轮次坐标续接注释），而分叉与补写会让同号事件并存；
    边界是同一件事的更强证据，且不需要知道号是几。
    """
    cut = -1
    for i, e in enumerate(events):
        if e.get("type") == "turn/start":
            cut = i
    return events[cut + 1:] if cut >= 0 else list(events)


def turn_started(events: List[dict]) -> bool:
    """这条流里有没有过轮次边界（`turn/start`）。

    没有它就无法界定「本轮」—— 此时调用方应当**闭嘴**而不是猜一个（见 `load_reminder`）。
    """
    return any(e.get("type") == "turn/start" for e in events)


def craft_reads_this_turn(events: List[dict]) -> List[str]:
    """本轮读过的工艺料路径（去重、按首次出现排序）。纯折，无状态。"""
    seen: List[str] = []
    for p in _paths_in_read_calls(_events_this_turn(events)):
        if p.startswith(CRAFT_PREFIXES) and p not in seen:
            seen.append(p)
    return seen


def already_reminded(events: List[dict]) -> bool:
    """本轮是否已经提醒过一次（折 tool/result 里的本模块标记，不另存状态）。"""
    for e in _events_this_turn(events):
        if e.get("type") != "tool/result":
            continue
        data = e.get("data") or {}
        if data.get("name") not in ("write_file", "edit_file", "create_chapter"):
            continue
        if REMINDER_MARK in str(data.get("result") or ""):
            return True
    return False


def chapter_range_matches(spec: Any, chapter_no: int) -> Optional[bool]:
    """`activation.chapter_range` 是否覆盖这一章。

    返回 `None` 表示**这条宣称读不懂**（调用方据此退回"适用于所有章"，
    并当场 warning）。为什么不猜一个范围：把 `"第一章"` 之类的形状读成"不适用"，
    就会在这一章该提醒时闭嘴 —— 而闭嘴是静默的那一类错。
    """
    if spec is None or spec == "":
        return True
    if not isinstance(spec, str):
        return None
    m = _RANGE_RE.match(spec)
    if m:
        lo, hi = int(m.group(1)), int(m.group(2))
        return lo <= chapter_no <= hi if lo <= hi else None
    m = _SINGLE_RE.match(spec)
    if m:
        return chapter_no == int(m.group(1))
    return None


def applicable_rules(rules_dir: Path, chapter_no: Optional[int]) -> List[str]:
    """这一章适用的写作规则文件名（排序确定；目录读不到就返回空表，不编）。

    `chapter_no is None`（动的不是章节）时返回全部 —— 那时没有"哪一章"可依，
    宁可把三份都列出来，也不替模型挑一份。
    """
    out: List[str] = []
    try:
        files = sorted(rules_dir.glob("*.json"))
    except OSError as e:
        logger.warning(f"⚠️ 写作规则目录读不到（{rules_dir}）: {e}")
        return []
    for f in files:
        spec: Any = None
        try:
            parsed: Dict[str, Any] = json.loads(f.read_text(encoding="utf-8"))
            act = parsed.get("activation")
            if isinstance(act, dict):
                spec = act.get("chapter_range")
        except Exception as e:  # noqa: BLE001
            logger.warning(f"⚠️ 写作规则 {f.name} 解析失败（按适用于所有章处理）: {e}")
        if chapter_no is None:
            out.append(f.name)
            continue
        m = chapter_range_matches(spec, chapter_no)
        if m is None:
            logger.warning(
                f"⚠️ {f.name} 的 activation.chapter_range 形状读不懂（{spec!r}）："
                f"按适用于所有章处理，不猜范围"
            )
            out.append(f.name)
        elif m:
            out.append(f.name)
    return out


def load_reminder(
    events: List[dict],
    rules_dir: Path,
    chapter_no: Optional[int],
    *,
    writing_chapter: bool,
) -> str:
    """写正文回执尾部该追加的那句提醒；不需要提醒时返回**空串**。

    `writing_chapter` 由调用方给（动的是不是 `chapters/` 下的正文），
    与 `chapter_no` 分开是因为：`chapter_no` 只在这章登记过时才有值，
    而新建一章恰恰还没有登记。

    稳态（这一轮真读过规则，或不是写正文）返回空串 ⇒ 一分钱不占，
    这是这条注解能常驻写路径的前提（与 `pending_review_note` 同一纪律）。
    """
    if not writing_chapter:
        return ""
    if not turn_started(events):
        # 界定不出「本轮」= 不知道读没读过。此时**不说话**比"当作没读过"诚实：
        # 不在运行内（HTTP 直调、脚本）根本没有模型在听这句话。
        return ""
    loaded = craft_reads_this_turn(events)
    if any(p.startswith("rules/") for p in loaded):
        return ""
    if already_reminded(events):
        return ""
    names = applicable_rules(rules_dir, chapter_no)
    if not names:
        return ""
    listed = "、".join(f"`rules/{n}`" for n in names)
    return (
        f"\n   ⚠️ {REMINDER_MARK}（`rules/` 下一份都没读）。这一章适用的是 {listed}。"
        f"读不读由你定，这不是拦截；但**没读过就别在回答里说「已按写作规则检查过」**，"
        f"那句话说的是你没有的东西。"
    )
