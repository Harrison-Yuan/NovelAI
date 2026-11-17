"""刀 2 —— 作者资产改动卡的数据层：一轮任务里 AI 改了哪几份资产，以及读不读得回差异。

作者报的是「让 AI 重设大纲和设定，看不出改了什么、新的是什么」。刀 1 之后每次覆盖都留下
可复原的基线，但**能复原不等于看得见**：那个坐标躺在事件流里，没有生产读者。
这一轮给它两个读者：界面的改动卡（`/world-bible/changes/*`）与模型侧的
`read_asset_version_diff` —— 两个读者共用同一个取数口（`WorldBibleStorage.baseline_diff`），
所以两份答案不可能长出不一致。

钉五层：
· J 判据 —— 射程只有一条本体（`assets.py`）；绝对路径入口与相对路径入口必须给同一个答案；
  那个相对前缀必须真是 `StorageConfig` 算出来的形状，不是手抄的字符串。
· C 聚合 —— 按轮、按文件聚合；净基准是**本轮第一次**落下的那份（不跟着后续写入换）；
  账本不进卡；没有轮号的改动不许挂到任何一轮头上。
· D 读回 —— 差异现算、永不截断；几种"没有可比的那一版"各说各的话；
  名字里带路径分隔符的 baseline 走不出 `.history`。
· Z 只读 —— 看一张卡不许改变被看的东西（盘面字节级不变，事件流一条不许多）。
· R 同源封条 —— 投影的计数与卡的清单必须认同一条射程；前端那份 TS 镜像的字段名必须与
  后端 `to_dict` 逐字对齐；那两个 URL 必须在路由表里真有产地
  （拼错一个字母 = 界面 404，而没有任何一条 Python 测试会红 —— 那是最贵的一种静默）。
"""

import asyncio
import hashlib
import json
import re
from pathlib import Path

import pytest

from app.langgraph_agent import transcript
from app.langgraph_agent.event_log import (
    EventType,
    SessionEventLog,
    read_session_events,
    set_current_event_log,
)
from app.services.summary.storage_config import StorageConfig
from app.services.world_bible.assets import (
    _RELATIVE_WB,
    asset_module_for,
    module_from_relative_path,
    target_for,
    target_from_relative_path,
)
from app.services.world_bible.changes import (
    NET_MODIFIED,
    NET_NO_BEFORE,
    NET_UNRECORDED,
    describe_asset_changes,
)
from app.services.world_bible.storage import WorldBibleStorage
from app.tools.atomic.file_tools import _write_file_fn

APP = Path(__file__).resolve().parents[1] / "app"
FRONTEND = Path(__file__).resolve().parents[2] / "frontend-electron" / "src"
WB = ".novelai/world_bible"
EVENTS = ".novelai/agent/events"

AUTHOR_DOC = {"volumes": [{"id": "v1", "title": "作者攒了三年的卷"}]}
AGENT_DOC = {"volumes": [{"id": "v1", "title": "AI 重设的一卷"}]}
SECOND_DOC = {"volumes": [{"id": "v1", "title": "AI 又改了一版的卷"}]}

WORK = "cardwork"
SESSION = "sess_card"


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


def _log(root: Path) -> SessionEventLog:
    """这条会话的事件流（直接构造，不走 `open_session_event_log` —— 那是写口，会顺手修复）。"""
    events_dir = root / EVENTS
    events_dir.mkdir(parents=True, exist_ok=True)
    return SessionEventLog(events_dir / f"{SESSION}.jsonl", SESSION)


def _author_outline(root: Path) -> Path:
    target = root / WB / "outline.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(AUTHOR_DOC, ensure_ascii=False, indent=2), "utf-8")
    return target


def _overwrite(root: Path, doc: str, *, start_turn: bool = False) -> None:
    """真走工具链：开轮（要的话）、落基线、落盘、埋点。一环都不 mock。

    ⚠️ 落点是五份 JSON，而 v1.27 之后 `write_file` / `edit_file` 被"只许条目级改法"的闸门
    拒在门外，这条链今天由 `json_edit` 走（它仍是非条目字段唯一那条通路，也是这一族
    还要防的那次整份重写）。换成被拒的入口，这张卡就没有一次真改动了。
    """
    from app.tools.atomic.json_edit_tool import _json_edit_fn

    log = _log(root)
    set_current_event_log(log)
    try:
        if start_turn:
            log.record_turn_start("把大纲重设一版")
        result = asyncio.run(_json_edit_fn(
            operation="set", file_path=f"{WB}/outline.json", json_path="$.volumes",
            value=json.dumps(json.loads(doc)["volumes"], ensure_ascii=False),
        ))
        assert result.success, result.error
    finally:
        set_current_event_log(None)


