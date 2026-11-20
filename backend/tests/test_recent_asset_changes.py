"""「最近动过的地基文件」那一栏 —— 跨会话、按时间窗聚合的**只读**投影。

上面那张卡（`test_asset_changes.py`）答的是"**这一轮**改了哪几份资产"，于是这些改动只在
那一轮的卡上出现一次，往上滚就没了。这一栏答的是另一个问题：最近这些天，AI 动过地基的
哪几份文件。它买到的只有**跨轮回看**这一件事，三件相邻的事刻意**不做**（作者的定形）：
不拦、不记已读未读（所以也不许有角标）、不整体撤回。

锁六件事，按"能被谁悄悄改坏"排序：

1. **射程**（本文件最值钱的一条）：`tracking/**`、`state`、派生索引、事件流自己、
   `meta.json` 这些 **Agent 自己的记账文件不许混进来**。混进来的后果不是"数字偏大"，
   是这一栏天天几十行、其中没有一行是作者能处置的，从此没人点开 —— 那一栏就白做了。
2. **窗口**：八天前那次改动不算"最近"；同一个文件里旧的与新的并存时，处数只数窗口内的。
3. **成本上界**：一条七天没写过的会话流**整条不必打开**（按文件 mtime 筛）。
   无差别扫全部会话文件会让"展开一次面板"变成一次全项目遍历，而慢的部分恰恰是旧会话。
4. **只读**：看这一栏不许改变被看的东西（盘面字节级不变、不许把目录建出来）。
5. **说人话的空态**：没有事件 / 作品还没建过 `.novelai` ⇒ 空清单，不是错误。
6. **同源封条**：`to_dict` 的键 ↔ 前端那份 interface 的字段名逐字对账；
   而且这一栏在界面上**没有任何可处置的东西**（没有 onClick、不进琥珀角标那个数）。
"""

import asyncio
import hashlib
import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app.langgraph_agent.event_log import (
    EventType,
    SessionEventLog,
    set_current_event_log,
)
from app.services.world_bible.changes import (
    RecentAssetChange,
    aggregate_recent_asset_changes,
    describe_recent_asset_changes,
)

FRONTEND = Path(__file__).resolve().parents[2] / "frontend-electron" / "src"
WB = ".novelai/world_bible"
EVENTS = ".novelai/agent/events"

SESSION = "sess_recent"
OUTLINE = f"{WB}/outline.json"
CHARACTERS = f"{WB}/characters.json"
CONFLICTS = f"{WB}/conflicts.json"
MANUSCRIPT = f"{WB}/story_outline.md"

AUTHOR_DOC = {"volumes": [{"id": "v1", "title": "作者攒了三年的卷"}]}
AGENT_DOC = {"volumes": [{"id": "v1", "title": "AI 重设的一卷"}]}


def window_days() -> int:
    """窗口天数的产地在端点那一侧（`RECENT_CHANGE_DAYS`），这里只问它，不抄一份数字。"""
    from app.api.endpoints.project import RECENT_CHANGE_DAYS

    return RECENT_CHANGE_DAYS


def cutoff() -> datetime:
    """与线上同一个 cutoff 算法（测试不自己决定"多久算最近"）。"""
    return datetime.now(timezone.utc) - timedelta(days=window_days())


def ago(**kwargs) -> str:
    """一条**裸本地**时刻串 —— 事件流真实落的就是这个形状（`datetime.now().isoformat()`）。

    必须**先算好存进变量再复用了再断言**：那串带微秒，两次调用必然差几微秒，
    拿"同一句话"当"同一个值"比会红得莫名其妙。
    """
    return (datetime.now() - timedelta(**kwargs)).isoformat()


@pytest.fixture
def book(tmp_path, monkeypatch):
    from app.services.project.project_context import project_context
    from app.services.project.project_manager import ProjectManager

    root = tmp_path / "book"
    root.mkdir()
    monkeypatch.setattr(
        ProjectManager, "get_work_id", classmethod(lambda cls, path: "recentwork"), raising=False
    )
    monkeypatch.setattr(project_context, "is_project_open", lambda: True)
    monkeypatch.setattr(project_context, "get_project_path", lambda: root)
    return root


