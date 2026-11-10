"""改动归属（P0a）—— 每一版正文要知道"是哪条会话的第几轮 AI 任务改的它"。

这份元数据是"整体撤回这次任务"唯一的立足点（docs/creation-scenarios.md §5.1 律二、§6.2 P0）。
版本快照只有 `version / timestamp / source / word_count / file`，而 `source` 是
**类别**不是**身份**："pre_accept" 只说"退回之前那一版"，答不了"哪一轮的改动"。

⚠️ 2026-11-10 语义翻面之后，这条链**更**吃紧而不是更松：改动当场落盘，所以归属必须在
**记账那一刻**（`record_landed_change`）盖到账目身上 —— 已经没有"作者点头之后才写盘"那次
机会可以替它补标。链路上那个反直觉的地方原样保留，本文件大部分测试都在钉它：

    **处置（退回）一次改动时，不在任何轮次之内。**

那是作者的一次独立 HTTP 请求。所以归属只能从**账目身上**读出来、透传给版本快照。
任何一环搞错方向，后果都不是报错而是**记错人**：快照挂着作者点击那一刻恰好在跑的别人的
轮次，于是"撤回第 3 轮"退掉的是别的任务的稿子，而界面回报成功 ——
与本次改造要根治的那类静默错误一模一样。

四类失败各自有对应的测试：
  记错人    → test_revert_uses_the_accounts_turn_not_the_live_one
  记成自己现读的 → test_revert_does_not_read_the_live_turn
  作者手改被误标 → test_manual_save_has_no_attribution
  老数据被猜   → test_old_account_file_loads_as_no_attribution（并锁"缺键 ≠ 第 0 轮"）

夹具说明：工具路径（`edit_file` / `write_file`）自己就会落盘 + 记账，所以这里**从
`list_pending()` 直接取刚记下的那一条**，不再读回执里的 `proposal_id` —— 那个键随闸门一起
删了；账目本身才是归属的承载物。造账的三条用例走 `land_and_record()`：先写盘、再记账。
"""

import asyncio
import json

import pytest

from app.api.endpoints import project as api
from app.langgraph_agent.run_context import AgentRunContext, current_attribution
from app.novel_services.data.chapter_version_manager import ChapterVersionManager
from app.services.chapter.chapter_proposal import ChapterProposalStore
from app.services.chapter.chapter_store import ChapterStore
from app.services.chapter.chapter_text import body_of
from app.services.project.project_context import project_context
from app.tools.atomic import file_tools

CID = "chapter_00001"
CHAPTER_REL = "chapters/chapter_00001_开局.md"
ORIGINAL = "他推开门，走进雨里。\n\n风很大，他裹紧了外套。"
AI_EDIT = "他推开门，走进雨里。\n\n风很大，他攥紧了伞柄。"


def call(coro):
    return asyncio.run(coro)


def edit(**kwargs):
    return asyncio.run(file_tools._edit_file_fn(**kwargs))


def write(path: str, content: str):
    return asyncio.run(file_tools._write_file_fn(file_path=path, content=content))


def versions(project):
    return ChapterVersionManager(project).list_versions(CID)


def meta_of(project, source):
    """取某一个来源标记的最新那版元数据（撤回算法读的就是这些字段）"""
    hits = [v for v in versions(project) if v.get("source") == source]
    assert hits, f"没有 {source} 这一版，现有：{[v.get('source') for v in versions(project)]}"
    return hits[-1]


def body_on_disk(project, chapter_no=1):
    entry = ChapterStore(project).index.by_no(chapter_no)
    assert entry is not None, f"第{chapter_no}章不在盘上"
    return body_of(entry.path.read_text(encoding="utf-8"))


def one_account(project, chapter_no=1):
    """刚被记下的那一条账 —— 回执里已经没有 `proposal_id` 可读了，账本身就是那份事实。"""
    pending = ChapterProposalStore(project).list_pending(chapter_no)
    assert len(pending) == 1, f"应当只有一条未处置账目：{[p.id for p in pending]}"
    return pending[0]