def _dump(doc: dict) -> str:
    return json.dumps(doc, ensure_ascii=False, indent=2)


def _tree_digest(root: Path) -> str:
    """整棵作品的字节指纹（含路径名与新增/删除的文件）。"""
    h = hashlib.sha256()
    for p in sorted(root.rglob("*")):
        h.update(p.relative_to(root).as_posix().encode())
        if p.is_file():
            h.update(p.read_bytes())
    return h.hexdigest()


# ═══════════════════════ J：射程只有一条 ═══════════════════════


def test_the_relative_prefix_is_the_real_getters_shape(tmp_path):
    """`_RELATIVE_WB` 必须是 `StorageConfig` 那个 getter 对真实项目算出来的同一段。

    它现在被拿去判**事件里那条相对路径**（投影与改动卡都没有绝对项目路径可用），
    所以它一旦与写侧认的目录分家，就会长成两种相反的错：卡漏一份资产，或凭空多一份。
    """
    real = StorageConfig.get_world_bible_dir(tmp_path / "book", create=False)
    assert str(real) == str(tmp_path / "book" / _RELATIVE_WB)


def test_both_entries_agree_on_every_shape(tmp_path):
    """绝对路径入口（写侧防线用）与相对路径入口（投影与卡用）必须给同一个答案。

    对账的是**落点本体** `target_from_relative_path` ↔ `target_for`（射程扩到手稿之后，
    这两条才是真在判的那一条）；模块名那一档（`module_from_relative_path` ↔
    `asset_module_for`）现在只是它的一个投影，一并核，投影错也当场红。
    """
    book = tmp_path / "book"
    for relative in (
        ".novelai/world_bible/outline.json",
        ".novelai/world_bible/characters.json",
        ".novelai/world_bible/story_outline.md",      # 手稿：认落点，不认模块
        ".novelai/world_bible/outline_v2.json",
        ".novelai/world_bible/outline.json.bak",
        ".novelai/world_bible/.history/outline_1_agent_write.json",
        ".novelai/world_bible/.history/story_outline_1_agent_write.md",
        ".novelai/world_bible/draft/outline.json",
        ".novelai/world_bible/draft/notes.md",
        ".novelai/creation/outline.json",
        "追踪/上下文.md",
        ".novelai/config/project.json",
    ):
        assert target_from_relative_path(relative) == target_for(book, book / relative), relative
        assert module_from_relative_path(relative) == asset_module_for(book, book / relative), relative


def test_the_module_name_is_a_projection_of_the_target_not_a_second_judgement():
    """`module_from_relative_path` 必须是 target 的**投影**，不是第二条判据。

    射程从"五个 json"扩到"json + 那一层的手稿"时，最容易走的错路是照原样再写一条
    `md_from_relative_path`，两边各判各的 —— 那就会长出"写侧给手稿落了底，而卡不认"
    这种两边都"没错"的裂缝。这条钉住：凡是 target 认的 json，模块名必须等于它的 stem；
    凡 target 不认的，模块名也必不认。手稿则**只**有落点、没有模块名（那需要一个归属判断）。
    """
    for relative in (
        ".novelai/world_bible/outline.json",
        ".novelai/world_bible/characters.json",
        ".novelai/world_bible/outline_v2.json",
        ".novelai/world_bible/story_outline.md",
        ".novelai/world_bible/outline_notes.md",
        "追踪/上下文.md",
    ):
        target = target_from_relative_path(relative)
        module = module_from_relative_path(relative)
        if target is None:
            assert module is None, f"target 不认而模块认：{relative}"
        elif target.endswith(".json"):
            assert module == Path(target).stem, f"投影与本体分家：{relative} -> {module}"
        else:
            assert module is None, f"手稿被安上了模块名（那是归属判断）：{relative}"