def write_stream(root: Path, session_id: str, rows) -> Path:
    """按 `(时刻, 相对路径)` 落一条只含 `nonchapter/write` 的会话流。

    不经 `append()` 是因为要造"八天前"那种时刻（`append` 只会盖章为现在），
    行形状与写侧一致：`seq / ts / type / data{path, tool, operation, baseline, turn, step}`。
    """
    events_dir = root / EVENTS
    events_dir.mkdir(parents=True, exist_ok=True)
    path = events_dir / f"{session_id}.jsonl"
    lines = [
        json.dumps({
            "seq": index, "ts": stamp, "type": EventType.NONCHAPTER_WRITE,
            "data": {"path": target, "tool": "write_file", "operation": "",
                     "baseline": "", "turn": 1, "step": index},
        }, ensure_ascii=False)
        for index, (stamp, target) in enumerate(rows, start=1)
    ]
    path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    return path


def column(root: Path):
    return describe_recent_asset_changes(root, cutoff=cutoff())


def _tree_digest(root: Path) -> str:
    """整棵作品的字节指纹（含路径名与新增/删除的文件）。"""
    h = hashlib.sha256()
    for p in sorted(root.rglob("*")):
        h.update(p.relative_to(root).as_posix().encode())
        if p.is_file():
            h.update(p.read_bytes())
    return h.hexdigest()


# ═══════════════════ 1. 射程：Agent 自己的笔记本不进这一栏 ═══════════════════


def test_the_agent_own_ledgers_never_join_this_column(book):
    """这一条防的是"这一栏长到没人读"，不是防一个数字偏差。

    那些落点**都真的**会被写进事件流（埋点不筛射程，它落的是原始事实），
    所以只要这一栏的判据松一寸，`tracking/` 与派生索引就会天天占着前排 ——
    作者要看到的是"AI 动了我的作品地基"，不是"AI 翻了它自己的笔记本"。
    """
    write_stream(book, SESSION, [
        (ago(minutes=5), OUTLINE),                       # 唯一该出现的一行
        (ago(minutes=6), "追踪/上下文.md"),
        (ago(minutes=7), ".novelai/tracking/context.md"),
        (ago(minutes=8), ".novelai/indexes/l1_index/chapter_00001.json"),
        (ago(minutes=9), ".novelai/state/story_state.json"),
        (ago(minutes=10), ".novelai/agent/events/另一个会话.jsonl"),
        (ago(minutes=11), f"{WB}/meta.json"),            # 同一层，但不在这五个模块里
        (ago(minutes=12), f"{WB}/draft/notes.md"),        # 子目录放什么都不进射程
        (ago(minutes=13), f"{WB}/outline.json.bak"),
    ])

    out = column(book)

    assert [(r.label, r.writes, r.path) for r in out] == [("大纲", 1, OUTLINE)], out
    assert all("tracking" not in r.path and "indexes" not in r.path for r in out)


def test_the_range_judgement_is_the_same_one_the_card_uses(book):
    """这一栏不另写一条射程判据：手稿那份 md 也在场（与那张卡同一个答案）。

    两边各认一个地方就会长出"卡上有这一行、侧栏没有"那种谁都不报错的裂缝。
    """
    write_stream(book, SESSION, [(ago(hours=1), MANUSCRIPT)])

    out = column(book)

    assert [(r.label, r.path) for r in out] == [("story_outline.md", MANUSCRIPT)], out


# ═══════════════════ 2. 窗口 ═══════════════════


def test_two_writes_on_one_file_are_one_row_counting_two(book):
    """聚合的本体：一个文件两行还是一个文件一行两处？—— 一行，写两处。"""
    late = ago(hours=3)
    first = ago(hours=2)
    last = ago(minutes=30)
    write_stream(book, SESSION, [(late, CHARACTERS), (first, OUTLINE), (last, OUTLINE)])

    out = column(book)

    assert [(r.label, r.writes) for r in out] == [("大纲", 2), ("角色", 1)], out
    assert out[0].path == OUTLINE
    assert [r.last_at for r in out] == [last, late], "按最后一次改动倒序，给的是那条事件的原串"


def test_a_write_eight_days_ago_is_not_recent(book):
    """窗口外的不算：八天前那次改动不该出现在"最近"这一栏里。"""
    write_stream(book, SESSION, [
        (ago(days=window_days() + 1), OUTLINE),
        (ago(hours=1), CONFLICTS),
    ])

    out = column(book)

    assert [(r.label, r.writes) for r in out] == [("矛盾", 1)], out


