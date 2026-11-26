"""读不懂的作者资产分区不许落盘 —— 刀 2 收尾之后紧接着长出来的那道防线（v5.7）。

触发它的是一次实测（2026-10-22，作者真实作品 `372bf698` 的 `outline.json`）：
盘上 17997 字节、6 个 volumes，是 AI 按**自己发明的一套结构**写的（顶层 `logline/theme/
reveal_ladder…`，卷条目用 `no/name/what_happens/end_bet`，`version: "4.0"`）。
`Outline(**raw)` 抛 12 个 ValidationError，而旧实现是 `except Exception: return Outline()`。
于是：

· 大纲面板显示「点击新建篇章开始规划你的故事结构」—— 作者以为那 6 卷没了；
· 他在这个空态上点一次保存，`save_module` 就拿着那个空对象把 6 卷**整份覆盖掉**，
  而界面报「保存成功」。陈旧副本那道 409 拦不住：盘上确实没人动过，是**我们自己没读进来**。
  这正是 `save_module` 自己在 docstring 里承认的盲区（「从没读过该分区就没有可比来源」）。

钉四层，各管一件事（两条 409 不许抢同一件事）：
· **S** 读盘的下落：不存在 / 读不懂 / 读成功，三格分开，「我们还没见过这种错」不许冒充前两格；
· **R** 读侧的故意降级：演成空态、**不登记指纹**，文件被修好之后自己恢复；
· **W** 写侧的防线：覆盖之前问**盘**（与实例读没读过无关，重启也拦得住），拒了就是一个字节不动；
· **C** 那句话出得了最后一公里（真 HTTP 通道 + 与「刷新重做」那一族互不冒充）。
"""

import asyncio
import json
from pathlib import Path

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.core.exceptions import (
    AuthorAssetUnreadable,
    setup_exception_handlers,
)
from app.services.world_bible.assets import ASSET_MODULES
from app.services.world_bible.manager import WorldBibleManager
from app.services.world_bible.models import Group, Outline
from app.services.world_bible.storage import WorldBibleStorage

APP = Path(__file__).resolve().parents[1] / "app"
WB = ".novelai/world_bible"

#: 实测形状（那部真作品的 outline.json 缩到 6 条分组）。**这份数据一个字节也不许被写侧改动**，
#: 它是证物：AI 按自己发明的一套结构写的盘，谁也没认领。
#:
#: ⚠️ 2026-11-04 第 3 刀换本体（v3）之后，这里"对不上"的格子仍是每一行一处：新本体的分组
#: 要求 `id` + `name`，这份自创形状本来就叫 `name`，缺的只有 `id` ⇒ 6 处而不是旧三层树那会的 12 处。
#: 数量由 `MISSING_PER_ROW` 显形，不许它哪天又变成一句谁也没核对的"12"。
MISSING_PER_ROW = 1
AGENT_INVENTED_OUTLINE = {
    "version": "4.0",
    "title": "（AI 重设的一版）",
    "logline": "少年在宇宙中向上",
    "theme": "成长",
    "protagonist_arc": {"he_wants": "活下去", "he_believes": "努力就有回报", "he_loses": "家乡"},
    "groups": [
        {"no": i, "name": f"第{i}卷", "what_happens": "事件", "end_bet": "赌注",
         "cost": "代价", "opponent": "对手", "chapters": [1, 2, 3]}
        for i in range(1, 7)
    ],
}
#: 能读出来的最小大纲（用来验「好的书绝不能被误报」）
HEALTHY_OUTLINE = {"groups": [{"id": "v1", "name": "作者攒了三年的卷"}]}


def _dump(doc):
    return json.dumps(doc, ensure_ascii=False, indent=2)


@pytest.fixture
def work(tmp_path):
    root = tmp_path / "book"
    (root / WB).mkdir(parents=True)
    WorldBibleManager.clear_cache()
    yield root
    WorldBibleManager.clear_cache()


def _write_outline(root, doc):
    target = root / WB / "outline.json"
    target.write_text(_dump(doc), "utf-8")
    return target


def _over_the_wire(exc):
    """把这次拒绝送回**产品那一套**处理器，量作者真正收到的那一份。"""
    probe = FastAPI()
    setup_exception_handlers(probe)

    @probe.get("/probe")
    def _raise():
        raise exc

    return TestClient(probe).get("/probe").json()


