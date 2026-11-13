"""圣经格 ↔ 前端面板之间的那条边（2b 的产地）。

为什么要有这个文件：`test_asset_adoption.py` 的 E 组早就钉过"面板看得见状态"，
它钉的是**模型交得出这一格**（`.dict()` 里有 `adoption`）与**角色格那两个手写投影函数**。
而 2026-11-02 现跑实测：设定面板调的既不是 `模型.dict()` 也不是 `/api/worldbuilding`
（那只零读者），它调的是 `/api/settings/list` —— 一条在 `endpoints/settings.py` 里
手写投影、只吐 `{id, name, category_id}` 的路。于是"盘上真是 pending、面板说不出"
这件事在判据全绿的情况下成立着。

同一个病本仓已经犯过两次：§十九「文本 grep 归因失真」、v1.4「取错对象」。
**判据要跑被验的那条通路本身**，而不是它同族里最顺手续的一条 —— 与
`test_bootstrap_paths.py` 里"自己 create_all 一遍"被判为替代品错误是同一条立场。

于是这里钉两件事：
① 逐格走**面板真调的那条读路由**：建条目 → 用作者的门口 `POST /bible/entry/adoption` 翻
   → 重新从盘上读那一条（中间 `clear_cache`，证明落的是盘而不是进程内存）。
   没记过那一次也必须读得出 `None`：判据只看"键在不在"会被 `adoption: null` 骗过去，
   而面板正是靠这一格分三态说话（契约 37：尺子自己要有正例）。
② 前端 api 层调的每条路径必须在 `create_app().routes` 里挂得上。路径清单从**产地现拉**：
   读 `src/api/*.ts` 的调用点 + 运行时枚举路由，不抄任何一份文档或注释
   （`router.py:59` 那句"前端 world-bible.api.ts 调用这些路由"就是抄来的说法，
   实测五组 api 里只有两组有读者，而那只零读者的 `characterApi` 里三条指向根本没挂的路径）。

⚠️ 后端单独检出（没有 `frontend-electron/`）时 ② 与 ① 的对账会 skip。
   **那条 skip 不是通过**：影子全量报数必须把它和真仓库的数字分开说，否则
   "尺子读不到对象"会被读成"尺子说没问题"（契约 43）。
"""

import re
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_current_user
from app.main import create_app
from app.services.project.project_context import project_context
from app.services.project.project_manager import ProjectManager
from app.services.world_bible import WorldBibleManager
from app.services.world_bible.assets import ASSET_LABELS, ASSET_MODULES

FRONTEND_SRC = Path(__file__).resolve().parents[2] / "frontend-electron" / "src"
ADOPTION_FIELD = "adoption"

# ═══════════════════════ 前端调用点：从产地现拉 ═══════════════════════

CALL_RE = re.compile(r"apiClient\.(get|post|put|patch|delete)\s*\(\s*[`'\"]([^`'\"]+)[`'\"]")
VERB = {"get": "GET", "post": "POST", "put": "PUT", "patch": "PATCH", "delete": "DELETE"}
PLACEHOLDER = "\u2731"  # ✱ —— 路径参数与模板插值的归一记号


@dataclass(frozen=True)
class Call:
    file: str
    line: int
    verb: str
    raw: str

    @property
    def normalized(self) -> str:
        # `/api/characters/${characterId}` 与 `/api/characters/{id}` 认成同一条边
        path = re.sub(r"\$\{[^}]*\}", PLACEHOLDER, self.raw)
        return re.sub(rf"{PLACEHOLDER}+$", PLACEHOLDER, path)


def _frontend_calls() -> list[Call]:
    if not FRONTEND_SRC.exists():
        pytest.skip(f"读不到前端 api 层（{FRONTEND_SRC}）——这条 skip 不是通过")
    calls: list[Call] = []
    for api_file in sorted((FRONTEND_SRC / "api").glob("*.ts")):
        for line_no, line in enumerate(api_file.read_text(encoding="utf-8").splitlines(), 1):
            for verb, path in CALL_RE.findall(line):
                calls.append(Call(api_file.name, line_no, VERB[verb], path))
    return calls


