"""改动归属（P0a）—— 每一版正文要知道"是哪条会话的第几轮 AI 任务要覆盖它"。

这份元数据是"整体撤回这次任务"唯一的立足点（docs/creation-scenarios.md §5.1 律二、§6.2 P0）。
今天版本快照只有 `version / timestamp / source / word_count / file`，而 `source` 是
**类别**不是**身份**："pre_accept" 说的是"采纳提案之前那一版"，答不了"哪一轮的提案"。

链路上有一个反直觉的地方，本文件大部分测试都在钉它：

    **采纳提案时不在任何轮次之内。**

那是作者的一次独立 HTTP 请求。所以归属必须**在工具调用内创建提案那一刻**盖到提案身上，
采纳时从提案读出来、透传给版本快照。任何一环搞错方向，后果都不是报错而是**记错人**：
快照挂着作者点击那一刻恰好在跑的别人的轮次，于是"撤回第 3 轮"退掉的是别的任务的稿子，
而界面回报成功 —— 与本次改造要根治的那类静默错误一模一样。

四类失败各自有对应的测试：
  记错人    → test_accept_uses_the_proposals_turn_not_the_live_one
  记成自己现读的 → test_apply_does_not_read_the_live_turn
  作者手改被误标 → test_author_manual_save_has_no_attribution
  老数据被猜   → test_old_files_load_as_no_attribution（并锁"缺键 ≠ 第 0 轮"）
"""

import asyncio
import json

import pytest

from app.api.endpoints import project as api
from app.langgraph_agent.run_context import AgentRunContext, current_attribution
from app.novel_services.data.chapter_version_manager import ChapterVersionManager
from app.services.chapter.chapter_proposal import ChapterProposalStore
from app.services.project.project_context import project_context
from app.tools.atomic import file_tools

CID = "chapter_00001"
CHAPTER_REL = "chapters/chapter_00001_开局.md"
ORIGINAL = "他推开门，走进雨里。\n\n风很大，他裹紧了外套。"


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


# ==================== 提案侧：归属在创建那一刻盖上 ====================


def test_proposal_created_in_a_turn_carries_that_turn(book, tagged):
    r = edit(file_path=CHAPTER_REL, old_string="他裹紧了外套", new_string="他攥紧了伞柄")
    assert r.success and r.data.get("proposal_id")

    proposal = ChapterProposalStore(book).get(1, r.data["proposal_id"])
    assert (proposal.session_id, proposal.turn_seq) == tagged


def test_proposal_created_outside_any_run_has_no_turn(book):
    r = edit(file_path=CHAPTER_REL, old_string="他裹紧了外套", new_string="他攥紧了伞柄")

    proposal = ChapterProposalStore(book).get(1, r.data["proposal_id"])
    assert proposal.session_id is None
    assert proposal.turn_seq is None


def test_proposal_attribution_survives_the_round_trip_through_disk(book, tagged):
    """落盘再读回来不能变：撤回时要按轮次跨章找提案，读错就等于漏章"""
    r = edit(file_path=CHAPTER_REL, old_string="他裹紧了外套", new_string="他攥紧了伞柄")
    store = ChapterProposalStore(book)

    raw = json.loads(
        (store._proposal_path(CID, r.data["proposal_id"])).read_text(encoding="utf-8")
    )
    assert raw["session_id"] == "sess_x" and raw["turn_seq"] == 7

    reloaded = store.get(1, r.data["proposal_id"])
    assert (reloaded.session_id, reloaded.turn_seq) == tagged
    # 列表读的是同一份文件，口径不能和单读不一致
    assert [(p.session_id, p.turn_seq) for p in store.list_pending(1)] == [tagged]


def test_old_proposal_file_without_attribution_loads_as_no_attribution(book):
    """打标上线前的提案文件缺这两个键 → None，不是 0

    折成 0 会把"不知道哪轮提的"伪装成"第 0 轮提的"，于是"撤回第 0 轮"能匹配上它，
    作者的旧改动被静默划进一个不存在的任务里。
    """
    r = edit(file_path=CHAPTER_REL, old_string="他裹紧了外套", new_string="他攥紧了伞柄")
    store = ChapterProposalStore(book)
    path = store._proposal_path(CID, r.data["proposal_id"])
    legacy = json.loads(path.read_text(encoding="utf-8"))
    legacy.pop("session_id", None)
    legacy.pop("turn_seq", None)
    path.write_text(json.dumps(legacy, ensure_ascii=False), encoding="utf-8")

    proposal = store.get(1, r.data["proposal_id"])
    assert proposal.session_id is None
    assert proposal.turn_seq is None


