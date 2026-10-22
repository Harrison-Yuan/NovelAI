"""作者资产的写侧防线 —— AI 改掉大纲/设定之前，那一份"改前"必须活在盘上。

这一轮要根治的是作者报告的那件事：**让 AI 重设大纲和设定之后，看不出改了什么、
新的是什么，也退不回去**。读码实证（docs/launch-checklist.md 的 L0-8）给出的原因是
记账单位只有"章"：非章节文件既不进审阅闸门、也没有版本快照（`.history` 那一套
只有作者从面板保存时才会写，AI 的路径整个绕过它），投影还刻意把它当成沉默事件吞掉。
于是"AI 静默盖掉整份大纲"是全链路无解的事 —— 不是 UI 少一个按钮。

三道防线，各管一件事，不互相替代：

· **基线**（`services/world_bible/assets.py`）：三个写盘点在覆盖前把盘上那份存成
  有坐标的基线。**存不下就中止这次覆盖** —— 不可逆损失不许静默（上线三问第一条）。
· **坐标**（`nonchapter/write` 事件的 `baseline` 字段）：这次改动落在哪一版之上，将来
  交付卡据此算 diff。事件里仍然只有原始事实，不存分类、不存 diff。
· **不盖回去**（`manager.py` 的指纹）：缓存里那份必须是盘上内容的投影 —— 读的时候对
  指纹（对不上先重读），保存的时候再对一次（对不上就 409）。
  这一格与基线管的是不同的事：基线让覆盖可复原，这一格让覆盖不发生。

钉四层：J 判据（射程只圈五个模块，不做模糊匹配、不顺手建目录）、
W 三条工具链真调盘（每条都从工具入口走一遍 —— 没有测试走过的链就等于没有那条链）、
E 事件坐标、C 陈旧副本。
"""

import asyncio
import contextlib
import json
import os
from pathlib import Path

import pytest

from app.langgraph_agent.event_log import (
    EventType,
    SessionEventLog,
    set_current_event_log,
)
from app.services.world_bible.assets import (
    ASSET_LABELS,
    ASSET_MODULES,
    ORIGIN_AGENT_WRITE,
    ORIGIN_USER_SAVE,
    asset_module_for,
)
from app.services.world_bible.manager import WorldBibleManager
from app.services.world_bible.storage import WorldBibleStorage
from app.tools.atomic.file_tools import _edit_file_fn, _write_file_fn
from app.tools.atomic.json_edit_tool import _json_edit_fn

APP = Path(__file__).resolve().parents[1] / "app"
WB = ".novelai/world_bible"

#: 作者原本那一版大纲（Volume 只要 id + title 就能解析）
AUTHOR_DOC = {"volumes": [{"id": "v1", "title": "作者攒了三年的卷"}]}
#: AI 重设的那一版 —— 故意与上一份长度不同，指纹（size + mtime_ns）必然变
AGENT_DOC = {
    "volumes": [
        {"id": "v1", "title": "AI 重设的一卷"},
        {"id": "v2", "title": "AI 重设的二卷"},
    ]
}


def _dump(doc):
    return json.dumps(doc, ensure_ascii=False, indent=2)


def _titles(text):
    return [v["title"] for v in json.loads(text).get("volumes", [])]


# ═══════════════════════ J：判据（射程） ═══════════════════════


def test_the_range_is_exactly_the_five_modules(tmp_path):
    """五个模块认得全，且每个都有对作者说话的名字（`ASSET_LABELS` 是它唯一的产地）。"""
    assert {m: asset_module_for(tmp_path, tmp_path / f"{WB}/{m}.json") for m in ASSET_MODULES} \
        == {m: m for m in ASSET_MODULES}
    assert set(ASSET_LABELS) == set(ASSET_MODULES)
    assert ASSET_LABELS["outline"] == "大纲"


