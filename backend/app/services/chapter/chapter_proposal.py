"""章节改动账本 —— AI 改过的每一处都记账，作者逐处「收下」或「退回原文」。

⚠️ 本模块的语义在 2026-11-10 翻过一次面，读代码前先看这一段，否则会处处觉得别扭。

旧语义（已废除）：**写入被推迟**。AI 改动只登记成提案，磁盘一字不动，作者逐段点头
之后 `apply_hunks` 才把它写进正文。
新语义（现在这份）：**改动照常落盘，账本记录的是"已生效但尚未处置"**。作者点「退回」
才写盘（写回原文），点「收下」只是销账。

为什么必须翻（`docs/creation-scenarios.md` §6.9 的第三次修订）
--------------------------------------------------------------
推迟写入这条路有一个无法回避的代价：**AI 看不见自己刚改的东西**。`read_file` 读的是
磁盘，而磁盘被扣在原文上；读侧注解只能告诉它"有 N 份提案尚未生效"（旧
`pending_review_note`），告不了它"生效后长什么样"。于是同一轮内"改开头 → 按新开头
改结尾"必然断链，它只能拿原文重写整章，每重写一次多挂一份互斥记录，攒到
`MAX_PENDING_PER_CHAPTER=20` 时 `create` 直接抛错、工具当场失败。实测这一条路今天
就在跑（闸门射程内 90 次成功写入 81 次停在待审），只是范围被放行判据限住了而已。
把"先批后生效"扩展到所有章，得到的是一个会失忆、会自相矛盾、会死锁的 agent，
和一个同一章挂着 12 份互斥稿子的审阅界面 —— 比作者原先抱怨的"看不见改动"更糟。

作者要的从来是「但凡改动必然让我知道改了什么」，不是「必须我先点头才准生效」。
这两件事在旧语义里被绑成了一件，拆开就是现在这套：**落盘保证 AI 不失忆，记账保证
作者不遗漏，退回保证作者随时能否决。**

反向 hunk：为什么下游一行没改就换到了新语义
--------------------------------------------
记账时算的是 `compute_hunks(现正文, 基线原文)`，而不是旧那样
`compute_hunks(基线原文, 现正文)`。参数顺序一换，产出的每一处 hunk 就变成
"把现正文变回原文"的那个动作：`old` 装 AI 改成的（此刻磁盘上的），`new` 装退回后
变成的（原文），`after` 取自新稿、因此天然能在现正文里定位。
于是 `apply_hunks` / `hunk_is_applicable` / `_plan` 那套段落定位**全部原样成立**，
`land_proposal` 也不用改一行 —— 它现在做的事就叫"退回"。这不是取巧：判据与写盘动作
同源这件事，正是本模块开头那条"整章指纹"教训要求的东西。
**代价是所有 `old`/`new` 的读法都反了过来**：任何想"这处改动改成了什么"的代码，
要读 `h.new` 以外的另一侧（`h.old`）。界面措辞、读侧注解、台账判据三处都因此重写过，
漏一处就是对着作者撒一个方向相反的谎。

存下来的三样
------------
hunks        段落级的 {现文, 原文} 对 —— "这一处被改成了什么、退回会变回什么"（`prop_` 前缀）
rejected_at  作者点"退回"的时刻 —— 同一份形状的另一档下落（`rej_` 前缀）
失效记录     AI 那一版文字不再逐字躺在正文里，这一处因此退不回去了（`inv_` 前缀）

第三样是 2026-12-01 补的，补的是**唯一一条会自己销毁证据的路**：`prune_unapplicable`
摘掉一处"退不回去"的改动时，原先只 `logger.info` 一句就把它从账上抹了。而"退不回去"
恰恰是"作者自己动手改了那一段"在盘上唯一的表征 —— 摘掉之后再问"AI 写的稿子被作者改
掉了多少"就没有任何原料可读（`applicable_hunks` 每次读都会重算一遍，算完就丢）。
它与 `rej_` 的区别是**作者没点过任何按钮**：一次直接编辑与一次明确收下，此前在盘上
完全同形（`drop-hunk` 只销账、零留痕），所以这条读数今天只能数出"改掉原话"，
数不出"明确收下"——那句实话写在 `services/analytics/decisions.py` 里。

它刻意**不存正文**：身份由 `hunk_id`（内容哈希）承担，再存一份作者已经不要的文字，
与本模块"不寄被退回的文字"那条纪律相反。存的是量（`ai_chars` / `base_chars`），
因为那一刻之后那两个数再也算不回来。

每份账只描述 **AI 那一次落盘的动作**，不存"本轮的净改动"，也不存整章基线：
一次落盘的差异精确等于它自己盖掉的那几段，退回它才不会顺手抹掉作者在两次落盘之间
亲手改的字。"这一轮把稿子改成了什么样"是展示层的聚合（按轮分组，数据源是版本快照），
存储层一旦自留一份聚合口径，就多出一种"聚合与实际动过什么不一致"的可能 ——
而磁盘现在是三方共用的：AI 在改，作者也在改。

除这两样之外的一切都是派生值，读时现算。`rejected_at` 一族的理由写在本模块
"退回"那一节的开头：**没有承载物，"回告"就无从回告** —— 一次不留下痕迹的点击，
与"根本没发生过"在磁盘上完全同形。

一份改动还能不能退，问的是"这些 {现文,原文} 还在这份正文上定位得上"（is_applicable），
因此不需要另存一份"产生时的整章指纹"。这个字段存在过，而它的用法是错的，值得留在这里：

它被当作失效判据 —— 整章指纹一变就把提案回收。但"作者在这章别处敲了一个字"同样会让它
变，于是**一批完全能落地的改动被静默删掉**（实测作品：作者改了第二章别处，那份提案要
替换的原文还原封不动躺在正文里，apply_hunks 打上去照样成功）。根因是这条判据与 apply
的判据（段落定位）不等价：整章指纹过严，又换不来任何安全性 —— 真正会盖掉作者改动的那种
情形（他改的正好是被替换的那一段），段落定位本身就已经失败，apply 必然 409。
**判据必须和"这件事会不会出错"同源，不能找一个相关的量来代理。**

差异（diff）照旧不落盘：它是 hunks 的派生值，谁要看谁现算（见 app.tools.diff，
与 chapter_version_manager 同一个原则 —— 存了就迟早和真相不一致）。每处改动的 id
同理，也是 (old,new,after) 的哈希：正因为它派生自内容，才既不用给旧提案补一次迁移，
也不会因为摘掉旁边的兄弟而变 —— 它认内容，不认位置。

为什么锚点是段落文本而不是行号
------------------------------
一次提案常含多处改动。用户同意第一处之后，后面所有改动的行号全体漂移，
按行号定位的第二个改动会写到错误的位置。段落文本自带定位能力（与 edit_file
的模糊匹配同一套思路），所以每个 hunk 独立可判定、可采纳、可跳过。

为什么账本不碰标题
------------------
标题的唯一权威是 H1，改标题走 PUT /chapters/rename。本模块一切计算都在
body_of() 剥掉 H1 之后进行，因此账目永远无法从后门改标题。若模型只改了 H1，
剥完正文后 hunks 为空：**那一次写入照常落盘（闸门已经不存在，没人拦它），
但一分钱账都不记** —— 作者会看到一处"AI 改了正文"而正文一个字没变，那是假账。
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
import time
import uuid
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from app.core.logging_config import get_logger
from app.services.chapter.chapter_identity import chapter_ref, format_id, parse_id
from app.services.chapter.chapter_text import body_of, collapse_ws, split_paragraphs
from app.tools.diff import compute_unified_diff, diff_stats

logger = get_logger(__name__)

# 单章挂多少条账**不设上限**。旧语义里这里是硬限（20 份，超出拒收并抛 RuntimeError），
# 因为"待审项越堆越长"当时是模型失控的信号 —— 而拒收的代价是**扣着不写**。
# 新语义下这条判据必须拆：一条账就是"作者必须知道、且必须能否决的一处改动"，
# 超限就丢掉一条，等于系统自己造出一个"AI 改了正文而作者无从否决"的洞 ——
# 那正是这本账存在的理由的反面，而且是唯一不可逆的那种错。
#
# 条数的量级 = **AI 的落盘次数 × 章**（记账单位就是单次落盘动作，见
# `record_landed_change`；同轮改写同一章三五次是常态）。控制展示压力的地方在界面：
# 按轮分组折叠（`GET /chapters/changes/flow` 已经把一轮的净改动算好了），
# 不在存储层削账本。
# 真正会让账自动变少的是 `prune_unapplicable`：作者改掉那一处现文，那条就退不回去，
# 摘掉它 —— 那是"这条账已经无法兑现"，不是"太多了"。

# 目录里三类文件的命名。**待审的一律 `prop_` 开头、被拒的一律 `rej_` 开头、已失效的
# 一律 `inv_` 开头**，所有计数与列举都按这三个前缀过滤 —— 用前缀而不是用子目录，是为了
# 让"某一章的全部提案记录"仍然是一个目录一件事（删章清理、按章统计都不用两处跑）。
# 三个前缀必须**同时**出现在每一处过滤点上：漏一个不是少算一类，是把那一类
# 当成另一类来数（`inv_` 混进 `prop_` 就是"作者还没处置的改动"里凭空多了几条永远处置
# 不掉的账）。封条：`test_pending_and_rejected_do_not_bleed_into_each_other`。
PENDING_PREFIX = "prop_"
REJECTED_PREFIX = "rej_"
INVALIDATED_PREFIX = "inv_"
_PENDING_GLOB = f"{PENDING_PREFIX}*.json"
_REJECTED_GLOB = f"{REJECTED_PREFIX}*.json"
_INVALIDATED_GLOB = f"{INVALIDATED_PREFIX}*.json"

#: 一处改动"退不回去"的**归因**。只有两档是真的，第三档是承认不知道：
#: · `before_this_write` 这次写入之前它就已经不在盘上了 —— 作者（或另一个任务）动过那一段
#: · `this_write`        是**这次写入**把它盖掉的 —— AI 自己改的，一条作者的表态都没有
#: · `""`                没有基线可比（调用方没给 `previous_body`），不许猜是哪一档
#:
#: 为什么必须有第二档：`prune_unapplicable` 唯一的调用点在 `record_landed_change` 里，
#: 而那一步的"现正文"就是刚写进去的 `landed_body`。模型连着改写同一章三五次是常态
#: （模块上面"条数的量级"那条注释写的就是这件事），于是**上一轮的 AI 稿被这一轮的 AI
#: 盖掉**也会被同一段代码摘掉。把它记成"作者改掉了原话"，就是拿系统自己的动作冒充
#: 作者的否决 —— 与 §6.4 那条"收下被记成被拒"是同一个错的镜像面。
#: 所以两档的并集才是"AI 稿没活下来"，而"作者动过手"只认第一档，且它还得扣掉
#: 同 hunk 已另有 `rej_` 记录的那些（那是明确退回，不是直接编辑）。
#: 判据写在 `services/analytics/decisions.py`，那里不许把三档合成一个数。
INVALIDATED_BEFORE = "before_this_write"
INVALIDATED_BY_WRITE = "this_write"
INVALIDATED_UNKNOWN = ""

# 每章最多留几条被拒记录。超了从最旧开始丢 —— 这是**提示台账**不是审计日志：
# 它唯一的用途是告诉模型"这一处作者刚说过不要"，那个价值随正文变动而自然消失
# （判据见 `rejected_review_note`），所以不需要无限留。
MAX_REJECTED_PER_CHAPTER = 20


def _normalize(text: str) -> str:
    """段落比对用的归一化：折叠一切空白（尺子在 `chapter_text.collapse_ws`）。

    与 ¶N 的引文判据共用同一把尺子：两处各写一份"怎么算同一句话"，迟早会在
    同一章上判出两个不同的答案 —— 而这两处本来就在同一条链上（模型按 ¶N 改 →
    闸门算 hunk → 采纳时再定位一遍）。

    与 file_tools._fuzzy_spans 同一动机 —— 模型给的文本里空格/全角空格/换行
    与磁盘不一致是常态，严格相等会让大量真实存在的改动被判成"找不到"。
    """
    return collapse_ws(text)


@dataclass(frozen=True)
class Hunk:
    """一处可独立处置的改动 —— **方向是"退回"，不是"写入"**（见模块头）。

    `old` 此刻磁盘上那一版（AI 改成的文字），`new` 退回之后变成的文字（原文）。
    所以两侧的空值含义与直觉相反，务必看清：
      - `new` 为空 ⇒ 这一段是 AI **新增**的，退回就是把它删掉；
      - `old` 为空 ⇒ AI **删掉**了这一段，退回就是把它插回去，
        此时没有现文可匹配，只能靠 `after`（现正文里紧邻其前的那一段）定位插入点。

    `kind` 说的是**这个动作**（要把 new 插进去 = insert），因此它和"AI 干了什么"
    恰好相反。给作者看的标签在 `proposal_view` 里对调过一次，别在这儿改 ——
    定位、判失效、写盘全都按动作方向算，那边是对的；错的只有措辞。
    """

    old: Tuple[str, ...]
    new: Tuple[str, ...]
    after: Optional[str] = None

    @property
    def id(self) -> str:
        """这一处改动的身份 —— 由内容算出来，不占存储、不需要给旧提案迁移。

        为什么不能用"它是这份提案里的第几处"当身份（接口以前就是这么寻址的）：提案会被
        摘短 —— 某一处被作者改掉原话、或部分采纳后只剩几处 —— 序号就整体前移，作者屏幕
        上那块绿和后端按序号取到的那一处不再是同一个东西，点下去写的可能是他没点的改动。
        摘掉旁边的兄弟不会改变这一处的内容，所以内容算出的 id 不会漂。

        一处改动的身份就是 (old, new, after) 三元组。同一份提案里两处三元组完全相同的
        改动共享一个 id，点一次 = 这两处一起处理 —— 它们连"发生在哪一段之后"都一样，
        是同一个动作的两个副本，不存在"写入了没被批准的内容"。
        """
        payload = json.dumps(
            [list(self.old), list(self.new), self.after], ensure_ascii=False
        )
        return "h" + hashlib.sha256(payload.encode("utf-8")).hexdigest()[:10]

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
    """一份「AI 已改正文、作者尚未处置」的账目（类名沿用，语义见模块头）。

    `session_id` / `turn_seq` 是**产生它时**那次 AI 任务的归属（哪条会话的第几轮）。
    为什么必须由记录来携带，而不是等处置时现读：处置是**作者的 HTTP 动作**，
    那一刻根本不在任何轮次之内（`POST /chapter/proposals/apply` 里没有 RunContext）。
    所以归属只能在工具调用内记账的那一刻盖上去，一路带到落盘 ——
    见 `save_version` 的 `turn_seq` 与 `project.py` 的处置端点。

    两者都可以是 None：非 Agent 运行内产生的记录（目前没有这种入口）就没有归属。
    None 是真话，不要折成 0 —— 那等于把"不知道谁改的"伪装成"第 0 轮改的"。
    """

    id: str
    chapter_no: int
    hunks: Tuple[Hunk, ...]
    source_tool: str
    created_at: float
    session_id: Optional[str] = None
    turn_seq: Optional[int] = None
    #: 作者点"退回"的时刻。**只有被退回的记录才有这个键**，待处置的永远没有 ——
    #: 同一份数据两种下落，用同一份形状承载（读出来落在哪一档由文件名前缀决定，
    #: 见 `PENDING_PREFIX` / `REJECTED_PREFIX`）。少了这个字段，"退回"就只剩
    #: 一次 logger.info，下一轮模型重读那一章时与"我根本没改过"完全不可区分。
    rejected_at: Optional[float] = None

    @property
    def is_rejected(self) -> bool:
        return self.rejected_at is not None

    @property
    def chapter_id(self) -> str:
        return format_id(self.chapter_no)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "chapter_no": self.chapter_no,
            "hunks": [h.to_dict() for h in self.hunks],
            "source_tool": self.source_tool,
            "created_at": self.created_at,
            # 只在有值时写键（与版本快照的 pinned 同一手法）：
            # 每份提案都挂一对 null 是纯噪声，而且老提案文件无需迁移
            **(
                {"session_id": self.session_id}
                if self.session_id is not None
                else {}
            ),
            **(
                {"turn_seq": self.turn_seq}
                if self.turn_seq is not None
                else {}
            ),
            **(
                {"rejected_at": self.rejected_at}
                if self.rejected_at is not None
                else {}
            ),
        }

    @staticmethod
    def from_dict(raw: dict) -> "Proposal":
        hunks = tuple(Hunk.from_dict(h) for h in raw.get("hunks") or [])
        turn_seq = raw.get("turn_seq")
        rejected_at = raw.get("rejected_at")
        return Proposal(
            id=str(raw["id"]),
            chapter_no=int(raw["chapter_no"]),
            hunks=hunks,
            source_tool=str(raw.get("source_tool") or ""),
            created_at=float(raw.get("created_at") or 0),
            session_id=(str(raw["session_id"]) if raw.get("session_id") else None),
            turn_seq=(int(turn_seq) if isinstance(turn_seq, int) and not isinstance(turn_seq, bool) else None),
            rejected_at=(float(rejected_at) if rejected_at else None),
        )


@dataclass(frozen=True)
class InvalidatedLanding:
    """一处**已失效的落盘**：AI 那一版文字不再逐字躺在正文里，这一处再也退不回去了。

    它是一条**事件**，不是一份状态 —— 记录的是"某一刻发现定位不上"，所以：

    · `invalidated_at` 是**发现时刻**，不是作者动手的时刻。作者的编辑没有事件
      （编辑器 3 秒防抖落盘，不经过这里），真实时刻今天无从得知，
      所以读数不许拿它算"作者多久之后改的"。
    · `proposal_id` / `hunk_id` 是身份：`hunk_id` 由内容哈希算出（见 `Hunk.id`），
      因此"哪一处"可以被指认，而**不必再存一份作者已经不要的文字**。
    · `found_by_*` 是**发现它的那次 AI 写入**的归属，不是动过那一段的人。字段名带上
      `found_` 就是为了不许后来的人把它读成归属：拿它统计"哪一轮的改动被改掉了"
      会数到改写下一版的那一轮头上，而那一轮什么都没做错。
    · `ai_chars` / `base_chars` 是**量**（AI 那几段 / 原文那几段的字符数）。它们必须在
      这一刻记下来：此后 AI 那一版已经从盘上消失了，任何后来者都算不回来。
    """

    proposal_id: str
    hunk_id: str
    chapter_no: int
    source_tool: str
    created_at: float
    invalidated_at: float
    invalidated_by: str
    found_session_id: Optional[str]
    found_turn_seq: Optional[int]
    ai_chars: int
    base_chars: int

    def to_dict(self) -> dict:
        return {
            "proposal_id": self.proposal_id,
            "hunk_id": self.hunk_id,
            "chapter_no": self.chapter_no,
            "source_tool": self.source_tool,
            "created_at": self.created_at,
            "invalidated_at": self.invalidated_at,
            # 无对照也照写（空串是有意义的第三档），但发现归属那两个键仍守"只在有值时写"
            "invalidated_by": self.invalidated_by,
            **(
                {"found_session_id": self.found_session_id}
                if self.found_session_id is not None
                else {}
            ),
            **(
                {"found_turn_seq": self.found_turn_seq}
                if self.found_turn_seq is not None
                else {}
            ),
            "ai_chars": self.ai_chars,
            "base_chars": self.base_chars,
        }

    @staticmethod
    def from_dict(raw: dict) -> "InvalidatedLanding":
        turn = raw.get("found_turn_seq")
        return InvalidatedLanding(
            proposal_id=str(raw.get("proposal_id") or ""),
            hunk_id=str(raw.get("hunk_id") or ""),
            chapter_no=int(raw["chapter_no"]),
            source_tool=str(raw.get("source_tool") or ""),
            created_at=float(raw.get("created_at") or 0),
            invalidated_at=float(raw.get("invalidated_at") or 0),
            invalidated_by=str(raw.get("invalidated_by") or INVALIDATED_UNKNOWN),
            found_session_id=(str(raw["found_session_id"]) if raw.get("found_session_id") else None),
            found_turn_seq=(int(turn) if isinstance(turn, int) and not isinstance(turn, bool) else None),
            ai_chars=int(raw.get("ai_chars") or 0),
            base_chars=int(raw.get("base_chars") or 0),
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


# ==================== 生效性判定 与 展示 ====================


def hunk_is_applicable(hunk: Hunk, current_body: str) -> bool:
    """一处改动还能不能落到这份正文上 —— 全仓唯一的失效判据。

    判的就是 apply 这一处会不会失败：单独拿它试定位一遍，不抛 LocateError 即可。
    逐处判而不是逐份判，是因为"这份提案里第 2 处被作者改掉了"不该连累第 1、3 处 ——
    每一处都有独立下落本来就是内联审阅的前提（每段各有一对 ✓/✕）。

    为什么不用"提案产生时的整章指纹"当判据（这里曾经用过，并且误删过可用的提案）：
    作者在这章任何别处改一个字都会让整章指纹变，而那些改动与这一段毫不相干。判据
    必须就是"这件事会不会出错"本身，不能拿一个相关的量来代理 —— 模块开头记着实测现场。
    """
    try:
        apply_hunks(current_body, [hunk])
    except LocateError:
        return False
    return True


def applicable_hunks(proposal: Proposal, current_body: str) -> List[Hunk]:
    """这份提案里还落得了地的那些处（按文档顺序；被作者改掉原话的会被剔掉）。"""
    return [h for h in proposal.hunks if hunk_is_applicable(h, current_body)]


def author_facing_kind(hunk: Hunk) -> str:
    """这一处**当时 AI 干了什么**（`insert` / `delete` / `replace`）。

    与 `Hunk.kind` 恰好相反：那边说的是"退回这个动作"（要把 new 插回去 = insert），
    这里说的是"被撤掉的那个动作"（原文被 AI 删过 = delete）。措辞只在这一层对调一次。

    提出来是因为它现在有两个读者：审阅界面（`proposal_view`）与跨章台账
    （`rejection_ledger_section`）。各自写一遍 if/elif，改了一边的下场是界面说
    "AI 删掉了它其实加上的内容"，而模型收到的台账指着反方向。
    """
    if not hunk.old:
        return "delete"
    if not hunk.new:
        return "insert"
    return "replace"


def proposal_view(proposal: Proposal) -> List[Dict]:
    """逐处改动的可处置形态：`[{id, kind, landed, original, anchor, added, removed}]`

    ⚠️ 这里**刻意不再输出 `old` / `new`** —— 存储层的 hunk 是"退回"方向
    （`h.old` = 现正文，`h.new` = 退回目标），这两个名字对翻转后的账本恰好指反方向，
    按字面读一定会读错。视图层用说人话的键名把方向钉死：

        landed     AI 改成的、**此刻正文里就是这几个字**（内联高亮标在它身上）
        original   退回之后会变回的文字（widget 里作为"改前的原文"给作者看）

    `kind` 同理按 **AI 干了什么** 命名，而不是按"退回动作"命名：
      - `h.old` 为空 ⇒ 退回要把原文插回去 ⇒ AI 当时**删掉**了它 ⇒ `kind = "delete"`
      - `h.new` 为空 ⇒ 退回要把现文删掉 ⇒ AI 当时**新增**了它 ⇒ `kind = "insert"`
      - 两侧都有 ⇒ `"replace"`
    （存储层 `Hunk.kind` 说的是动作方向，那里是对的；措辞只在这一层对调一次。）

    `added` / `removed` 也是按"AI 改了多少"算的：diff 取 `原文 → 现文`，
    于是 `+` 就是作者新看到的字。拿反过来的那一对去数行数，界面上会说
    "AI 删掉了它其实加上的内容"。

    `id` 是给作者点的那把把手（收下/退回都按它寻址），不是位置序号 —— 序号会在一旁
    某处被摘掉之后整体前移，把手就会指向另一处改动。

    不需要 current_body —— 这一层只把 hunks 摊开，两色各自来自它自己的
    {landed, original}，与磁盘上那份正文无关。"还能不能退回"由 is_applicable 单独回答：
    判定与展示分家，展示侧就不会再发生"拿展示的输入顺手当判据"那种事。

    整份文件的 unified diff 与账本级行数统计都不给 —— 它们都能由 hunks 推出，
    而界面正是逐处渲染的；多送一份就多出一种"两处显示不一致"的可能。
    退不回去的账根本走不到这里（读端已回收），所以也不再需要 conflict 字段。
    """
    views = []
    for hunk in proposal.hunks:
        landed, original = list(hunk.old), list(hunk.new)
        kind = author_facing_kind(hunk)
        text = compute_unified_diff(
            "\n\n".join(original), "\n\n".join(landed), label="hunk"
        )
        views.append({
            "id": hunk.id,
            "kind": kind,
            "landed": landed,
            "original": original,
            "anchor": hunk.preview()["anchor"],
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

    def _rejection_path(self, chapter_id: str, record_id: str) -> Path:
        return self._chapter_dir(chapter_id) / f"{REJECTED_PREFIX}{record_id}.json"

    def _invalidation_path(self, chapter_id: str, proposal_id: str, hunk_id: str) -> Path:
        """`inv_<提案 id>_<处 id>.json` —— **一处一个文件**，不像 `rej_` 那样一批一个。

        理由有两个。① 同一份提案里几处改动的**归因可以不同**（这一处被本次写入盖掉、
        那一处在这次写入之前就已经不在盘上），合成一份文件就得为它再发明一个
        "批内每条各自为什么"的形状；② `hunk_id` 是内容哈希，天然唯一且幂等 ——
        同一处不可能被失效两次（第一次就把它从待审里摘了），所以不存在撞名。
        """
        return self._chapter_dir(chapter_id) / f"{INVALIDATED_PREFIX}{proposal_id}_{hunk_id}.json"

    # ── 写 ──

    def record_landed_change(
        self,
        chapter_no: int,
        prev_body: str,
        landed_body: str,
        source_tool: str = "",
        session_id: Optional[str] = None,
        turn_seq: Optional[int] = None,
    ) -> Optional[Proposal]:
        """记一笔「AI 刚把这一章落盘成了 `landed_body`」；无实质改动时返回 None。

        ⚠️ 调用时机必须是**落盘成功之后**（`file_tools._note_chapter_change`，
        与 `_note_nonchapter_change` 同一个位置）。写在落盘之前，一次失败的覆盖
        会在账上留下一条"AI 改过这一格"，而作者点开看稿子一个字没变 ——
        那条假账比不记更糟，它教给作者的是"这本账不可信"。

        记账的原子单位是 **AI 这一次落盘的动作**，不是"本轮的净改动"。
        一次 `write_file` 的差异精确等于它自己盖掉的那几段，所以退回它也绝不会
        顺手抹掉作者在两次落盘之间亲手改的字 —— 这一点必须成立，因为磁盘现在是
        三方共用的：AI 在改，作者也在改。
        "这一轮把稿子改成了什么样"是**展示**层的聚合（按轮分组，数据源见
        `change_task.task_change_detail` 与 `GET /chapters/changes/flow`），
        不是存储层的事：存一份聚合口径就多出一种"聚合与实际动过什么不一致"的可能。

        hunk 的方向是**反的** —— `compute_hunks(landed_body, prev_body)` 算的是
        "把刚写进去的正文变回它盖掉的那一版"，于是下游的 apply 天生就是"退回"
        （模块头"反向 hunk"一节详述）。两个参数别写反，写反了就变成
        "作者点退回，稿子朝 AI 的方向再走一遍"。

        不需要旧语义那套"重复提交合并"：改动既然已经落盘，模型把同一版再写一次
        得到的是 `prev_body == landed_body` → hunks 为空 → 不记账。空转自然收敛，
        不必拿指纹去猜它是不是在绕圈子。
        """
        chapter_id = format_id(chapter_no)
        # 先摘掉退不回去的，再记新账：顺序反了一条已经点不动的记录会一直占着
        # 读侧计数，而作者会对着一个反复点击、永远没反应的工具条以为界面坏了。
        # 判据用 `landed_body`（**此刻磁盘上的正文**），与作者随后打开这一章 GET 到的
        # 那份是同一把尺子 —— 两边的输入必须一致，否则总览数出来的处数点不进去。
        # `prev_body` 一并传下去做归因：它是唯一能区分"这次写入盖掉的"与"这次写入之前
        # 就已经不在盘上的"那份对照物，而只有这一步的调用方手里有它。
        dropped, pruned = self.prune_unapplicable(
            chapter_no, landed_body,
            previous_body=prev_body,
            found_session_id=session_id,
            found_turn_seq=turn_seq,
        )
        if dropped or pruned:
            logger.info(
                f"🧹 {chapter_id} 回收 {pruned} 处已无法退回的改动（{dropped} 份账随之清空）"
            )

        hunks = compute_hunks(landed_body, prev_body)
        if not hunks:
            return None

        proposal = Proposal(
            id=f"prop_{uuid.uuid4().hex[:12]}",
            chapter_no=chapter_no,
            hunks=tuple(hunks),
            source_tool=source_tool,
            created_at=time.time(),
            session_id=session_id,
            turn_seq=turn_seq,
        )
        path = self._proposal_path(chapter_id, proposal.id)
        path.parent.mkdir(parents=True, exist_ok=True)
        self._atomic_write(path, json.dumps(proposal.to_dict(), ensure_ascii=False, indent=2))
        logger.info(
            f"📒 已落盘改动记账: {chapter_id} {proposal.id}"
            f"（{len(hunks)} 处，来源 {source_tool or 'unknown'}，作者尚未处置）"
        )
        return proposal

    def delete(self, chapter_no: int, proposal_id: str) -> bool:
        path = self._proposal_path(format_id(chapter_no), proposal_id)
        if not path.exists():
            return False
        path.unlink()
        return True

    def purge_chapter(self, chapter_no: int) -> bool:
        """连根删掉某一章的提案目录（待审的与被拒的记录一起）。

        为什么要有：`delete` 只删一份提案，而**删章**之后这一章再没有任何入口能被
        打开 —— 目录留在盘上就是"再也无人可处理的待审计数"（角标挂着、点进去是空的）。
        编号永不复用，所以这里不存在"以后还会回来的章"这种顾虑。

        由 `ChapterStore.delete` 调用（那条路是唯一允许改 chapters/ 的地方），
        不是由 HTTP 端点各自记得补一步 —— 漏一处的后果不是报错，是永久残留一条假账。
        """
        chapter_dir = self._chapter_dir(format_id(chapter_no))
        if not chapter_dir.is_dir():
            return False
        shutil.rmtree(chapter_dir, ignore_errors=True)
        return not chapter_dir.exists()

    # ── 拒绝：把"作者说不要"变成一条留得下来的事实 ──
    #
    # 原先的拒绝就是 `path.unlink()`，事实当场蒸发：模型下一轮重读那一章，看到的是
    # 磁盘原文 + 零提示，与"我根本没提过"完全不可区分，于是原地重提同一处。
    # 作者拒、AI 再提、作者再拒 —— 这就是 R3。留一份 `rej_` 记录是唯一能对称补上
    # 读侧注解的前提（见 `rejected_review_note`）。
    # 注意**不拦重提**：作者随时可以改主意，替他挡掉同一处等于剥夺他反悔的能力，
    # 那是拿"少一次打扰"去换"系统替作者做主"，方向错的。留痕 + 告知就够。

    def record_rejection(self, proposal: Proposal, reason: str = "") -> Optional[Proposal]:
        """把一份（或一份里的几处）改动归档成被拒记录，返回那条记录。

        调用方负责随后删掉待审文件 —— 分两步是有原因的：`drop-hunk` 只拒一处，
        需要"记这一处 + 改写剩下的仍待审"，硬合成一个"拒绝"方法就得为它单独再开参数。
        """
        if not proposal.hunks:
            return None
        record = Proposal(
            id=proposal.id,
            chapter_no=proposal.chapter_no,
            hunks=proposal.hunks,
            source_tool=proposal.source_tool,
            created_at=proposal.created_at,
            session_id=proposal.session_id,
            turn_seq=proposal.turn_seq,
            rejected_at=time.time(),
        )
        path = self._rejection_path(format_id(proposal.chapter_no), f"{proposal.id}_{reason}")
        path.parent.mkdir(parents=True, exist_ok=True)
        self._atomic_write(path, json.dumps(record.to_dict(), ensure_ascii=False, indent=2))
        self._trim_rejected(proposal.chapter_no)
        return record

    def list_rejected(self, chapter_no: int) -> List[Proposal]:
        """某一章的被拒记录，按拒绝时刻升序。"""
        chapter_dir = self._chapter_dir(format_id(chapter_no))
        if not chapter_dir.exists():
            return []
        out: List[Proposal] = []
        for path in sorted(chapter_dir.glob(_REJECTED_GLOB)):
            try:
                out.append(Proposal.from_dict(json.loads(path.read_text(encoding="utf-8"))))
            except (json.JSONDecodeError, KeyError, TypeError, ValueError) as e:
                logger.warning(f"⚠️ 被拒记录损坏，跳过: {path.name}, {e}")
        out.sort(key=lambda p: (p.rejected_at or 0.0, p.id))
        return out

    def iter_rejected(self) -> List[Tuple[int, List[Proposal]]]:
        """全项目各章的被拒台账：`[(chapter_no, records)]`，只列真有记录的章。

        与 `list_all_pending` 同一条律：**遍历盘上的章目录，不遍历章节清单**。
        被删掉的章也可能还压着账；按索引遍历会让这些账变成谁也数不清的幽灵，
        而在这里顺手过滤，调用方就再也没机会说"这笔账因为章没了而作废"。
        要不要只留在册章节，是调用方的事。

        只返回真有记录的章：判"这笔账今天还算不算"要拿现文比对
        （`reverted_change_is_live`），让调用方为一千多章各读一遍正文是白烧。
        """
        root = self._root()
        if not root.exists():
            return []
        out: List[Tuple[int, List[Proposal]]] = []
        for chapter_dir in sorted(root.iterdir()):
            if not chapter_dir.is_dir():
                continue
            chapter_no = parse_id(chapter_dir.name)
            if chapter_no is None:
                continue
            records = self.list_rejected(chapter_no)
            if records:
                out.append((chapter_no, records))
        # 最近被拒的先说（台账是给"接下来别重犯"用的，不是考古）
        out.sort(key=lambda item: (-max((r.rejected_at or 0.0) for r in item[1]), item[0]))
        return out

    def _trim_rejected(self, chapter_no: int) -> None:
        """每章只留最近 `MAX_REJECTED_PER_CHAPTER` 条被拒记录，超了从最旧丢。"""
        records = self.list_rejected(chapter_no)
        excess = len(records) - MAX_REJECTED_PER_CHAPTER
        if excess <= 0:
            return
        chapter_dir = self._chapter_dir(format_id(chapter_no))
        for record in records[:excess]:
            for path in chapter_dir.glob(f"{REJECTED_PREFIX}{record.id}_*.json"):
                path.unlink(missing_ok=True)

    def reject(
        self,
        chapter_no: int,
        proposal_id: str,
        hunk_ids: Optional[Sequence[str]] = None,
    ) -> Tuple[int, int]:
        """作者说"不要"。返回 (记下的处数, 该章剩余的待审份数)。

        与 `delete` 的区别就是这个动作的**全部**意义：`delete` 是"这条请求不存在了"
        （失效回收用它），`reject` 是"作者看过并且拒绝了"（必须留痕）。
        少了留痕，拒绝与从未提交过在磁盘上完全同形，模型下一轮必然重提。

        不硬拦重提，也**不静默摘掉其余各处**：只拒一处时剩下的照旧待审，
        那正是 `replace_hunks` 一直管的规矩。
        """
        proposal = self.get(chapter_no, proposal_id)
        if proposal is None:
            return 0, len(self.list_pending(chapter_no))

        if hunk_ids is None:
            rejected, kept = list(proposal.hunks), []
        else:
            wanted = set(hunk_ids)
            rejected = [h for h in proposal.hunks if h.id in wanted]
            kept = [h for h in proposal.hunks if h.id not in wanted]
        if not rejected:
            return 0, len(self.list_pending(chapter_no))

        self.record_rejection(
            Proposal(
                id=proposal.id,
                chapter_no=proposal.chapter_no,
                hunks=tuple(rejected),
                source_tool=proposal.source_tool,
                created_at=proposal.created_at,
                session_id=proposal.session_id,
                turn_seq=proposal.turn_seq,
            ),
            reason="all" if not kept else "+".join(h.id for h in rejected),
        )
        if kept:
            self.replace_hunks(proposal, kept)
        else:
            self.delete(chapter_no, proposal.id)
        return len(rejected), len(self.list_pending(chapter_no))

    def prune_unapplicable(
        self,
        chapter_no: int,
        current_body: str,
        *,
        previous_body: Optional[str] = None,
        found_session_id: Optional[str] = None,
        found_turn_seq: Optional[int] = None,
    ) -> Tuple[int, int]:
        """把**退不回去**的改动从账上摘掉，返回 (整份删掉的份数, 摘掉的处数)。

        判据与写盘同源（`hunk_is_applicable` 拿这一处试退一遍）：作者在那一段又改了字，
        AI 那一版就不再逐字躺在正文里，按锚点定位不上 —— 这条硬退会把作者刚写的话
        一起盖掉，所以它不是"还能不能落地"的问题，而是"还能不能安全地退回"的问题。

        **逐处摘，不是整份删**：一份账三处改动，作者改掉其中一处的现文，另外两处
        还在等他处置 —— 连着一起丢就是第二次误删（判据从整章指纹换成段落定位要修的
        正是这类账）。摘到一处不剩才删记录 —— replace_hunks 本来就管这件事。

        ⚠️ 摘之前先留一条 `inv_` 记录（2026-12-01 补）。原先这里只 `logger.info` 一句
        就把证据抹了，而"退不回去"恰恰是"作者自己动手改掉了 AI 那段"在盘上唯一的表征：
        账一摘，`applicable_hunks` 从此看不见它，"AI 稿被改掉了多少"这个数就永远算不出来
        —— 销毁证据的那一步恰好是唯一的取证现场。

        `previous_body` 决定归因能不能分档，**只有本次写入的调用方给得出**（它就是这次
        写入之前的那一版）。不传就记成"无对照"而不是猜一个：拿 `current_body` 自己当
        基线会把"AI 连续改写同一章"全数成作者动过手，那正是本模块反复罚过的
        "拿系统自己的动作冒充作者的表态"。
        """
        dropped = pruned = 0
        for existing in self.list_pending(chapter_no):
            live_ids = {h.id for h in applicable_hunks(existing, current_body)}
            dead = [h for h in existing.hunks if h.id not in live_ids]
            if not dead:
                continue
            pruned += len(dead)
            live = [h for h in existing.hunks if h.id in live_ids]
            self._record_invalidated(
                existing, dead,
                previous_body=previous_body,
                found_session_id=found_session_id,
                found_turn_seq=found_turn_seq,
            )
            if self.replace_hunks(existing, live) is None:
                dropped += 1
        return dropped, pruned

    def _record_invalidated(
        self,
        proposal: Proposal,
        hunks: Sequence[Hunk],
        *,
        previous_body: Optional[str],
        found_session_id: Optional[str],
        found_turn_seq: Optional[int],
    ) -> None:
        """留痕：一处一条 `inv_` 记录。**唯一写这类记录的地方**（封条钉的就是这一处）。

        留痕失败不许拖垮这次写入：调用方是 AI 落盘那条热路径，账摘错了大不了少一条
        统计，而写入半途失败是"作者看不到改动"。所以这里整段吞异常，只 warn ——
        与 `record_rejection` 那条"记不上就如实报"不同：那一处是作者的否决权，
        少一条就再也补不回来；这一处是工程读数。
        """
        try:
            chapter_id = format_id(proposal.chapter_no)
            now = time.time()
            for hunk in hunks:
                by = (
                    INVALIDATED_UNKNOWN
                    if previous_body is None
                    else (
                        INVALIDATED_BY_WRITE
                        if hunk_is_applicable(hunk, previous_body)
                        else INVALIDATED_BEFORE
                    )
                )
                record = InvalidatedLanding(
                    proposal_id=proposal.id,
                    hunk_id=hunk.id,
                    chapter_no=proposal.chapter_no,
                    source_tool=proposal.source_tool,
                    created_at=proposal.created_at,
                    invalidated_at=now,
                    invalidated_by=by,
                    found_session_id=found_session_id,
                    found_turn_seq=found_turn_seq,
                    # 量要在这一刻算：AI 那一版从此刻起就不在盘上了
                    ai_chars=sum(len(p) for p in hunk.old),
                    base_chars=sum(len(p) for p in hunk.new),
                )
                path = self._invalidation_path(chapter_id, proposal.id, hunk.id)
                path.parent.mkdir(parents=True, exist_ok=True)
                self._atomic_write(path, json.dumps(record.to_dict(), ensure_ascii=False, indent=2))
        except Exception as e:  # noqa: BLE001
            logger.warning(f"⚠️ 失效落盘留痕失败（不影响这次写入）: {e}")

    def list_invalidated(self, chapter_no: int) -> List[InvalidatedLanding]:
        """某一章已失效的落盘（按发现时刻升序）。损坏的一条跳过并留声，不当没有。"""
        chapter_dir = self._chapter_dir(format_id(chapter_no))
        if not chapter_dir.exists():
            return []
        out: List[InvalidatedLanding] = []
        for path in sorted(chapter_dir.glob(_INVALIDATED_GLOB)):
            try:
                out.append(InvalidatedLanding.from_dict(json.loads(path.read_text(encoding="utf-8"))))
            except (json.JSONDecodeError, KeyError, TypeError, ValueError) as e:
                logger.warning(f"⚠️ 失效记录损坏，跳过: {path.name}, {e}")
        out.sort(key=lambda r: (r.invalidated_at, r.hunk_id))
        return out

    def iter_invalidated(self) -> List[Tuple[int, List[InvalidatedLanding]]]:
        """全项目各章的失效记录：`[(chapter_no, records)]`，只列真有记录的章。

        与 `iter_rejected` 同一条律：**遍历盘上的章目录，不遍历章节清单** —— 从外部
        编辑器删掉的章那批记录仍在盘上，按索引遍历会让它们变成谁也数不清的幽灵。
        要不要只留在册章节，是调用方的事。
        """
        root = self._root()
        if not root.exists():
            return []
        out: List[Tuple[int, List[InvalidatedLanding]]] = []
        for chapter_dir in sorted(root.iterdir()):
            if not chapter_dir.is_dir():
                continue
            chapter_no = parse_id(chapter_dir.name)
            if chapter_no is None:
                continue
            records = self.list_invalidated(chapter_no)
            if records:
                out.append((chapter_no, records))
        return out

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
            source_tool=proposal.source_tool,
            created_at=proposal.created_at,
            # 归属必须跟着改写后的那一份走。漏传 = 每次回收失效改动都会悄悄洗掉一次任务的痕迹，
            # 而洗掉的后果不是报错，是那份改动从此无法整体撤回（律二）。
            session_id=proposal.session_id,
            turn_seq=proposal.turn_seq,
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
        """某一章**尚未处置**的账，按产生时间升序（作者先看到的应该是更早的改动）。"""
        chapter_dir = self._chapter_dir(format_id(chapter_no))
        if not chapter_dir.exists():
            return []
        out: List[Proposal] = []
        for path in sorted(chapter_dir.glob(_PENDING_GLOB)):
            try:
                out.append(Proposal.from_dict(json.loads(path.read_text(encoding="utf-8"))))
            except (json.JSONDecodeError, KeyError, TypeError, ValueError) as e:
                logger.warning(f"⚠️ 提案文件损坏，跳过: {path.name}, {e}")
        out.sort(key=lambda p: (p.created_at, p.id))
        return out

    def list_all_pending(self) -> List[Proposal]:
        """全项目所有**尚未处置**的账（按章目录遍历，不按章节列表遍历）。

        为什么单独一个入口：**被删掉的章也可能还压着账**。跨章撤回要能看见它们才能
        一并清掉；若实现成 `for e in index.entries(): list_pending(e.chapter_no)`，
        那些账就成了谁也数不清、谁也删不掉的幽灵角标。
        代价是拿不到标题，由调用方按 chapter_no 现查。
        """
        root = self._root()
        if not root.exists():
            return []
        out: List[Proposal] = []
        for chapter_dir in sorted(root.iterdir()):
            if not chapter_dir.is_dir() or parse_id(chapter_dir.name) is None:
                continue
            for path in sorted(chapter_dir.glob(_PENDING_GLOB)):
                try:
                    out.append(Proposal.from_dict(json.loads(path.read_text(encoding="utf-8"))))
                except (json.JSONDecodeError, KeyError, TypeError, ValueError) as e:
                    logger.warning(f"⚠️ 提案文件损坏，跳过: {path.name}, {e}")
        out.sort(key=lambda p: (p.chapter_no, p.created_at, p.id))
        return out

    def count_pending_by_chapter(self) -> Dict[str, int]:
        """全项目各章待审提案数（章节列表挂角标、全书总览用）。

        数的是**盘上真实存在的记录**，不掺任何"这一章还在不在"的过滤。曾经加过一道
        按索引的过滤来消幽灵计数，那是错的方向：章文件只是临时读不到（stat 失败、
        外部编辑器正写着）也会让角标凭空消失 —— 为了修一个少见的脏数据，
        换来一个"作者的待审改动看不见"的新故障。幽灵计数的正解在写入侧：
        删章时连带清目录（`ChapterStore.delete` → `purge_chapter`）。
        """
        root = self._root()
        if not root.exists():
            return {}
        counts: Dict[str, int] = {}
        for chapter_dir in sorted(root.iterdir()):
            if not chapter_dir.is_dir() or parse_id(chapter_dir.name) is None:
                continue
            n = len(list(chapter_dir.glob(_PENDING_GLOB)))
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


# ==================== 读侧状态注入 ====================
##
## 改动照常落盘之后，旧那条洞（"模型读回来看到磁盘原文，于是判定没写进去、原样再提一次"）
## 自动没了：它读回来的就是自己刚写进去的文字。这一节的注解补的是**另一件**模型零成本查
## 不到、查错代价又大的事 —— 这些字虽然在场，却**还没被作者处置**，随时可能被逐处退回原文。
## 与 agent_node 里的 index_coverage 同属"能力缺口提示"那一类。
##
## 仍然只注入**状态**，不注入内容。理由换了，结论没换：账本里存的是逐处的 {现文, 原文}，
## 把"作者若逐处退回之后会长成什么样"摊成一份合并稿递过去，模型就会照着那份谁都没收下的
## 稿子往下写 —— 而作者随时能退回其中任何一处。那时第三章那处钩子被抽走，第四章却已有
## 三句话在承接它 —— 从"浪费一次工具调用"升级成"作品里的一处实际矛盾"，而且模型毫无线索，
## 因为它"核对过"。


def note_rejection(project_path: Path, chapter_no: int, count: int) -> None:
    """把"作者退回了几个处"broadcast 一条 notice 出去 —— 回告模型的第二条路。

    为什么两条路都要：`rejected_review_note` 说的是**这一章**的状态（得去读那一章才看得见），
    notice 说的是**下一轮**的开场白（模型没去读也照样知道）。R3 那个循环里最贵的一步
    恰恰是"模型以为自己没提过"，堵一处不堵另一处都还会转下去。

    失败只告警不抛：作者那一下点击已经生效了（正文已换回原文、账也从待审里摘掉了），
    回告没送出去不该让整端点回 500 —— 但也不能不说，那又是一处静默。
    """
    if count <= 0:
        return
    try:
        from app.langgraph_agent.notices import append_notice
        from app.services.chapter.chapter_index import ChapterIndex

        # 路径必须是**真存在的那个文件名**：notice 里的 path 是模型会拿去 read_file 的
        # 字符串，给一个 `chapters/chapter_00001` 这种拼出来的名字，它照读必然读不到，
        # 于是"被拒了"这条信息会被它归进"这些通知不可信"那一堆。
        entry = ChapterIndex(Path(project_path)).by_no(chapter_no)
        relpath = (
            entry.path.relative_to(project_path).as_posix()
            if entry
            else f"{chapter_ref(chapter_no)}（文件已不在盘上）"
        )
        # `op="rejected"` 是既有的事件键名（前端与投影按它分拣），本轮不改名：
        # 它现在说的是"作者退回了这些处"，与 `rej_` 前缀同属一笔命名债务。
        append_notice(
            project_path,
            op="rejected",
            relpath=relpath,
            summary=f"作者已退回 {count} 处改动（正文已换回原文）。不要再把它们改回去。",
        )
    except Exception as e:  # noqa: BLE001
        logger.warning(f"⚠️ 拒绝回告投递失败（不影响本次拒绝）: {chapter_ref(chapter_no)} ({e})")


def pending_review_summary(
    project_path: Path, chapter_no: Optional[int], current_file: str
) -> Dict:
    """某章**未处置**的 AI 改动计数 —— 读侧注解与"全书改动"总览共用同一份判定。

    Args:
        current_file: 这一章**当前在磁盘上的整份文本**（含 H1）。标题由本函数自己剥，
            理由与 pending_review_note 相同：加/剥不对称会数出假的失效份数。

    Returns:
        {"proposals": 还能退回的份数, "hunks": 还能退回的处数}

        键名 `proposals` / `hunks` 是前端与总览的契约，本轮不动；读它们的人要清楚
        数的是**已经生效、作者还没处置**的改动，不是"悬着等写入"的改动。

        两个数都只算 is_applicable 通过的那些 —— 在新语义里这句话读作
        "这一处还退得回去"：现文已被作者改掉原话的那些处，点退回必然 409，把它们算进
        "还有几处没处置"会同时骗到两个对象 —— 模型以为作者还有一堆处理要点，作者打开
        总览却数不出那么多块红绿。
    """
    if chapter_no is None:
        return {"proposals": 0, "hunks": 0}

    proposals = ChapterProposalStore(Path(project_path)).list_pending(chapter_no)
    if not proposals:
        return {"proposals": 0, "hunks": 0}

    body = body_of(current_file or "")
    # 只数、不删：这是读路径（模型注解、全书总览都会走），回收留给 GET /chapter/proposals
    # 与 `record_landed_change` 那两处。判据一致，所以这里数出来的和作者随后看到的
    # 必然是同一批。
    usable = [ls for ls in (applicable_hunks(p, body) for p in proposals) if ls]
    return {"proposals": len(usable), "hunks": sum(len(ls) for ls in usable)}


def pending_review_note(
    project_path: Path, chapter_no: Optional[int], current_file: str
) -> str:
    """某一章压着多少处**作者尚未处置**的 AI 改动 —— 附在"读这一章"的工具结果后面。

    无未处置项时返回空串。稳态下一分钱不占，这是这条注解能常驻读路径的前提。

    Args:
        current_file: 这一章**当前在磁盘上的整份文本**（含 H1）。标题由本函数自己剥，
            好让各个调用点没有"剥没剥"这个选项 —— 加/剥不对称会数出假的冲突份数
            （与 project.py 的 _chapter_body、version_manager.diff_against 同一条理由）。
    """
    if chapter_no is None:
        return ""
    summary = pending_review_summary(project_path, chapter_no, current_file)
    if not summary["proposals"]:
        return ""

    # ⚠️ 这句说的是"已经在正文里了"，不是旧语义那句"尚未生效"。方向反过来的后果是
    # 现成的：模型读到旧那句会以为自己的改动还悬着，于是原样再写一遍 —— 而它这一遍
    # 确实落了盘，账上因此多挂一份互斥的改动，作者对着两版同一处不知道哪版是你要的。
    note = (
        f"\n\n📝 这一章有 {summary['proposals']} 份**尚未处置**的 AI 改动"
        f"（共 {summary['hunks']} 处）：它们**已经写进正文**，你现在读到的就是改后的文字。"
        "作者还没逐处「采纳」，随时可能把其中任何一处撤销回原文 —— 所以别把这版当定稿继续"
        "往下盖，更不要为了「让它生效」再写同一处一遍（那只会多挂一条账）。"
    )
    return note


def reverted_change_is_live(hunk: Hunk, current_body: str) -> bool:
    """这一处"作者已退回"的记录，今天还算不算一笔账。

    判据两句话：**AI 那一版（`h.old`）已经不在正文里，且（若 `h.new` 非空）原文又回到了
    正文里**。三种 hunk 各自读作：

      AI 新增被删掉（`h.new` 空，退回 = 删掉现文）
          ⇒ 只看 `h.old` 还在不在。还在 ⇒ 没退回（或又被写回去了），不算账。
      AI 删除被插回（`h.old` 空，退回 = 把原文插回来）
          ⇒ 只看 `h.new` 在不在。不在 ⇒ 那次删除仍然生效着，这笔退回还没发生过。
      改写（两侧都非空）
          ⇒ 两侧都要：AI 那版已消失**且**原文回来了，才叫"这一处已经退回了"。

    ⚠️ **不能沿用 `applicable_hunks`**（旧语义里这条判据用的就是它）。`is_applicable` 问的是
    "`h.old` 还能不能在现正文里定位上"，也就是"还能不能退回"；被退回的那一处恰好**再也不
    能定位**（`h.old` 已被换掉了）。沿用它会刚好在"作者刚刚退回"那一刻判成过期 ——
    而那正是最该提醒模型"这一处作者已经退了、别再改回去"的时刻。判据必须与它要回答的
    问题同源，这里问的是"退回发生过没有"，不是"退回还做不做得到"。

    作者后来把这段整个重写掉（两侧都找不到）时它也返回 False：继续 nag 一句正文里
    已经不存在的事实，只会把模型的注意力往错方向带。这条判据因此顺带让台账自动过期，
    不需要另设 TTL。
    """
    texts = [t for _, _, t in split_paragraphs(current_body)]
    if hunk.old and _find_run(texts, hunk.old, 0) >= 0:
        return False
    if hunk.new and _find_run(texts, hunk.new, 0) < 0:
        return False
    return bool(hunk.old or hunk.new)


def rejected_review_note(
    project_path: Path, chapter_no: Optional[int], current_file: str
) -> str:
    """这一章有几处改动作者已经退回原文 —— 附在"读这一章"的工具结果后面。

    与 `pending_review_note` 对称，补的是 R3 那个洞：模型重读那一章时，"作者刚把这一处
    退回原文"与"我根本没提过"在磁盘上长得一模一样（都是原文），于是它原地再改一遍，
    作者原地再退一次。留一份 `rej_` 记录 + 这一句回告，是唯一对称补上这个洞的办法。

    判据见 `reverted_change_is_live`：**AI 那一版已不在正文里、原文又回来了，才算一笔账**。
    方向与旧语义相反（旧的那句是"被拒改动的那个原话还在正文里"），因为旧语义下"拒绝"
    意味着从没写入，新语义下"退回"意味着正文已被换回去。

    数的是**去重之后的处数**（按 `Hunk.id`）：同一处被退两遍就是台账上的两条记录，
    但盘上仍然只有一处别再去动它。而"改回去→再被退"恰恰是本模块要打断的那个循环，
    若按记录行数报数，最该说准的时候它说得最离谱。

    只报处数、不报内容：被退回的措辞是 AI 写的、作者明确不要的东西，
    把它原样送回上下文等于再递一次。
    """
    if chapter_no is None:
        return ""
    records = ChapterProposalStore(Path(project_path)).list_rejected(chapter_no)
    if not records:
        return ""

    body = body_of(current_file or "")
    live = len({
        h.id
        for r in records
        for h in r.hunks
        if reverted_change_is_live(h, body)
    })
    if not live:
        return ""

    return (
        f"\n\n⛔ 这一章有 {live} 处 AI 改动**已被作者撤销原文**，正文里现在就是撤销后的样子。"
        "**不要再把它们改回去**：作者已经用一次撤销表过态，改回去只会让他再撤一次。"
        "确实认为这个改动必要，就在回答里说明理由并直接问他要不要，别提交。"
    )


def revert_recurrence_note(
    project_path: Path, chapter_no: Optional[int], proposal: Optional[Proposal]
) -> str:
    """刚写进去的这几处里，有几处**正是作者退回过的那一处** —— 附在**写正文的回执尾部**。

    **为什么另外三处信号在这一刻全是静音的**（这一句的存在理由，不是锦上添花）：
    `rejected_review_note`、跨章台账段（`rejection_ledger_section`）、审阅总览数的都是
    "退回**仍然生效**"，判据 `reverted_change_is_live` —— 而"重提"恰恰把 AI 那一版又写回了
    正文，于是那个判据当场变假，三处一起闭嘴。**R3 那个循环里最该响的一刻，正是它们
    一起安静的一刻**：作者退、模型写回、账上"仍然生效"归零 ⇒ 系统看起来干干净净，
    而作者屏幕上那一处又要变回去了。
    ⇒ 所以这一句的判据只能是 **`Hunk.id` 逐字相同**（内容哈希），**绝不许过 live**。
    把它接进 live 那一族，本函数就退化回它要补的那个洞。

    三个边界都得说清：
    · **下界，而且知道漏在哪**：`Hunk.id = sha256([old, new, after])`，而现跑证实 `after`
      装的是**前一段**的文字 —— 于是"同一处重犯但邻段也改了"对不上号，"换了两个字的重犯"
      也对不上号。宁可按逐字算准，不做相似度猜测：误报一次"你重犯了"被作者看见是假的，
      这句以后就没人信（判据 `test_a_repeat_with_a_changed_neighbour_is_not_reported`
      钉的就是这个形状，将来换尺子必须连它一起改）。
    · **只报处数与遍数，不寄被退回的文字**：那些措辞是 AI 写的、作者明确不要的东西，
      原样送回上下文等于再递一次（与 `rejected_review_note`、台账段同一条律）。
    · **不拦**：改动此刻已经在正文里（2026-11-10 之后没有待审队列）。这句要的是模型把
      它当"没谈定"处理 —— 说明理由去问，或者自己换回原文；替作者挡下这次写入不是这里的事，
      那是"拿少一次打扰去换系统替作者做主"。

    Args:
        proposal: **这一次落盘刚记下的那份账**（`record_landed_change` 的返回值）。
            传 None（这一轮没有实质改动）时返回空串。
    """
    if chapter_no is None or proposal is None or not proposal.hunks:
        return ""
    tally: Dict[str, int] = {}
    for record in ChapterProposalStore(Path(project_path)).list_rejected(chapter_no):
        for hunk in record.hunks:
            tally[hunk.id] = tally.get(hunk.id, 0) + 1
    if not tally:
        return ""

    hit = [h.id for h in proposal.hunks if h.id in tally]
    if not hit:
        return ""
    worst = max(tally[hid] for hid in hit)
    repeated = next((hid for hid in hit if tally[hid] == worst and worst > 1), "")

    lines = [
        f"\n\n⛔ 这一次写进去的内容里，有 {len(hit)} 处**与作者退回过的那一处逐字相同**"
        "（按内容对上的，不是猜的）。"
    ]
    if repeated:
        lines.append(f"其中有一处作者已经退回过 **{worst}** 次 —— 这是第 {worst + 1} 遍。")
    lines.append(
        "改动已经在正文里了，但请把它当作**还没谈定**：要么在回答里说明你为什么认为该改、"
        "直接问作者要不要；他没说要，就把这几处换回原文。**别等作者再退一次** —— "
        "同一处反复第三次，消耗的不是你的时间，是他还愿不愿意继续改这本书。"
    )
    return "".join(lines)