def _backend_routes() -> set[tuple[str, str]]:
    """运行时枚举，不 grep 装饰器：prefix 是 `include_router` 才拼上的。"""
    from fastapi.routing import APIRoute

    routes = set()
    for route in create_app().routes:
        if not isinstance(route, APIRoute):
            continue
        for method in route.methods or set():
            if method in VERB.values():
                routes.add((method, re.sub(r"\{[^/]+\}", PLACEHOLDER, route.path)))
    return routes


def _is_live(call: Call, routes: set[tuple[str, str]]) -> bool:
    target = call.normalized
    return any(
        verb == call.verb and (path == target or path.rstrip("/") == target.rstrip("/"))
        for verb, path in routes
    )


#: 已知死通路（第 3 刀「零读者」那一族的存量，2b 这口不删码，作者定形「立判据不删码」）。
#: 双向对账：多出一条 ⇒ 有人新接线了一条不存在的通路；少掉一条 ⇒ 这份账该挪了。
KNOWN_DEAD: set[tuple[str, str, str]] = {
    ("world-bible.api.ts", "GET", "/api/characters"),
    ("world-bible.api.ts", "POST", "/api/characters"),
    ("world-bible.api.ts", "PUT", "/api/characters/${characterId}"),
}

#: 为什么它现在还留着：`world-bible.api.ts` 是 `character.api.ts` / `conflict.api.ts` /
#: `setting.api.ts` 的影子，那三组 api 连同文件末尾那个聚合导出实测零读者。
#: ⚠️ 这一句是**待办**，不是许可 —— 摘与不摘由作者定，定了要回来改这份名单。
KNOWN_DEAD_REASON = "world-bible.api.ts 那三组零读者影子 api（作者 2026-11-02 定：立判据不删码）"

# ═══════════════════════ 面板真调的那条读路由 ═══════════════════════


@dataclass(frozen=True)
class GridRoute:
    """一格 = 面板实际用的一条读路（+ 建条目与详情各一条）。

    ⚠️ 这里的 URL 是**从前端源码里核出来的**，不是从后端路由表里挑顺眼的：
    `worldbuilding` 这一格后端同时挂着 `/api/worldbuilding`（零读者）与
    `/api/settings/list`（设定面板在用），挑前者这条判据就会一直绿着而面板一直看不见。
    """
    module: str
    create: tuple[str, dict]
    create_with_qp: bool
    read: str
    detail: str | None = None
    #: 新那条 id 在回执里的键名。大纲那一格的编号**住在家**（`outline_edit.next_entry_id`），
    #: 回执交的是 `entry_id` 而不是 `id` —— 前端不许自己排号，所以这里也不许假定它叫 `id`。
    id_key: str = "id"


GRIDS: tuple[GridRoute, ...] = (
    GridRoute("characters", ("/api/characters/create", {"name": "封条角色"}), False,
              "/api/characters/list", "/api/characters/{id}"),
    GridRoute("conflicts",
              ("/api/conflicts", {"name": "封条矛盾", "type": "internal", "description": "d"}),
              True, "/api/conflicts", "/api/conflicts/{id}"),
    GridRoute("foreshadowing",
              ("/api/foreshadowing", {"title": "封条伏笔", "description": "d", "planted_at": 1}),
              True, "/api/foreshadowing", "/api/foreshadowing/{id}"),
    GridRoute("worldbuilding", ("/api/settings", {"name": "封条设定", "category_id": "其他"}),
              False, "/api/settings/list", "/api/settings/{id}"),
    # ⚠️ 第五格 2026-11-03 才进来（作者要画布 ⇒ 大纲有了作者面条目级写口 `POST /outline/entry`）。
    # 建的是**一条事件**：`happen` 是那一格里唯一必填的那一格（其余四格留空正是这一格该有的形状，
    # 而面板必须把"缺哪一格"画得出来）。
    GridRoute("outline",
              ("/api/outline/entry", {"collection": "events", "action": "create",
                                      "fields": {"happen": "封条事件：他签了「待核」"}}),
              True, "/api/outline", None, "entry_id"),
)