def test_lookalike_paths_are_not_author_assets(tmp_path):
    """不做"路径里含 outline 就算"的模糊匹配。

    误抓的代价是作者看见一堆根本没发生的"改动防线"（那是"误报会让机制被无视"的另一面）：
    `outline_notes.md` 是笔记，`.bak` 是备份，`outline_v2.json` 是作者在同一个目录里放的
    另一份东西（它不是事实源，给它落基线等于替作者做了他没做的决定），`.history/` 里是副本本身，
    子目录里的 JSON 不知道是什么，`creation/` 是另一个容器 —— 都不许进射程。
    """
    for relative in (
        "outline_notes.md",
        f"{WB}/outline_notes.md",
        f"{WB}/outline.json.bak",
        f"{WB}/outline_v2.json",
        f"{WB}/my_outline.json",
        f"{WB}/.history/outline_20261022_101010_000000_agent_write.json",
        f"{WB}/draft/outline.json",
        f"{WB}/tracking.json",
        ".novelai/creation/outline.json",
    ):
        assert asset_module_for(tmp_path, tmp_path / relative) is None, relative


def test_the_judgement_creates_nothing(tmp_path):
    """一条判据不许顺手建目录 —— 一次"看看这是不是资产"不该留下写的副作用。"""
    fresh = tmp_path / "fresh"
    fresh.mkdir()
    assert asset_module_for(fresh, fresh / WB / "outline.json") == "outline"
    assert not (fresh / ".novelai").exists(), "判据把目录建出来了"


# ═══════════════════════ W：三条工具链真调盘 ═══════════════════════

WORK = "baselinework"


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
    WorldBibleManager.clear_cache()
    yield root
    WorldBibleManager.clear_cache()


def _author_outline(root):
    target = root / WB / "outline.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(_dump(AUTHOR_DOC), "utf-8")
    return target


def _baselines(root, origin):
    return sorted((root / WB / ".history").glob(f"*_{origin}.json"))


def _any_baseline(root):
    return sorted(root.glob("**/.history/*.json"))


def test_write_file_leaves_the_author_version_behind(work):
    """AI 整份盖掉大纲之前，作者那一版必须先变成一个能读回来的基线。

    这条链的终点不是"多出个文件"，而是"能读出改前原文"：断言的是基线内容 == 作者那一版。
    """
    target = _author_outline(work)
    result = asyncio.run(
        _write_file_fn(file_path=f"{WB}/outline.json", content=_dump(AGENT_DOC))
    )
    assert result.success, result.error
    assert _titles(target.read_text("utf-8")) == ["AI 重设的一卷", "AI 重设的二卷"]

    made = _baselines(work, ORIGIN_AGENT_WRITE)
    assert len(made) == 1, made
    assert _titles(made[0].read_text("utf-8")) == ["作者攒了三年的卷"]


def test_edit_file_leaves_the_author_version_behind(work):
    """局部编辑同样把盘上那份换掉了 —— 三个写盘点共用一条判据，缺一不可。"""
    target = _author_outline(work)
    result = asyncio.run(
        _edit_file_fn(
            file_path=f"{WB}/outline.json",
            old_string="作者攒了三年的卷",
            new_string="作者改了一处的卷",
        )
    )
    assert result.success, result.error
    assert _titles(target.read_text("utf-8")) == ["作者改了一处的卷"]

    made = _baselines(work, ORIGIN_AGENT_WRITE)
    assert len(made) == 1 and _titles(made[0].read_text("utf-8")) == ["作者攒了三年的卷"]


def test_json_edit_leaves_the_author_version_behind(work):
    """`json_edit` 是 AI 改大纲/设定最常用的手（它能整份重写 JSON），过去却连基线都不留。"""
    target = _author_outline(work)
    result = asyncio.run(
        _json_edit_fn(
            operation="set",
            file_path=f"{WB}/outline.json",
            json_path="$.volumes",
            value=json.dumps(AGENT_DOC["volumes"], ensure_ascii=False),
        )
    )
    assert result.success, result.error
    assert _titles(target.read_text("utf-8")) == ["AI 重设的一卷", "AI 重设的二卷"]

    made = _baselines(work, ORIGIN_AGENT_WRITE)
    assert len(made) == 1 and _titles(made[0].read_text("utf-8")) == ["作者攒了三年的卷"]


