"""作者决策统计 —— 把「作者到底点了什么」算成一份可重算的投影（§6.1 末那两条欠账的下家）。

改造前的形状（读码实证）：那些事实**早就在盘上**，只是没人读成一个数 ——
采纳留 `pre_accept` 版本快照、拒绝留 `rej_*.json` 台账、整体撤回留 `turn/voided`、
系统播报留 `notice` 事件。唯一真没有留痕的是「AI 改了非章节的记账文件」：
当年 `_review_gate` 第一道 `return None` 既不拦也不记（S14 那句"可以静默覆盖整份人设"），
`json_edit` 更是连闸门都不过。⚠️ 那道闸门连同 `_review_gate` 本身已在 2026-11-10
语义翻面时整块删除（改动照常落盘 + 必然留下一条未处置账目），上面那句说的是**改造前**。
所以这一轮：

· 补一类事实：`nonchapter/write`（只存相对路径 + 工具 + 操作，**不存分类**）；
· 补一个下家：`services/analytics/decisions.py` 现算统计，读数走 `decisions_to_text`；
· 分类是派生量，判据只在 `bucket_of` 一处，目录前缀取自 `StorageConfig`（不手写第二份）。

钉五层：P 判据（纯函数与分类）、W 埋点接线（真的从工具落进事件流）、R 同源封条、
S 只读封条（统计层不许写盘、不许修事件流）、M 下家（读数脚本真的跑一遍——
统计没人调就是 §6.11 那个"产物没有下家"的病再犯一遍）。

2026-11-10 翻面时本文件删了一条用例：`test_an_auto_landed_chapter_write_is_not_a_ledger_change`。
它的前提是"这一章走的是自动落盘放行（`change_task.auto_landing_eligible`）⇒ 不过提案、
直接落盘"，而放行判据与"落盘可以不过账"这个形态一起被删掉了：**现在每一笔正文落盘都必然
留下一条账目**，"放行后不过账"那种章根本不存在，留着这条测试只能靠断言一件不可能发生的
事而恒过。W 那一层的其余判据（章节正文不许混进记账文件流量）原样迁到新语义上。
"""

import asyncio
import ast
import contextlib
import json
from pathlib import Path

import pytest

from app.langgraph_agent.event_log import (
    EventType,
    SessionEventLog,
    set_current_event_log,
)
from app.services.analytics import (
    WriteRoots,
    bucket_of,
    compute_author_decisions,
    compute_decisions_from_facts,
    decisions_to_text,
)
from app.services.analytics.decisions import (
    ACCEPT_SOURCE,
    BIBLE_MANUSCRIPT,
    BIBLE_OTHER,
    BUCKETS,
    count_events,
)
from app.services.chapter.chapter_proposal import ChapterProposalStore
from app.services.chapter.chapter_store import ChapterStore
from app.services.world_bible.assets import ASSET_LABELS, ASSET_MODULES
from app.tools.atomic.file_tools import _edit_file_fn, _write_file_fn
from app.tools.atomic.json_edit_tool import _json_edit_fn

APP = Path(__file__).resolve().parents[1] / "app"
ROOTS = WriteRoots()


# ═══════════════════════ P：判据（纯函数与分类） ═══════════════════════


def _ev(etype, **data):
    return {"type": etype, "data": data}


def _events(turns=2, notices=(), voided=(), writes=()):
    out = [_ev("turn/start") for _ in range(turns)]
    out += [_ev(EventType.NOTICE, kind=kind) for kind in notices]
    out += [_ev(EventType.TURN_VOIDED, turn=t, reason=r) for t, r in voided]
    out += [
        _ev(EventType.NONCHAPTER_WRITE, path=p, tool=t, operation=o) for p, t, o in writes
    ]
    return out


def test_no_decisions_yet_reports_no_rate():
    """一次都没决定过时说"拒绝率 0%"是把没数据当结论 —— 宁缺勿假在这里同样成立。"""
    stats = compute_decisions_from_facts(
        events_by_session={}, version_records=[], rejected_records=[], roots=ROOTS
    )
    assert stats.decided == 0
    assert stats.rejection_rate is None
    assert "—" in decisions_to_text(stats)


def test_rejection_rate_counts_hunks_not_actions():
    """作者拒掉三处 = 一次动作、三个决定。分母用"处"才是对 AI 产出的真实否决率。"""
    stats = compute_decisions_from_facts(
        events_by_session={},
        version_records=[{"source": ACCEPT_SOURCE}, {"source": "manual_save"}],
        rejected_records=[["h1", "h2", "h3"], []],
        roots=ROOTS,
    )
    assert stats.accepted == 1
    assert stats.rejected_hunks == 3
    assert stats.rejection_actions == 1, "空记录（0 处）不该算一次拒绝动作"
    assert abs(stats.rejection_rate - 0.75) < 1e-9


def test_bucket_separates_the_things_an_author_cares_about():
    """同一层 `.novelai/` 里，"改掉人设"与"重算了一个索引"是两种完全不同的事。"""
    cases = {
        ".novelai/world_bible/characters.json": "characters",
        ".novelai/world_bible/worldbuilding.json": "worldbuilding",
        ".novelai/world_bible/conflicts.json": "conflicts",
        ".novelai/world_bible/foreshadowing.json": "foreshadowing",
        ".novelai/world_bible/outline.json": "outline",
        ".novelai/creation/outline.json": "outline",
        ".novelai/indexes/l1_index/chapter_00001.json": "index",
        ".novelai/chapters.json": "ledger",
        ".novelai/agent/events/sess_1.jsonl": "ledger",
        "追踪/上下文.md": "other",
        "chapters/chapter_00003.md": "manuscript",
    }
    for path, bucket in cases.items():
        assert bucket_of(path, ROOTS) == bucket, path