def test_the_range_judgement_has_exactly_the_declared_consumers():
    """判射程的地方只有那一条本体，消费方必须点名可数。

    再多一处**自己写一份**"什么算大纲文件"，就是刀 1 那条判据防的病复发：
    写侧、投影、卡三处各认各的，作者迟早看见"卡说有改动、点开什么都没有"。

    射程现在有两个入口，各点名各的：
    · `target_from_relative_path`（吃作品内相对路径）—— 事件流与卡拿到的就是相对路径；
    · `target_from_name`（吃模块名或文件名）—— 写侧防线与两个读回口用它做归一。
    `assets.py` 自己那几处是本体的**内部投影**（`module_from_relative_path` 与
    绝对路径入口 `target_for` 都往下走同一条），不算第二个判据。
    """
    def calls(marker: str, definition: str) -> dict:
        found = {}
        for py in sorted(APP.rglob("*.py")):
            text = py.read_text(encoding="utf-8")
            n = text.count(marker) - (1 if definition in text else 0)
            if n:
                found[py.relative_to(APP).as_posix()] = n
        return found

    relative_entries = calls("target_from_relative_path(", "def target_from_relative_path(")
    assert set(relative_entries) == {
        "services/world_bible/assets.py",      # 内部投影 + 绝对路径入口的换算
        "langgraph_agent/transcript.py",       # 计数（卡的出现判据）
        "services/world_bible/changes.py",     # 清单（卡的内容）
    }, relative_entries

    name_entries = calls("target_from_name(", "def target_from_name(")
    assert set(name_entries) == {
        "services/world_bible/storage.py",     # 落基线 + 读回 diff（两处共用一个归一）
        "tools/atomic/asset_diff_tool.py",     # 模型侧读回口
        "api/endpoints/project.py",            # 界面侧读回口
    }, name_entries

    # 反向自核：旧的模块判据不许还有人偷偷在判射程（它现在只是投影）
    stale = calls("module_from_relative_path(", "def module_from_relative_path(")
    assert not stale, f"射程判据长回了旧入口：{stale}"


# ═══════════════════════ C：按轮聚合 ═══════════════════════


def test_a_real_overwrite_shows_up_as_one_row_with_a_readable_diff(work):
    """这一格存在的意义：作者能读出"改前那一版"与"现在这一版"的逐行差异。

    全链真走一遍（工具落盘 → 基线 → 事件 → 聚合 → 现算 diff），一环都不 mock。
    """
    _author_outline(work)
    _overwrite(work, _dump(AGENT_DOC), start_turn=True)

    report = describe_asset_changes(work, SESSION, [1])
    assert len(report.changes) == 1, report.to_dict()
    row = report.changes[0]
    assert (row.module, row.label, row.net, row.writes) == ("outline", "大纲", NET_MODIFIED, 1)
    assert row.path == f"{WB}/outline.json"
    assert row.baseline, "净改动没有基准就没有这张卡 —— 它与刀 1 那道防线是同一条链"

    diff = WorldBibleStorage(work).baseline_diff("outline", row.baseline)
    assert "reason" not in diff, diff
    assert "作者攒了三年的卷" in diff["diff"] and "AI 重设的一卷" in diff["diff"]
    assert diff["stats"] == {"added": 1, "removed": 1}, diff["stats"]


def test_the_net_baseline_is_the_one_this_turn_started_from(work):
    """同一份资产被写两次：净基准仍是**动手前那一版**，不是最后两次之间的差。

    跟着换基准就会说错话：作者看到的是"第二次改了什么"，
    而他要的是"这一轮把我的大纲改成了什么"。
    """
    _author_outline(work)
    _overwrite(work, _dump(AGENT_DOC), start_turn=True)
    first = describe_asset_changes(work, SESSION, [1]).changes[0].baseline
    _overwrite(work, _dump(SECOND_DOC))

    row = describe_asset_changes(work, SESSION, [1]).changes[0]
    assert row.writes == 2
    assert row.baseline == first, "基准跟着后续写入换了"

    diff = WorldBibleStorage(work).baseline_diff("outline", row.baseline)
    assert "作者攒了三年的卷" in diff["diff"] and "AI 又改了一版的卷" in diff["diff"]


def test_a_brand_new_asset_is_listed_as_created(work):
    """本轮新建 = 没有改前可比。这不是一种"改动"：画成一类就会问出一个不可能有的答案。

    落点是手稿：五份 JSON 今天新建不了（v1.27 的闸门判在 `exists()` 之前，
    新建与覆盖收到的是同一句"请走条目级通路"）。
    """
    log = _log(work)
    log.record_turn_start("新建一份科技底盘手稿")
    set_current_event_log(log)
    try:
        result = asyncio.run(_write_file_fn(
            file_path=f"{WB}/tech_base_v3.md", content="# 科技底盘 v3\n\n第一版。\n"))
        assert result.success, result.error
    finally:
        set_current_event_log(None)

    assert [e["type"] for e in log.read_all()] == [
        EventType.TURN_START, EventType.NONCHAPTER_WRITE
    ]
    row = describe_asset_changes(work, SESSION, [1]).changes[0]
    assert (row.net, row.baseline, row.label) == (NET_NO_BEFORE, None, "tech_base_v3.md")