def land_and_record(project, landed_body, turn=(None, None), chapter_no=1):
    """AI 把这一章**落盘成了** `landed_body` 并记账（先写盘、再记账）。

    顺序不能反：只记账不写盘造的是一条指向"盘上不存在的内容"的假账，任何走
    `prune_unapplicable` 的读取路径（含处置端点）都会当场把它摘掉。
    """
    session_id, turn_seq = turn
    prev_body = body_on_disk(project, chapter_no)
    if landed_body != prev_body:
        ChapterStore(project).save_content(
            chapter_no, landed_body, force_version=True,
            version_source="pre_edit_backup",
            version_attribution=(session_id, turn_seq),
        )
    proposal = ChapterProposalStore(project).record_landed_change(
        chapter_no,
        prev_body=prev_body,
        landed_body=landed_body,
        source_tool="edit_file",
        session_id=session_id,
        turn_seq=turn_seq,
    )
    assert proposal is not None and proposal.hunks, "夹具没能产出一条账目"
    return proposal


def _prepare_book(tmp_path, monkeypatch, *, turn=("sess_x", 7)):
    """把 tmp_path 装成"已有一章正文的作品"，并让工具层以为自己在那一轮里"""
    monkeypatch.setattr(project_context, "is_project_open", lambda: True)
    monkeypatch.setattr(project_context, "get_project_path", lambda: tmp_path)
    monkeypatch.setattr(file_tools, "_get_project_path", lambda: tmp_path)
    monkeypatch.setattr(file_tools, "_current_attribution", lambda: turn)

    (tmp_path / "chapters").mkdir(parents=True, exist_ok=True)
    call(api.create_chapter(api.CreateChapterRequest(title="开局")))
    call(api.save_chapter_content(
        api.SaveChapterRequest(chapter_id=CID, content=ORIGINAL)
    ))
    return tmp_path


@pytest.fixture
def book(tmp_path, monkeypatch):
    return _prepare_book(tmp_path, monkeypatch, turn=(None, None))


@pytest.fixture
def tagged(monkeypatch):
    """让工具层以为自己在 sess_x 的第 7 轮里（P0a 只关心值有没有流到该去的地方）"""
    monkeypatch.setattr(file_tools, "_current_attribution", lambda: ("sess_x", 7))
    return ("sess_x", 7)


# ==================== 源头：轮号确实来自事件流 ====================


def test_current_attribution_reads_the_live_turn_from_the_event_log(tmp_path):
    """不在运行内 = (None, None)；在运行内 = (会话 id, 当前轮)，且随轮次推进

    这是"归属的唯一入口"。它必须读事件流的权威（`SessionEventLog.current_turn`），
    而不是自己数：工具层自己维护一份轮号，就是第二套真相。
    """
    async def scenario():
        assert current_attribution() == (None, None)

        async with AgentRunContext(session_id="sess_a", project_path=tmp_path) as ctx:
            assert current_attribution() == ("sess_a", 0)  # 还没开轮
            ctx.event_log.record_turn_start("第一条指令")
            assert current_attribution() == ("sess_a", 1)
            ctx.event_log.record_turn_start("第二条指令")
            assert current_attribution() == ("sess_a", 2)

        # 退出后必须干净：绑定还挂着的话，下一次 HTTP 请求会读到上一个 Agent 的轮次
        assert current_attribution() == (None, None)

    asyncio.run(scenario())


def test_nested_run_reports_its_own_turn(tmp_path):
    """子运行报自己的轮次，不报父的

    父第 5 轮委派出一个子运行，子自己从第 1 轮开始。若子读到 5，父与子的改动会
    混在同一个"任务"里，撤回父就把子写的字一起抹掉。
    """
    child_dir = tmp_path / "child"
    child_dir.mkdir()

    async def scenario():
        async with AgentRunContext(session_id="parent", project_path=tmp_path) as outer:
            outer.event_log.record_turn_start("派活")
            outer.event_log.record_turn_start("再派活")
            assert current_attribution() == ("parent", 2)

            async with AgentRunContext(session_id="child", project_path=child_dir) as inner:
                inner.event_log.record_turn_start("子的第一轮")
                assert current_attribution() == ("child", 1)

            assert current_attribution() == ("parent", 2)

    asyncio.run(scenario())


# ==================== 记账侧：归属在记那一刻盖上 ====================


