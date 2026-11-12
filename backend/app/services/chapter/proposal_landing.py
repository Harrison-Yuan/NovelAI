"""把一处已生效的 AI 改动退回原文的唯一实现 —— 各个处置入口同调这一处。

⚠️ 语义在 2026-11-10 翻过面（理由见 `chapter_proposal.py` 模块头）。存储层的 hunk 现在是
**退回方向**：`h.old` = 此刻磁盘上的那一版（AI 改成的），`h.new` = 退回去之后变成的（原文）。
于是这个文件里的定位与写盘逻辑一行都不用改 —— 它过去叫"把提案落地成正文"，现在做的事
叫"把这一处退回原文"。函数名 `land_proposal`、状态名 `STATUS_APPLIED` 都是那一轮的遗留，
本轮不改名（改名的代价落在端点与测试上，收益只有好看），只把措辞钉在事实上。

为什么单独一个模块，而不是放进 `chapter_proposal.py`：那个模块管的是**账本与定位**
（读写 `prop_*.json`、算 hunk、按段落锚点定位），它从不碰 `ChapterStore`、不写版本快照、
不做索引记账。处置这件事要同时动那三样，塞进去等于让账本长出一条写正文的手，
而"账本自己不动正文"正是"作者的每一次点击都只影响他说要影响的那一段"的前提。

为什么必须由**所有处置入口共用**这一处（`docs/harness-alignment.md` §E5 契约 1）：
退回链路里有三条一旦分叉就各自好笑的规矩 ——
① 冲突判据（那一处的现文被作者改掉就不许硬退）、② 版本归属（必须用账目自带的
`(session_id, turn_seq)`，不在处置那一刻现读当前轮，`chapter_proposal.py` 明令禁止的那件事）、
③ 事务性（选中的一处定位不上就整体不写）。
现在读它的是三个端点（逐处退回 / 整份退回 / 整章「全撤回」）——一处 / 一份 / 一章三种射程
共用同一段收尾。两份实现里改了一份另一份没改，结果就是同一个动作**点按钮成功、
走另一条路半写**，而半份改动既不通顺也没法靠再点一次撤销。§E5 的 T5 把这件事钉成封条。
（旧语义下还有一个"对话通道"的调用方 `land_pending_proposals`，随那套授权凭据一起删了；
这条"只有一处实现"的纪律不因调用方变少而失效 —— 下一个入口照样必须走这里。）

状态是三态而不是布尔（契约 4：绝不半成功报成功）：
`applied` / `conflict` / `gone` / `not_found` / `unreadable` / `version_backup_failed`。
调用方各自翻译成 HTTP 码，**判据只在这里有一份**。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, Sequence

from app.core.logging_config import get_logger
from app.services.chapter.chapter_identity import chapter_ref

logger = get_logger(__name__)

STATUS_APPLIED = "applied"
STATUS_CONFLICT = "conflict"
STATUS_GONE = "gone"
STATUS_NOT_FOUND = "not_found"
STATUS_UNREADABLE = "unreadable"
STATUS_BACKUP_FAILED = "version_backup_failed"


@dataclass(frozen=True)
class Landing:
    """一次退回尝试的结果（一字未写时 `applied=0`，且磁盘上什么都没发生）。

    字段名 `applied` / `status` 是旧语义那一轮留下的（当时读作"写进去了几处"），
    现在读作"退回了几处"。改名会连带 HTTP 响应键（前端契约），故只登记不改。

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
    审阅比的是"编辑器里那份"，退回时写的也是那一份。中间只要有一次 H1 的加/剥不对称，
    就会出现"H1 被删了"这种根本不存在的差异。
    """
    from app.novel_services import chapter_utils
    from app.services.chapter.chapter_text import body_of

    text = chapter_utils.read_chapter(project_path, chapter_no)
    if text is None:
        return None
    return body_of(text)


def _pick(proposal, hunk_ids: Optional[Sequence[str]]):
    """按 id 取要退回的那些改动，**保持文档顺序**（顺序错乱会让锚点互相打架）。

    省略 = 全部。**只取点中的那几处**，不是"整份账"—— 一份账不是整章覆写：
    一处「退回」只该把那一处换回原文，其余各处继续挂在同一份账上等作者处置。

    请求里出现账上没有的 id 就整体作罢：那说明调用方拿的是一份过期列表
    （这一处已被作者退回、收下，或已被摘走），此时"把剩下的几处退回去"等于替作者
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
    """把一份账里选中的那些处**退回原文**。唯一入口，各个处置端点都走它。

    函数名说的是旧语义的"落地"。在新语义里 `apply_hunks(body, hunks)` 拿到的 hunk 是
    退回方向（`old` = 现文，`new` = 原文），所以这一行写盘写的就是原文 ——
    名字反了，动作没反。改名的连带代价见模块头，本轮只把措辞钉在事实上。

    事务性：选中的任何一处定位不上就**整体不写**（`apply_hunks` 抛 `LocateError`，
    我们原样返回 conflict）。半份退回既不通顺（一段回到原文、隔壁留着 AI 那版），
    也没法靠再点一次撤销。

    只退回一部分时，未被退回的那些仍挂在同一份账上（`replace_hunks`）——
    内联审阅里每处各有「收下 / 退回」，点了其中一处不该顺手作废其余几处。
    全退完（或省略 `hunk_ids`）才是"这份账处置完了"。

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
            message="这一份账已经不在未处置清单里了（作者已退回或收下，"
                    "或那些改动已被作者改掉原话后被摘走）。",
        )

    selected, missing = _pick(proposal, hunk_ids)
    if missing:
        return Landing(
            status=STATUS_GONE,
            chapter_no=chapter_no,
            proposal_id=proposal.id,
            missing_hunk_ids=tuple(missing),
            remaining=len(store.list_pending(chapter_no)),
            message="这几处改动已经不在这份账上了（可能已被作者退回、收下，或被摘走）。",
        )

    current_body = _current_body(project_path, chapter_no)
    if current_body is None:
        return Landing(
            status=STATUS_UNREADABLE,
            chapter_no=chapter_no,
            proposal_id=proposal.id,
            remaining=len(store.list_pending(chapter_no)),
            # 念身份原样，不造序数：这一章连正文都读不出来，`chapter_no` 到 `order`
            # 的换算在这里尤其不可信（文件不在盘上时顺序表位置本身就可能已经变了）。
            message=f"{chapter_ref(chapter_no)} 的正文读不出来，一字未写。",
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
            message="这一处的现文已被改动，退不回去。请重新读这一章后再处置。",
        )

    # ⚠️ 命名债务：`version_source` 仍写 `pre_accept`。它的含义已经从"采纳之前的那一版"
    # 变成"**退回之前**的那一版"（也就是 AI 改成的那一版还在盘上的那一刻）。取值不改是因为
    # 版本历史界面、`chapter_version_manager` 的归档口径与前端都按这个名字分拣；
    # 它的"accept"字样与作者的直觉相反，读历史时要按新含义读。
    #
    # 标这个 source 而不是笼统的"手动保存"：这一版是"作者要抽走之前的那一版"，
    # 它是唯一能撤销这次退回的东西，必须留在里程碑档（不随时间衰减），
    # 也不能混在 ⌘S 那一堆里让作者翻历史时认不出来。
    #
    # 归属从**账目身上**取，不在这里现读当前轮次：HTTP 处置那一刻不在任何轮次之内；
    # 而读的也必须是账目自带的那一对 —— 否则同一份账走两条通道会记出两个归属，
    # "整体撤回这轮任务"就会退错版本，而界面看着全成功。这条是 §E5 契约 2。
    try:
        entry = ChapterStore(project_path).save_content(
            chapter_no,
            new_body,
            force_version=True,
            version_source="pre_accept",
            version_attribution=(proposal.session_id, proposal.turn_seq),
        )
    except VersionBackupFailed as e:
        # 记录**不被消费**：拒绝发生在 replace_hunks/delete 之前，作者修好磁盘可以原样再来一次
        return Landing(
            status=STATUS_BACKUP_FAILED,
            chapter_no=chapter_no,
            proposal_id=proposal.id,
            remaining=len(store.list_pending(chapter_no)),
            error=e,
            message="退回前的那一版没能存进版本历史，所以这次退回被拒了：正文一个字没动。",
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
    except Exception as e:  # 记账失败不能让退回失败——正文已经换回原文了
        logger.warning(f"⚠️ 索引刷新调度失败（不影响退回）: {entry.chapter_id} ({e})")

    logger.info(
        f"✅ 改动已退回原文: {entry.chapter_id} {proposal.id}"
        f"（{len(selected)}/{len(proposal.hunks)} 处），该章还剩 {remaining} 份未处置"
    )
    return Landing(
        status=STATUS_APPLIED,
        chapter_no=chapter_no,
        proposal_id=proposal.id,
        applied=len(selected),
        remaining=remaining,
        word_count=entry.word_count,
        message=f"已把 {len(selected)} 处改动退回原文",
    )


# ⚠️ 这里**刻意没有**一个"把整章所有未处置的账一次性退回"的入口（旧语义下曾写过一版
# `land_chapter_pending`，零调用方，删了）。理由仍然是射程口径：章级整批的动作归
# `POST /chapter/proposals/reject-all`（编辑器顶栏「全撤回」），它自己负责逐份循环、
# 留痕与"没退干净就如实报"。服务层再开一个看起来更短的入口，就等于给下一次"退多了"
# 准备好一条正当的路。**一个没人读、语义又略宽一档的产地不是备用工具，是给下一个人准备的错。**
# 与此同形的教训见刚删掉的 `app/core/timezone.py`。