def test_a_write_recorded_before_the_defense_is_not_claimed_as_created(work):
    """**没有 `baseline` 这个键** ≠ 本轮新建 —— 这条是只读终验在作者真实作品上抓的。

    那部书里 8/8 条资产写入都没有这个键（它们落下来那天刀 1 还没开工）。
    并成一格之后，卡上会在一份作者攒了三年的大纲上写一句「本轮新建」——
    这一格存在的理由正是"作者分不清哪份是新东西"，它自己说一次假话比缺这一格更坏。
    """
    _author_outline(work)
    log = _log(work)
    log.record_turn_start("（升级之前的那一轮）")
    log.append(EventType.NONCHAPTER_WRITE, {
        "path": f"{WB}/outline.json", "tool": "write_file", "operation": "",
        "turn": 1, "step": 1,                       # 键整个不存在，不是空串
    })

    row = describe_asset_changes(work, SESSION, [1]).changes[0]
    assert (row.net, row.baseline, row.writes) == (NET_UNRECORDED, None, 1)
    assert row.net != NET_NO_BEFORE, "说不出改前是哪一版，不许冒充「知道它是本轮新写的」"
    # 写了几次是数得出的事实，这一格不许因为拿不到坐标就连它一起不说
    assert row.path == f"{WB}/outline.json"


def test_the_first_write_of_the_turn_sets_the_verdict_for_all_of_them(work):
    """一笔写入拿不拿得到坐标，与它是本轮第几笔无关 —— **以第一笔为准**，两个方向都锁。

    后一笔有基线不许把这一行升级成"可比"：那等于拿"第二次写入之前那一版"冒充
    "这一轮动手之前那一版"（上一条 `test_the_net_baseline_is_the_one_this_turn_started_from`
    讲的是同一个毛病的另一个方向）。
    """
    log = _log(work)
    log.record_turn_start("同一轮里两次写入")
    log.append(EventType.NONCHAPTER_WRITE, {
        "path": f"{WB}/outline.json", "tool": "write_file", "operation": "",
        "baseline": "outline_a_agent_write.json", "turn": 1, "step": 1,
    })
    log.append(EventType.NONCHAPTER_WRITE, {
        "path": f"{WB}/outline.json", "tool": "json_edit", "operation": "set",
        "turn": 1, "step": 2,                        # 这一笔没有坐标
    })

    row = describe_asset_changes(work, SESSION, [1]).changes[0]
    assert (row.net, row.baseline, row.writes) == (NET_MODIFIED, "outline_a_agent_write.json", 2)


def test_ledger_files_are_out_of_the_card(work):
    """agent 自己的账本与配置不进这张卡：卡答的是"我的大纲/设定怎么了"。"""
    log = _log(work)
    for path in ("追踪/上下文.md", ".novelai/config/project.json", ".novelai/chapters.json"):
        log.append(
            EventType.NONCHAPTER_WRITE,
            {"path": path, "tool": "write_file", "operation": "",
             "baseline": "", "turn": 1, "step": 1},
        )
    assert describe_asset_changes(work, SESSION, [1]).changes == []


def test_a_write_without_a_turn_is_not_blamed_on_any_turn(work):
    """没有轮号的改动不进任何一张卡：猜一个轮号 = 把一次写入记到别人那轮头上。

    它仍然在事实源里、统计侧照样读得到 —— 这张卡只是不能替它编一个归属。
    """
    _author_outline(work)
    log = _log(work)
    log.append(
        EventType.NONCHAPTER_WRITE,
        {"path": f"{WB}/outline.json", "tool": "write_file", "operation": "",
         "baseline": "outline_x_agent_write.json", "turn": None, "step": None},
    )
    assert describe_asset_changes(work, SESSION, [1]).changes == []


def test_an_empty_turn_set_is_refused(work):
    """没有轮次就没有"改前那一版"：宁可拒绝，也不把整条会话的改动混成一张卡。"""
    with pytest.raises(ValueError):
        describe_asset_changes(work, SESSION, [])


# ═══════════════════════ D：读回 ═══════════════════════


def test_each_kind_of_nothing_says_its_own_name(work):
    """四种"这一格没有可展示的差异"是四种事实，并成一句就是替 AI 作了保。"""
    storage = WorldBibleStorage(work)
    assert storage.baseline_diff("tracking")["reason"] == "unknown_module"
    assert storage.baseline_diff("outline")["reason"] == "no_baselines"

    _author_outline(work)
    name = storage.baseline_before_overwrite("outline", origin="agent_write")
    assert storage.baseline_diff("outline", "outline_2020_2020_agent_write.json")["reason"] \
        == "baseline_missing"
    assert storage.baseline_diff("outline", name)["reason"] == "unchanged"

    # 带路径分隔符的名字走不出 .history：事件流是盘上数据，一条被改坏的坐标不该读到别处去
    assert storage.baseline_diff("outline", "../../etc/passwd")["reason"] == "baseline_missing"
    assert storage.baseline_diff("outline", f"../{name}")["reason"] == "baseline_missing"
    # `../outline.json` 指回的是**资产本体**：让它被当成"改前那一版"，
    # 两份一模一样的东西一比就报 `unchanged` —— 一条坏坐标会被说成"这一版什么都没改"，
    # 而这句话正好是作者最怕听到的那句假话。
    assert storage.baseline_diff("outline", "../outline.json")["reason"] == "baseline_missing"

    (work / WB / "outline.json").unlink()
    assert storage.baseline_diff("outline", name)["reason"] == "current_missing"