def test_an_author_save_also_leaves_a_baseline(work):
    """作者从面板保存同样先落基线，而且来源进文件名 —— "这一版是谁写掉的"是坐标的一部分。"""
    storage = WorldBibleStorage(work)
    _author_outline(work)
    storage.save_outline(storage.load_outline())

    made = _baselines(work, ORIGIN_USER_SAVE)
    assert [m.name.endswith(f"_{ORIGIN_USER_SAVE}.json") for m in made] == [True]
    assert _titles(made[0].read_text("utf-8")) == ["作者攒了三年的卷"]


def test_a_brand_new_asset_has_no_baseline(work):
    """新建没有"改前"可言：硬造一份空基线只会让后来人以为有。"""
    result = asyncio.run(
        _write_file_fn(file_path=f"{WB}/characters.json", content='{"characters": []}')
    )
    assert result.success, result.error
    assert _any_baseline(work) == [], "新建资产却落了基线"


def test_files_outside_the_range_are_not_baselined(work):
    """不圈住的东西不假装在射程内：账本与配置被 AI 改掉时不该长出基线。

    这一条同时防"防线过度膨胀"：每个非章节文件都留一份会把 .history 变成垃圾场，
    而那五个模块之外的东西（`tracking/*.md` 是 agent 自己的账本）本来就不是作者资产。
    """
    (work / "追踪").mkdir()
    (work / "追踪" / "上下文.md").write_text("进度：第 3 章\n", "utf-8")
    for path, content in (
        ("追踪/上下文.md", "进度：第 4 章\n"),
        (".novelai/config/project.json", '{"a": 1}'),
    ):
        result = asyncio.run(_write_file_fn(file_path=path, content=content))
        assert result.success, result.error
    assert _any_baseline(work) == [], "射程之外的文件被基线了"


def test_retention_keeps_the_newest_even_when_its_content_is_old(tmp_path):
    """清理按**文件名**排，不按 `st_mtime` —— `copy2` 会把来源文件的时间戳一起带过来。

    真实形状是"作者从外部恢复了一份旧版"：那份内容的 mtime 停在很久以前，于是按 mtime
    排时**刚落的基线排在最旧**，被清理掉 —— 覆盖照样成功，历史静默没了。
    """
    storage = WorldBibleStorage(tmp_path)
    storage.wb_dir.mkdir(parents=True, exist_ok=True)   # 构造 storage 不再顺手建目录（只读方不许改作品形状）
    source = storage.wb_dir / "outline.json"
    names = []
    for i in range(11):
        source.write_text(_dump({"volumes": [{"id": "v1", "title": f"第{i}卷"}]}), "utf-8")
        names.append(storage.baseline_before_overwrite("outline", origin=ORIGIN_AGENT_WRITE))
    long_ago = 1_000_000_000
    os.utime(source, (long_ago, long_ago))
    newest = storage.baseline_before_overwrite("outline", origin=ORIGIN_USER_SAVE)

    kept = {f.name for f in (tmp_path / WB / ".history").glob("outline_*.json")}
    assert newest in kept, "刚落的基线被清掉了 —— 按 st_mtime 排就会这样"
    assert len(kept) == 10, kept
    assert kept == set(names[2:]) | {newest}, "留下的必须按**落下的先后**算，不是按内容的时间戳"


def test_pruning_never_touches_a_backup_this_defense_did_not_take(tmp_path):
    """旧格式的备份（名字里没有 origin 那一段）不占基线名额，也不许被这条防线删掉。

    这条来自**只读终验**而不是读码推演：真实作品的 `.history` 里躺着
    `characters_20260907_103226.json` 这种文件（2026-10-22 实测：一部作品 8 个 characters +
    2 个 foreshadowing，另一部 6 个 characters）。这道防线每次 AI 覆盖都会落一份，
    `keep=10` 的名额很快就会轮到那些旧文件 ⇒ **防线不许成为"删掉作者既有历史"的起因**，
    它防的正是不可逆损失。
    """
    storage = WorldBibleStorage(tmp_path)
    storage.history_dir.mkdir(parents=True, exist_ok=True)   # 作者既有历史：由"外部"落进来的，这道防线不参与
    legacy = storage.history_dir / "characters_20260907_103226.json"
    legacy.write_text('{"characters": []}', "utf-8")
    source = storage.wb_dir / "characters.json"
    for i in range(14):
        source.write_text(json.dumps({"characters": [{"id": f"c{i}"}]}), "utf-8")
        storage.baseline_before_overwrite("characters", origin=ORIGIN_AGENT_WRITE)

    assert legacy.is_file(), "这条防线删掉了它自己没造的历史"
    mine = [f.name for f in storage.history_dir.glob("characters_*_agent_write.json")]
    assert len(mine) == 10, mine