# ═══════════════════════ S：读盘的下落 ═══════════════════════


def test_a_missing_partition_is_genuinely_empty(tmp_path):
    """文件不存在 = 真的没有，这是合法状态，不是「读不懂」。

    误报会让机制被无视：新书第一次进设定面板就弹一句「我读不懂」，
    作者以后看见真的读不懂也会当成又一个 bug。
    """
    storage = WorldBibleStorage(tmp_path / "nothing")
    assert storage.load_outline().groups == []
    assert storage.read_error("outline") is None
    assert not (tmp_path / ".novelai").exists(), "问一句读不读得出来，不许把目录建出来"


@pytest.mark.parametrize("broken,expect", [
    ("{ 这不是合法的 JSON", "不是合法的 JSON"),
    (_dump(["一个", "数组"]), "顶层应该是一个对象"),
])
def test_a_broken_file_names_the_fact_and_where_it_lives(work, broken, expect):
    """读不懂要说清三件事：哪个分区、为什么、文件在哪儿（作者这一刻最需要第三件）。"""
    target = work / WB / "outline.json"
    target.write_text(broken, "utf-8")
    storage = WorldBibleStorage(work)

    with pytest.raises(AuthorAssetUnreadable) as caught:
        storage.load_outline()
    fact = caught.value
    assert fact.module == "outline"
    assert expect in fact.reason, fact.reason
    assert fact.path == str(target), "路径报错了地方，作者就找不到那个文件"
    assert storage.read_error("outline").reason == fact.reason, \
        "同一个事实有两个答案，等于没有答案"


def test_a_structure_mismatch_counts_instead_of_calling_the_file_empty(work):
    """`Outline(**raw)` 抛 ValidationError：那 6 卷还在盘上，只是字段对不上。

    数量要说出来 —— 「6 处对不上」与「对不上」给作者的确定程度不一样，
    而前者才是他能动手修的那种信息。

    ⚠️ 这个数字**不许写死**：它由"证物有几卷 × 每卷缺几格"算出，两样都在夹具旁边说明。
    原来这里是硬写的 12（旧三层模型每卷缺 `id` + `title`），第 2 刀换本体之后真实读数是 6
    —— 写死的数字只会让人以为防线松了，而它其实是模型换了必填格。
    """
    _write_outline(work, AGENT_INVENTED_OUTLINE)
    expected = len(AGENT_INVENTED_OUTLINE["groups"]) * MISSING_PER_ROW
    with pytest.raises(AuthorAssetUnreadable) as caught:
        WorldBibleStorage(work).load_outline()
    assert "结构对不上" in caught.value.reason
    assert f"（{expected} 处" in caught.value.reason, \
        f"该报 {expected} 处：{caught.value.reason}"


def test_an_unexpected_error_is_not_reported_as_unreadable(work, monkeypatch):
    """「我们还没见过这种错」不许冒充「这一份读不懂」：前者要冒出去，后者有专门的句子。

    把未知异常收进 `AuthorAssetUnreadable` 会让一次真故障长得像作者的文件坏了 ——
    那是把 bug 洗成数据问题，比不接更难查。
    """
    _write_outline(work, HEALTHY_OUTLINE)
    real_loads = json.loads

    def boom(text):
        if "groups" in text:
            raise RuntimeError("没见过这种错")
        return real_loads(text)

    monkeypatch.setattr(json, "loads", boom)
    with pytest.raises(RuntimeError):
        WorldBibleStorage(work).load_outline()
    with pytest.raises(RuntimeError):
        WorldBibleStorage(work).read_error("outline")


def test_the_model_table_serves_both_sides_of_the_defense():
    """读盘、「覆盖前问一句」与「造一份空的」必须共用同一张 分区→模型 表。

    两张表迟早有一处认得 `outline.json` 而另一处不认得（`assets.py::_RELATIVE_WB` 那条老病），
    那种漏法的表现是：防线看着 A 分区，读盘读的是 B 分区，而谁也不报错。
    """
    assert set(WorldBibleStorage._PARTITION_MODELS) == set(ASSET_MODULES) | {"meta"}


# ═══════════════════════ R：读侧的故意降级 ═══════════════════════


