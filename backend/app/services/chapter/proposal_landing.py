"""把待审提案落地成正文的唯一实现 —— 端点与工具同调这一处。

为什么单独一个模块，而不是放进 `chapter_proposal.py`：那个模块管的是**提案库与定位**
（读写 `prop_*.json`、算 hunk、按段落锚点定位），它从不碰 `ChapterStore`、不写版本快照、
不做索引记账。落地这件事要同时动那三样，塞进去等于让提案库长出一条写正文的手，
而"提案库只读正文"正是审阅闸门敢在写盘前拦一道的前提。

为什么必须由端点与工具**共用**（`docs/harness-alignment.md` §E5 契约 1）：
采纳链路里有三条一旦分叉就各自好笑的规矩 ——
① 冲突判据（那一处的原话被作者改掉就不许硬写）、② 版本归属（必须用提案自带的
`(session_id, turn_seq)`，不在落地那一刻现读当前轮，`chapter_proposal.py:167-171` 明令禁止的那件事）、
③ 事务性（选中的一处定位不上就整体不写）。
两份实现里改了一份另一份没改，结果就是同一个提案**点按钮成功、走对话半写**，
而半份改动既不通顺也没法靠再点一次撤销。§E5 的 T5 把这件事钉成封条。

状态是三态而不是布尔（契约 4：绝不半成功报成功）：
`applied` / `conflict` / `gone` / `not_found` / `unreadable` / `version_backup_failed`。
调用方各自翻译成 HTTP 码（端点）或 `ToolResult`（工具），**判据只在这里有一份**。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, Sequence

from app.core.logging_config import get_logger

logger = get_logger(__name__)

STATUS_APPLIED = "applied"
STATUS_CONFLICT = "conflict"
STATUS_GONE = "gone"
STATUS_NOT_FOUND = "not_found"
STATUS_UNREADABLE = "unreadable"
STATUS_BACKUP_FAILED = "version_backup_failed"


@dataclass(frozen=True)
class Landing:
    """一次落地尝试的结果（一字未写时 `applied=0`，且磁盘上什么都没发生）。

    `error` 只在 `version_backup_failed` 时带 —— 它 carrying 的是
    `VersionBackupFailed` 本身，因为"盘满"与"快照撞号"要给作者的下一步动作不一样，
    那句人话由调用方按异常类型分档（见 `project.py::_backup_refusal_text`），
    服务层不替界面决定措辞。
    """

    status: str
    chapter_no: int
    proposal_id: str = ""
    applied: int = 0
    remaining: int = 0
    word_count: int = 0
    hunk_id: str = ""
    anchor: str = ""
    missing_hunk_ids: Sequence[str] = ()
    message: str = ""
    error: Optional[BaseException] = field(default=None, compare=False, repr=False)

    @property
    def ok(self) -> bool:
        return self.status == STATUS_APPLIED


def _current_body(project_path: Path, chapter_no: int) -> Optional[str]:
    """读某一章当前在磁盘上的正文（不含 H1）。None = 这一章读不出来。

    口径与 GET /chapter 完全一致（原 `project.py::_chapter_body` 的规矩搬到这里）：
    审阅比的是"编辑器里那份"，采纳后写的也是那一份。中间只要有一次 H1 的加/剥不对称，
    就会出现"H1 被删了"这种根本不存在的差异。
    """
    from app.novel_services import chapter_utils
    from app.services.chapter.chapter_text import body_of

    text = chapter_utils.read_chapter(project_path, chapter_no)
    if text is None:
        return None
    return body_of(text)


def _pick(proposal, hunk_ids: Optional[Sequence[str]]):
    """按 id 取要落地的那些改动，**保持文档顺序**（顺序错乱会让锚点互相打架）。

    省略 = 全部。**只取点中的那几处**，不是"整份提案"—— 提案不是整章覆写：
    一处 ✓ 只该把那一处写进稿子，其余各处继续挂在同一份提案上等作者点头。

    请求里出现提案上没有的 id 就整体作罢：那说明调用方拿的是一份过期列表
    （这一处已被摘走或已落地过），此时"把剩下的几处写进去"等于替作者
    猜他要干什么 —— 而这个动作的后果是改写他的稿子。
    """
    if not hunk_ids:
        return list(proposal.hunks), []
    wanted = set(hunk_ids)
    have = {h.id for h in proposal.hunks}
    missing = [i for i in hunk_ids if i not in have]
    if missing:
        return [], missing
    return [h for h in proposal.hunks if h.id in wanted], []


def land_proposal(
    project_path: Path,
    chapter_no: int,
    proposal_id: str,
    hunk_ids: Optional[Sequence[str]] = None,
) -> Landing:
    """把一份提案里选中的改动写进正文。唯一入口，端点与工具都走它。

    事务性：选中的任何一处定位不上就**整体不写**（`apply_hunks` 抛 `LocateError`，
    我们原样返回 conflict）。半份改动既不通顺，也没法靠再点一次撤销。

    只落地一部分时，未被落地的那些仍挂在同一份提案上待审（`replace_hunks`）——
    内联审阅里每处各有一对 ✓/✕，点了其中一处不该顺手作废其余几处。
    全落完（或省略 `hunk_ids`）才是"这份提案处理完了"。

    幂等（契约 5）：这一份已经不在盘上了 ⇒ 回 `not_found`，不是异常、更不是"成功 0 处"。
    """
    from app.services.chapter.chapter_proposal import (
        ChapterProposalStore,
        LocateError,
        apply_hunks,
    )
    from app.services.chapter.chapter_store import ChapterStore, VersionBackupFailed

    project_path = Path(project_path)
    store = ChapterProposalStore(project_path)
    proposal = store.get(chapter_no, proposal_id)
    if proposal is None:
        return Landing(
            status=STATUS_NOT_FOUND,
            chapter_no=chapter_no,
            proposal_id=proposal_id,
            remaining=len(store.list_pending(chapter_no)),
            message="这一份提案已经不在待审里了（已落地，或作者自己改掉了原文被摘走）。",
        )

    selected, missing = _pick(proposal, hunk_ids)
    if missing:
        return Landing(
            status=STATUS_GONE,
            chapter_no=chapter_no,
            proposal_id=proposal.id,
            missing_hunk_ids=tuple(missing),
            remaining=len(store.list_pending(chapter_no)),
            message="这几处改动已经不在这份提案里了（可能被作者改掉了原文，或已采纳过）。",
        )

    current_body = _current_body(project_path, chapter_no)
    if current_body is None:
        return Landing(
            status=STATUS_UNREADABLE,
            chapter_no=chapter_no,
            proposal_id=proposal.id,
            remaining=len(store.list_pending(chapter_no)),
            message=f"第 {chapter_no} 章的正文读不出来，一字未写。",
        )

    try:
        new_body = apply_hunks(current_body, selected)
    except LocateError as e:
        return Landing(
            status=STATUS_CONFLICT,
            chapter_no=chapter_no,
            proposal_id=proposal.id,
            hunk_id=e.hunk.id,
            anchor=e.hunk.preview()["anchor"],
            remaining=len(store.list_pending(chapter_no)),
            message="这一处的原文已被改动，无法定位。请重新审阅后再落地。",
        )

    # 标 pre_accept 而不是笼统的"手动保存"：这一版是"AI 要改掉之前的原稿"，
    # 它是唯一能撤销这次落地的东西，必须留在里程碑档（不随时间衰减），
    # 也不能混在 ⌘S 那一堆里让作者翻历史时认不出来。
    #
    # 归属从**提案身上**取，不在这里现读当前轮次：HTTP 采纳那一刻不在任何轮次之内；
    # 而工具那条路虽然在轮次里，读的也必须是提案自带的那一对 —— 否则同一个提案
    # 走两条通道会记出两个归属，"整体撤回这轮任务"就会退错版本，而界面看着全成功。
    # 这条是 §E5 契约 2，也是 T6 断言的东西。
    try:
        entry = ChapterStore(project_path).save_content(
            chapter_no,
            new_body,
            force_version=True,
            version_source="pre_accept",
            version_attribution=(proposal.session_id, proposal.turn_seq),
        )
    except VersionBackupFailed as e:
        # 提案**不被消费**：拒绝发生在 replace_hunks/delete 之前，作者修好磁盘可以原样再来一次
        return Landing(
            status=STATUS_BACKUP_FAILED,
            chapter_no=chapter_no,
            proposal_id=proposal.id,
            remaining=len(store.list_pending(chapter_no)),
            error=e,
            message="上一版没能存进版本历史，所以这次落地被拒绝了：正文一个字没动。",
        )

    applied_ids = {h.id for h in selected}
    rest = [h for h in proposal.hunks if h.id not in applied_ids]
    if rest:
        store.replace_hunks(proposal, rest)
    else:
        store.delete(chapter_no, proposal.id)

    remaining = len(store.list_pending(chapter_no))
    try:
        from app.novel_services.data.story_state import schedule_auto_update

        schedule_auto_update(project_path, chapter_no, new_body)
    except Exception as e:  # 记账失败不能让落地失败——改动已经写进正文了
        logger.warning(f"⚠️ 索引刷新调度失败（不影响落地）: {entry.chapter_id} ({e})")

    logger.info(
        f"✅ 提案已落地: {entry.chapter_id} {proposal.id}"
        f"（{len(selected)}/{len(proposal.hunks)} 处），剩余待审 {remaining}"
    )
    return Landing(
        status=STATUS_APPLIED,
        chapter_no=chapter_no,
        proposal_id=proposal.id,
        applied=len(selected),
        remaining=remaining,
        word_count=entry.word_count,
        message=f"已落地 {len(selected)} 处改动",
    )


# ⚠️ 这里**刻意没有**一个"落地整章所有待审"的入口（曾写过一版 `land_chapter_pending`，
# 零调用方，删了）。理由不是省代码，是射程口径：
#   章级整批 = "作者按下发送**这一刻之后**这一章悬着的所有改动"，
#   凭据快照 = "作者按下发送**那一刻**他那一张摊着的几份提案"。
# 前者会把模型在本轮里新提、作者从没看过 diff 的改动一起写进稿子 —— 那正是 §E5
# 不变量 2 要挡的那件事，而它只要存在一个看起来正当的入口，就迟早会有人接。
# 与此同形的教训见刚删掉的 `app/core/timezone.py`：**一个没人读、语义又略宽一档的
# 产地不是备用工具，是给下一个人准备的错。** 逐份落地的循环在工具那一侧（它读快照）。