# ═══════════════════════ 中止：存不下就不许覆盖 ═══════════════════════


@pytest.fixture
def no_room(monkeypatch):
    """让"存基线"这一步失败（磁盘满 / 权限不足）—— 三条工具链共用这一个故障注入。"""
    import shutil as _shutil

    def boom(*a, **kw):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(_shutil, "copy2", boom)


def test_a_baseline_that_cannot_be_stored_aborts_the_overwrite(work, no_room):
    """**整条链上最要紧的一格**：没有退路的覆盖不许发生（旧实现把它吞成一句 warning）。

    断言三件事：工具回报失败、盘上还是作者那一版、而且没有留下"AI 改过大纲"的假事实。
    """
    target = _author_outline(work)
    events_dir = work / ".novelai" / "agent" / "events"
    events_dir.mkdir(parents=True, exist_ok=True)
    log = SessionEventLog(events_dir / "sess_abort.jsonl", "sess_abort")
    set_current_event_log(log)
    try:
        result = asyncio.run(
            _write_file_fn(file_path=f"{WB}/outline.json", content=_dump(AGENT_DOC))
        )
    finally:
        set_current_event_log(None)

    assert not result.success, "基线存不下却照样盖掉了"
    assert "未改动" in result.error and "作者资产" in result.error, result.error
    assert _titles(target.read_text("utf-8")) == ["作者攒了三年的卷"]
    assert [e for e in log.read_all() if e["type"] == EventType.NONCHAPTER_WRITE] == []


def test_edit_file_aborts_too(work, no_room):
    """三个写盘点是同一道防线，谁都不能"写成功而历史没了"。"""
    target = _author_outline(work)
    result = asyncio.run(
        _edit_file_fn(
            file_path=f"{WB}/outline.json",
            old_string="作者攒了三年的卷",
            new_string="没落成的卷",
        )
    )
    assert not result.success, result.error
    assert "未改动" in (result.error or ""), result.error
    assert _titles(target.read_text("utf-8")) == ["作者攒了三年的卷"]


def test_json_edit_aborts_too(work, no_room):
    """`json_edit` 那一支同样不能"写成功而历史没了"（它过去连基线都不问）。"""
    target = _author_outline(work)
    result = asyncio.run(
        _json_edit_fn(
            operation="set",
            file_path=f"{WB}/outline.json",
            json_path="$.volumes[0].title",
            value='"被盖掉的卷"',
        )
    )
    assert not result.success, result.error
    assert "未改动" in (result.error or ""), result.error
    assert _titles(target.read_text("utf-8")) == ["作者攒了三年的卷"]


# ═══════════════════════ E：事件里的坐标 ═══════════════════════


@contextlib.contextmanager
def _bound_log(root, session="sess_baseline"):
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


def test_the_event_points_at_a_real_file(work):
    """`nonchapter/write` 带的那一格必须是**盘上真读得回来**的基线名。

    存的是坐标不是内容：diff 由两份快照派生，谁要展示谁现算（与章节侧同一条规矩）。
    """
    _author_outline(work)
    with _bound_log(work) as log:
        asyncio.run(_write_file_fn(file_path=f"{WB}/outline.json", content=_dump(AGENT_DOC)))
        asyncio.run(_write_file_fn(file_path="追踪/上下文.md", content="进度：第 5 章\n"))

    events = _writes(log)
    assert len(events) == 2, events
    asset = next(e for e in events if e["data"]["path"].endswith("outline.json"))
    ledger = next(e for e in events if e["data"]["path"] == "追踪/上下文.md")

    name = asset["data"]["baseline"]
    assert name and (work / WB / ".history" / name).is_file(), (name, asset)
    assert _titles((work / WB / ".history" / name).read_text("utf-8")) == ["作者攒了三年的卷"]
    assert ledger["data"]["baseline"] == "", "射程之外的文件不该有基线坐标"