def test_the_stale_write_does_not_inflate_its_files_count(book):
    """同一个文件既有旧的又有新的：处数只数窗口内那一处。

    只按文件筛（mtime 新就整份算）会把它报成两处 —— 数字看着差不多，
    但它从此是"这本书最近被改了几次"的意思，而不是作者以为的"这几天改了几次"。
    """
    stale = ago(days=window_days() + 2)
    fresh = ago(hours=1)
    write_stream(book, SESSION, [(stale, OUTLINE), (fresh, OUTLINE)])

    out = column(book)

    assert [(r.label, r.writes, r.last_at) for r in out] == [("大纲", 1, fresh)], out


def test_an_unreadable_stamp_is_not_counted(book):
    """时刻读不懂就当没动过：宁可不显示，也不摆一条谁都对不上号的条目。"""
    fresh = ago(hours=1)
    write_stream(book, SESSION, [("这不是一个时刻", OUTLINE), (fresh, CHARACTERS)])

    out = column(book)

    assert [r.label for r in out] == ["角色"], out


# ═══════════════════ 3. 成本上界 ═══════════════════


def test_a_stream_the_window_cannot_reach_is_never_opened(book):
    """一条七天没写过的会话流**整条不必打开**（这就是这一栏的成本上界）。

    ⚠️ 这条构造在真实运行里到不了：事件流是 append-only，文件的最后写入时刻就是它
    最后一条事件的时刻，所以"mtime 很旧而内容很新"只能是有人手改过历史。
    这里故意这样摆，是为了让判据**可见**：如果实现是"无差别扫全部会话文件"，
    这条就会红 —— 而那正是"展开一次面板变成一次全项目遍历"的那个形状。
    反证在后半段：mtime 拉回现在，同一份内容立刻读得出来 ⇒ 上面那次空是"没打开"，
    不是解析失败（封条不许恒过）。
    """
    path = write_stream(book, SESSION, [(ago(minutes=5), OUTLINE)])
    stale = (datetime.now(timezone.utc) - timedelta(days=window_days() + 2)).timestamp()
    os.utime(path, (stale, stale))

    assert column(book) == []

    fresh = datetime.now(timezone.utc).timestamp()
    os.utime(path, (fresh, fresh))
    assert [r.label for r in column(book)] == ["大纲"], "反证：不是读不出，是这条本不该打开"


def test_a_fresh_stream_still_drops_its_own_stale_events(book):
    """文件级筛与事件级筛是两道**独立的**筛：文件新 ≠ 里面每条都新。"""
    stale = ago(days=window_days() + 3)
    write_stream(book, SESSION, [(stale, OUTLINE)])
    assert column(book) == []                     # 文件此刻是新的，内容却全是旧的

    assert aggregate_recent_asset_changes(
        [{"type": EventType.NONCHAPTER_WRITE, "ts": stale, "data": {"path": OUTLINE}}],
        cutoff=cutoff(),
    ) == []


# ═══════════════════ 4. 只读 ═══════════════════


def test_reading_the_column_changes_nothing(book):
    """看这一栏不许改变被看的东西：一个字节都不许多，目录也不许多。

    走的是 `read_session_events`（不修复、不建目录），**不是** `open_session_event_log` ——
    后者会往事实源里补写合成事件，"作者展开了一次面板"不该改变作者看的东西。
    """
    write_stream(book, SESSION, [(ago(hours=1), OUTLINE)])
    before = _tree_digest(book)

    column(book)

    assert _tree_digest(book) == before, "读一次这一栏改变了作品"