def test_the_diff_is_never_truncated(work):
    """后端给的是答案本身。要控体积的是消费方（模型的 message 自己裁预览），不是这里。"""
    storage = WorldBibleStorage(work)
    _author_outline(work)
    name = storage.baseline_before_overwrite("outline", origin="agent_write")
    big = {"volumes": [{"id": f"v{i}", "title": f"第{i}卷"} for i in range(400)]}
    (work / WB / "outline.json").write_text(_dump(big), "utf-8")

    result = storage.baseline_diff("outline", name)
    assert result["stats"]["added"] >= 400, result["stats"]
    assert "截断" not in result["diff"] and "…" not in result["diff"]


# ═══════════════════════ Z：看卡不许改变被看的东西 ═══════════════════════


def test_reading_the_card_changes_nothing(work):
    """纯读投影：查完一张卡，作品目录必须**一个字节都没多**，也没有新目录。

    两个真实的诱惑都被这一条挡住：`open_session_event_log` 会顺手崩溃修复（补写合成事件），
    `WorldBibleStorage` 一实例化就 mkdir —— 而"看一眼改了什么"之后，
    作者再问"上一次改动留没留痕"，答案不该被这一次查看改过。
    """
    _author_outline(work)
    _overwrite(work, _dump(AGENT_DOC), start_turn=True)
    before = _tree_digest(work)

    report = describe_asset_changes(work, SESSION, [1])
    WorldBibleStorage(work).baseline_diff("outline", report.changes[0].baseline)

    assert _tree_digest(work) == before, "读一张卡改变了作品"


def test_a_read_never_creates_the_history_it_is_about_to_call_missing(tmp_path):
    """上面那条挡不住的情形：**什么都没建过的一部书**。这是 v5.4 只读终验补的洞。

    `WorldBibleStorage.__init__` 曾无条件 mkdir `world_bible/` 与 `.history/`。真实作品
    恰好都已经有 `.history`（终验在盘上看不出来），而上一条的 fixture 又恰好先落过一版
    基线 —— 于是这条读路带着副作用却两侧全绿。没有测试走过的链，就等于没有那条链。
    """
    book = tmp_path / "fresh"
    book.mkdir()
    before = _tree_digest(book)

    assert describe_asset_changes(book, SESSION, [1]).changes == []
    assert WorldBibleStorage(book).baseline_diff("outline")["reason"] == "no_baselines"
    assert WorldBibleStorage(book).fingerprint("outline") is None

    assert _tree_digest(book) == before, "一次只读改变了作品的形状"
    assert not (book / WB).exists(), "读一次就把目录建出来了"


def test_reading_a_dead_stream_does_not_repair_it(work):
    """一条没收尾的会话（崩溃留下的孤儿流）读起来也不许被补写。

    这不是洁癖：修一条流 = 往事实源里写一件没发生过的结论（`turn/end(interrupted)`
    与每个在跑工具的 `lost` 结果），而改动卡要的恰恰是"事件流说的就是发生过的那些"。
    """
    log = _log(work)
    log.append(EventType.TURN_START, {"turn": 1})
    log.append(EventType.TOOL_CALL, {"call_id": "call_hang", "name": "read_file",
                                     "arguments": {}, "turn": 1, "step": 1})
    before = len(log.read_all())

    read_session_events(work, SESSION)
    assert len(read_session_events(work, SESSION)) == before, "读一次就多了一堆合成 closer"


def test_a_missing_stream_reads_empty(work):
    """这条会话还没落过事件 → 空清单，不是错误，也不把目录建出来。"""
    assert read_session_events(work, "sess_never_written") == []
    assert not (work / ".novelai").exists()


# ═══════════════════════ R：同源与对账 ═══════════════════════