def test_bucket_follows_the_roots_it_is_given():
    """目录前缀是传进来的（产地是 StorageConfig），判据里不许硬写第二份路径。"""
    custom = WriteRoots(bible="data/lore", indexes="data/derived", storage="data")
    assert bucket_of("data/lore/characters.json", custom) == "characters"
    assert bucket_of("data/derived/l1/x.json", custom) == "index"
    assert bucket_of("data/chapters.json", custom) == "ledger"
    assert bucket_of(".novelai/world_bible/characters.json", custom) == "other"


def test_a_chapter_file_never_hides_in_other():
    """章节正文出现在这一类里，说明两本账的分叉（`_note_chapter_change` /
    `_note_nonchapter_change`）漏了它 —— 那必须单独成桶、必须被看见。"""
    assert bucket_of("chapters/chapter_00001_开局.md", ROOTS) == "manuscript"
    assert bucket_of("./chapters/x.md", ROOTS) == "manuscript"


# ═════════ P2：作者定形「人设与设定是两个概念……矛盾和伏笔各自维护」（2026-10-30） ═════════

def test_the_asset_partitions_each_get_their_own_bucket():
    """并成一桶时，"改掉一个人物"与"补了一条世界观"在作者看到的账上长得一模一样 ——
    那是**合并，不是分类**。作者当日定形要求它们各自一格。"""
    labels = dict(BUCKETS)
    assert labels, "桶表是空的 —— 下面那条负例就成了恒真"
    for module in ASSET_MODULES:
        path = f".novelai/world_bible/{module}.json"
        assert bucket_of(path, ROOTS) == module, path
    assert set(ASSET_MODULES) <= set(labels), "五格必须在给人看的名单里都出现"
    assert "bible" not in labels, "旧的那一桶「人设与设定」又回来了"


def test_the_asset_bucket_names_are_not_retyped_in_the_analytics_layer():
    """格名只有一个产地（`ASSET_LABELS`）。统计那边抄一份中文，改一处就漂一处（契约 40）。

    ⚠️ 等值断言抓不到"抄了一份"（抄的与取的值本来就相等），所以这条走 **AST**：
    `ASSET_BUCKETS` 必须由 `ASSET_LABELS` / `ASSET_MODULES` 现推，且 `BUCKETS` 的字面量里
    不许再出现任何一格的名字。尺子自己要有正例：拿一段"抄了名字"的假源码跑同一条判据，
    必须抓得到。
    """
    def literals_of(node) -> list[str]:
        return [x.value for x in ast.walk(node) if isinstance(x, ast.Constant) and isinstance(x.value, str)]

    tree = ast.parse((APP / "services" / "analytics" / "decisions.py").read_text(encoding="utf-8"))
    nodes = {}
    for node in tree.body:
        if isinstance(node, ast.Assign):
            targets = node.targets
        elif isinstance(node, ast.AnnAssign):
            targets = [node.target]
        else:
            continue
        for target in targets:
            if isinstance(target, ast.Name):
                nodes[target.id] = node

    derived = nodes.get("ASSET_BUCKETS")
    assert derived is not None, "四格的名字必须由 ASSET_LABELS 现取（不再有那张手抄表）"
    dumped = ast.dump(derived)
    assert "ASSET_LABELS" in dumped and "ASSET_MODULES" in dumped, "桶名不是从产地推出来的"

    labels = set(ASSET_LABELS.values())
    assert len(labels) == len(ASSET_LABELS), "产地自己有重名，下面的负例就没牙了"
    for name in ("BUCKETS", "ASSET_BUCKETS"):
        copied = [s for s in literals_of(nodes[name]) if s in labels]
        assert not copied, f"{name} 里抄了格名：{copied}"

    # 正例：把名字抄回去，同一条判据必须抓得到（否则上面那三条断言是恒真的）
    fake = ast.parse('BUCKETS = (("characters", "角色"), ("other", "其他"))').body[0]
    assert [s for s in literals_of(fake) if s in labels] == ["角色"]


def test_a_manuscript_never_borrows_an_asset_bucket():
    """旧判据写的是 `"outline" in name` ⇒ `story_outline.md` 那份**手稿**会冒领「大纲」那一格的账，
    而权威的那一份是 `outline.json`。同名不同后缀互相冒领，0b 在基线名那一层治过，这里是投影层。"""
    assert bucket_of(".novelai/world_bible/outline.json", ROOTS) == "outline"        # 正例
    for manuscript in ("story_outline.md", "outline_notes.md", "tech_base_v3.md"):
        assert bucket_of(f".novelai/world_bible/{manuscript}", ROOTS) == BIBLE_MANUSCRIPT, manuscript
    assert dict(BUCKETS)[BIBLE_MANUSCRIPT], "手稿那一格必须有给人看的名字"


def test_the_system_accounts_are_not_counted_as_author_assets():
    """`candidates_ignored.json` / `meta.json` 住同一个目录，但它们是系统自己的账 ——
    「AI 动了你的设定」与「AI 记了一笔自己的账」混在一格，作者就没法分。"""
    for account in ("candidates_ignored.json", "meta.json"):
        assert bucket_of(f".novelai/world_bible/{account}", ROOTS) == BIBLE_OTHER, account
    assert dict(BUCKETS)[BIBLE_OTHER]
    # 正例：真资产不会被顺手归进系统账
    assert bucket_of(".novelai/world_bible/worldbuilding.json", ROOTS) == "worldbuilding"