def test_a_name_that_is_not_a_session_stream_is_skipped(book):
    """名字不像会话流的文件不是原料（与 `is_valid_session_id` 那一条白名单同理）。"""
    path = write_stream(book, SESSION, [(ago(hours=1), OUTLINE)])
    (path.parent / "不是会话流.jsonl").write_text(
        json.dumps({"type": EventType.NONCHAPTER_WRITE, "ts": ago(minutes=1),
                    "data": {"path": OUTLINE}}, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    out = column(book)

    assert [r.writes for r in out] == [1], "那条脏文件被当成原料读了"


# ═══════════════════ 5. 空态说人话 ═══════════════════


def test_a_book_that_never_ran_the_agent_reads_empty(tmp_path):
    """连 `.novelai` 都没有的一部新书：空清单，不是错误，也不把目录建出来。"""
    fresh_book = tmp_path / "fresh"
    fresh_book.mkdir()

    assert describe_recent_asset_changes(fresh_book, cutoff=cutoff()) == []
    assert not (fresh_book / ".novelai").exists(), "问一次就在作者的书里建出目录"


def test_no_events_at_all_is_an_empty_list(book):
    write_stream(book, SESSION, [])

    assert column(book) == []


# ═══════════════════ 端到端：写侧落的事件，这一栏真读得回来 ═══════════════════


def _land_outline_write(root: Path, doc: dict) -> None:
    """真走工具链：开轮 → 留底 → 落盘 → 埋点，一环都不 mock。

    ⚠️ 入口是 `json_edit` 而不是 `write_file`：v1.27 之后通用写盘口打不到那五份 JSON
    （闸门直接拒，而**被拒的写入不留事实** —— 见 `test_author_decisions` 那条）。
    这一栏的原料必须是真落过盘的那次改动。
    """
    from app.tools.atomic.json_edit_tool import _json_edit_fn

    log = SessionEventLog(root / EVENTS / f"{SESSION}.jsonl", SESSION)
    set_current_event_log(log)
    try:
        log.record_turn_start("把大纲重设一版")
        result = asyncio.run(_json_edit_fn(
            operation="set", file_path=OUTLINE, json_path="$.volumes",
            value=json.dumps(doc["volumes"], ensure_ascii=False),
        ))
        assert result.success, result.error
    finally:
        set_current_event_log(None)


def test_writes_that_really_landed_show_up_here(book):
    """这一栏的原料是**别人写的** jsonl：字段名或路径形状一改，卡与统计可能各自还绿，
    而这一栏静默变成永远空着 —— 只有把写入方也拉进来才量得到。
    """
    (book / WB).mkdir(parents=True, exist_ok=True)
    (book / OUTLINE).write_text(json.dumps(AUTHOR_DOC, ensure_ascii=False), encoding="utf-8")
    _land_outline_write(book, AGENT_DOC)
    _land_outline_write(book, {"volumes": [{"id": "v1", "title": "AI 又改了一版的卷"}]})

    out = column(book)

    assert [(r.label, r.writes, r.path) for r in out] == [("大纲", 2, OUTLINE)], out


# ═══════════════════ 6. 同源封条：界面那份镜像与"只读"这条纪律 ═══════════════════


def _ts_block(name: str) -> str:
    ts = (FRONTEND / "api" / "project.api.ts").read_text(encoding="utf-8")
    found = re.search(r"export interface %s \{(.*?)\n\}" % name, ts, re.S)
    assert found, f"前端没有 `export interface {name}` 这一格"
    return found.group(1)


def test_the_frontend_mirror_matches_the_column_fields():
    """字段只改一边是本仓反复清点的病：后端多一个键 = 界面读不到，前端多一个 = 白算。"""
    row = RecentAssetChange(path=OUTLINE, label="大纲", writes=2, last_at=ago(hours=1))

    assert set(re.findall(r"^ {4}([A-Za-z_]\w*)\??:", _ts_block("RecentAssetChange"), re.M)) \
        == set(row.to_dict()), row.to_dict()

    assert re.search(r"^ {4}assets\?: RecentAssetChange\[\]", _ts_block("ChapterChangesOverview"), re.M), (
        "必须是**可选**字段：旧后端不返回它时界面该整块不显示，而不是拿 undefined 去 .map"
    )


def test_the_column_is_read_only_in_the_panel():
    """这一栏没有可处置的东西 ⇒ 界面上不许长出按钮、角标，也不许参与琥珀角标那个数。

    钉的是三件"以后顺手加一下"的入口：
    · `onClick`：这一栏不做撤回（退一条设定会牵出"基于它写的正文要不要连带退"那个未定形）；
    · `text-warning`：琥珀色只配给"等你处置的处数"，用在这里就是第二个角标；
    · `total` 的来源仍是 `pending_hunks_total`：把 asset 条数加进去，那个数就成了谎话。
    """
    src = (FRONTEND / "components" / "layout" / "ManuscriptChangesPanel.tsx").read_text("utf-8")
    start = src.index("assets !== undefined && (")
    block = src[start:]

    assert "onClick" not in block, "只读的一栏长出了可点的东西"
    assert "text-warning" not in block, "这一栏不许有角标/琥珀色提示"
    assert re.search(r"const total = data\?\.pending_hunks_total \|\| 0", src), "琥珀角标那个数换了来源"