def test_the_degradation_stops_inside_the_manager(work):
    """读不懂时 `manager` 内部仍交空模型（**故意**），但这条演空**不许漏到端点以外**。

    ⚠️ 2026-11-03 改判：这一条原来叫 `test_the_panel_sees_empty_without_crashing`，
    并直接断 `served.data["volumes"] == []` —— 那等于把"我们没读进来"钉成了界面的合同。
    作者那部 6 卷 9136 字的书就是这么被演成空态的（面板据此还劝他"点新建篇章开始规划"，
    他真点了就是一次整份覆盖）。现在端点交的是读侧投影，见
    `tests/test_outline_view.py::test_the_endpoint_stops_serving_the_degraded_empty_model`
    —— 那一条与这一条是一对：**manager 的降级要留着**（写侧那道 409 靠它"没登记来源"），
    **漏到作者眼前是不行的**。两边同时成立才既不误伤防线、又不骗人。
    """
    from app.api.endpoints.outline import get_outline

    _write_outline(work, AGENT_INVENTED_OUTLINE)
    body = WorldBibleManager.get_instance(work)
    assert body.outline.groups == []
    assert "outline" not in body._loaded_from, "空态不是盘上内容的投影，不许登记来源"

    served = asyncio.run(get_outline(project_path=str(work), current_user=None, _=None))
    assert served.success, "读端点不许把这一次降级抛给作者"
    # ⚠️ 2026-11-03 第 2 刀改判：原来这里断的是 `"volumes" not in served.data`（投影不交模型
    # 那个键）。新本体的**内容面**本来就叫 `events` / `volumes`，那句话失去对象。
    # 它要钉的东西没变，只是换了问法：端点不许把"我们没读进来"说成"这本书没有大纲"。
    face = served.data
    assert face["exists"] and not face["parsable"], (face["exists"], face["parsable"])
    assert face["missing_cells"], "读不懂却不指名是哪一条缺哪一格 ⇒ 作者无从动手修"
    assert face["unknown_keys"], "证物那些模型外的键（logline/theme/…）被静默吞了"


def test_a_fixed_file_is_read_again_without_a_restart(work):
    """不登记指纹的副作用是自愈：文件被修好之后，下一次读就拿到真内容。

    顺带钉住误报的另一半：好的那一份读进来必须登记来源，
    否则紧接着的保存会被当成「没读过的整份 PUT」而绕过陈旧检查。
    """
    _write_outline(work, AGENT_INVENTED_OUTLINE)
    body = WorldBibleManager.get_instance(work)
    assert body.outline.groups == []

    _write_outline(work, HEALTHY_OUTLINE)
    assert [v.name for v in body.outline.groups] == ["作者攒了三年的卷"], "没自愈"
    assert "outline" in body._loaded_from


# ═══════════════════════ W：覆盖之前问盘 ═══════════════════════


def test_saving_over_an_unreadable_partition_is_refused(work):
    """证物级的一条：拦住之后盘上那一份的形状**一个字节都不许多、都不许改**。

    「可复原」永远不该是一次本来能避免的覆盖的理由，所以这里要的是不写，
    而不是写了再靠基线兜。顺带钉住：被拒的这次保存连 `.history` 也不该建 ——
    谁落盘谁建目录是刀 2 定的立场，没落盘就没资格建。
    """
    target = _write_outline(work, AGENT_INVENTED_OUTLINE)
    before = target.read_bytes()
    body = WorldBibleManager.get_instance(work)
    assert body.outline.groups == []          # 作者看到的那个空态

    body._outline = body.outline               # 面板整体 PUT 的正是这份空投影
    with pytest.raises(HTTPException) as caught:
        body.save_module("outline")

    assert caught.value.status_code == 409
    assert caught.value.detail["reason"] == "asset_unreadable"
    assert "大纲" in caught.value.detail["message"]
    assert target.read_bytes() == before, "说了拒绝却没拦住"
    assert not (work / WB / ".history").exists(), "被拒的这次保存在落盘之前就止步了"