@pytest.fixture(scope="module")
def work(tmp_path_factory):
    """一部真作品，并且它是"当前打开的那一部"（用完原样还回去）。

    只改 `_current_project_path` 这一个字段而不是 `get_project_path()` 那个方法：
    打标那一扇门（`bible_adoption::_project_path`）与角色/设定两条读路读的是这个字段，
    而矛盾/伏笔两条读路读的是 `?project_path=` 参数。两边必须是同一部作品，
    否则这里就在验"内存里那一格与盘上那一格谁赢"。
    """
    root = tmp_path_factory.mktemp("bible-read-projection") / "projects" / "seal0001"
    assert ProjectManager.create_project(str(root), "seal0001", "圣经读侧封条书", "")
    before = project_context._current_project_path
    project_context._current_project_path = root
    WorldBibleManager.clear_cache()
    yield root
    project_context._current_project_path = before
    WorldBibleManager.clear_cache()


@pytest.fixture
def client(work) -> TestClient:
    """跑过 startup 的 TestClient；鉴权覆盖掉（这一口验的是投影，不是那两道闸）。"""
    app = create_app()
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=1)
    with TestClient(app) as c:
        yield c


def _find_by_id(node, wanted: str):
    """在任意嵌套形状里按 id 找那一条（各格返回的容器键名不一样，这里不写死五套）。"""
    if isinstance(node, dict):
        if node.get("id") == wanted:
            return node
        for value in node.values():
            got = _find_by_id(value, wanted)
            if got is not None:
                return got
    elif isinstance(node, list):
        for value in node:
            got = _find_by_id(value, wanted)
            if got is not None:
                return got
    return None


def _flip(client, module: str, entry_id: str, to: str) -> None:
    """作者的门口：这条路由是采纳态唯一的写侧通道。"""
    response = client.post("/api/bible/entry/adoption",
                           json={"module": module, "entry_id": entry_id, "adoption": to})
    assert response.status_code == 200, f"打标失败 {module}/{entry_id}→{to}: {response.text[:200]}"
    # 落的是盘，不是进程内存里那个对象：不清缓存就读出 pending，证明不了面板下一次还看得见
    WorldBibleManager.clear_cache()


# ═══════════════════════ ① 逐格：面板那条读路真的带得出这一格 ═══════════════════════