def test_no_attribution_writes_no_keys(book):
    """没有归属就不写这两个键（与 pinned 同一手法）：每份提案挂一对 null 是纯噪声"""
    r = edit(file_path=CHAPTER_REL, old_string="他裹紧了外套", new_string="他攥紧了伞柄")
    store = ChapterProposalStore(book)
    raw = json.loads(store._proposal_path(CID, r.data["proposal_id"]).read_text(encoding="utf-8"))

    assert "session_id" not in raw and "turn_seq" not in raw


# ==================== 采纳侧：从提案身上读，绝不现读 ====================


def _open_proposal(book):
    """在协程里开一份待审提案（不能用模块顶部的 edit()：它自己 asyncio.run，嵌不进循环）"""
    proposal = ChapterProposalStore(book).create(
        1, ORIGINAL, ORIGINAL.replace("外套", "伞柄"),
        source_tool="edit_file",
        session_id="sess_x", turn_seq=7,
    )
    assert proposal is not None
    return proposal.id


def test_accept_tags_the_snapshot_with_the_proposals_turn(tmp_path, monkeypatch):
    """采纳后，那一版快照必须带提案的归属 —— 撤回靠的就是这个字段"""
    root = _prepare_book(tmp_path, monkeypatch)

    async def scenario():
        proposal_id = _open_proposal(root)
        await api.post_chapter_proposal_apply(
            api.ProposalApplyRequest(chapter_id=CID, proposal_id=proposal_id)
        )

    asyncio.run(scenario())

    snapshot = meta_of(root, "pre_accept")
    assert snapshot["session_id"] == "sess_x"
    assert snapshot["turn_seq"] == 7


def test_accept_uses_the_proposals_turn_not_the_live_one(tmp_path, monkeypatch):
    """🔴 反例：提案出自第 7 轮，采纳那一刻另一个会话正在跑第 3 轮

    这是整条链最容易做错的一处，做错之后不报错、只是记错人。
    若采纳时现读当前轮，这份快照会被挂到 sess_y 的第 3 轮上 ——
    "撤回 sess_y 第 3 轮"会抹掉一段与它无关的稿子，而 sess_x 第 7 轮退不干净。
    """
    root = _prepare_book(tmp_path, monkeypatch)
    other = tmp_path / "other"
    other.mkdir()

    async def scenario():
        proposal_id = _open_proposal(root)

        # 换一个会话、换一个轮次，模拟"作者点保留时恰好有别的 Agent 在跑"
        async with AgentRunContext(session_id="sess_y", project_path=other) as rival:
            for i in range(3):
                rival.event_log.record_turn_start(f"无关的第{i}轮")
            assert current_attribution() == ("sess_y", 3)  # 现读会读到这个

            await api.post_chapter_proposal_apply(
                api.ProposalApplyRequest(chapter_id=CID, proposal_id=proposal_id)
            )

    asyncio.run(scenario())

    snapshot = meta_of(root, "pre_accept")
    assert snapshot["turn_seq"] == 7, "记到采纳那一刻的轮次上了"
    assert snapshot["session_id"] == "sess_x"


def test_accept_of_a_legacy_proposal_writes_no_attribution(book):
    """打标上线前的提案被采纳：快照不该有归属，也不该有这两个键

    撤回遇到它时要如实报"无法归属到任务的历史改动"（§6.2 已知边界），
    而不是悄悄退错版本 —— 少退一格比假装退干净了诚实。
    """
    store = ChapterProposalStore(book)
    proposal = store.create(1, ORIGINAL, ORIGINAL.replace("外套", "伞柄"), source_tool="edit_file")

    call(api.post_chapter_proposal_apply(
        api.ProposalApplyRequest(chapter_id=CID, proposal_id=proposal.id)
    ))

    snapshot = meta_of(book, "pre_accept")
    assert "session_id" not in snapshot and "turn_seq" not in snapshot


# ==================== 直接落盘的备份 ====================


def test_title_only_edit_backups_with_the_live_turn(book, tagged):
    """正文一字不差时放行落盘，这条 `pre_edit_backup` 是 AI 直写路径的样本

    走的是 `file_tools` 里那处**直调 `save_version`** 的备份 —— 它不经过
    `ChapterStore._backup`。这个事实本身值得钉一下：以为只有一个漏斗，
    新写入口就会漏掉归属。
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
