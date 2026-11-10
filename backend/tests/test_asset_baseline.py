"""作者资产的写侧防线 —— AI 改掉大纲/设定之前，那一份"改前"必须活在盘上。

这一轮要根治的是作者报告的那件事：**让 AI 重设大纲和设定之后，看不出改了什么、
新的是什么，也退不回去**。读码实证（docs/launch-checklist.md 的 L0-8）给出的原因是
记账单位只有"章"：非章节文件既不进审阅闸门、也没有版本快照（`.history` 那一套
只有作者从面板保存时才会写，AI 的路径整个绕过它），投影还刻意把它当成沉默事件吞掉。
于是"AI 静默盖掉整份大纲"是全链路无解的事 —— 不是 UI 少一个按钮。

三道防线，各管一件事，不互相替代：

· **基线**（`services/world_bible/assets.py`）：三个写盘点在覆盖前把盘上那份存成
  有坐标的基线。**存不下就中止这次覆盖** —— 不可逆损失不许静默（上线三问第一条）。
  ⚠️ v1.27 之后这条防线对那五份结构化 JSON 只剩 `json_edit` 一个通用入口：
  `write_file` / `edit_file` 打到那里，会被"只许条目级改法"的闸门**拒在留底之前**
  （见 `test_the_gate_sits_in_front_of_the_baseline_lane`）。手稿 `.md` 那一层与
  `user_save` 照旧整份可写，所以这一族不是遗产 —— 它防的还是真会发生的那几次覆盖。
· **坐标**（`nonchapter/write` 事件的 `baseline` 字段）：这次改动落在哪一版之上，将来
  交付卡据此算 diff。事件里仍然只有原始事实，不存分类、不存 diff。
· **不盖回去**（`manager.py` 的指纹）：缓存里那份必须是盘上内容的投影 —— 读的时候对
  指纹（对不上先重读），保存的时候再对一次（对不上就 409）。
  这一格与基线管的是不同的事：基线让覆盖可复原，这一格让覆盖不发生。

钉六层：J 判据（射程只圈五个模块，不做模糊匹配、不顺手建目录）、
W 三条工具链真调盘（每条都从工具入口走一遍 —— 没有测试走过的链就等于没有那条链）、
E 事件坐标、C 陈旧副本、D 这次拒绝出得了端点（不被包装层换个码）、
F 可达性封条（这一族再长出来时当场红）。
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
    target_for,
)
from app.services.world_bible.manager import WorldBibleManager
from app.services.world_bible.storage import WorldBibleStorage
from app.tools.atomic.file_tools import _edit_file_fn, _write_file_fn
from app.tools.atomic.json_edit_tool import _json_edit_fn

APP = Path(__file__).resolve().parents[1] / "app"
WB = ".novelai/world_bible"

#: 作者原本那一版大纲（`Group` 只要 id + name 就能解析）
AUTHOR_DOC = {"groups": [{"id": "v1", "name": "作者攒了三年的卷"}]}
#: AI 重设的那一版 —— 故意与上一份长度不同，指纹（size + mtime_ns）必然变
#: ⚠️ 新长出来的那一卷带 `"adoption": "pending"`（2026-10-30 刀 2）：agent 经通用写盘口
#: **新建**的条目如果不自带待批标记，就当场变成"它自己读得到、看起来却像作者已定"的东西，
#: 那条防线会拒这次写入。这一族测的是**基线**（覆盖可复原），不是采纳态 ——
#: payload 合规之后它测的仍然是那件事；作者没打标之前，这一卷不进常驻段。
#: （2026-11-03 第 2 刀：卷那一格的身份字段从 `title` 换成 `name`，两份夹具跟着换名，
#: 判据量的那件事一个字没改。）
AGENT_DOC = {
    "groups": [
        {"id": "v1", "name": "AI 重设的一卷"},
        {"id": "v2", "name": "AI 重设的二卷", "adoption": "pending"},
    ]
}


def _dump(doc):
    return json.dumps(doc, ensure_ascii=False, indent=2)


def _titles(text):
    return [v["name"] for v in json.loads(text).get("groups", [])]


#: 那一层里的**手稿**（`.md`）：v1.27 之后 W 组与中止组都要用它 —— 那两组的通用写盘链
#: 只有打 `.md` 才还活着（五份 JSON 已被闸门拒在留底之前）。判据与副作用见 M 组那段说明。
MANUSCRIPT = f"{WB}/story_outline.md"
AUTHOR_MD = "# 长夜无疆 · 故事大纲 v1.0（可读版）\n\n第一版：六卷因果链。\n"
AGENT_MD = "# 长夜无疆 · 故事大纲 v2.0（可读版）\n\n第二版：AI 把它重写成五卷。\n"


def _manuscript(root, text=AUTHOR_MD):
    target = root / MANUSCRIPT
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, "utf-8")
    return target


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
    `.bak` 是备份，`outline_v2.json` 是作者在同一个目录里放的**另一份 json**（它不是那五个
    事实源之一，给它落基线等于替作者决定"这份也算资产"），`.history/` 里是副本本身，
    子目录里的不知道是什么，`creation/` 是另一个容器 —— 都不许当成结构化分区。

    ⚠️ 这一条管的是**模块名**那一档（五个 json）。手稿 `.md` 走的是落点那一档，
    认不认由 `test_every_manuscript_in_that_layer_is_protected` 明说，两档不许混着谈。
    """
    for relative in (
        "outline_notes.md",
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


def _agent_sets_outline_groups(root, groups):
    """AI 改掉 outline.json：v1.27 之后 `write_file` / `edit_file` 已被闸门拒在门外，
    下面 C/D/E 三组要的那次"盘上被人改了"只能由 `json_edit` 落下（它仍是非条目字段的通路）。
    """
    return asyncio.run(_json_edit_fn(
        operation="set", file_path=f"{WB}/outline.json",
        json_path="$.groups", value=json.dumps(groups, ensure_ascii=False),
    ))


def _baselines(root, origin):
    return sorted((root / WB / ".history").glob(f"*_{origin}.json"))


def _any_baseline(root):
    return sorted(root.glob("**/.history/*.json"))


def test_the_gate_sits_in_front_of_the_baseline_lane(work):
    """v1.27 的闸门在这条防线上的形状：**拒在留底之前**。

    这一格原先断的是"AI 整份盖掉大纲之前，作者那一版必须先变成能读回来的基线"，
    而它的前提（AI 还能整份盖）已被粒度那一刀取消 —— 照原样留着，它就变成一条
    "只有闸门坏了才会红"的死判据。改断闸门自己：两次拒绝都不许在 `.history` 里留下基线。
    那半格很实在 —— 一次没发生的覆盖留下一份"改前那一版"，改动卡就能替它编出一段 diff。
    """
    target = _author_outline(work)
    overwrite = asyncio.run(
        _write_file_fn(file_path=f"{WB}/outline.json", content=_dump(AGENT_DOC))
    )
    assert not overwrite.success, "整份覆盖没拦住"
    replace = asyncio.run(_edit_file_fn(
        file_path=f"{WB}/outline.json",
        old_string="作者攒了三年的卷", new_string="作者改了一处的卷",
    ))
    assert not replace.success, "把地基 JSON 当纯文本替换没拦住"

    assert _titles(target.read_text("utf-8")) == ["作者攒了三年的卷"], "拒了却改了盘"
    assert _baselines(work, ORIGIN_AGENT_WRITE) == [], "被拒的写入留下一份「改前那一版」"


def test_edit_file_on_a_manuscript_leaves_the_previous_version_behind(work):
    """`edit_file` 改掉那一层里的手稿时同样先落底 —— 这条链只有这一条测试走过。

    粒度那一刀刻意**不**收 `.md`：手稿没有条目级通路，而真实流量里 AI 重写可读大纲走的就是
    这条路（`tech_base_v3.md` 4 次、`story_outline.md` 1 次）。收掉它等于把作者逼进死角，
    见 `docs/creation-scenarios.md` §6.9 那条边界。
    """
    target = _manuscript(work)
    result = asyncio.run(_edit_file_fn(
        file_path=MANUSCRIPT, old_string="六卷因果链", new_string="五卷因果链",
    ))
    assert result.success, result.error
    assert "五卷因果链" in target.read_text("utf-8")

    made = _md_baselines(work, ORIGIN_AGENT_WRITE)
    assert len(made) == 1, made
    assert made[0].read_text("utf-8") == AUTHOR_MD


def test_json_edit_leaves_the_author_version_behind(work):
    """`json_edit` 是 AI 改大纲/设定最常用的手（它能整份重写 JSON），过去却连基线都不留。"""
    target = _author_outline(work)
    result = asyncio.run(
        _json_edit_fn(
            operation="set",
            file_path=f"{WB}/outline.json",
            json_path="$.groups",
            value=json.dumps(AGENT_DOC["groups"], ensure_ascii=False),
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
    """新建没有"改前"可言：硬造一份空基线只会让后来人以为有。

    落点换成手稿 —— v1.27 之后"AI 新建一份五个模块之一的 JSON"这条路本身也不存在了
    （闸门判在 `exists()` 之前，新建与覆盖收到的是同一句拒绝）。
    """
    result = asyncio.run(_write_file_fn(
        file_path=f"{WB}/tech_base_v9.md", content="# 科技底盘 v9（AI 新写的一版）\n"))
    assert result.success, result.error
    assert list((work / WB / ".history").glob("*")) == [], "新建资产却落了基线"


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
        source.write_text(_dump({"groups": [{"id": "v1", "name": f"第{i}卷"}]}), "utf-8")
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

    落点是手稿而不是 `outline.json`：五份 JSON 今天到不了这一步（闸门先拒，见 W 组），
    而"作者的原稿只有一次"这句话在 `.md` 那一层仍然归这条防线管。
    """
    target = _manuscript(work)
    events_dir = work / ".novelai" / "agent" / "events"
    events_dir.mkdir(parents=True, exist_ok=True)
    log = SessionEventLog(events_dir / "sess_abort.jsonl", "sess_abort")
    set_current_event_log(log)
    try:
        result = asyncio.run(_write_file_fn(file_path=MANUSCRIPT, content=AGENT_MD))
    finally:
        set_current_event_log(None)

    assert not result.success, "基线存不下却照样盖掉了"
    assert "未改动" in result.error and "作者资产" in result.error, result.error
    assert target.read_text("utf-8") == AUTHOR_MD
    assert [e for e in log.read_all() if e["type"] == EventType.NONCHAPTER_WRITE] == []


def test_edit_file_aborts_too(work, no_room):
    """几个写盘点是同一道防线，谁都不能"写成功而历史没了"。"""
    target = _manuscript(work)
    result = asyncio.run(_edit_file_fn(
        file_path=MANUSCRIPT, old_string="六卷因果链", new_string="没落成的五卷",
    ))
    assert not result.success, result.error
    assert "未改动" in (result.error or ""), result.error
    assert target.read_text("utf-8") == AUTHOR_MD


def test_json_edit_aborts_too(work, no_room):
    """`json_edit` 那一支同样不能"写成功而历史没了"（它过去连基线都不问）。"""
    target = _author_outline(work)
    result = asyncio.run(
        _json_edit_fn(
            operation="set",
            file_path=f"{WB}/outline.json",
            json_path="$.groups[0].name",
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
        assert _agent_sets_outline_groups(work, AGENT_DOC["groups"]).success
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

    ⚠️ 留底有**两条合法路子**，两条都算、但一条都不许少：
    · 通用写盘点自己调 `_asset_baseline_before_overwrite(...)`（`write_file` / `edit_file` / `json_edit`）；
    · 条目级入口把归属交给服务层 —— `save_module(..., origin=ORIGIN_AGENT_WRITE)`，
      基线由 `WorldBible.save_module` 按真 origin 落（刀 1 的 `edit_world_bible` 走这条）。
    第二条认的是**字面参数**，所以把 `origin=` 那一段删掉，这一处立刻从 `baselined` 里掉出去，
    这条就当場红 —— 它不会因为我"多认一条路子"而变成恒真。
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
    ) | files_calling("origin=ORIGIN_AGENT_WRITE", "def nothing_calls_it_like_this")
    assert instrumented == {
        "tools/atomic/bible_edit_tool.py",
        "tools/atomic/file_tools.py",
        "tools/atomic/json_edit_tool.py",
    }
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
    assert [v.name for v in bible.outline.groups] == ["作者攒了三年的卷"]

    assert _agent_sets_outline_groups(work, AGENT_DOC["groups"]).success
    assert [v.name for v in bible.outline.groups] == ["AI 重设的一卷", "AI 重设的二卷"], \
        "缓存把 agent 的成果挡住了"


def test_saving_a_stale_copy_is_refused(work):
    """作者拿着改前那一份点保存 = 把 AI 刚重设的大纲整份盖回去。这一格必须止步。

    409 而不是照样写：改动没执行、也不是服务端的故障，客户端该做的是一次刷新。
    """
    from fastapi import HTTPException

    _author_outline(work)
    bible = WorldBibleManager.get_instance(work)
    stale = bible.outline                      # 面板拿到的那一份（作者版）
    _agent_sets_outline_groups(work, AGENT_DOC["groups"])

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
    from app.services.world_bible.models import Group

    _author_outline(work)
    bible = WorldBibleManager.get_instance(work)
    bible.outline.groups.append(Group(id="v9", name="作者新加的一卷"))
    bible.save_module("outline")               # 作者版 → 作者版 + 一卷
    bible.save_module("outline")               # 紧接第二次：不许自冲突
    titles = [v.name for v in WorldBibleManager.get_instance(work).outline.groups]
    assert titles == ["作者攒了三年的卷", "作者新加的一卷"], titles


# ═══════════════════ D：拒绝出了防线之后，不许在端点层被换个码 ═══════════════════

AUTHOR_WB_DOC = {"power_systems": [{"id": "ps1", "name": "作者攒的体系", "type": "灵气"}]}
#: 故意多一条，盘上那一份的指纹（size + mtime_ns）必然变
#: ⚠️ 多出来那条带 `pending`（刀 2）：agent 经通用写盘口**新建**的条目必须自己声明"还没打标"，
#: 否则那次写入会被采纳态防线拒掉 —— 而这一条测的是"拒绝出不出得了端点（409）"，
#: 不是采纳态。payload 合规之后它测的仍然是原来那件事。
AGENT_WB_DOC = {"power_systems": [
    {"id": "ps1", "name": "作者攒的体系", "type": "灵气"},
    {"id": "ps2", "name": "AI 补的体系", "type": "星辰", "adoption": "pending"},
]}


def _author_worldbuilding(root):
    target = root / WB / "worldbuilding.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(_dump(AUTHOR_WB_DOC), "utf-8")
    return target


def test_the_refusal_reaches_the_author_as_409_through_the_endpoint(work):
    """刀 1 在函数层验过这次拒绝；这一条验的是**它出得了端点**（真链，一环不 mock）。

    次序是作者真实撞上的那一个：面板读过一次设定（实例登记了指纹）→ AI 直接改掉盘上那份
    → 作者点保存。`except Exception` 把它揉成 500 之后，客户端读到的是"服务器坏了"，
    于是按 5xx 的惯例重试（再撞一次）或以为已经存好 —— 而"先刷新"那句实话死在包装层里。
    """
    from fastapi import HTTPException

    from app.api.endpoints.worldbuilding import update_worldbuilding
    from app.services.world_bible.models import Worldbuilding

    _author_worldbuilding(work)
    wb = WorldBibleManager.get_instance(work)
    panel_copy = Worldbuilding(**wb.worldbuilding.dict())      # 面板手上那一份（作者版）
    landed = asyncio.run(_json_edit_fn(
        operation="set", file_path=f"{WB}/worldbuilding.json", json_path="$.power_systems",
        value=json.dumps(AGENT_WB_DOC["power_systems"], ensure_ascii=False),
    ))
    assert landed.success, landed.error

    with pytest.raises(HTTPException) as caught:
        asyncio.run(update_worldbuilding(
            project_path=str(work), worldbuilding_data=panel_copy.dict(),
            current_user=None, _=None,
        ))
    assert caught.value.status_code == 409, caught.value.status_code
    assert "设定" in str(caught.value.detail), caught.value.detail

    on_disk = json.loads((work / WB / "worldbuilding.json").read_text("utf-8"))
    assert [p["name"] for p in on_disk["power_systems"]] == ["作者攒的体系", "AI 补的体系"], \
        "端点说了拒绝却没拦住这次覆盖"


def _raise_out_of_date(label):
    """摆出防线**真抛的那一个**异常类（不是随便一个 409）来问包装层：它出去时还是 409 吗。"""
    from app.core.exceptions import AuthorAssetOutOfDate

    return AuthorAssetOutOfDate(label)


def test_the_three_late_wrappers_pass_the_refusal_through(work, monkeypatch):
    """三个补漏的端点（`create_power_system` / `create_location` / `adopt`）。

    这里不重验防线本身（那由上面两条与刀 1 那组钉），只验包装层那三行。
    为什么不能像上一条那样走真链：这两个 POST 先读一次分区（读的时候就把指纹刷成盘上最新），
    要 409 就得让改盘正好落在"读完与保存之间"那个交错里 —— 函数层造不出那个时机，
    而造时机要 mock 的恰恰是被验的那一格。所以把防线的那一句异常原样摆到端点面前。
    """
    from fastapi import HTTPException

    from app.api.endpoints import bible_candidates, worldbuilding
    from app.api.endpoints.bible_candidates import AdoptRequest
    from app.api.endpoints.worldbuilding import LocationCreateRequest, PowerSystemCreateRequest
    from app.services.world_bible.candidates import KINDS
    from app.services.world_bible.manager import WorldBible

    def boom(self, module):
        raise _raise_out_of_date(ASSET_LABELS.get(module, module))

    monkeypatch.setattr(WorldBible, "save_module", boom)
    monkeypatch.setattr(
        bible_candidates, "adopt_candidates",
        lambda path, kind, keys: (_ for _ in ()).throw(_raise_out_of_date("角色")),
    )

    cases = {
        "create_power_system": lambda: worldbuilding.create_power_system(
            project_path=str(work),
            power_system_data=PowerSystemCreateRequest(name="新体系", type="灵气", description=""),
            current_user=None, _=None,
        ),
        "create_location": lambda: worldbuilding.create_location(
            project_path=str(work),
            location_data=LocationCreateRequest(name="新城", type="city", description="", parent=None),
            current_user=None, _=None,
        ),
        "adopt": lambda: bible_candidates.adopt(
            request=AdoptRequest(kind=KINDS[0], keys=["characters:某人"]),
            current_user=None,
        ),
    }
    for name, run in cases.items():
        with pytest.raises(HTTPException) as caught:
            asyncio.run(run())
        assert caught.value.status_code == 409, f"{name} 把这次拒绝揉成了 {caught.value.status_code}"
        assert "刷新" in str(caught.value.detail), f"{name} 出去的那句不是防线那句实话"


def test_a_real_server_error_is_still_a_500_through_those_wrappers(work, monkeypatch):
    """另一件事不许被上面那条顺手废掉：真的故障仍然要报 500。

    两条判据各管一件事 —— 只放行 HTTPException、不放开其它，这正是那个分支的形状。
    """
    from fastapi import HTTPException

    from app.api.endpoints.worldbuilding import PowerSystemCreateRequest, create_power_system
    from app.services.world_bible.manager import WorldBible

    def boom(self, module):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(WorldBible, "save_module", boom)
    with pytest.raises(HTTPException) as caught:
        asyncio.run(create_power_system(
            project_path=str(work),
            power_system_data=PowerSystemCreateRequest(name="新体系", type="灵气", description=""),
            current_user=None, _=None,
        ))
    assert caught.value.status_code == 500, caught.value.status_code


# ═══════════════════ F：这一族再长出来时当场红 ═══════════════════


def _endpoints_that_can_reach_the_refusal():
    """调用图能走到 `save_module`（409 的唯一产地）的端点函数：{(文件, 函数名, 那个 try 的行号)}。

    判据是**可达性**，不是"哪些端点写了 broad except" —— 全 API 有 47 处 broad catch，
    把它们一律要求放行 HTTPException 就是误报（误报会让这条机制在第三次被无视）。
    图按名字近似（`Name.id` 与 `Attribute.attr` 都算），所以它可能**多算**而不会漏算：
    成员数被钉在下面那条测试里，数字一动就当场红，由人裁决。
    """
    import ast
    from collections import defaultdict, deque

    calls_of, node_of = {}, {}
    name_to_funcs = defaultdict(set)
    producers = set()
    for py in sorted(APP.rglob("*.py")):
        key_prefix = py.relative_to(APP).as_posix()
        for node in ast.walk(ast.parse(py.read_text(encoding="utf-8"))):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            key = (key_prefix, node.name)
            names = set()
            for call in ast.walk(node):
                if isinstance(call, ast.Call):
                    if isinstance(call.func, ast.Name):
                        names.add(call.func.id)
                    elif isinstance(call.func, ast.Attribute):
                        names.add(call.func.attr)
            calls_of[key], node_of[key] = names, node
            name_to_funcs[node.name].add(key)
            if "save_module" in names:
                producers.add(key)

    callers = defaultdict(set)
    for key, names in calls_of.items():
        for nm in names:
            for target in name_to_funcs.get(nm, ()):
                if target != key:
                    callers[target].add(key)

    reaching, queue = set(producers), deque(producers)
    while queue:
        cur = queue.popleft()
        for up in callers.get(cur, ()):
            if up not in reaching:
                reaching.add(up)
                queue.append(up)

    #: `save_module` 自己是产地、不在 `reaching` 里（那张集合装的是"调用者"），
    #: 但它是判据的种子 —— 少了它，端点里那一堆直接调用一条也认不出来（实测踩过）。
    #: 具体几处不由这句注释说话，由下面那条判据的数钉着（第 2 刀撤了六条子路由，
    #: 从 30 变 24；写在注释里的数字没有人核对，迟早是假的）。
    reach_names = {k[1] for k in reaching} | {"save_module"}
    out = []
    for key in sorted(reaching):
        if not key[0].startswith("api/endpoints/"):
            continue
        for node in ast.walk(node_of[key]):
            if not isinstance(node, ast.Try):
                continue
            inner = set()
            for stmt in node.body:
                for call in ast.walk(stmt):
                    if isinstance(call, ast.Call):
                        if isinstance(call.func, ast.Name):
                            inner.add(call.func.id)
                        elif isinstance(call.func, ast.Attribute):
                            inner.add(call.func.attr)
            if inner & reach_names:
                out.append((key[0], key[1], node.lineno, node))
    return out


def test_every_endpoint_that_can_hit_the_refusal_passes_it_through():
    """能撞上这次拒绝的端点，那个把调用包住的 try 必须**认得** HTTPException。

    这一条是机械的：新开一个写作者资产的端点而忘了放行，作者就会拿到一句 500，
    而后端一切正常、没有任何一条别的测试会红（本仓清点过的最贵的一种静默）。

    算"掩蔽"的前提是这个 try 里**真有一条接得住一切的分支** —— 只 `except ValueError`
    的那种 try 根本接不住 409，异常自然往上冒，要求它加放行就是误报（误报会让这条机制
    在第三次被无视）。
    """
    import ast

    def except_types(handler):
        t = handler.type
        if t is None:                       # bare `except:` —— 什么都接
            return {"__all__"}
        return ({n.id for n in ast.walk(t) if isinstance(n, ast.Name)}
                | {n.attr for n in ast.walk(t) if isinstance(n, ast.Attribute)})

    BROAD = {"__all__", "Exception", "BaseException"}

    def passes_through(handler):
        """这个 handler 是**原样透传**吗：接的是 HTTPException，且最后一条语句是裸 `raise`。

        只看"接的类型对不对"有个洞：`except HTTPException as e: raise HTTPException(500, str(e))`
        也写着 HTTPException，而它恰恰就是把这次拒绝换个码的那一种（变异 m02 打的就是它）。
        """
        if "HTTPException" not in except_types(handler):
            return False
        last = handler.body[-1]
        return isinstance(last, ast.Raise) and last.exc is None

    rows = _endpoints_that_can_reach_the_refusal()
    # ⚠️ 30 → 24（2026-11-03 第 2 刀）：撤掉的六条是 `outline.py` 那六条三层子路由
    # （`create_arc` / `update_arc` / `delete_arc` / `create_plot_point` /
    # `update_plot_point` / `delete_plot_point`），它们各带一个包着 `save_module` 的 try。
    # 数字变小**不是防线松了**：能整份盖写作者资产的路少六条，`PUT /api/outline` 那条仍在
    # （它就在上面那张表里，`('api/endpoints/outline.py', 'update_outline', …)`）。
    # 这张表的方向是"少一条也要红"，所以撤通路的人必须回来把账说明白 —— 不许顺手把数字改小。
    assert len(rows) == 24, (
        f"能走到 save_module 的端点 try 容器从 24 变成 {len(rows)} —— "
        f"有人新开或关掉了一条能整份盖写作者资产的路，这条判据要重新确认："
        f"{[(f, n, ln) for f, n, ln, _ in rows]}"
    )
    masked = [
        (f, name, ln) for f, name, ln, try_node in rows
        if any(except_types(h) & BROAD for h in try_node.handlers)
        and not any(passes_through(h) for h in try_node.handlers)
    ]
    assert masked == [], f"这些端点把 409 揉成了别的码：{masked}"


def test_the_refusal_has_exactly_one_producer_and_one_class():
    """上面那条判据的种子必须只有一个产地，否则它会在别处失灵。

    "能走到 `save_module`" 之所以够用，是因为**写作者资产只有这一个入口**。
    这个入口现在抛**两种** 409（陈旧副本 `AuthorAssetOutOfDate`、
    读不懂 `unreadable_refusal`，见 v5.7 的 `test_asset_unreadable.py`），
    可达性判据不受影响 —— 它认的是 `HTTPException` 这一层，两个类都从同一处冒出来。
    真要红的是"多一个入口"（比如有人新写一份整份覆盖设定的方法），
    或"同一个类从别处冒出来"（那时放行点就不止一处了）。
    """
    import ast

    CLASSES = {"AuthorAssetOutOfDate", "unreadable_refusal"}
    defs, raises = set(), set()
    for py in sorted(APP.rglob("*.py")):
        for node in ast.walk(ast.parse(py.read_text(encoding="utf-8"))):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == "save_module":
                defs.add(py.relative_to(APP).as_posix())
            if isinstance(node, ast.Raise) and any(
                isinstance(t, ast.Name) and t.id in CLASSES for t in ast.walk(node)
            ):
                raises.add(py.relative_to(APP).as_posix())
    assert defs == {"services/world_bible/manager.py"}, defs
    assert raises == {"services/world_bible/manager.py"}, raises


# ═══════════════════════ M：手稿（那一层的 .md）进射程 ═══════════════════════
#
# 作者定形（2026-10-29）：「那两份 md 今天被工具整份覆盖时一份底都不留」→ 纳入作者资产射程。
# 落这一刀之前我实测过它确实成立：`asset_module_for(<书>/story_outline.md) is None`，
# 于是三个写盘点都当它是普通文件。而 D2 刚把这两份路径**念给模型**（模型现在知道它们存在、
# 也会去读去改），风险面比 D2 之前更大 —— 这条不是在补旧账，是在补自己新挖的坑。
#
# ⚠️ 这一扩带来一个必须摊开的副作用：**那一层里所有 .md 都进射程**，包括作者随手放的笔记
# （`outline_notes.md` 这种）。为什么不白名单化：白名单要逐份回答"这份算不算一份设定"，
# 那是归属判断（第二把尺子），不在"射程"这一条的射程里。宁可多留一份底，不可漏留一份手稿 ——
# 多留的代价是 `.history` 多几个文件、卡上多一行；漏留的代价是作者的原稿只有一次。

# 夹具常量 MANUSCRIPT / AUTHOR_MD / AGENT_MD 在文件头（v1.27 起 W 组也要用）。


def _md_baselines(root, origin):
    return sorted((root / WB / ".history").glob(f"*_{origin}.md"))


def test_overwriting_a_manuscript_leaves_the_previous_version_behind(work):
    """AI 整份盖掉一份手稿之前，改前那一版必须先变成一个能读回来的基线。"""
    target = work / MANUSCRIPT
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(AUTHOR_MD, "utf-8")

    result = asyncio.run(_write_file_fn(file_path=MANUSCRIPT, content=AGENT_MD))
    assert result.success, result.error
    assert target.read_text("utf-8") == AGENT_MD, "这次覆盖根本没发生，下面两句就都是空话"

    made = _md_baselines(work, ORIGIN_AGENT_WRITE)
    assert len(made) == 1, made
    assert made[0].read_text("utf-8") == AUTHOR_MD
    # 基线得带**真后缀**：落成 `.json` 的话，"这一份是什么"只能靠猜，而下面的读回口按后缀找它
    assert made[0].suffix == ".md", made[0].name


def test_the_manuscript_baseline_can_be_read_back(work):
    """留了底还得**认得回来** —— 这条不是上一条的补充，是它的存在理由。

    只放开写侧判据而读回口不认，会得到一种比"根本没底"更难查的状态：`.history` 里躺着
    一份谁都不认领的备份，而改动卡与模型侧同时回答"这个名字不在射程里"。
    这正是我在方案里点名的那个坑（"留了底，但那份底没人认"）。
    """
    target = work / MANUSCRIPT
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(AUTHOR_MD, "utf-8")
    asyncio.run(_write_file_fn(file_path=MANUSCRIPT, content=AGENT_MD))

    result = WorldBibleStorage(work).baseline_diff("story_outline.md")
    assert result.get("reason") != "unknown_module", f"写侧认它、读回口不认它：{result}"
    assert "diff" in result, result
    assert "六卷因果链" in result["diff"] and "重写成五卷" in result["diff"], result["diff"]


def test_a_manuscript_and_a_json_never_share_a_baseline_name(work):
    """同 stem 不同后缀的两个落点必须互不冒领 —— 否则两份基线会说谎。

    想当然的做法是只认 stem（`outline`）。真撞上 `outline.json` 与 `outline.md` 同时存在时，
    `startswith("outline_")` 让两边的清理与读回互相认领：删手稿的旧版会数着 json 的名额，
    而"这份底对应哪一版原稿"从文件名上就分不出来 —— 那张卡说的每一行都不可信了。
    """
    (work / WB).mkdir(parents=True, exist_ok=True)
    (work / f"{WB}/outline.json").write_text(_dump(AUTHOR_DOC), "utf-8")
    (work / MANUSCRIPT).write_text(AUTHOR_MD, "utf-8")

    _agent_sets_outline_groups(work, AGENT_DOC["groups"])
    asyncio.run(_write_file_fn(file_path=MANUSCRIPT, content=AGENT_MD))

    json_ones = _baselines(work, ORIGIN_AGENT_WRITE)
    md_ones = _md_baselines(work, ORIGIN_AGENT_WRITE)
    assert [p.name for p in json_ones] == [p.name for p in json_ones if p.name.startswith("outline_")]
    assert [p.name for p in md_ones] == [p.name for p in md_ones if p.name.startswith("story_outline_")]
    assert len(json_ones) == 1 and len(md_ones) == 1, (json_ones, md_ones)
    # 各自的来源文件对得上：读错一份就等于替作者把另一份当成改前版本
    assert json.loads(json_ones[0].read_text("utf-8"))["groups"][0]["name"] == "作者攒了三年的卷"
    assert md_ones[0].read_text("utf-8") == AUTHOR_MD


def test_pruning_a_json_never_eats_the_manuscript_with_the_same_stem(work):
    """同 stem 的两个落点**不共用清理名额** —— 上一条只钉了命名，这一条钉那个名额本身。

    为什么上一条不够：M 组那条只检查"两份基线各自叫什么名、内容对不对"，
    而名额这件事长在 `_cleanup_old_versions` 的认领逻辑里。
    我按两种"只认 stem"的写法实测过（变异验真，不是推演）：
    · 弱版（glob 去掉后缀 + `_ours` 去掉 `endswith(suffix)`，但 `middle` 仍按 `[-len(suffix):]` 切）
      ⇒ **全部判据一条不红**（53 passed）。切片那一步替 md 挡了一下，认领恰好还是失败的。
    · 完整版（再把 `middle` 改成不按后缀切，即真正"名字里认不出后缀"的那一种写法）
      ⇒ 只有本条红，报"手稿的基线被一次 json 的覆盖清理掉了"。
    后果正是这条防线存在的理由本身：作者的手稿历史被一次 json 的覆盖悄悄删掉。
    所以这里给 `_ours` 那句 docstring 补上它自己缺的那把尺子。
    """
    (work / WB).mkdir(parents=True, exist_ok=True)
    (work / f"{WB}/outline.json").write_text(_dump(AUTHOR_DOC), "utf-8")
    history = work / WB / ".history"
    history.mkdir(parents=True, exist_ok=True)

    #: 两份**比下面所有 json 基线都旧**的手稿基线（文件名按 `{stem}_{stamp}_{origin}{suffix}`
    #: 排，2020 年的 stamp 一定排在名额尾部 ⇒ "只认 stem"的实现会先吃掉它们）
    manuscripts = []
    for stamp in ("20200101_000000_000001", "20200101_000000_000002"):
        f = history / f"outline_{stamp}_{ORIGIN_AGENT_WRITE}.md"
        f.write_text(f"作者的手稿历史 {stamp}\n", "utf-8")
        manuscripts.append(f)

    storage = WorldBibleStorage(work)
    for _ in range(12):                                # 超过 keep=10 才会触发清理
        storage.baseline_before_overwrite("outline", origin=ORIGIN_AGENT_WRITE)

    for f in manuscripts:
        assert f.is_file(), f"手稿的基线被一次 json 的覆盖清理掉了：{f.name}"
    kept_json = sorted(p.name for p in history.glob("outline_*.json"))
    assert len(kept_json) == 10, kept_json


def test_every_manuscript_in_that_layer_is_protected(tmp_path):
    """射程明说不挑手稿：那一层里的 `.md` **一律**受保护，包括看着像笔记的那份。

    这一条是把我上一轮那句"给它落基线等于替作者做决定"反过来讲清楚：
    挑哪份算手稿 = 归属判断（要先回答"什么算一份设定"），不在射程这一条的射程里。
    宁可多留底。⚠️ 副作用同时钉在这里，别让它以后被读成"顺手加的"。
    """
    for name in ("story_outline.md", "tech_base_v3.md", "outline_notes.md"):
        assert target_for(tmp_path, tmp_path / WB / name) == name, name
    # 而它**不**因此获得一个模块名或中文名 —— 那是归属那一档，见 test_asset_changes 的投影判据
    for name in ("story_outline.md", "outline_notes.md"):
        assert asset_module_for(tmp_path, tmp_path / WB / name) is None, name