@pytest.mark.parametrize("grid", GRIDS, ids=[g.module for g in GRIDS])
def test_the_panel_read_route_walks_every_state_of_the_adoption_axis(client, work, grid: GridRoute):
    """一条真条目在面板那条读路上走完三态：没记过 → 待批 → 已采纳 → 再退回待批。

    三次读数都断，一次不能省：
    · 只断 pending 会被"只在 pending 时才塞键"的写法骗过去，而面板要把
      "没记过 / 已采纳 / 待批"说成三句话，靠的正是那条读路在三种情况下都给出这一格；
    · 作者手填的那一条一建出来就背着待批，等于我们替他声明了一次"我还没同意"
      （契约 30 禁的那类冒充，方向反过来）；
    · 打完标面板还看不见，就是"按钮点下去没有反馈"；退回不落地，就是"误点只能删条目"。
    """
    create_url, body = grid.create
    params = {"project_path": str(work)} if grid.create_with_qp else {}
    made = client.post(create_url, params=params, json=body)
    assert made.status_code == 200, f"{grid.module} 建条目失败：{made.text[:200]}"
    entry_id = made.json()["data"][grid.id_key]

    def read(url: str) -> dict:
        response = client.get(url.format(id=entry_id), params={"project_path": str(work)})
        assert response.status_code == 200, f"{url} 读失败：{response.text[:200]}"
        found = _find_by_id(response.json()["data"], entry_id)
        assert found is not None, (
            f"{url} 的返回里找不到 {entry_id} —— 选择器失效了，这条封条就是摆设"
        )
        assert ADOPTION_FIELD in found, (
            f"{grid.module} 这一格面板调的 {url} 说不出采纳态；它现在的键是 {sorted(found)}"
        )
        return found[ADOPTION_FIELD]

    urls = [grid.read] + ([grid.detail] if grid.detail else [])

    for url in urls:
        assert read(url) is None, f"{url}：作者手填的一条不该一建出来就是待批"

    _flip(client, grid.module, entry_id, "pending")
    for url in urls:
        assert read(url) == "pending", f"{url}：打完标面板那条读路还看不见 ⇒ 点了没反馈"

    _flip(client, grid.module, entry_id, "approved")
    for url in urls:
        assert read(url) == "approved", f"{url}：退回已采纳没落到面板那条读路上"

    _flip(client, grid.module, entry_id, "pending")
    for url in urls:
        assert read(url) == "pending", f"{url}：再退回待批不落地"

    if grid.detail:
        # 列表与详情必须说同一个数：两处各判一次，作者点哪边都算蒙
        assert read(grid.read) == read(grid.detail)


# ═══════════════════════ ② 面板与后端的清单对账 ═══════════════════════


def test_the_four_grids_are_a_subset_of_what_the_backend_recognises():
    """这份封条覆盖的四格必须都在后端 `ASSET_MODULES` 里，且用的名字是**那一套**。

    它钉住的是"以后加了第五个叫法而这里还在用旧的"这种漂法：打标那扇门按 `ASSET_MODULES`
    认格名，认不到就 400，而面板只会显示一句"请求参数错误"。
    """
    assert {g.module for g in GRIDS} <= set(ASSET_MODULES), (
        f"封条里的格 {sorted(g.module for g in GRIDS)} 与后端认的 {list(ASSET_MODULES)} 不一致"
    )


def test_a_frontend_route_the_seal_pins_is_still_called_by_a_panel():
    """这里钉的每条读路必须**仍然长在面板的 api 层里**。

    反过来的方向（面板改调另一条而这份封条还钉着旧路）就是本次这个病的形状：
    `/api/worldbuilding` 挂着、`.dict()` 带着这一格，而面板调的是 `/api/settings/list`。
    """
    called = {c.raw for c in _frontend_calls()}
    for grid in GRIDS:
        for url in (grid.read, grid.detail, grid.create[0]):
            if url is None:
                # 第五格（大纲）只有一条列表读路：画布与那块面板读的是**同一份投影**，
                # 没有"详情"这一条路 —— 一条事件的全部五格就在那一份里。
                # ⚠️ 这里原来会 `None.split` 当场炸（四格时代每格都有 detail，这条分支从没被走到过；
                # 加第五格才暴露 —— 契约 37 那一族的又一个形状：**没被测过的路径不是不存在的路径**）。
                continue
            plain = url.split("{")[0].rstrip("/")
            assert any(raw.split("?")[0].rstrip("/").startswith(plain) for raw in called), (
                f"{grid.module} 这一格的 {url} 已经没有任何面板在调了 —— "
                "要么面板换了通路（封条得跟着搬），要么这条已经死了（该进 KNOWN_DEAD）"
            )