def test_every_bucket_the_judgement_can_return_has_a_name():
    """`bucket_lines()` 用 `labels.get(k, k)` 兜底 —— 判据多返回一个没登记的键时，
    作者看到的就是 `bible_manuscript` 这种机器名。这条把「返回值 ⊆ 桶表」钉住。"""
    probed = [f".novelai/world_bible/{m}.json" for m in ASSET_MODULES] + [
        ".novelai/world_bible/story_outline.md",
        ".novelai/world_bible/meta.json",
        ".novelai/indexes/l1_index/chapter_00001.json",
        ".novelai/chapters.json",
        "chapters/chapter_00001.md",
        "追踪/上下文.md",
    ]
    returned = {bucket_of(p, ROOTS) for p in probed}
    missing = returned - set(dict(BUCKETS))
    assert not missing, f"这些桶没有给人看的名字：{sorted(missing)}"
    assert set(ASSET_MODULES) <= returned, "上面那组探针必须真覆盖到五格，否则这条是恒真的"


def test_stats_are_idempotent_and_order_free():
    kwargs = dict(
        events_by_session={
            "a": _events(turns=2, notices=["quality"], writes=[("chapters.md", "write_file", "")]),
            # 两条会话落在**同一个桶、同一个工具**上：跨会话必须是累加而不是覆盖，
            # 否则"最常被改的那一类"会只统计到最后读的那条会话。
            "b": _events(turns=1, notices=["style", "style"], writes=[("追踪/进度.md", "write_file", "")]),
        },
        version_records=[{"source": ACCEPT_SOURCE}],
        rejected_records=[["h1"]],
        roots=ROOTS,
    )
    once = compute_decisions_from_facts(**kwargs)
    flipped = compute_decisions_from_facts(
        **{**kwargs, "events_by_session": dict(reversed(list(kwargs["events_by_session"].items())))}
    )
    assert once == flipped, "同一份盘算出两个结果，那它就不是投影是一份账"
    assert once.turns == 3 and once.sessions == 2
    assert once.notices_by_kind == {"quality": 1, "style": 2}
    assert once.nonchapter_writes == 2
    assert once.writes_by_bucket == {"other": 2} and once.writes_by_tool == {"write_file": 2}


def test_malformed_events_are_skipped_not_fatal():
    """统计读的是历史流：坏的一条（缺 type、data 不是 dict）跳过，不许整份失声。"""
    counted = count_events(
        [{"no_type": 1}, _ev(EventType.NOTICE), {"type": "turn/start", "data": None}]
    )
    assert counted["turns"] == 1
    assert counted["notices"] == {"info": 1}, "没写 kind 的播报按 info 记，不许丢"


def test_voided_turns_and_rollbacks_are_two_different_numbers():
    """`turn/voided` 是"这轮被作废了"，撤回只是它今天唯一的产地；
    两个数分开报，将来多一种作废原因时统计不会自动骗人。"""
    counted = count_events(
        _events(voided=[(3, "rollback"), (4, "rollback"), (5, "someone_elses_reason")])
    )
    assert counted["voided"] == 3
    assert counted["rollbacks"] == 2


def test_reads_the_whole_work_from_disk(tmp_path, monkeypatch):
    """没有打开作品、或作品里没有事件流时，还给一份空统计而不是抛错。"""
    assert compute_author_decisions(None).sessions == 0
    empty = tmp_path / "fresh"
    empty.mkdir()
    assert compute_author_decisions(empty).decided == 0


# ═══════════════════════ W：埋点真的落进事件流 ═══════════════════════

WORK = "decisionwork"


@pytest.fixture
def work(tmp_path, monkeypatch):
    from app.services.project.project_context import project_context
    from app.services.project.project_manager import ProjectManager

    root = tmp_path / "book"
    root.mkdir()
    monkeypatch.setattr(
        ProjectManager, "get_work_id", classmethod(lambda cls, path: WORK), raising=False
    )
    monkeypatch.setattr(project_context, "is_project_open", lambda: True)
    monkeypatch.setattr(project_context, "get_project_path", lambda: root)
    return root


@contextlib.contextmanager
def _bound_log(root: Path, session: str = "sess_decide"):
    events_dir = root / ".novelai" / "agent" / "events"
    events_dir.mkdir(parents=True, exist_ok=True)
    log = SessionEventLog(events_dir / f"{session}.jsonl", session)
    set_current_event_log(log)
    try:
        yield log
    finally:
        set_current_event_log(None)


def _writes(log):
    return [e for e in log.read_all() if e["type"] == EventType.NONCHAPTER_WRITE]


def _outline(work: Path) -> Path:
    """一份可直接编辑的大纲 JSON（json_edit 只能写 `.json`）。"""
    (work / ".novelai" / "world_bible").mkdir(parents=True, exist_ok=True)
    target = work / ".novelai" / "world_bible" / "outline.json"
    target.write_text(json.dumps({"volumes": [{"title": "第一卷"}]}, ensure_ascii=False), "utf-8")
    return target


def _chapter_file(work: Path, chapter_no: int) -> str:
    """按**登记好的真名**拿相对路径：自己拼 `chapter_00001.md` 会被章节身份闸门的
    规则 3 拒掉（一个编号两处正文），那条测试就什么都没走到。"""
    real = next((work / "chapters").glob(f"chapter_{chapter_no:05d}_*.md"))
    return real.relative_to(work).as_posix()