def test_account_recorded_in_a_turn_carries_that_turn(book, tagged):
    r = edit(file_path=CHAPTER_REL, old_string="他裹紧了外套", new_string="他攥紧了伞柄")
    assert r.success and r.message.startswith("✅ 已编辑")
    assert body_on_disk(book) == AI_EDIT, "改动已落盘，账才能记在它身上"

    proposal = one_account(book)
    assert (proposal.session_id, proposal.turn_seq) == tagged


def test_account_recorded_outside_any_run_has_no_turn(book):
    edit(file_path=CHAPTER_REL, old_string="他裹紧了外套", new_string="他攥紧了伞柄")

    proposal = one_account(book)
    assert proposal.session_id is None
    assert proposal.turn_seq is None


def test_account_attribution_survives_the_round_trip_through_disk(book, tagged):
    """落盘再读回来不能变：撤回时要按轮次跨章找账目，读错就等于漏章"""
    edit(file_path=CHAPTER_REL, old_string="他裹紧了外套", new_string="他攥紧了伞柄")
    store = ChapterProposalStore(book)
    proposal_id = one_account(book).id

    raw = json.loads(store._proposal_path(CID, proposal_id).read_text(encoding="utf-8"))
    assert raw["session_id"] == "sess_x" and raw["turn_seq"] == 7

    reloaded = store.get(1, proposal_id)
    assert (reloaded.session_id, reloaded.turn_seq) == tagged
    # 列表读的是同一份文件，口径不能和单读不一致
    assert [(p.session_id, p.turn_seq) for p in store.list_pending(1)] == [tagged]


def test_old_account_file_loads_as_no_attribution(book):
    """打标上线前的账目文件缺这两个键 → None，不是 0

    折成 0 会把"不知道哪轮改的"伪装成"第 0 轮改的"，于是"撤回第 0 轮"能匹配上它，
    作者的旧改动被静默划进一个不存在的任务里。
    """
    edit(file_path=CHAPTER_REL, old_string="他裹紧了外套", new_string="他攥紧了伞柄")
    store = ChapterProposalStore(book)
    proposal_id = one_account(book).id
    path = store._proposal_path(CID, proposal_id)
    legacy = json.loads(path.read_text(encoding="utf-8"))
    legacy.pop("session_id", None)
    legacy.pop("turn_seq", None)
    path.write_text(json.dumps(legacy, ensure_ascii=False), encoding="utf-8")

    proposal = store.get(1, proposal_id)
    assert proposal.session_id is None
    assert proposal.turn_seq is None


def test_no_attribution_writes_no_keys(book):
    """没有归属就不写这两个键（与 pinned 同一手法）：每份账目挂一对 null 是纯噪声"""
    edit(file_path=CHAPTER_REL, old_string="他裹紧了外套", new_string="他攥紧了伞柄")
    store = ChapterProposalStore(book)
    raw = json.loads(
        store._proposal_path(CID, one_account(book).id).read_text(encoding="utf-8")
    )

    assert "session_id" not in raw and "turn_seq" not in raw


# ==================== 处置侧：从账目身上读，绝不现读 ====================


def test_revert_tags_the_snapshot_with_the_accounts_turn(tmp_path, monkeypatch):
    """退回后，那一版快照必须带账目的归属 —— 撤回靠的就是这个字段"""
    root = _prepare_book(tmp_path, monkeypatch)

    async def scenario():
        proposal = land_and_record(root, AI_EDIT, turn=("sess_x", 7))
        await api.post_chapter_proposal_apply(
            api.ProposalApplyRequest(chapter_id=CID, proposal_id=proposal.id)
        )

    asyncio.run(scenario())

    snapshot = meta_of(root, "pre_accept")
    assert snapshot["session_id"] == "sess_x"
    assert snapshot["turn_seq"] == 7