def test_the_grid_names_the_panel_sends_are_the_ones_the_backend_recognises():
    """前端那一族说的四个格名与四句中文名，必须逐字对后端的两份产地。

    两个家分开在两个仓里：`assets.ASSET_MODULES`（写侧认的键）与
    `assets.ASSET_LABELS`（对作者说话的名字）。前端 `lib/entryAdoption.ts` 里
    `BibleGrid` 与 `GRID_LABEL` 是它们的一份抄本 —— 抄本会漂，而漂了的代价不是编译错误：
    键漂了后端回一句 400「未知的资产格」，中文名漂了作者在同一天里听到两个名字
    （`ASSET_LABELS` 那段注释记的正是作者批过的这一类）。
    """
    if not FRONTEND_SRC.exists():
        pytest.skip(f"读不到前端 lib（{FRONTEND_SRC}）——这条 skip 不是通过")

    src = (FRONTEND_SRC / "lib" / "entryAdoption.ts").read_text(encoding="utf-8")

    union = re.search(r"export type BibleGrid\s*=\s*([^\n]+)", src)
    assert union, "没读到 `BibleGrid` 那一行——选择器失效了，这条封条就是摆设"
    sent_keys = set(re.findall(r"'([^']+)'", union.group(1)))
    assert sent_keys <= set(ASSET_MODULES), (
        f"前端要送的格名 {sorted(sent_keys)} 里有后端不认的：{sorted(sent_keys - set(ASSET_MODULES))}"
    )

    table = re.search(r"export const GRID_LABEL[^{]*\{([\s\S]*?)\}", src)
    assert table, "没读到 `GRID_LABEL` 那一张表"
    labels = dict(re.findall(r"^\s*(\w+):\s*'([^']+)',?$", table.group(1), re.M))
    assert set(labels) == sent_keys, f"两张表的键不一致：{sorted(set(labels))} ≠ {sorted(sent_keys)}"
    for key, said in labels.items():
        assert said == ASSET_LABELS[key], f"{key} 这一格后端叫「{ASSET_LABELS[key]}」而面板说「{said}」"


def test_the_sealed_grids_are_exactly_the_five_the_panel_offers():
    """这份封条覆盖的格 = 前端那族格名的格 = **后端那五格全在里面**。

    ⚠️ **2026-11-03 反向改判**（作者要画布那一口）：这里原来断的是
    `sent == set(ASSET_MODULES) - {"outline"}`，因为 2b 那一口的射程由作者定成四格，
    而大纲欠着 N39 那条不对称（大纲内容进上下文不过 `is_adopted`）。
    那两条前提后来各自兑现了：§二十七 把读侧收平成两面（`render_for_prompt` 只念
    `is_adopted`），而画布这一刀给作者开了条目级写口 ⇒ **大纲的面板从此有点得动的那一枚**。
    留着那句 `- {"outline"}` 就变成一句谎，所以正面钉"五格齐全"。

    仍然成立的一半：两边的清单必须是**同一张**（"两边各加了一格而没人对齐"这种漂法照抓）。
    """
    if not FRONTEND_SRC.exists():
        pytest.skip(f"读不到前端 lib（{FRONTEND_SRC}）——这条 skip 不是通过")
    src = (FRONTEND_SRC / "lib" / "entryAdoption.ts").read_text(encoding="utf-8")
    union = re.search(r"export type BibleGrid\s*=\s*([^\n]+)", src)
    assert union, "没读到 `BibleGrid` 那一行——选择器失效了，这条封条就是摆设"
    sent = set(re.findall(r"'([^']+)'", union.group(1)))
    assert sent == {g.module for g in GRIDS}, f"面板给的格 {sorted(sent)} 与这份封条 {sorted(g.module for g in GRIDS)} 不是一张清单"
    assert sent == set(ASSET_MODULES), (
        f"五格里少了谁：{sorted(set(ASSET_MODULES) - sent)}；多出来的是不是一格后端不认的：{sorted(sent - set(ASSET_MODULES))}"
    )