def test_write_file_on_a_manuscript_leaves_a_fact(work):
    """AI 整份写一份 world_bible 下的**手稿** —— 不拦，但**不再无声**。

    ⚠️ 这条前身用的是 `characters.json`，那句"今天不拦"已经反了：那五份结构化 JSON
    今天被 `_asset_json_write_guard` 挡在写盘之前（只许条目级的 `edit_world_bible`）。
    换到手稿不是因为手稿不重要，而是它是这一类里**唯一还允许整份写**的一档 ——
    它没有条目级通路，也没有"采纳"这一格（那是个未定形的产品决定）。
    命题本身不变：**只要真的落了盘，就必须留下一条事实**。
    """
    with _bound_log(work) as log:
        result = asyncio.run(
            _write_file_fn(
                file_path=".novelai/world_bible/tech_base_v3.md",
                content="练气期之上是筑基，主角卡在这里三年。",
            )
        )
    assert result.success
    events = _writes(log)
    assert len(events) == 1
    data = events[0]["data"]
    assert data["path"] == ".novelai/world_bible/tech_base_v3.md"
    assert data["tool"] == "write_file"
    assert data["operation"] == ""
    assert "bucket" not in data and "category" not in data, "分类是派生量，不许写进事实源"


def test_a_refused_asset_json_write_leaves_no_fact(work):
    """被边界挡下的写入**一条事实都不留**。

    这条与上一条是一对：埋点挂在 `os.replace` 成功之后，所以"拦在写盘之前"和
    "写盘失败"两种都没发生过任何变化 —— 留一条"AI 改过设定"就是假事实，
    而护栏将来会依据它去拦一次根本没发生的变化（与 `_note_nonchapter_change`
    开头那句同一条理由）。
    """
    with _bound_log(work) as log:
        result = asyncio.run(
            _write_file_fn(file_path=".novelai/world_bible/characters.json", content='{"a": 1}')
        )
    assert not result.success, "五份结构化 JSON 已经能被整份盖 —— 那一刀漏了"
    assert _writes(log) == [], "拒掉的写入留下一条事实，统计会把它数成一次真实改动"


def test_edit_file_on_a_ledger_file_leaves_a_fact(work):
    """两个写入面都要记账：`edit_file` 走的是另一条写盘流程（`_apply_edit`），
    漏一处，那份"哪个工具改的"分布就少一路真实流量。"""
    target = work / "追踪" / "上下文.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("进度：第 3 章\n", encoding="utf-8")

    with _bound_log(work) as log:
        result = asyncio.run(
            _edit_file_fn(file_path="追踪/上下文.md", old_string="第 3 章", new_string="第 4 章")
        )
    assert result.success
    events = _writes(log)
    assert len(events) == 1
    assert events[0]["data"]["tool"] == "edit_file"
    assert events[0]["data"]["path"] == "追踪/上下文.md"


def test_unchanged_rewrite_is_not_recorded_as_a_change(work):
    """内容一字未改的重写不算"AI 改了设定"，否则统计会被空转灌满。"""
    with _bound_log(work) as log:
        asyncio.run(_write_file_fn(file_path="追踪/上下文.md", content="进度：第 3 章\n"))
        asyncio.run(_write_file_fn(file_path="追踪/上下文.md", content="进度：第 3 章\n"))
    assert len(_writes(log)) == 1, "第一次是创建（真改动），第二次是空转"


def test_a_write_that_never_landed_records_nothing(work, monkeypatch):
    """埋点必须落在 `os.replace` **成功之后**：写盘失败时一条都不记。

    2026-11-10 之前这条判据由"审阅闸门跑在写盘之前"撑着（闸门命中就根本不走到埋点）；
    闸门删掉之后它反而更要紧 —— 现在每一次尝试都会走到写盘那一步，
    埋点若写在落盘之前，一次失败的覆盖就留下一条"AI 改过这一格"的假事实。
    这条钉的是埋点的**位置**，判据由上面几条钉。

    ⚠️ 用的路径是 world_bible 那一层的 **`.md` 手稿**，不是那五份结构化 JSON ——
    后者今天被 `_asset_json_write_guard` 挡在写盘之前（只许条目级的 `edit_world_bible`），
    拿它来测会"照样通过但什么都没测到"：那次写入根本走不到 `os.replace`，
    于是"埋点在落盘之后"这条判据被悄悄换成了"闸门在埋点之前"，而屏幕上一片绿。
    """
    from app.tools.atomic import file_tools as ft

    def _refuse(*args, **kwargs):
        raise OSError("磁盘已满")

    monkeypatch.setattr(ft.os, "replace", _refuse)
    with _bound_log(work) as log:
        result = asyncio.run(
            _write_file_fn(file_path=".novelai/world_bible/tech_base_v3.md", content="练气期")
        )
    assert not result.success
    assert _writes(log) == [], "落盘失败却记了一笔，护栏会去拦一次根本没发生的变化"