def test_the_guard_asks_the_disk_not_the_instance(work):
    """后端重启（实例换掉、从没读过）也拦得住 —— 这是它与指纹防线的全部分工。

    指纹那条问的是「我们手里这版是从哪一版读来的」，重启后没有可比对象就放行；
    这一条问的是「盘上那份现在还读得出来吗」，与实例的记忆无关。
    """
    from app.api.endpoints.outline import update_outline

    target = _write_outline(work, AGENT_INVENTED_OUTLINE)
    before = target.read_bytes()
    WorldBibleManager.clear_cache()

    fresh = WorldBibleManager.get_instance(work)
    assert not fresh._loaded_from, "这条链要的就是「从没读过」那个形状"
    with pytest.raises(HTTPException) as caught:
        # 真链：面板拿着一次空读的结果整份 PUT（`_outline` 由端点直接赋值）
        asyncio.run(update_outline(
            project_path=str(work), outline_data=Outline().dict(),
            current_user=None, _=None,
        ))
    assert caught.value.status_code == 409, "重启之后这次覆盖过得去了"
    assert target.read_bytes() == before


def test_the_refusal_comes_before_the_refresh_advice(work):
    """实例读过一次好的、之后盘被写坏：这时该说「别存，先修文件」，不该说「刷新后重做」。

    两条判据同时成立的那一格按指纹走，会把作者支去做错的事 ——
    刷新拿到的正是那份读不懂的东西（空态），「在最新内容上重做」就是让他把空态存回去。
    """
    _write_outline(work, HEALTHY_OUTLINE)
    body = WorldBibleManager.get_instance(work)
    stale = body.outline
    _write_outline(work, AGENT_INVENTED_OUTLINE)     # AI 把盘上那份写坏了

    body._outline = stale
    with pytest.raises(HTTPException) as caught:
        body.save_module("outline")
    assert caught.value.detail["reason"] == "asset_unreadable"
    assert "刷新" not in caught.value.detail["message"], caught.value.detail["message"]


def test_a_healthy_book_is_never_refused(work):
    """误报的代价：如果正常保存也弹这句，作者下一次就真的不会读它了。

    钉三个具体形状：新书**第一次**落盘（盘上什么都没有）、读完就存（盘上没人动过）、
    以及紧接着的第二次保存。第一个是最疼的一格 —— 它拒掉的不是别的，
    是「作者写下这份作品的第一个设定」，而「文件不存在」恰恰是它最合法的状态。
    """
    body = WorldBibleManager.get_instance(work)
    body.outline.groups.append(Group(id="v1", name="新书的第一卷"))
    body.save_module("outline")
    assert json.loads((work / WB / "outline.json").read_text("utf-8"))["groups"][0]["name"] \
        == "新书的第一卷", "第一次落盘被自己的防线拒了"

    body.outline.groups.append(Group(id="v9", name="作者新加的一卷"))
    body.save_module("outline")
    body.save_module("outline")
    assert [v.name for v in body.outline.groups] == ["新书的第一卷", "作者新加的一卷"]


def test_unknown_keys_are_not_this_judgements_business(work):
    """模型里没有的键（实测那部书的 `worldbuilding.concepts` 带 `properties`/`synced_from_l1`）
    读得出来 → **不归这条判据管**。「无损投影」是另一格（launch-checklist 的④），
    两个判据不许抢同一件事：把「会丢未知键」也算成「读不懂」，
    那部书从现在起任何一次保存都会被拒，而它其实是能读的。
    """
    (work / WB / "worldbuilding.json").write_text(_dump({"concepts": [
        {"id": "c1", "name": "灵气", "category": "能量", "description": "",
         "properties": {"kind": "模型外的键"}, "synced_from_l1": True},
    ]}), "utf-8")
    storage = WorldBibleStorage(work)
    assert storage.read_error("worldbuilding") is None
    assert storage.load_worldbuilding().concepts[0].name == "灵气"


# ═══════════════════════ C：那句话出得了最后一公里 ═══════════════════════