# ═══════════════ ③ 矛盾面板开的门与那两张取值表（v1.33）═══════════════
#
# 起点与上面两族同一个病：**两个仓各有一份清单，谁也不看着谁**。
# 矛盾这一格今天开了新建与编辑两扇门，于是三份清单必须逐字对齐：
# 面板上摆的格子（`lib/conflictFields.ts`）↔ 后端收的格子（`ConflictCreateRequest` /
# `ConflictUpdateRequest`）↔ 那两个枚举（`ConflictType` / `ConflictStatus`）。
# 漂了的代价全都不是编译错误：多一格 = 作者填了一格后端不吃（屏幕说存好了，盘上没有）；
# 少一格 = 后端必填的格子没人填；取值漂了 = 一条脏值落到盘上，下一次读盘时
# 那一条矛盾自己读不懂。

CONFLICT_FIELDS_TS = "lib/conflictFields.ts"


def _conflict_fields_src() -> str:
    if not FRONTEND_SRC.exists():
        pytest.skip(f"读不到前端 lib（{FRONTEND_SRC}）——这条 skip 不是通过")
    target = FRONTEND_SRC / CONFLICT_FIELDS_TS
    assert target.is_file(), (
        f"读不到 {CONFLICT_FIELDS_TS}：矛盾面板的取值表与格子清单没有产地了"
    )
    return target.read_text(encoding="utf-8")


def _ts_string_array(src: str, const: str) -> list[str]:
    """读 `export const X = [ ... ]` 里那一串单引号字面量。读不到就红（不许静默交回空表）。"""
    block = re.search(rf"export const {const}[^=]*=\s*\[([\s\S]*?)\n\]", src)
    assert block, f"没读到 `export const {const}` —— 选择器失效了，这条封条就是摆设"
    return re.findall(r"'([^']+)'", block.group(1))


def _ts_choice_table(src: str, const: str) -> dict[str, str]:
    """读 `Choice<T>[]` 那一张表：取值 → 对作者说的那句话。"""
    block = re.search(rf"export const {const}[^=]*=\s*\[([\s\S]*?)\n\]", src)
    assert block, f"没读到 `export const {const}` —— 选择器失效了，这条封条就是摆设"
    found = re.findall(
        r"\{\s*value:\s*'([^']+)'\s*,\s*label:\s*'([^']+)'", block.group(1)
    )
    assert found, f"`export const {const}` 里一张带 value 与 label 的对象都没读到"
    return dict(found)


def test_the_conflict_type_and_status_tables_are_the_backend_enums():
    """面板那两张取值表的**键**必须与后端那两个枚举逐字同一份，一个不多一个不少。

    中文标签后端没有产地（模型里只有 `description="类型"` 这种），所以这里只比取值；
    标签是不是人话由前端那条判据看（`src/lib/conflictFields.test.ts`）。
    """
    from app.services.world_bible.models import ConflictStatus, ConflictType

    src = _conflict_fields_src()
    for const, enum, 中文 in (
        ("CONFLICT_TYPE_OPTIONS", ConflictType, "类型"),
        ("CONFLICT_STATUS_OPTIONS", ConflictStatus, "状态"),
    ):
        table = _ts_choice_table(src, const)
        assert set(table) == {e.value for e in enum}, (
            f"矛盾{中文}那一张表与后端枚举不是一份清单："
            f"面板有而后端不认的={sorted(set(table) - {e.value for e in enum})}，"
            f"后端有而面板摆不出来的={sorted({e.value for e in enum} - set(table))}"
        )
        for value, label in table.items():
            assert label.strip(), f"{中文}「{value}」没有对作者说的话"