def test_a_chapter_write_is_not_recorded_as_nonchapter(work):
    """已有章节的正文改动走的是**改动账本**，不许被算进"AI 动了记账文件"那一类。

    前提要重新钉住（翻面之前钉的是 `data["proposal_id"]`，那个键随闸门一起删了）：
    这一次写入**真的落了盘**（回执 `✅ 已写入`），并且**真的留下一条未处置账目**。
    两条缺一，这条测试就什么都没走到 —— 它读的会是一份本来就该为空的事件流，永远绿。
    """
    store = ChapterStore(work)
    store.create("第一章 开棺", "他推开棺盖，里面是空的。")
    with _bound_log(work) as log:
        result = asyncio.run(
            _write_file_fn(
                file_path=_chapter_file(work, 1), content="# 第一章 开棺\n\n改过的正文。"
            )
        )
    assert result.success, result.error
    assert result.message.startswith("✅ 已写入"), f"回执说的不是当场生效：{result.message}"
    assert "proposal_id" not in (result.data or {}), "旧语义那个「这次没落盘」的键又回来了"
    assert ChapterProposalStore(work).list_pending(1), "改动没进账本，这条测试空转"
    assert _writes(log) == [], "章节正文的改动混进这一类，护栏的数据就废了"


def test_a_rejected_edit_records_nothing(work):
    """JSONPath 无匹配 = 请求被拒在写盘之前，一条事实都不该留。"""
    target = _outline(work)
    with _bound_log(work) as log:
        missed = asyncio.run(
            _json_edit_fn(operation="set", file_path=target.relative_to(work).as_posix(),
                          json_path="$.no_such_key", value="1")
        )
        assert not missed.success
        assert _writes(log) == [], "一次没发生的改动不该留下一条「AI 改过设定」的假事实"

        done = asyncio.run(
            _json_edit_fn(operation="set", file_path=target.relative_to(work).as_posix(),
                          json_path="$.volumes[0].title", value="第二卷")
        )
        assert done.success
    events = _writes(log)
    assert len(events) == 1
    assert events[0]["data"]["tool"] == "json_edit"
    assert events[0]["data"]["operation"] == "set"
    assert events[0]["data"]["path"].endswith("world_bible/outline.json")