def test_the_refusal_reaches_the_author_as_one_human_sentence(work):
    """真链：端点 → 产品那套处理器 → 客户端收到的 `{success, code, message, data}`。

    这是 v5.6 那条通道判据在这一族上的落地：`reason`（代码名）进 `data` 供客户端分支，
    **永不上屏**；`message` 必须同时说清「文件还在」和「再按保存没用」——
    少一句作者就没有可执行的下一步。
    """
    from app.api.endpoints.outline import update_outline

    _write_outline(work, AGENT_INVENTED_OUTLINE)
    with pytest.raises(HTTPException) as caught:
        asyncio.run(update_outline(
            project_path=str(work), outline_data={"groups": []},
            current_user=None, _=None,
        ))
    refusal = caught.value
    assert isinstance(refusal.detail, dict), "字典 detail 才有客户端能用的那一半"

    body = _over_the_wire(refusal)
    assert body["code"] == 409
    assert body["message"] == refusal.detail["message"], "通道把那句人话换了"
    assert body["data"] == {"reason": "asset_unreadable", "module": "outline"}, body["data"]
    assert "asset_unreadable" not in body["message"], "代码名不该上屏"
    for phrase in ("一个字没动", "这次保存没有执行", "反复按保存"):
        assert phrase in body["message"], f"少了那句：{phrase}"


def test_this_refusal_and_the_stale_one_are_two_different_sentences(work):
    """两道防线、两句实话：经通道之后仍然不许并成一句。

    它们的下一步动作相反 —— 一档「先修文件，别再按保存」，一档「刷新后在最新内容上重做」。
    并成一句等于把作者支去做错的事（与章侧 `_backup_refusal` 两档同一个判据）。
    """
    from app.core.exceptions import AuthorAssetOutOfDate, unreadable_refusal

    _write_outline(work, AGENT_INVENTED_OUTLINE)
    fact = WorldBibleStorage(work).read_error("outline")
    unreadable = _over_the_wire(unreadable_refusal("大纲", fact))
    stale = _over_the_wire(AuthorAssetOutOfDate("大纲"))

    assert unreadable["message"] != stale["message"], (unreadable, stale)
    assert "刷新" in stale["message"] and "刷新" not in unreadable["message"]
    assert "反复按保存" in unreadable["message"] and "反复按保存" not in stale["message"]
    assert unreadable["data"]["reason"] == "asset_unreadable"
    assert stale["data"] is None, "那句是纯字符串，不该凭空造出一个代码名"