def test_the_two_conflict_doors_take_exactly_the_cells_the_panel_offers():
    """编辑那扇门收的格子 = 面板摆的那五格；新建那扇门收的 = 表单那四格。

    ⚠️ 连**顺序**一起比：清单本身是给人读的，两份顺序不同就说明有人在中间插过一格而
    没人对账过（`test_the_grid_names_the_panel_sends_are_the_ones_the_backend_recognises`
    用的是集合，那一族不需要顺序；这里需要，因为格子就是表单的排版）。
    """
    from app.api.endpoints.conflicts_new import ConflictCreateRequest, ConflictUpdateRequest

    src = _conflict_fields_src()
    assert _ts_string_array(src, "CONFLICT_EDITABLE_FIELDS") == list(
        ConflictUpdateRequest.model_fields
    ), "面板开的编辑格与后端收的格子不是同一份清单"
    assert _ts_string_array(src, "CONFLICT_CREATE_FIELDS") == list(
        ConflictCreateRequest.model_fields
    ), "新建表单摆的格子与后端收的格子不是同一份清单"


def test_the_conflict_read_paths_still_hand_out_the_author_face_shape(client, work):
    """新建之后走面板那条读路读回来：这一条的采纳态是「没记过」，不是待批。

    这条与 ① 那一族同源，但 ① 用的是 `GRIDS` 里那份**封条自己造的** payload；
    这一条要钉的是 v1.33 新开的表单真送得出去（四格、名字剪首尾、`type` 用枚举原值）。
    """
    made = client.post(
        "/api/conflicts",
        params={"project_path": str(work)},
        json={"name": "  封条新建的矛盾  ", "type": "person_vs_self",
              "description": "界面上填的那一句", "intensity": 7},
    )
    assert made.status_code == 200, made.text[:200]
    entry_id = made.json()["data"]["id"]
    assert made.json()["data"]["name"] == "封条新建的矛盾", "名字没剪首尾就落盘了"

    read = client.get("/api/conflicts", params={"project_path": str(work)})
    found = _find_by_id(read.json()["data"], entry_id)
    assert found, f"新建的那一条读路念不出来：{entry_id}"
    assert found["intensity"] == 7 and found["type"] == "person_vs_self"
    assert found[ADOPTION_FIELD] is None, "作者手填的一条不该一建出来就背着待批或已采纳"
    assert "proposed_edit" in found, "读路漏了这一格 ⇒ 面板连「读不到」都说不出"


def test_the_panel_put_sends_one_cell_and_that_is_what_lands(client, work):
    """面板那条 `PUT /api/conflicts/{id}` 走**真链**（FastAPI 解析 + 依赖层）落成一格。

    为什么这条不能省成函数层：v1.33 把请求模型从裸 `str` 改成**收枚举**、给强度补了
    `ge=1, le=10`，而那些判据今天全在 FastAPI 的解析层里 —— 直接调端点协程等于自己
    `ConflictUpdateRequest(...)` 造一份已经解析好的对象，把要验的那一层整个绕过去
    （与 `test_asset_baseline.py` 那句"没有测试走过的链就等于没有那条链"同一条立场）。
    这条写路以前**零读者**，今天才第一次有人调它。
    """
    made = client.post(
        "/api/conflicts",
        params={"project_path": str(work)},
        json={"name": "封条改名书", "type": "internal", "description": "作者写的那一版",
              "intensity": 4},
    )
    assert made.status_code == 200, made.text[:200]
    entry_id = made.json()["data"]["id"]
    url = f"/api/conflicts/{entry_id}"

    def read() -> dict:
        got = client.get("/api/conflicts", params={"project_path": str(work)})
        found = _find_by_id(got.json()["data"], entry_id)
        assert found, f"读路念不出这一条：{entry_id}"
        return found

    # 一格一 PUT（界面上是失焦即存）：改了描述，别的格子一个字都不许多动
    edited = client.put(url, params={"project_path": str(work)}, json={"description": "改后的那一版"})
    assert edited.status_code == 200, edited.text[:200]
    after = read()
    assert after["description"] == "改后的那一版"
    assert after["name"] == "封条改名书" and after["intensity"] == 4 and after["type"] == "internal"

    # 边界在真链上也拦得住（不是只有函数层那道构造）。
    # ⚠️ 这一条顺手纠正了我自己的一处**预期**：我原本断的是 FastAPI 默认的 422，
    # 真链跑出来是 **400** —— 这仓把请求校验错误统一交给 `validation_exception_handler`
    # （`core/exceptions.py:142`，`code: 400` + `errors[]`）。在函数层测永远看不见这一层，
    # 而写下的"422"会变成一条只有真链能推翻的假话。
    for body, 那一格 in (({"intensity": 99}, "intensity"), ({"status": "already_over"}, "status")):
        refused = client.put(url, params={"project_path": str(work)}, json=body)
        assert refused.status_code == 400, f"{那一格} 没被拦下：{refused.text[:200]}"
        said = refused.json()["errors"]
        assert said and said[0]["loc"] == f"body -> {那一格}", f"没点名是哪一格被拒：{said}"
        assert said[0]["msg"], "拒了却不说什么原因（前端只会 toast 出一句空话）"
    assert read()["intensity"] == 4 and read()["status"] == "planning", "说了 400 却照样落盘"

    # 五格之外的那两格送上来：不报错，也不生效（后端没有它们的写入口）
    ignored = client.put(url, params={"project_path": str(work)}, json={
        "participants": [{"entity": "季杳", "role": "protagonist", "stance": "x"}],
        "timeline": [{"chapter": 3, "event": "e", "action": "introduced"}],
        "status": "resolved",
    })
    assert ignored.status_code == 200, ignored.text[:200]
    after = read()
    assert after["participants"] == [] and after["timeline"] == []
    assert after["status"] == "resolved", "门内那一格（status）必须落，否则上面两句就都是空话"


