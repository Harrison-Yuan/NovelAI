"""章节改动提案 —— 审阅模式（AI 改已有章节先出提案，人逐段同意才落盘）。

为什么需要这一层
----------------
write_file / edit_file 原本直接改磁盘：改完磁盘上只有一份真相（新内容）。
于是"看到改动"和"接受改动"之间没有位置 —— 老内容只能事后从版本快照里捞，
"同意"这个动作根本不存在，"回退"只能反向覆写一遍。要做出逐行对比、可同意可回退的
审阅体验，唯一的办法是**把写入本身推迟**：AI 产出提案，用户决策之前磁盘基线一字不动。

只存两样事实
------------
hunks          段落级的 {old, new} 对 —— "AI 想改哪里、改成什么"
baseline_hash  提案产生时整章正文的指纹 —— 用来告诉用户"你后来又改过了"

差异（diff）照旧不落盘：它是 hunks 的派生值，谁要看谁现算（见 app.tools.diff，
与 chapter_version_manager 同一个原则 —— 存了就迟早和真相不一致）。

为什么锚点是段落文本而不是行号
------------------------------
一次提案常含多处改动。用户同意第一处之后，后面所有改动的行号全体漂移，
按行号定位的第二个改动会写到错误的位置。段落文本自带定位能力（与 edit_file
的模糊匹配同一套思路），所以每个 hunk 独立可判定、可采纳、可跳过。

为什么提案不碰标题
------------------
标题的唯一权威是 H1，改标题走 PUT /chapters/rename。本模块一切计算都在
body_of() 剥掉 H1 之后进行，因此提案永远无法从后门改标题。若模型只改了 H1，
剥完正文后 hunks 为空，闸门会明确回绝而不是静默丢弃这个改动。
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import time
import uuid
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from app.core.logging_config import get_logger
from app.services.chapter.chapter_identity import format_id, parse_id
from app.services.chapter.chapter_text import body_of, split_paragraphs
from app.tools.diff import compute_unified_diff, diff_stats

logger = get_logger(__name__)

# 单章最多同时挂多少个提案：防失控（模型反复提交会挤爆审阅面板，
# 也更可能是它绕圈子而不是真有新改动）。超出时拒收新提案并回报已有数量。
MAX_PENDING_PER_CHAPTER = 20

# 提案回执的固定前缀。它同时是给模型读的话和给 Agent 循环判的分支条件：
# 看到"改动已提交待审"就必须跳过"章节已写入"那套后续动作（通知前端刷新、
# 更新追踪账本、质量护栏），否则模型会以为自己已经改好了磁盘上的正文。
# 与 agent_node 既有的 `startswith("错误:")` 同一类字符串契约，故只定义一次。
PROPOSAL_MARKER = "📝 提案待审"

_WS = re.compile(r"\s+")


def _normalize(text: str) -> str:
    """段落比对用的归一化：折叠一切空白。

    与 file_tools._fuzzy_spans 同一动机 —— 模型给的文本里空格/全角空格/换行
    与磁盘上不一致是常态，严格相等会让大量真实存在的改动被判成"找不到"。
    """
    return _WS.sub("", text or "")


@dataclass(frozen=True)
class Hunk:
    """一处独立可采纳的改动。

    old 为空 = 纯插入，此时靠 after（基线中紧邻其前的那一段）定位插入点；
    new 为空 = 纯删除。
    """

    old: Tuple[str, ...]
    new: Tuple[str, ...]
    after: Optional[str] = None

    @property
    def kind(self) -> str:
        if not self.old:
            return "insert"
        if not self.new:
            return "delete"
        return "replace"

    def to_dict(self) -> dict:
        return {"old": list(self.old), "new": list(self.new), "after": self.after}

    @staticmethod
    def from_dict(raw: dict) -> "Hunk":
        return Hunk(
            old=tuple(raw.get("old") or ()),
            new=tuple(raw.get("new") or ()),
            after=raw.get("after"),
        )

    def preview(self) -> Dict[str, str]:
        """给审阅界面的一小段上下文（只用于辨认位置，不用于定位）。"""
        if self.old:
            return {"anchor": self.old[0]}
        if self.after:
            return {"anchor": self.after}
        return {"anchor": ""}


@dataclass(frozen=True)
class Proposal:
    """一份待审的章节改动。"""

    id: str
    chapter_no: int
    hunks: Tuple[Hunk, ...]
    baseline_hash: str
    source_tool: str
    created_at: float

    @property
    def chapter_id(self) -> str:
        return format_id(self.chapter_no)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "chapter_no": self.chapter_no,
            "hunks": [h.to_dict() for h in self.hunks],
            "baseline_hash": self.baseline_hash,
            "source_tool": self.source_tool,
            "created_at": self.created_at,
        }

    @staticmethod
    def from_dict(raw: dict) -> "Proposal":
        hunks = tuple(Hunk.from_dict(h) for h in raw.get("hunks") or [])
        return Proposal(
            id=str(raw["id"]),
            chapter_no=int(raw["chapter_no"]),
            hunks=hunks,
            baseline_hash=str(raw.get("baseline_hash") or ""),
            source_tool=str(raw.get("source_tool") or ""),
            created_at=float(raw.get("created_at") or 0),
        )


# ==================== diff → hunks ====================


def compute_hunks(old_body: str, new_body: str) -> List[Hunk]:
    """两份正文 → 段落级 hunk 列表（顺序即文档顺序）。

    段落而不是行：小说里"一行"就是一个自然段，行级 diff 会把一句话的改动
    显示成整段红+整段绿。段级还有一处实际好处 —— 与 read_file 的 ¶N 坐标同构，
    模型看到的段号和审阅界面上的段能对上。

    连续等长的改写会拆成一段一个 hunk：difflib 默认把"改了相邻三段"报成一个
    replace 块，那等于把三段绑成一次同意。逐段拆开才谈得上"这段我要、那段我不要"。
    长度不等的改写不拆 —— 那是段落被合并或拆分，硬拆出来的半边独立采纳必然不通顺。
    """
    if old_body == new_body:
        return []

    old_paras = [t for _, _, t in split_paragraphs(old_body)]
    new_paras = [t for _, _, t in split_paragraphs(new_body)]
    matcher = SequenceMatcher(None, old_paras, new_paras, autojunk=False)

    hunks: List[Hunk] = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        old_run = tuple(old_paras[i1:i2])
        new_run = tuple(new_paras[j1:j2])
        if tag == "replace" and len(old_run) == len(new_run):
            for k, (o, n) in enumerate(zip(old_run, new_run)):
                after = old_paras[i1 + k - 1] if (i1 + k) > 0 else None
                hunks.append(Hunk(old=(o,), new=(n,), after=after))
            continue
        # 前置段作为锚点：old 为空的纯插入没有任何可匹配的内容，只能靠
        # "它紧跟在哪一段后面"定位；它同时也是重复段落的消歧依据。
        after = old_paras[i1 - 1] if i1 > 0 else None
        hunks.append(Hunk(old=old_run, new=new_run, after=after))
    return hunks


def baseline_fingerprint(body: str) -> str:
    return "sha256:" + hashlib.sha256(body.encode("utf-8")).hexdigest()


# ==================== 定位与拼装 ====================


def _find_run(texts: Sequence[str], targets: Sequence[str], cursor: int) -> int:
    """从 cursor 起找第一段与 targets 逐段对应的下标；找不到返回 -1。

    只向前搜索（cursor 单调递增）正是多次采纳不出错的关键：同一句话在章里
    出现两遍时，第二个 hunk 不会被拉回到第一个 hunk 已经处理过的位置。
    """
    if not targets:
        return -1
    norm = [_normalize(t) for t in targets]
    n = len(texts)
    if len(norm) > n:
        return -1
    for i in range(max(cursor, 0), n - len(norm) + 1):
        if all(_normalize(texts[i + k]) == norm[k] for k in range(len(norm))):
            return i
    return -1


def _find_para(texts: Sequence[str], target: str, cursor: int) -> int:
    if not target:
        return -1
    want = _normalize(target)
    for i in range(max(cursor, 0), len(texts)):
        if _normalize(texts[i]) == want:
            return i
    return -1


class LocateError(Exception):
    """某个 hunk 在当前正文里已无法定位（基线被改动过）。"""

    def __init__(self, index: int, hunk: Hunk):
        self.index = index
        self.hunk = hunk
        super().__init__(f"第 {index + 1} 处改动在当前正文里已找不到对应段落")


def _search_floor(texts: Sequence[str], hunk: Hunk, cursor: int) -> int:
    """本 hunk 允许开始匹配的最早段落下标。

    锚点优先于顺序游标：同一句话在章里出现两遍时，光靠"从 cursor 往后找"仍会
    撞上前一遍（前一遍可能落在别的 hunk 管不到的区间里）。after 说的是
    "改动发生在哪一段之后"，用它当下界才是模型/基线给出的那条位置信息。
    锚点段自己已被改动（跨提案叠加）时退回顺序游标，不因此判冲突。
    """
    if not hunk.after:
        return cursor
    at = _find_para(texts, hunk.after, cursor)
    return at + 1 if at >= 0 else cursor


def _plan(body: str, hunks: Sequence[Hunk]) -> List[Tuple[int, int, str]]:
    """把 hunks 定位成 (start, end, replacement) 字符区间，按文档顺序。

    所有 hunk 都对着**同一份原始 body** 定位，替换在最后逆序拼装 —— 这样
    "只采纳其中三段"和"采纳五段"里每一段的落点都相同，部分采纳不会互相错位。

    Raises:
        LocateError: 任一 hunk 无法定位（调用方据此整体作罢，不写半成品）
    """
    paras = split_paragraphs(body)
    texts = [t for _, _, t in paras]
    cursor = 0
    spans: List[Tuple[int, int, str]] = []

    for idx, hunk in enumerate(hunks):
        new_text = "\n\n".join(hunk.new)

        if hunk.old:
            at = _find_run(texts, hunk.old, _search_floor(texts, hunk, cursor))
            if at < 0:
                raise LocateError(idx, hunk)
            start = paras[at][0]
            end = paras[at + len(hunk.old) - 1][1]
            cursor = at + len(hunk.old)
            spans.append((start, end, new_text))
            continue

        # 纯插入：本段没有任何可匹配的内容，只能钉在锚点段之后。
        # 分隔符由插入点这一侧补齐 —— 段落之间是空行，插进去的文字两边都要有。
        if hunk.after:
            at = _find_para(texts, hunk.after, cursor)
            if at < 0:
                raise LocateError(idx, hunk)
            start = end = paras[at][1]
            cursor = at + 1
            spans.append((start, end, f"\n\n{new_text}" if new_text else ""))
        else:
            start = end = 0
            if not texts:
                spans.append((0, len(body), new_text))
            else:
                spans.append((start, end, f"{new_text}\n\n" if new_text else ""))
    return spans


def apply_hunks(body: str, hunks: Sequence[Hunk]) -> str:
    """把 hunks 全部打进 body，返回新正文。

    逆序拼接：绝对偏移不受后面的替换影响，未被触碰的区间逐字节保持原样
    （连段落间的空行数目都不动）—— 一次采纳不会顺带重排全章格式。
    """
    if not hunks:
        return body
    spans = _plan(body, hunks)
    out = body
    for start, end, replacement in reversed(spans):
        if replacement:
            out = out[:start] + replacement + out[end:]
            continue
        # 删除型：一并清掉段落间的分隔空行，不留空洞
        prefix = out[:start].rstrip("\n")
        suffix = out[end:].lstrip("\n")
        out = prefix + ("\n\n" + suffix if prefix and suffix else suffix)
    return out


# ==================== 展示（派生值，读时现算） ====================


def proposal_view(proposal: Proposal, current_body: str) -> Dict:
    """提案在当前磁盘正文上的可审阅形态。

    比的是"现在这份"而不是提案诞生时的基线：基线之后用户自己又改过的部分必须显形，
    否则同意动作会连带盖掉他后来的改动。定位失败时给冲突事实而不是假差异。

    返回值只有两样：conflict（有没有对不上）与 hunks（逐处改动）。
    整份文件的 unified diff 与提案级行数统计都不给 —— 它们都能由 hunks 推出，
    而界面正是逐处渲染的；多送一份就多出一种"两处显示不一致"的可能。
    """
    stale = baseline_fingerprint(current_body) != proposal.baseline_hash
    try:
        apply_hunks(current_body, proposal.hunks)
    except LocateError as e:
        return {
            "conflict": {
                "index": e.index,
                "anchor": e.hunk.preview()["anchor"],
                "stale": stale,
            },
            "hunks": _hunk_views(proposal, located=False),
        }
    return {"conflict": None, "hunks": _hunk_views(proposal, located=True)}


def _hunk_views(proposal: Proposal, located: bool) -> List[Dict]:
    """逐处改动的视图：{index, kind, old, new, added, removed, anchor, locatable}

    单处只由它自己的 {old,new} 决定，与文档其它部分无关 —— 这正是"逐段采纳"
    能成立的前提：勾掉任何一段都不影响其余段的展示与定位。
    old / new 是段落数组而不是拼好的字符串：前端据此分别着红/绿，
    不必（也不许）再实现一遍 diff —— 两套算法迟早算出两种结果。
    """
    views = []
    for i, hunk in enumerate(proposal.hunks):
        text = compute_unified_diff("\n\n".join(hunk.old), "\n\n".join(hunk.new), label="hunk")
        views.append({
            "index": i,
            "kind": hunk.kind,
            "old": list(hunk.old),
            "new": list(hunk.new),
            "anchor": hunk.preview()["anchor"],
            "locatable": located,
            **diff_stats(text),
        })
    return views


# ==================== 存储 ====================


class ChapterProposalStore:
    """提案仓库：{project}/.novelai/proposals/{chapter_id}/{proposal_id}.json

    必须落盘而不是放内存：审阅的本质是"等人来看"，而等待的时间尺度是分钟到小时，
    期间后端完全可能重启（桌面端尤其频繁）。放内存的提案会在最不该丢的时候丢掉，
    丢掉的就是模型已经改好的内容 —— 用户只会看到"AI 什么也没做"。
    """

    def __init__(self, project_path: Path):
        self._project_path = Path(project_path)

    # ── 路径 ──

    def _root(self) -> Path:
        from app.services.summary.storage_config import StorageConfig

        return StorageConfig.get_proposals_dir(self._project_path)

    def _chapter_dir(self, chapter_id: str, create: bool = False) -> Path:
        path = self._root() / chapter_id
        if create:
            path.mkdir(parents=True, exist_ok=True)
        return path

    def _proposal_path(self, chapter_id: str, proposal_id: str) -> Path:
        return self._chapter_dir(chapter_id) / f"{proposal_id}.json"

    # ── 写 ──

    def create(
        self,
        chapter_no: int,
        old_body: str,
        new_body: str,
        source_tool: str = "",
    ) -> Optional[Proposal]:
        """登记一份提案；无实质差异或重复提交时返回 None。

        重复提交必须收敛成一份：模型会在"自检→修复→再自检"的循环里把同一处改动
        再提一遍，每次生成新提案就让审阅面板越堆越长，用户分不清哪条是最新的。
        """
        chapter_id = format_id(chapter_no)
        if len(self.list_pending(chapter_no)) >= MAX_PENDING_PER_CHAPTER:
            raise RuntimeError(
                f"{chapter_id} 已有 {MAX_PENDING_PER_CHAPTER} 份提案待审，"
                f"请先在审阅面板处理后再提交新改动。"
            )

        hunks = compute_hunks(old_body, new_body)
        if not hunks:
            return None

        signature = self._signature(chapter_no, hunks)
        for existing in self.list_pending(chapter_no):
            if self._signature(chapter_no, existing.hunks) == signature:
                logger.info(f"⏭️ 重复提案已合并: {chapter_id} {existing.id}")
                return existing

        proposal = Proposal(
            id=f"prop_{uuid.uuid4().hex[:12]}",
            chapter_no=chapter_no,
            hunks=tuple(hunks),
            baseline_hash=baseline_fingerprint(old_body),
            source_tool=source_tool,
            created_at=time.time(),
        )
        path = self._proposal_path(chapter_id, proposal.id)
        path.parent.mkdir(parents=True, exist_ok=True)
        self._atomic_write(path, json.dumps(proposal.to_dict(), ensure_ascii=False, indent=2))
        logger.info(
            f"📝 提案待审: {chapter_id} {proposal.id}"
            f"（{len(hunks)} 处改动，来源 {source_tool or 'unknown'}）"
        )
        return proposal

    def _signature(self, chapter_no: int, hunks: Sequence[Hunk]) -> str:
        """改动内容指纹（与提案 id 无关）：同一批改动任何时候再提都是同一份。"""
        payload = json.dumps(
            [[list(h.old), list(h.new), h.after] for h in hunks],
            ensure_ascii=False,
        )
        return hashlib.sha256(f"{chapter_no}:{payload}".encode("utf-8")).hexdigest()

    def delete(self, chapter_no: int, proposal_id: str) -> bool:
        path = self._proposal_path(format_id(chapter_no), proposal_id)
        if not path.exists():
            return False
        path.unlink()
        return True

    def replace_hunks(
        self, proposal: Proposal, hunks: Sequence[Hunk]
    ) -> Optional[Proposal]:
        """改写一份提案，只留下这些 hunk；一处不剩就连记录一起删掉（返回 None）。

        内联审阅要求每一处改动都有独立下落：采纳了 1/3 处，剩下 2 处必须还挂在
        同一份提案上等待。原先"部分采纳 = 其余作废"会让用户的勾选悄悄吞掉两次改动。
        """
        path = self._proposal_path(format_id(proposal.chapter_no), proposal.id)
        if not hunks:
            if path.exists():
                path.unlink()
            return None
        kept = Proposal(
            id=proposal.id,
            chapter_no=proposal.chapter_no,
            hunks=tuple(hunks),
            baseline_hash=proposal.baseline_hash,
            source_tool=proposal.source_tool,
            created_at=proposal.created_at,
        )
        self._atomic_write(path, json.dumps(kept.to_dict(), ensure_ascii=False, indent=2))
        return kept

    # ── 读 ──

    def get(self, chapter_no: int, proposal_id: str) -> Optional[Proposal]:
        path = self._proposal_path(format_id(chapter_no), proposal_id)
        if not path.exists():
            return None
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
            proposal = Proposal.from_dict(raw)
        except (json.JSONDecodeError, KeyError, TypeError, ValueError) as e:
            logger.warning(f"⚠️ 提案文件损坏，按不存在处理: {path.name}, {e}")
            return None
        # id 以文件名为准：手改过文件名与内容不一致时，认目录里的那个，
        # 否则前端拿到一条点不动的提案（apply 按 id 找不到文件）。
        return proposal if proposal.id == proposal_id else None

    def list_pending(self, chapter_no: int) -> List[Proposal]:
        """某章待审提案，按产生时间升序（用户先看到的应该是更早的改动）。"""
        chapter_dir = self._chapter_dir(format_id(chapter_no))
        if not chapter_dir.exists():
            return []
        out: List[Proposal] = []
        for path in sorted(chapter_dir.glob("prop_*.json")):
            try:
                out.append(Proposal.from_dict(json.loads(path.read_text(encoding="utf-8"))))
            except (json.JSONDecodeError, KeyError, TypeError, ValueError) as e:
                logger.warning(f"⚠️ 提案文件损坏，跳过: {path.name}, {e}")
        out.sort(key=lambda p: (p.created_at, p.id))
        return out

    def count_pending_by_chapter(self) -> Dict[str, int]:
        """全项目各章待审提案数（章节列表挂角标用）。"""
        root = self._root()
        if not root.exists():
            return {}
        counts: Dict[str, int] = {}
        for chapter_dir in sorted(root.iterdir()):
            if not chapter_dir.is_dir() or parse_id(chapter_dir.name) is None:
                continue
            n = len(list(chapter_dir.glob("prop_*.json")))
            if n:
                counts[chapter_dir.name] = n
        return counts

    @staticmethod
    def _atomic_write(path: Path, text: str) -> None:
        fd, tmp = tempfile.mkstemp(suffix=".tmp", dir=str(path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(text)
            os.replace(tmp, path)
        except Exception:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise


# ==================== 审阅开关 ==================
##
## 开关放在项目配置里而不是让模型每次传参：审不审是**作者**的偏好，
## 交给模型决定就意味着它随时可能"忘了传"而绕过审阅 —— 正是要防的那类静默失效。

_CONFIG_RELPATH = ("agent", "review.json")
_REVIEW_DEFAULT = True


def _config_path(project_path: Path) -> Path:
    from app.services.summary.storage_config import StorageConfig

    path = StorageConfig.get_project_storage_dir(Path(project_path))
    for part in _CONFIG_RELPATH:
        path = path / part
    return path


def is_review_enabled(project_path: Optional[Path]) -> bool:
    """本章改动是否要先经人工审阅（配置缺失/损坏 → 开启，安全侧默认）。"""
    if not project_path:
        return _REVIEW_DEFAULT
    path = _config_path(Path(project_path))
    if not path.exists():
        return _REVIEW_DEFAULT
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as e:
        logger.warning(f"⚠️ 审阅配置读取失败（按开启处理）: {e}")
        return _REVIEW_DEFAULT
    return bool(data.get("enabled", _REVIEW_DEFAULT))


def set_review_enabled(project_path: Path, enabled: bool) -> bool:
    path = _config_path(Path(project_path))
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps({"enabled": bool(enabled)}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return True
    except OSError as e:
        logger.error(f"❌ 审阅配置持久化失败: {e}")
        return False


# ==================== 读侧状态注入 ====================
##
## 审阅模式扣住了 AI 的**写**，却没有补偿它的**读**：模型提交完提案再回去读同一章，
## 读到的是磁盘原文，于是判定"刚才没写进去"、原样再提一次 —— 提案库里多出近似重复的
## 一份，作者要连点两次采纳。下面两个函数补的就是这个事实：模型零成本查不到、查错代价
## 大，与 agent_node 里的 index_coverage 同属"能力缺口提示"那一类。
##
## 只注入**状态**，不注入内容。给模型一份"原文叠加待审改动"的合并稿看着更贴心，实际是
## 换了一个更隐蔽的错：它会以为自己已经改好、并据此往下写，而作者随后点了"放弃"。那时
## 第三章那处钩子从未存在，第四章却已有三句话在承接它 —— 从"浪费一次工具调用"升级成
## "作品里的一处实际矛盾"，而且模型毫无线索，因为它"核对过"。


def pending_review_note(
    project_path: Path, chapter_no: Optional[int], current_file: str
) -> str:
    """某一章压着多少处未生效的改动 —— 附在"读这一章"的工具结果后面。

    无待审项时返回空串。稳态下一分钱不占，这是这条注解能常驻读路径的前提。

    Args:
        current_file: 这一章**当前在磁盘上的整份文本**（含 H1）。标题由本函数自己剥，
            好让各个调用点没有"剥没剥"这个选项 —— 加/剥不对称会数出假的冲突份数
            （与 project.py 的 _chapter_body、version_manager.diff_against 同一条理由）。
    """
    if chapter_no is None:
        return ""
    proposals = ChapterProposalStore(Path(project_path)).list_pending(chapter_no)
    if not proposals:
        return ""

    fingerprint = baseline_fingerprint(body_of(current_file or ""))
    stale = sum(1 for p in proposals if p.baseline_hash != fingerprint)
    hunks = sum(len(p.hunks) for p in proposals)

    note = (
        f"\n\n📝 本章另有 {len(proposals)} 份待审提案（共 {hunks} 处改动）**尚未生效**，"
        "你看到的仍是磁盘原文。这不是「没写进去」，别再提交同一处改动。"
    )
    if stale:
        note += (
            f"其中 {stale} 份与当前正文已经对不上（作者后来又改过），"
            "需由作者在审阅面板处理，不要由你重提。"
        )
    return note


def unmerged_review_note(project_path: Path) -> str:
    """全书还有多少章没落盘 —— 附在"什么都没搜到"的检索结果后面。

    搜不到有两种完全不同的原因：书里真的没有，或者那部分还压在待审队列里、从未进过
    正文。只报前者的话，模型会拿它当前提继续推理（"这条设定没出现过，那我新增一条"），
    而新增的很可能正撞上一份待审改动。同 index_status 那句"别把没索引当成没内容"。
    """
    counts = ChapterProposalStore(Path(project_path)).count_pending_by_chapter()
    if not counts:
        return ""
    total = sum(counts.values())
    return (
        f"\n\n注意：{len(counts)} 章共 {total} 份待审提案尚未写入正文，本次检索覆盖不到它们。"
        "搜不到不等于书里没有。"
    )