def test_the_baseline_defense_covers_exactly_the_instrumented_writers():
    """埋点与基线必须成对出现在同一批文件里。

    多一处埋点却没有基线 = 新开了一个能盖掉作者资产的写盘点，而它连"改前"都不留。
    把两件事绑在一起，不必等有人翻文档才记得配对（同 `test_author_decisions` 那条
    "埋点入口唯一性"是一个路子）。
    """
    def files_calling(marker, definition):
        found = set()
        for py in sorted(APP.rglob("*.py")):
            text = py.read_text(encoding="utf-8")
            if text.count(marker) - (1 if definition in text else 0) > 0:
                found.add(str(py.relative_to(APP)))
        return found

    instrumented = files_calling("note_nonchapter_write(", "def note_nonchapter_write(")
    baselined = files_calling(
        "_asset_baseline_before_overwrite(", "def _asset_baseline_before_overwrite("
    )
    assert instrumented == {"tools/atomic/file_tools.py", "tools/atomic/json_edit_tool.py"}
    assert baselined == instrumented, f"埋点与基线脱钩：{instrumented ^ baselined}"


# ═══════════════════════ C：陈旧副本 ═══════════════════════


def test_a_direct_write_by_the_agent_is_visible_on_next_read(work):
    """作者报告的前半段（"看不出新的是什么"）有一半出在这里：缓存不给重读的机会。

    AI 直接改掉 outline.json 之后，面板下一次读必须读到**新内容**，而不是实例里那份
    懒加载的旧对象 —— 否则作者看到的是旧大纲，还以为是 AI 根本没改。
    """
    from app.services.world_bible.models import Outline

    _author_outline(work)
    bible = WorldBibleManager.get_instance(work)
    assert isinstance(bible.outline, Outline)
    assert [v.title for v in bible.outline.volumes] == ["作者攒了三年的卷"]

    asyncio.run(_write_file_fn(file_path=f"{WB}/outline.json", content=_dump(AGENT_DOC)))
    assert [v.title for v in bible.outline.volumes] == ["AI 重设的一卷", "AI 重设的二卷"], \
        "缓存把 agent 的成果挡住了"


def test_saving_a_stale_copy_is_refused(work):
    """作者拿着改前那一份点保存 = 把 AI 刚重设的大纲整份盖回去。这一格必须止步。

    409 而不是照样写：改动没执行、也不是服务端的故障，客户端该做的是一次刷新。
    """
    from fastapi import HTTPException

    _author_outline(work)
    bible = WorldBibleManager.get_instance(work)
    stale = bible.outline                      # 面板拿到的那一份（作者版）
    asyncio.run(_write_file_fn(file_path=f"{WB}/outline.json", content=_dump(AGENT_DOC)))

    bible._outline = stale                     # 面板整体 PUT：把它手上那份塞回来再保存
    with pytest.raises(HTTPException) as caught:
        bible.save_module("outline")
    assert caught.value.status_code == 409
    assert "大纲" in str(caught.value.detail)

    assert _titles((work / WB / "outline.json").read_text("utf-8")) == [
        "AI 重设的一卷", "AI 重设的二卷"
    ], "说了 409 却没拦住"


def test_a_normal_save_is_never_flagged_as_stale(work):
    """误报会让机制被无视：读完就保存（盘上没人动过）绝不能 409。

    一次成功的保存必须把它刚写出去的那一版登记成来源 —— 否则紧接着的第二次保存
    会拿着旧指纹与自己刚写的新内容相比，自己跟自己冲突。
    """
    from app.services.world_bible.models import Volume

    _author_outline(work)
    bible = WorldBibleManager.get_instance(work)
    bible.outline.volumes.append(Volume(id="v9", title="作者新加的一卷"))
    bible.save_module("outline")               # 作者版 → 作者版 + 一卷
    bible.save_module("outline")               # 紧接第二次：不许自冲突
    titles = [v.title for v in WorldBibleManager.get_instance(work).outline.volumes]
    assert titles == ["作者攒了三年的卷", "作者新加的一卷"], titles