def test_the_model_lane_reads_the_same_answer_as_the_card(work):
    """模型侧那个工具与界面的卡必须是**同一个取数口**，否则两份答案会长出不一致。

    作者问"你把大纲改成什么样了"，模型手上只有那份文件、没有坐标 —— 所以 `baseline`
    留空要能落到"最近落下的那一版"，而不是报一个"参数缺失"让它去猜。
    """
    from app.tools.atomic.asset_diff_tool import _read_asset_version_diff_fn

    _author_outline(work)
    _overwrite(work, _dump(AGENT_DOC), start_turn=True)
    row = describe_asset_changes(work, SESSION, [1]).changes[0]

    result = asyncio.run(_read_asset_version_diff_fn(module="outline"))
    assert result.success, result.error
    assert result.data["baseline"] == row.baseline
    assert "作者攒了三年的卷" in result.message and "AI 重设的一卷" in result.message

    # 与界面同一份答案（同一个 storage 方法，不是各算一遍）
    same = WorldBibleStorage(work).baseline_diff("outline", row.baseline)
    assert result.data["diff"] == same["diff"] and result.data["stats"] == same["stats"]


def test_the_model_lane_never_blends_the_kinds_of_nothing(work):
    """工具给模型的那几句"没有差异"也不许混：**混一次就会替 AI 作保**。

    模型是照着这句话向作者转述的。把"这一格里没有基线"说成"没有改动"，
    作者听到的是"AI 什么也没做"，而真相是"AI 做的那一次被防线中止了"。
    """
    from app.tools.atomic.asset_diff_tool import _read_asset_version_diff_fn

    wrong = asyncio.run(_read_asset_version_diff_fn(module="tracking"))
    assert not wrong.success and "outline" in wrong.error, wrong.error

    empty = asyncio.run(_read_asset_version_diff_fn(module="outline"))
    assert empty.success and "在这套留档机制里没有基线" in empty.message, empty.message
    # 只许说**机制之内**的事：作者书里那些早于刀 1 的改动本来就没档，
    # 一句"谁都没盖过它"会被他自己的事件流推翻（v5.4 只读终验：真实作品 8/8 条如此）。
    assert "自机制启用以来" in empty.message, empty.message
    assert "谁都没盖过它" not in empty.message, empty.message

    _author_outline(work)
    _overwrite(work, _dump(AGENT_DOC), start_turn=True)
    gone = asyncio.run(_read_asset_version_diff_fn(
        module="outline", baseline="outline_2020_2020_000000_agent_write.json"))
    assert gone.success and "淘汰" in gone.message, gone.message
    assert "一字不差" not in gone.message
    assert "在这套留档机制里没有基线" not in gone.message


def test_the_model_lane_can_read_a_manuscript_too(work):
    """模型侧必须也认手稿那个落点 —— 写侧留了底而这一侧读不回来，就是"有备份没人认"。

    这条与界面那张卡不重复：它们走的是同一个 `baseline_diff`，但**入口的归一**
    （`target_from_name`）是两处各有一套的。把这里退回"只认五个模块名"，
    界面上的卡仍然列着手稿那一行（`changes.py` 有它自己的判据），而模型问一句
    "我改了什么"会得到一句"未知的作者资产"—— 两边各对一半，谁都不红。
    """
    from app.tools.atomic.asset_diff_tool import _read_asset_version_diff_fn

    manuscript = work / WB / "story_outline.md"
    manuscript.parent.mkdir(parents=True, exist_ok=True)
    manuscript.write_text("# 作者的原稿\n\n第一版：六卷因果链。\n", "utf-8")

    log = _log(work)
    set_current_event_log(log)
    try:
        log.record_turn_start("把手稿重编一版")
        result = asyncio.run(_write_file_fn(
            file_path=f"{WB}/story_outline.md", content="# 作者的原稿\n\n第二版：AI 收成三卷。\n"))
        assert result.success, result.error
    finally:
        set_current_event_log(None)

    read = asyncio.run(_read_asset_version_diff_fn(module="story_outline.md"))
    assert read.success, read.error
    assert "六卷因果链" in read.message and "收成三卷" in read.message, read.message
    assert read.data["baseline"].endswith("_agent_write.md"), read.data["baseline"]

    # 认错名字的模型要能看见手稿这一档，否则它只会反复试五个模块名
    wrong = asyncio.run(_read_asset_version_diff_fn(module="story_outline"))
    assert not wrong.success and "story_outline.md" in wrong.error, wrong.error