def test_the_frontend_only_calls_routes_the_backend_mounts():
    """全量对账：前端 api 层每一条调用都要在后端挂得上，多一条死的就红。"""
    calls = _frontend_calls()
    routes = _backend_routes()
    assert len(calls) >= 60, f"调用点只抓到 {len(calls)} 条——抽取器失效了，这条封条就是摆设"

    dead = {(c.file, c.verb, c.raw) for c in calls if not _is_live(c, routes)}
    assert dead == KNOWN_DEAD, (
        f"死通路清单漂了。多出来的：{sorted(dead - KNOWN_DEAD)}"
        f"；已经不在了（把这份账挪走，别把通路留着）：{sorted(KNOWN_DEAD - dead)}"
    )
    assert KNOWN_DEAD_REASON, "豁免必须带着为什么，没有为什么的豁免就是放宽判据"


def test_the_zero_reader_shadow_is_still_zero_reader(client):
    """`world-bible.api.ts` 那三组影子 api 必须**仍然零读者**，一个都不许多。

    它在名单里挂着是因为零读者，不是因为"作者还没决定" —— 一旦有人把某个面板接到
    `characterApi` 上，那三条指向不存在路径的调用立刻会从死码变成活的报错，
    而这份豁免名单就成了谎。所以这里现数引用点：除了这只文件自己，别处一处都不许有。
    """
    if not FRONTEND_SRC.exists():
        pytest.skip(f"读不到前端源码（{FRONTEND_SRC}）——这条 skip 不是通过")
    name = "world-bible.api"
    importers = []
    for ts in FRONTEND_SRC.rglob("*.ts*"):
        if ts.parent.name == "api":
            continue
        text = ts.read_text(encoding="utf-8")
        for group in ("characterApi", "conflictApi", "worldbuildingApi"):
            if re.search(rf"\bimport\b[^\n]*\b{group}\b[^\n]*from ['\"]@/api/{name}", text):
                importers.append(f"{ts.relative_to(FRONTEND_SRC)}:{group}")
    assert importers == [], (
        f"影子 api 被接上了：{importers} —— 那三条死通路立刻变活报错，"
        "先修 `world-bible.api.ts` 再谈接线，并把 KNOWN_DEAD 这份账改掉"
    )
