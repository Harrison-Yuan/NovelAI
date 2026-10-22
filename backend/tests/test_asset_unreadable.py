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
from app.services.world_bible.models import Outline, Volume
from app.services.world_bible.storage import WorldBibleStorage

APP = Path(__file__).resolve().parents[1] / "app"
WB = ".novelai/world_bible"

#: 实测形状（那部真作品的 outline.json 缩到 6 卷）：每一卷缺 `id` 与 `title`
#: → 恰好 12 个 ValidationError。**这份数据一个字节也不许被写侧改动**，它是证物。
AGENT_INVENTED_OUTLINE = {
    "version": "4.0",
    "title": "（AI 重设的一版）",
    "logline": "少年在宇宙中向上",
    "theme": "成长",
    "protagonist_arc": {"he_wants": "活下去", "he_believes": "努力就有回报", "he_loses": "家乡"},
    "volumes": [
        {"no": i, "name": f"第{i}卷", "what_happens": "事件", "end_bet": "赌注",
         "cost": "代价", "opponent": "对手", "chapters": [1, 2, 3]}
        for i in range(1, 7)
    ],
}
#: 能读出来的最小大纲（用来验「好的书绝不能被误报」）
HEALTHY_OUTLINE = {"volumes": [{"id": "v1", "title": "作者攒了三年的卷"}]}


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
    assert storage.load_outline().volumes == []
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

    数量要说出来 —— 「12 处对不上」与「对不上」给作者的确定程度不一样，
    而前者才是他能动手修的那种信息。
    """
    _write_outline(work, AGENT_INVENTED_OUTLINE)
    with pytest.raises(AuthorAssetUnreadable) as caught:
        WorldBibleStorage(work).load_outline()
    assert "结构对不上" in caught.value.reason
    assert str(len(AGENT_INVENTED_OUTLINE["volumes"]) * 2) in caught.value.reason


def test_an_unexpected_error_is_not_reported_as_unreadable(work, monkeypatch):
    """「我们还没见过这种错」不许冒充「这一份读不懂」：前者要冒出去，后者有专门的句子。

    把未知异常收进 `AuthorAssetUnreadable` 会让一次真故障长得像作者的文件坏了 ——
    那是把 bug 洗成数据问题，比不接更难查。
    """
    _write_outline(work, HEALTHY_OUTLINE)
    real_loads = json.loads

    def boom(text):
        if "volumes" in text:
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


def test_the_panel_sees_empty_without_crashing(work):
    """读不懂时界面这一侧演成空态（**故意**，见 `WorldBible._load`），读端点不抛。

    这一格与 W 层的分工是判据，不是妥协的遮羞布：读侧演空态是已登记的下一刀
    （面板要连界面一起做，见 launch-checklist 的②），
    写侧的拒绝**不依赖**这里 —— 所以这份假空换不来一次成功的覆盖。
    """
    from app.api.endpoints.outline import get_outline

    _write_outline(work, AGENT_INVENTED_OUTLINE)
    body = WorldBibleManager.get_instance(work)
    assert body.outline.volumes == []
    assert "outline" not in body._loaded_from, "空态不是盘上内容的投影，不许登记来源"

    served = asyncio.run(get_outline(project_path=str(work), current_user=None, _=None))
    assert served.data["volumes"] == [], "读端点没有把这一次降级挡住"


def test_a_fixed_file_is_read_again_without_a_restart(work):
    """不登记指纹的副作用是自愈：文件被修好之后，下一次读就拿到真内容。

    顺带钉住误报的另一半：好的那一份读进来必须登记来源，
    否则紧接着的保存会被当成「没读过的整份 PUT」而绕过陈旧检查。
    """
    _write_outline(work, AGENT_INVENTED_OUTLINE)
    body = WorldBibleManager.get_instance(work)
    assert body.outline.volumes == []

    _write_outline(work, HEALTHY_OUTLINE)
    assert [v.title for v in body.outline.volumes] == ["作者攒了三年的卷"], "没自愈"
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
    assert body.outline.volumes == []          # 作者看到的那个空态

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
    body.outline.volumes.append(Volume(id="v1", title="新书的第一卷"))
    body.save_module("outline")
    assert json.loads((work / WB / "outline.json").read_text("utf-8"))["volumes"][0]["title"] \
        == "新书的第一卷", "第一次落盘被自己的防线拒了"

    body.outline.volumes.append(Volume(id="v9", title="作者新加的一卷"))
    body.save_module("outline")
    body.save_module("outline")
    assert [v.title for v in body.outline.volumes] == ["新书的第一卷", "作者新加的一卷"]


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
            project_path=str(work), outline_data={"volumes": []},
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
    assert sentence_sites == {"services/world_bible/manager.py"}, sentence_sites