def test_the_card_endpoint_accepts_a_manuscript_name(work):
    """界面那个取差异的地址也必须认手稿 —— 它与模型车道共用取数口，但**白名单各写各的**。

    这一格以前是手写的 `module not in ASSET_MODULES`：写侧给手稿落了底，
    这个读口回一句 400，作者点开"看改了什么"什么也看不到。
    它是"留了底但那份底没人认"在界面上的那一半，与上一条各守一个入口。
    """
    from fastapi import HTTPException

    from app.api.endpoints.project import get_asset_change_diff

    manuscript = work / WB / "story_outline.md"
    manuscript.parent.mkdir(parents=True, exist_ok=True)
    manuscript.write_text("# 作者的原稿\n\n第一版：六卷因果链。\n", "utf-8")
    asyncio.run(_write_file_fn(
        file_path=f"{WB}/story_outline.md", content="# 作者的原稿\n\n第二版：AI 收成三卷。\n"))

    out = asyncio.run(get_asset_change_diff(module="story_outline.md", baseline=None))
    assert out["success"] and "六卷因果链" in out["diff"], out
    assert out["baseline"].endswith("_agent_write.md"), out["baseline"]

    # 射程之外仍在入口就拒（这条不是给 md 开的后门）
    with pytest.raises(HTTPException) as caught:
        asyncio.run(get_asset_change_diff(module="tracking/上下文.md", baseline=None))
    assert caught.value.status_code == 400, caught.value.status_code


def test_the_projection_count_and_the_card_agree_on_the_range(work):
    """"要不要画这张卡"（投影现数）与"卡上列了哪几行"必须认同一条射程。

    两侧分开判迟早分家：卡出现了却是空的（作者学会无视它，比没有卡更糟），
    或有改动而卡不出现（正是这一刀要消灭的那种静默）。
    同一批事件、同一个事实源：先落进会话流，再分别喂投影与卡 —— 两边读的是同一份。
    """
    log = _log(work)
    log.append(EventType.TURN_START, {"turn": 1})
    for path, tool, baseline in (
        (f"{WB}/outline.json", "write_file", "outline_x_agent_write.json"),
        ("追踪/上下文.md", "write_file", ""),
        (f"{WB}/worldbuilding.json", "json_edit", "worldbuilding_y_agent_write.json"),
        # 手稿也在这一条判据的射程里（作者定形：md 纳入作者资产射程）。
        # 把它放进**同一批**事件而不是单开一条测试，是因为这条测的是"两侧认不认同一条射程"：
        # 任何一侧单独退回 `module_from_relative_path`（只认五个 json）就当场分家。
        (f"{WB}/story_outline.md", "edit_file", "story_outline_z_agent_write.md"),
    ):
        log.append(
            EventType.NONCHAPTER_WRITE,
            {"path": path, "tool": tool, "operation": "", "baseline": baseline,
             "turn": 1, "step": 2},
        )

    turn = transcript.fold(log.read_all()).turns[0]
    rows = describe_asset_changes(work, SESSION, [1]).changes
    assert turn.counts["asset_writes"] == len(rows) == 3, (turn.counts, rows)
    # 手稿没有中文名，卡上就报它的文件名 —— 那一档归属（"这份算不算一份设定"）不是这张卡定的
    assert [r.label for r in rows] == ["大纲", "设定", "story_outline.md"], rows


def test_two_manuscripts_never_merge_into_one_row(work):
    """两份不同的手稿在卡上必须各成一行。

    `changes.py` 里那行注释承诺的就是这件事（"作者看到'大纲改过 3 次'，而那 3 次里
    两次改的是另一份文件"）。键如果取成中文名或对作者说一句归属话，两张手稿就会并成一行 ——
    那张卡从此说的每一行都不再可核。
    """
    log = _log(work)
    log.append(EventType.TURN_START, {"turn": 1})
    for path, step in ((f"{WB}/story_outline.md", 2), (f"{WB}/tech_base_v3.md", 3)):
        for _ in range(2):
            log.append(
                EventType.NONCHAPTER_WRITE,
                {"path": path, "tool": "write_file", "operation": "",
                 "baseline": f"{Path(path).stem}_x_agent_write.md", "turn": 1, "step": step},
            )

    rows = describe_asset_changes(work, SESSION, [1]).changes
    assert [r.module for r in rows] == ["story_outline", "tech_base_v3"], rows
    assert [r.writes for r in rows] == [2, 2], rows
    assert [r.label for r in rows] == ["story_outline.md", "tech_base_v3.md"], rows


def _urls_the_card_calls() -> list:
    """从 `project.api.ts` 里读出这张卡用的那两个地址（从代码里读，不是从注释里）。"""
    text = (FRONTEND / "api" / "project.api.ts").read_text(encoding="utf-8")
    block = text[text.index("getAssetChangesByTask"): text.index("rejectAllChapterProposals")]
    return re.findall(r"apiClient\.get\('([^']+)'", block)