def test_the_fact_and_the_sentence_have_one_producer_each():
    """可达性判据的种子：事实只有一个产地，那句话也只有一个产地。

    与 `test_asset_baseline.py::test_the_refusal_has_exactly_one_producer_and_one_class`
    同一条立场 —— 多一个产地（比如某个端点自己拼一句「读不懂」），
    「能走到 `save_module` 的端点必须放行 HTTPException」那条封条就在别处失灵。
    """
    import ast

    fact_sites, sentence_sites = set(), set()
    for py in sorted(APP.rglob("*.py")):
        rel = py.relative_to(APP).as_posix()
        for node in ast.walk(ast.parse(py.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Raise):
                continue
            names = {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}
            if "AuthorAssetUnreadable" in names:
                fact_sites.add(rel)
            if "unreadable_refusal" in names:
                sentence_sites.add(rel)
    assert fact_sites == {"services/world_bible/storage.py"}, fact_sites
    # 那句话的**产地**仍只有一处（工厂 `unreadable_refusal`）。`apply_outline_template`
    # 是第二个**调用点**：拿模板盖掉一份我们没读懂的大纲 = 替作者清空它，所以它也在
    # 读到大纲文件读不懂时拒绝，但走的是同一个工厂，不另拼一句
    # （见 `test_asset_baseline.py::test_the_refusal_has_exactly_one_producer_and_one_class`）。
    assert sentence_sites == {
        "services/world_bible/manager.py",
        "api/endpoints/outline.py",
    }, sentence_sites


# ═══════════════════════ P：无损投影（launch-checklist ④ 那一格） ═══════════════════════
#
# 这一格 2026-10-22 就登记了，当年押后的理由是（`launch-checklist.md:266-268` 原文）：
# 「它要的是"模型容得下"或"迁移作者数据"，而这两条都要求先回答**数据形状分歧**
# （AI 发明的 no/name/what_happens vs 模型的三层 volumes/arcs/plot_points）
# ⇒ 归刀 3 的大纲面板那一格一起做，不在这里顺手做。」
#
# 2026-10-29 实测推翻了那个耦合：`extra='allow'` 与形状分歧**正交**。
# 它让模型不认识的键原样进出，而**必填缺失该抛还是抛** —— 下面的
# `test_allow_does_not_rescue_a_missing_required_field` 钉住这一半，
# 凭的就是那件证物（真书 6 卷缺 id/title，加 allow 之后依旧 12 处读不懂）。
#
# ⚠️ 落这一组判据之前，我先被自己的工具骗过一次：拿 `python /tmp/probe.py` 跑探针，
# `sys.path[0]` 是**脚本目录**而不是 cwd，于是它 import 到的是真仓库那份 pristine 模型，
# 两次"对照"量的其实是同一份代码，报出来的差异是假的。判据必须跑在被测对象上才算尺子
# （契约 37 那句「读不到被测对象的尺子比没有尺子更糟」，第四次兑现，这次是加载路径这一层）。

#: 逐键抄自真书《吞噬星空》`worldbuilding.concepts[0]`（2026-10-29 只读探测）。
#: ⚠️ 那两个模型外的键**不是垃圾**：`properties.importance = 10` 是作者给这条设定定的重要性，
#: 而模型自己的 `importance` 默认 5。`extra='ignore'` 的现行为（实测）是：删掉装真值的那个键，
#: 再写进一个 5 —— 于是"作者说 10、系统报 5"连一点痕迹都不留。契约 30 那一族的现成标本。
PARASITE_CONCEPT = {
    "id": "91cb86",
    "name": "五心向天修炼法",
    "category": "能力系统",
    "description": "地球上唯一一种修炼基因原能的方法，通过五心向天吸收宇宙能量。",
    "properties": {"importance": 10, "source_chapters": [12]},
    "source": "user",
    "created_at": "2026-08-28 17:52:38.572384",
    "updated_at": "2026-08-28 17:52:38.572390",
    "synced_from_l1": False,
}


def _write_json(root, name, doc):
    target = root / WB / name
    target.write_text(_dump(doc), encoding="utf-8")
    return target


def test_a_routine_save_keeps_the_keys_the_model_does_not_know(work):
    """④ 的本体：改一个字段点一次保存，不许顺手删掉我们不认识的键。

    这条必须是**走真通路**的（`save_module` → `storage.save_worldbuilding`），
    不是拿 `model_dump()` 比字典：丢键这件事发生在落盘那一步，而落盘那一步还有
    `default=str` 与 `.dict()` 这些形状，只比内存会把"其实没跑到"演成绿。
    """
    target = _write_json(work, "worldbuilding.json", {"concepts": [PARASITE_CONCEPT]})

    manager = WorldBibleManager.get_instance(work)
    manager.worldbuilding.concepts[0].description = "作者自己补了一句"
    manager.save_module("worldbuilding")

    after = json.loads(target.read_text(encoding="utf-8"))["concepts"][0]
    # 正例锚：作者的改动确实落盘了。没有这一句，"整条根本没写"也能让上面两行看起来是绿的
    assert after["description"] == "作者自己补了一句", "这次保存压根没落盘，下面两句都是空话"
    assert after["properties"] == {"importance": 10, "source_chapters": [12]}, (
        f"模型不认识的 `properties` 被这次保存删掉了：{sorted(after)}"
    )
    assert after["synced_from_l1"] is False, "同上，`synced_from_l1` 被删了"


def test_the_no_loss_promise_holds_one_level_deeper_too(work):
    """`allow` 是**逐类**挂的 ⇒ 漏一层，那一层底下就是个洞，而顶层判据照样绿。

    这条是上一条的深度版本：寄生键藏在 `basic_info` 里面（`Character.basic_info`
    是嵌套模型，不是 `Character` 自己的字段）。只给顶层分区模型挂 allow 的实现，
    在这一条上必须红 —— 否则"六个分区都保住了"这句话是假的。
    """
    doc = {"characters": [{
        "id": "k1", "name": "季杳",
        "basic_info": {"age": 18, "handwritten_note": "作者在界面外自己加的一格"},
    }]}
    target = _write_json(work, "characters.json", doc)

    manager = WorldBibleManager.get_instance(work)
    manager.characters.characters[0].name = "季杳"      # 动一个模型认识的字段
    manager.save_module("characters")

    after = json.loads(target.read_text(encoding="utf-8"))["characters"][0]
    assert after["basic_info"].get("handwritten_note") == "作者在界面外自己加的一格", (
        f"嵌套层的模型外键被吃掉了：{after['basic_info']}"
    )


def test_parasite_keys_never_reach_the_resident_section(work, monkeypatch):
    """`allow` 只保证「不删」，**不保证「念」**。

    这一条防的是一个很好走的滑坡：既然"什么键都留得下"，下一步就有人把它念给模型。
    寄生键不许进常驻段（每轮都付），也不许改变判态 —— 否则一本只有外壳的书会
    因为寄生键的存在被报成"作者有内容了"（契约 30 那句"空壳不算内容"的反面）。
    """
    from app.prompt_registry.providers.builtin import foundation_section
    from app.services.world_bible.readiness import read_foundations

    _write_json(work, "worldbuilding.json", {"concepts": [PARASITE_CONCEPT]})
    monkeypatch.setattr(
        "app.langgraph_agent.run_context.current_project_path", lambda: work
    )

    text = foundation_section({"core": {}})
    assert "source_chapters" not in text and "synced_from_l1" not in text, (
        "模型外的寄生键被念进了每轮都付的常驻段"
    )
    partition = read_foundations(work).of("worldbuilding")
    assert partition.counts == {
        "power_systems": 0, "locations": 0, "organizations": 0, "concepts": 1,
    }, f"判态被寄生键污染：{partition.counts}"


def test_allow_does_not_rescue_a_missing_required_field(work):
    """证物形状加 allow 之后**依旧**每卷一处读不懂 —— 这条守的是那句真话。

    拦的是一种很自然的走法：有人为了让那本真书的大纲"读得懂"，
    顺手把 extra 调松（或把必填去掉）。那样常驻段那句
    「这份文件我们读不懂，不许据此说作者没写」会翻成「还没有一条内容」——
    一句假话，而它对面正是作者攒了多年的 6 卷。
    """
    _write_outline(work, AGENT_INVENTED_OUTLINE)
    err = WorldBibleStorage(work).read_error("outline")
    expected = len(AGENT_INVENTED_OUTLINE["groups"]) * MISSING_PER_ROW
    assert err is not None, "必填缺失被 extra 的宽松配置放过了：证物那一格已经不再报错"
    assert f"（{expected} 处" in err.reason, f"下落还在，但话术漂了：{err.reason}"


def test_the_allow_policy_has_exactly_one_home():
    """`extra` 这条配置只准有一个产地：`AssetModel`。

    写成 AST 而不是文本搜索（契约 31/35 同一条律，理由也一样）：docstring 里谈
    `extra='ignore'` 是正当的（本仓的规矩是把理由写在代码旁边），文本封条会逼人
    为了过测去删注释。这里认两件事：① 谁在类体里定义了 `model_config`
    ② 谁还直接继承着 `BaseModel`（那意味着它绕过了底座，将来新增一个类就会漏一个洞）。
    """
    import ast

    def holes(source: str):
        tree = ast.parse(source)
        configs, bare = set(), set()
        for node in ast.walk(tree):
            if not isinstance(node, ast.ClassDef):
                continue
            bases = [b.id if isinstance(b, ast.Name) else "" for b in node.bases]
            if "BaseModel" in bases and node.name != "AssetModel":
                bare.add(node.name)
            if any(isinstance(s, ast.Assign)
                   and any(isinstance(t, ast.Name) and t.id == "model_config" for t in s.targets)
                   for s in node.body):
                configs.add(node.name)
        return configs, bare

    source = (APP / "services/world_bible/models.py").read_text(encoding="utf-8")
    configs, bare = holes(source)
    assert configs == {"AssetModel"}, f"`extra` 有了第二个产地：{configs}"
    assert not bare, f"这些类绕过了底座，直接继承 BaseModel：{bare}"

    # 反向自核：这把尺子必须抓得到人造的漏（契约 29 那条同一条律，第三次用）。
    # ⚠️ 它第一次跑就抓到了**这条判据自己的**错：`holes()` 返回 `(configs, bare)`，
    # 我头一遍把第一个返回值当成了"抓到的类"，于是正例恒不通过 —— 一个假封条。
    _, caught = holes("class Sneaky(BaseModel):\n    x: int\n")
    assert caught == {"Sneaky"}, "封条抓不到裸 BaseModel ⇒ 上面那两句是恒真的"