def test_revert_uses_the_accounts_turn_not_the_live_one(tmp_path, monkeypatch):
    """🔴 反例：账目出自第 7 轮，退回那一刻另一个会话正在跑第 3 轮

    这是整条链最容易做错的一处，做错之后不报错、只是记错人。
    若处置时现读当前轮，这份快照会被挂到 sess_y 的第 3 轮上 ——
    "撤回 sess_y 第 3 轮"会抹掉一段与它无关的稿子，而 sess_x 第 7 轮退不干净。
    """
    root = _prepare_book(tmp_path, monkeypatch)
    other = tmp_path / "other"
    other.mkdir()

    async def scenario():
        proposal = land_and_record(root, AI_EDIT, turn=("sess_x", 7))

        # 换一个会话、换一个轮次，模拟"作者点退回时恰好有别的 Agent 在跑"
        async with AgentRunContext(session_id="sess_y", project_path=other) as rival:
            for i in range(3):
                rival.event_log.record_turn_start(f"无关的第{i}轮")
            assert current_attribution() == ("sess_y", 3)  # 现读会读到这个

            await api.post_chapter_proposal_apply(
                api.ProposalApplyRequest(chapter_id=CID, proposal_id=proposal.id)
            )

    asyncio.run(scenario())

    snapshot = meta_of(root, "pre_accept")
    assert snapshot["turn_seq"] == 7, "记到处置那一刻的轮次上了"
    assert snapshot["session_id"] == "sess_x"


def test_revert_of_a_legacy_account_writes_no_attribution(book):
    """打标上线前的账目被退回：快照不该有归属，也不该有这两个键

    撤回遇到它时要如实报"无法归属到任务的历史改动"（§6.2 已知边界），
    而不是悄悄退错版本 —— 少退一格比假装退干净了诚实。
    """
    proposal = land_and_record(book, AI_EDIT, turn=(None, None))

    call(api.post_chapter_proposal_apply(
        api.ProposalApplyRequest(chapter_id=CID, proposal_id=proposal.id)
    ))

    snapshot = meta_of(book, "pre_accept")
    assert "session_id" not in snapshot and "turn_seq" not in snapshot


# ==================== 直接落盘的备份 ====================


def test_title_only_edit_backups_with_the_live_turn(book, tagged):
    """只改 H1（正文一字不差）时照样落盘、照样留 `pre_edit_backup` —— 但不记账

    走的是 `file_tools` 里那处**直调 `save_version`** 的备份 —— 它不经过
    `ChapterStore._backup`。这个事实本身值得钉一下：以为只有一个漏斗，
    新写入口就会漏掉归属。（记账那一侧的"只改 H1 不算改动"见
    `test_chapter_review_gate.py::test_title_only_change_is_written_and_not_recorded`。）
    """
    r = edit(file_path=CHAPTER_REL, old_string="# 开局", new_string="# 开局·修订")
    assert r.success

    snapshot = meta_of(book, "pre_edit_backup")
    assert (snapshot.get("session_id"), snapshot.get("turn_seq")) == tagged


def test_manual_save_has_no_attribution(book, tagged):
    """作者 ⌘S 是"这一版凭什么留"的理由，不是"哪轮 AI 任务"的归属

    手改档快照一律无标，撤回任务时才分得清"这期间作者自己动过手" ——
    那是必须弹 diff 确认的情形（§6.2 P0b 交叠保护），静默覆盖作者的手改是丢稿。

    `tagged` 是**故意挂上的副作用**（别当未用参数删掉）：让工具层以为正处在
    sess_x 第 7 轮里，再走一次 HTTP 手动保存。只有"轮次确实在跑"时仍然无标，
    才证明无归属来自"写入方是作者"这个判断，而不是碰巧没人打标。
    """
    call(api.save_chapter_content(
        api.SaveChapterRequest(chapter_id=CID, content="作者自己改的一段。", force_version=True)
    ))

    snapshot = meta_of(book, "manual_save")
    assert "session_id" not in snapshot and "turn_seq" not in snapshot


def test_finalize_is_not_attributed_to_any_turn(book):
    """定稿是作者主动钉的一版，不属于任何 AI 任务

    它调的是 `save_version(source="finalized", pinned=True)`，与"被谁覆盖掉"是两件事。
    给它挂轮次会让"定稿"出现在任务撤回的影响面里，而作者钉的板不该被撤回抹掉。
    """
    call(api.post_chapter_finalize(
        api.ChapterFinalizeRequest(chapter_id=CID, label="第一稿交付")
    ))

    snapshot = meta_of(book, "finalized")
    assert snapshot.get("pinned") is True
    assert "session_id" not in snapshot and "turn_seq" not in snapshot