def test_the_count_reaches_the_ui_through_the_live_path_too(work):
    """计数必须走通**实时那一条路**，不只是全量重放。

    `nonchapter/write` 自己不产出 patch（它不画节点），所以这个数是搭在后续任何一次
    变化的补丁里送出去的 —— 最要紧的是**收尾那一份**：作者看到卡的时候这一轮已经结束。
    这条测的就是"写是最后一个事件"这一种排法；如果只有 `fold()` 认得它，
    界面读到的 `counts` 会永远缺这一格，而刷新一次又是对的（最难复现的那种错）。
    """
    events = [
        {"type": EventType.TURN_START, "data": {"turn": 1}, "seq": 1, "ts": "t1"},
        {"type": EventType.NONCHAPTER_WRITE, "seq": 2, "ts": "t2", "data": {
            "path": f"{WB}/outline.json", "tool": "write_file", "operation": "",
            "baseline": "outline_x_agent_write.json", "turn": 1, "step": 3}},
        {"type": EventType.TURN_END, "data": {"turn": 1, "status": "completed"},
         "seq": 3, "ts": "t3"},
    ]
    projector = transcript.Projector()
    state = transcript.new_state()
    out_of: dict = {}
    for event in events:
        patch = projector.feed(event)
        out_of[event["seq"]] = patch is not None
        if patch is not None:
            transcript.merge_patch(state, patch)
    tail = projector.flush()
    if tail is not None:
        transcript.merge_patch(state, tail)
    merged = transcript.state_to_transcript(state, last_seq=projector.transcript().last_seq)

    assert merged == transcript.fold(events), "增量与全量折出了两份不同的过程"
    assert merged.turns[0].counts["asset_writes"] == 1
    # 那条写自己不发补丁（它不画节点），数是搭在收尾那一份里出去的
    assert out_of == {1: True, 2: False, 3: True}, out_of


def test_the_two_card_endpoints_have_a_real_origin_in_the_mounted_app():
    """前端那两个 URL 必须在**装好的那棵树**里真有产地（不是只在 project.router 里）。

    一个端点要能被调用，得过两层挂载（`api_router` 的 `/project` 与 app 的 `/api`）；
    只比 router 内的相对路径会放过"注册了但整条前缀接错"这一类，而它的表现
    恰好是界面 404 而没有任何一条 Python 测试会红 —— 最贵的一种静默
    （本仓那条老判据：没人走得通的通路等于没有）。
    """
    needed = _urls_the_card_calls()
    assert needed == ["/api/project/world-bible/changes/by-task",
                      "/api/project/world-bible/changes/diff"], needed

    from app.main import app

    mounted = {getattr(r, "path", "") for r in app.routes}
    for url in needed:
        assert url in mounted, f"{url} 在装好的 app 里没有产地"


def test_the_frontend_mirror_matches_the_report_fields(work):
    """后端 `to_dict` 的键 ↔ 前端那份 interface 的字段名，逐字对账。

    字段只改一边是这个仓反复清点的病（`test_transcript_projection` 里那条同族）：
    后端多一个字段 = 界面读不到；前端多一个字段 = 后端白算，而它看起来像"有这个信息"。
    """
    ts = (FRONTEND / "api" / "project.api.ts").read_text(encoding="utf-8")

    def mirror(name: str) -> set:
        body = ts[ts.index(f"export interface {name} {{"):]
        body = body[: body.index("\n}")]
        return set(re.findall(r"^ {4}([A-Za-z_]\w*)\??:", body, re.M))

    report = describe_asset_changes(work, SESSION, [1])
    assert mirror("AssetChangeReport") - {"success"} == set(report.to_dict()), report.to_dict()

    # 行的字段清单：拿真的 dataclass 产一次，而不是照抄一份期望清单（两边一起漏登记也算绿）
    from app.services.world_bible.changes import AssetChange

    row = AssetChange(module="outline", label="大纲", path=f"{WB}/outline.json",
                      writes=1, baseline="outline_x_agent_write.json", net=NET_MODIFIED)
    assert set(row.to_dict()) == mirror("AssetChange"), (row.to_dict(), mirror("AssetChange"))


def test_the_net_domain_is_the_same_on_both_sides():
    """字段名对得上还不够：`net` 的**取值集合**两侧必须逐字相同。

    后端多一档而前端那份 union 里没登记时，界面那一行会落进最后的 fallback
    （"与动手前那一版对比"）——它说的恰好是这一格最不该断言的事，而 TS 编译不报错、
    Python 侧一切正常。值只改一边比字段只改一边更静。
    """
    ts = (FRONTEND / "api" / "project.api.ts").read_text(encoding="utf-8")
    lines = [ln for ln in ts.splitlines() if re.match(r"^\s+net: '", ln)]
    assert len(lines) == 1, f"`net` 的取值域在前端只该有一处产地：{lines}"
    values = set(re.findall(r"'([^']*)'", lines[0]))
    assert values == {NET_MODIFIED, NET_NO_BEFORE, NET_UNRECORDED}, values