def test_a_failed_disk_write_records_nothing(work, monkeypatch):
    """比"请求被拒"更窄的那一层：`_save_json` 里 write_text 自己失败（磁盘、权限）。
    埋点写在落盘之前就会留下一条假事实 —— 而护栏将来会依据它去拦一次根本没发生的变化。"""
    target = _outline(work)
    real = Path.write_text

    def _disk_full(self, *args, **kwargs):
        if self == target:
            raise OSError("磁盘已满")
        return real(self, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", _disk_full)
    with _bound_log(work) as log:
        result = asyncio.run(
            _json_edit_fn(operation="set", file_path=target.relative_to(work).as_posix(),
                          json_path="$.volumes[0].title", value="第二卷")
        )
    assert not result.success
    assert _writes(log) == [], "落盘失败却记了一笔，这份数据就从原料变成了毒料"


def test_a_view_changes_nothing_and_records_nothing(work):
    target = work / ".novelai" / "world_bible" / "outline.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps({"volumes": []}), "utf-8")
    with _bound_log(work) as log:
        asyncio.run(
            _json_edit_fn(operation="view", file_path=target.relative_to(work).as_posix(), json_path="$")
        )
    assert _writes(log) == []


def test_instrumentation_never_breaks_the_write(work):
    """没有当前事件流（不在任何轮次里，比如脚本直接调工具）时，写盘照常成功。"""
    result = asyncio.run(_write_file_fn(file_path="追踪/上下文.md", content="进度：第 1 章\n"))
    assert result.success, "一次埋点失败的代价不该是作者的稿子没写进去"
    assert (work / "追踪" / "上下文.md").exists()


def test_a_broken_instrumentation_never_eats_the_write(work, monkeypatch):
    """埋点是**旁路**：它自己出错时主链（写盘）必须照常成功。
    这条钉的是 `note_nonchapter_write` 里那个宽 `except` —— 收窄成只 catch 路径错误，
    一次谁也没预料到的意外就会把作者这一章一起带倒（而那才是真正丢稿子的路径）。"""
    from app.langgraph_agent import event_log as el

    def _boom():
        raise RuntimeError("事件流取不到")

    monkeypatch.setattr(el, "get_current_event_log", _boom)
    with _bound_log(work):
        result = asyncio.run(_write_file_fn(file_path="追踪/上下文.md", content="进度：第 2 章\n"))
    assert result.success
    assert (work / "追踪" / "上下文.md").read_text(encoding="utf-8") == "进度：第 2 章\n"


def test_a_truncated_last_line_does_not_silence_the_session(work):
    """崩在半行上是 JSONL 的常态（进程被杀在最后一条 append 中间）。
    统计读的是历史流：跳过坏的那一行就好，整份归零等于对作者说"你没动过设定"。"""
    with _bound_log(work):
        asyncio.run(
            _write_file_fn(file_path=".novelai/world_bible/tech_base_v3.md", content="练气期")
        )
    stream = work / ".novelai" / "agent" / "events" / "sess_decide.jsonl"
    with open(stream, "a", encoding="utf-8") as f:
        f.write('{"seq": 99, "type": "nonchap')

    stats = compute_author_decisions(work)
    assert stats.nonchapter_writes == 1, "末尾半行不该吃掉前面读得出来的那一条"
    assert "事件流" not in stats.unreadable, "能读出一半不是读不出，别把有数据报成没数据"


def test_stats_read_the_facts_the_tools_produced(work):
    """端到端闭环：工具落的事件必须能被统计读回来（字段名两边对不上就是白埋）。

    ⚠️ 第一条前身是 `write_file` 盖 `characters.json`，那一格今天被边界挡了
    （五份结构化 JSON 只许条目级改法），于是换成 `json_edit` 改大纲里的一格 ——
    这条因此顺带钉住了另一件事：**两条通路（结构化 / 通用写盘）落的事件都读得回来**，
    少一条就是白埋。
    """
    target = _outline(work)
    with _bound_log(work):
        asyncio.run(
            _json_edit_fn(operation="set", file_path=target.relative_to(work).as_posix(),
                          json_path="$.volumes[0].title", value="第二卷")
        )
        asyncio.run(_write_file_fn(file_path=".novelai/config/settings.json", content="{}"))
        asyncio.run(_write_file_fn(file_path="追踪/上下文.md", content="进度\n"))

    stats = compute_author_decisions(work)
    assert stats.nonchapter_writes == 3
    assert stats.writes_by_bucket == {"outline": 1, "ledger": 1, "other": 1}
    assert stats.writes_by_tool == {"json_edit": 1, "write_file": 2}
    assert stats.turns == 0 and stats.sessions == 1


def test_unreadable_parts_are_declared_not_counted_as_zero(work):
    """一份读不出的章节清单会让"采纳次数"变成 0，而 0 与"没读到"是两个事实。
    后者必须申报出来 —— 不然这份统计会替人说一句它没资格说的话。"""
    with _bound_log(work):
        asyncio.run(_write_file_fn(file_path=".novelai/config/settings.json", content="{}"))
    # 版本目录存在，读取才会真的走到"按章节清单翻历史"那一步（清单坏了要在两处都炸出来）
    (work / ".novelai" / "chapter_versions").mkdir(parents=True, exist_ok=True)
    (work / ".novelai" / "chapters.json").write_text('{"nope": 1}', encoding="utf-8")

    stats = compute_author_decisions(work)
    assert stats.nonchapter_writes == 1, "事件流读得出来，就不该跟着一起归零"
    assert "事件流" not in stats.unreadable
    assert set(stats.unreadable) == {"版本历史", "被拒台账"}
    assert stats.accepted == 0
    assert "读不出" in decisions_to_text(stats)


def test_rejections_and_accepts_are_read_from_where_they_actually_live(work):
    """拒绝读 `rej_*.json` 台账，采纳读 `pre_accept` 版本快照 —— 都是既有事实源，
    这一层一个新存储都不加（律一）。

    ⚠️ 台账那一半的**造法**在 2026-11-10 换了：账目必须"先落盘、再登记"
    （`ChapterStore.save_content` + `record_landed_change`）。只登记不写盘是在造一条
    指向"盘上根本不存在的内容"的假账 —— 任何走 `prune_unapplicable` 的读路径都会当场
    把它摘掉，统计读回来就是 0，而没人看得出为什么（前身用的 `store.create` 恰好就是
    那种只挂账不写盘的旧入口）。

    `pre_accept` 那个来源名也换了含义：今天它标的是"**退回之前**那一版"
    （`proposal_landing.land_proposal` 写的），名字是登记过的债务，这里按新含义读。
    """
    store = ChapterStore(work)
    original = "他推开棺盖，里面是空的。"
    landed = "他推开棺盖，里面躺着他自己。"
    store.create("第一章 开棺", original)
    store.save_content(1, landed, force_version=True)          # 先落盘
    proposals = ChapterProposalStore(work)
    proposal = proposals.record_landed_change(
        1, prev_body=original, landed_body=landed,
        source_tool="edit_file", session_id="sess_x", turn_seq=2,
    )
    assert proposal is not None, "夹具坏了：这笔落盘没记下账"

    rejected_hunks, _remaining = proposals.reject(1, proposal.id)
    assert rejected_hunks == 1

    ChapterStore(work).save_content(
        1, "定稿正文。", force_version=True, version_source=ACCEPT_SOURCE,
        version_attribution=("sess_x", 2),
    )

    stats = compute_author_decisions(work)
    assert stats.rejected_hunks == 1 and stats.rejection_actions == 1
    assert stats.accepted == 1
    assert abs(stats.rejection_rate - 0.5) < 1e-9


# ═══════════════════════ R：同源与登记封条 ═══════════════════════════════════════════════


def test_the_accepted_label_matches_the_service_that_writes_it():
    """统计数的 `pre_accept` 与落地动作写的那个字符串必须同源 ——
    同名不同义（或改了一处忘另一处）会让"采纳次数"静默变成 0，而界面一切正常。

    ⚠️ 这条判据的家搬过一次，搬家原因是 §E5 契约 1：采纳逻辑从 `project.py` 的端点
    抽进了 `services/chapter/proposal_landing.py`，让 HTTP 按钮与对话工具**同调一处**。
    端点里那个字面量因此消失了 —— 旧断言（"project.py 里含这句"）当时立刻变红，
    这正是它该有的反应：它钉的从来不是"project.py 里有个字符串"，
    而是"发布采纳这个动作的地方与统计读的地方同名"。

    顺手把它升级成**单产地**：只判"存在"会放过第二处写 `"pre_accept"` 的地方
    （两处各写一次，早晚会有一处被改成别的词，而读数只认一个字面量）。

    ⚠️ 升级的第一版又踩了本仓这两年反复踩的那一脚：按**源码文本**扫，
    于是 `decisions.py` 里那句解释读数的**注释**
    （`#: 采纳一次的证据：chapter_store.save_content(..., version_source="pre_accept")`）
    被算成了第二个产地，封条红得理直气壮而盘上只有一处在写。
    ⇒ 判"谁在写这个值"必须按 AST 认**调用里带这个关键字**的那一处；
    提它名字的注释不但该放过，而且是要留的（它是读侧唯一的说明书）。
    """
    writers = []
    unparseable = []
    for path in sorted(APP.rglob("*.py")):
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except SyntaxError:
            # 解析不了的文件**不算干净**：这条封条要的是"只有一处在写"，
            # 一个量不动它的文件必须报出来，不能 skip 过去假装这条过了。
            unparseable.append(path.name)
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            for kw in node.keywords:
                if (kw.arg == "version_source" and isinstance(kw.value, ast.Constant)
                        and kw.value.value == ACCEPT_SOURCE):
                    writers.append(path.relative_to(APP).as_posix())

    assert not unparseable, f"这些文件解析不了，封条量不到它们：{unparseable}"
    assert sorted(set(writers)) == ["services/chapter/proposal_landing.py"], \
        f"真的在写 {ACCEPT_SOURCE} 的地方变成了 {sorted(set(writers))}"
    assert ACCEPT_SOURCE == "pre_accept", "读数那侧的常量漂了，写侧还写着老字面量"


def test_the_statistic_reads_the_same_names_the_log_writes():
    """统计比对的是字符串字面量（读的是历史流，不该依赖枚举还在），
    所以枚举值一旦改名，统计会**静默停止计数**而写侧一切正常。
    这条封条把两侧的名字钉在一起 —— "同名不同义"就是这么防住的。"""
    assert EventType.TURN_START == "turn/start"
    assert EventType.TURN_VOIDED == "turn/voided"
    assert EventType.NOTICE == "notice"
    assert EventType.NONCHAPTER_WRITE == "nonchapter/write"


def test_the_new_event_is_known_and_draws_no_node_but_it_is_not_silent():
    """投影必须认得它（不认得 = 作者界面天天报"事件流对不上"），而且它**不画节点**。

    v5.4 改判：这一条原来钉的是"它登记在 `_SILENT_EVENTS` 里、界面一格都不画"。
    用途变了 —— 那条事件里的 `baseline` 从今天起有了生产读者（作者资产改动卡，L0-8），
    "全沉默"就不再是它的性质。现在钉的是两件事：**不逐条画节点**（一次任务改七八个
    记账文件是常态，铺成流水账会把对话冲走），**但它喂给本轮一个 `asset_writes`**。
    两个方向都封：登记册不许把它收回去（那条分支会走到 default ⇒ 天天报未知事件），
    也不许有人"顺手"给它加一个节点（那要重新回答"改一次画一行"该不该）。
    """
    from app.langgraph_agent import transcript

    assert EventType.NONCHAPTER_WRITE not in transcript._SILENT_EVENTS

    events = [
        {"type": "turn/start", "data": {"turn": 1}, "seq": 1, "ts": "2026-10-22T10:00:00"},
        {"type": EventType.NONCHAPTER_WRITE, "data": {
            "turn": 1, "step": 2, "tool": "write_file", "operation": "",
            "path": ".novelai/world_bible/outline.json", "baseline": "outline_x_agent_write.json"},
         "seq": 2, "ts": "2026-10-22T10:00:01"},
        {"type": EventType.NONCHAPTER_WRITE, "data": {
            "turn": 1, "step": 3, "tool": "write_file", "operation": "",
            "path": "追踪/上下文.md", "baseline": ""}, "seq": 3, "ts": "2026-10-22T10:00:02"},
        {"type": "turn/end", "data": {"turn": 1, "status": "completed"}, "seq": 4,
         "ts": "2026-10-22T10:00:03"},
    ]
    turn = transcript.fold(events).turns[0]
    assert turn.nodes == (), "非章节写入今天仍不该逐条画进时间线"
    assert turn.counts["asset_writes"] == 1, (
        "作者资产算了 1、agent 自己的账本不算 —— 都算会让每张卡都出现又多数是空的"
    )


def test_the_instrumentation_has_exactly_one_producer():
    """埋点入口只有一个定义（`note_nonchapter_write`）：谁都能自己 append 一条，
    字段清单就会长出第二份；调这个入口的地方也必须钉死 —— 多一处就多一份口径，
    少一处就静默少一块原料。"""
    definitions = []
    callers = []
    for py in sorted(APP.rglob("*.py")):
        text = py.read_text(encoding="utf-8")
        rel = py.relative_to(APP).as_posix()
        if "def note_nonchapter_write(" in text:
            definitions.append(rel)
        elif "note_nonchapter_write(" in text:
            callers.append(rel)
    assert definitions == ["langgraph_agent/event_log.py"], (
        f"埋点入口长出了第二个定义：{definitions}"
    )
    assert sorted(callers) == [
        "tools/atomic/bible_edit_tool.py",
        "tools/atomic/file_tools.py",
        "tools/atomic/json_edit_tool.py",
    ], f"非章节写入的埋点出现了新的产地：{sorted(callers)}"
    # ^ 第三个产地是刀 1 的条目级写入口（`edit_world_bible`）。它**不自己 append**，
    #   走的还是那一个定义 —— 这条封条防的是"长出第二个定义/第二份字段清单"，
    #   不是"只许两处调用"。加进来是因为多一处就多一份口径：那张卡的原料现在有三个来源，
    #   `test_the_baseline_defense_covers_exactly_the_instrumented_writers` 会同时要求
    #   这一处也留得下基线（否则就是新开了一个能盖掉作者资产却不留底的口子）。


def test_the_event_carries_exactly_the_declared_fields():
    """字段清单只有一处定义（`record_nonchapter_write`）；加一个键要在这里一起加，
    否则统计侧读不到、写侧却以为报了。

    `baseline` 是**坐标**不是标签：改前那份落在 `.history/` 的哪个文件里（空串 = 没有改前
    可看）。它的产地是 `services/world_bible/assets.py` 那道防线，存不下就中止覆盖，
    所以这一格永远不会以"该有却没有"的形态出现 —— 判据见 `tests/test_asset_baseline.py`。
    """
    with pytest.MonkeyPatch.context() as mp:
        from app.langgraph_agent import event_log as el

        captured = {}

        def fake_append(self, event_type, data):
            captured["type"] = event_type
            captured["data"] = data
            return 1

        mp.setattr(el.SessionEventLog, "append", fake_append)
        log = el.SessionEventLog(Path("/tmp/does-not-matter.jsonl"), "s")
        log.record_nonchapter_write(path="a/b.json", tool="json_edit", operation="set")
    assert captured["type"] == EventType.NONCHAPTER_WRITE
    assert set(captured["data"]) == {
        "path", "tool", "operation", "baseline", "turn", "step",
    }


# ═══════════════════════ S：统计层只读 ═══════════════════════════════════════════════


def test_the_analytics_layer_never_writes():
    """读一条事件流不许顺手修复它 —— `open_session_event_log` 会往事实源补写合成事件，
    一次"看看统计"绝不能改动任何一条历史。"""
    import ast

    called = set()
    for py in sorted((APP / "services" / "analytics").glob("*.py")):
        for node in ast.walk(ast.parse(py.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call):
                called.add(node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", ""))
    for forbidden in ("write_text", "mkdir", "dump", "open_session_event_log", "save_content"):
        assert forbidden not in called, f"统计层出现了写的动作：{forbidden}"
    assert "_read_jsonl" in called, "读事件流必须走本地只读解析（上面那条才成立）"


def test_every_analytics_constant_has_a_production_reader():
    """统计层最容易长出来的东西是"定义了但没人读"的一张表——§6.11 诊断过的同一类病
    （`WATCHED_NOTICE_KINDS` 就是写这条测试时被当场判出来的：它零读者，删）。
    只数生产代码里的读者：测试在读不算，那条链照样是断的。"""
    import ast
    import re

    production = "\n".join(p.read_text(encoding="utf-8") for p in sorted(APP.rglob("*.py")))
    for py in sorted((APP / "services" / "analytics").glob("*.py")):
        for node in ast.parse(py.read_text(encoding="utf-8")).body:
            if isinstance(node, ast.Assign):
                if len(node.targets) != 1 or not isinstance(node.targets[0], ast.Name):
                    continue
                name = node.targets[0].id
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                name = node.target.id  # 带类型的常量（`BUCKETS: Tuple[...] = ...`）同样是常量
            else:
                continue
            if not re.fullmatch(r"[A-Z_]+", name):
                continue
            reads = len(re.findall(rf"\b{name}\b", production)) - 1
            assert reads > 0, f"统计层的常量 {name} 零读者（声明了却没人读就是第二份事实）"


def test_reading_the_stats_leaves_the_work_untouched(tmp_path):
    """只读层的最终验收不是"源码里找不到写的动作"，而是**盘上什么都没多**：
    上面那条 AST 封条看不见 `StorageConfig` 里那句顺手 `mkdir` —— 而它今天真的在
    一次纯读路径上把 `.novelai/world_bible`、`chapter_versions` 建了出来。"""
    def listing(book: Path):
        return sorted(p.relative_to(book).as_posix() for p in book.rglob("*"))

    fresh = tmp_path / "fresh"
    fresh.mkdir()
    compute_author_decisions(fresh)
    assert list(fresh.rglob("*")) == [], "还没开始写的作品，被「看一眼统计」多出一个目录"

    started = tmp_path / "started"
    (started / ".novelai").mkdir(parents=True)
    before = listing(started)
    compute_author_decisions(started)
    assert listing(started) == before, "统计读了一次，作者的地基里多出了新东西"


# ═══════════════════ M：这份读数真的有人调（下家） ═══════════════════

SCRIPT = APP.parent / "scripts" / "report_author_decisions.py"


def _readout():
    import importlib.util

    spec = importlib.util.spec_from_file_location("report_author_decisions", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_readout_actually_runs(tmp_path, capsys):
    """统计若没有任何人调，就是 §6.11 诊断过的"产物没有下家"再犯一遍 ——
    所以这条不是测函数，是测那扇门打得开：读数脚本真的跑一次真实作品。"""
    module = _readout()
    book = tmp_path / "book"
    book.mkdir()

    assert module.main([str(book)]) == 0
    out = capsys.readouterr().out
    assert "作者决策" in out and "拒绝率" in out

    assert module.main([str(tmp_path / "没有这部作品")]) == 2, "路径写错时该说清楚，而不是报一份空统计"


def test_the_readout_leans_on_json_for_trend_lines(tmp_path, capsys):
    """攒数据的那一段是要拿它算趋势的（护栏阈值、S11 排序）：文案给人看，JSON 给下一段脚本读。"""
    module = _readout()
    book = tmp_path / "book"
    book.mkdir()

    assert module.main([str(book), "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert set(payload) >= {"nonchapter_writes", "writes_by_bucket", "rejection_rate", "unreadable"}
