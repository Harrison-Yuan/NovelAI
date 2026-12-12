"""大纲**读侧投影**（`world_bible/outline_view.py`）的判据。

这一文件 2026-11-03 跟着本体换过一次心脏（第 2 刀）。换之前它量的是"任意形状都尽力读出"
那一套（`parts` / `top_rows` / `slots` / `dropped_keys`），换之后**形状只有一种**：
`Outline = 一条事件队列 events + 一张卷的平表 volumes`。

但本文件的存在理由一条没变，而且它比形状更长寿 —— 起点是作者那部真书：

```
盘上 9136 字、6 卷（AI 按自己发明的结构写的）
storage._read_partition : ValidationError ⇒ AuthorAssetUnreadable   ← 这半一直是对的
manager._load           : 接住它 ⇒ 交回一份**空模型**，只落一行 warning
GET /api/outline        : 于是实答空的 volumes ⇒ 面板画空态「点新建篇章开始规划」
                        ⇒ 他照那一屏点下去，那 6 卷就是一次覆盖
```

⇒ 钉的是"只有一个产地"，以及那个产地**不许犯的三种错**：
① 把读不懂演成没有（那天那个病）；② 演空的时候顺手把内容丢了；③ 为了好看重新解释作者的字。

⚠️ 这里刻意**不**用真作品那 9136 字做夹具（判据要能自己跑），用的是
`test_asset_unreadable.py` 里那份**从真书缩出来的证物形状** `AGENT_INVENTED_OUTLINE`——
两处夹具同源，一处谎就两处红。
"""
import asyncio
import ast
import json
import re
from pathlib import Path
from typing import List, Tuple

import pytest

from app.api.endpoints.outline import get_outline
from app.services.world_bible.assets import ASSET_MODULES
from app.services.world_bible import models as wb_models
from app.services.world_bible.fill import entry_collections, identity_field
from app.services.world_bible.manager import WorldBibleManager
from app.services.world_bible.outline_edit import OutlineEditError, apply_outline_edit, editable_fields
from app.services.world_bible.models import (
    AdoptionState,
    Group,
    Outline,
    OutlineEvent,
    Thread,
    is_adopted,
)
from app.services.world_bible.outline_view import (
    EVENT_CELLS,
    EVENT_NAME_CELL,
    EVENT_ROW_CELLS,
    GROUP_CELLS,
    GROUP_NAME_CELL,
    GROUP_ROW_CELLS,
    OutlineRow,
    OutlineView,
    THREAD_NAME_CELL,
    event_is_shell,
    group_is_shell,
    project_outline,
    read_outline_view,
    render_for_prompt,
)
from tests.target_read import require_frontend_text
from tests.test_asset_unreadable import AGENT_INVENTED_OUTLINE, HEALTHY_OUTLINE

APP_ROOT = Path(__file__).resolve().parents[1] / "app"
WB = ".novelai/world_bible"

#: 一份空大纲（新本体那份的骨架，一格内容都没有）
EMPTY_OUTLINE = {"version": "3.0.0", "updated_at": "2026-01-01T00:00:00",
                 "updated_by": "user", "events": [], "edges": [], "groups": [], "threads": []}

#: **新本体（v3）那一份**：一张因果图（三条事件 + 一条边）+ 两个分组 + 一条线。
#: 三种下落各占一种：`ev_002` 有几格还空着（作者没填）、`ev_003` 是 agent 建的建议
#: （待打标 ⇒ 只许出现在作者面）、`g_002` 带一个模型外的键（不静默丢）。
MODEL_SHAPED = {
    "version": "3.0.0",
    "updated_at": "2026-11-03T10:00:00",
    "updated_by": "user",
    "events": [
        {"id": "ev_001", "label": "采季站的冬天", "groups": ["g_001"],
         "happen": "他一个人在采季站守完了整个冬天",
         "conflict_shape": "补给船提前离开，他只能一个人守",
         "choice_cost": "他放弃了跟船回去的机会",
         "info_gap": "他不知道自己已经被名单划掉",
         "hook_in": "上一卷末尾那道没回执的电",
         "hook_out": "他为什么不去解释",
         "emotion_beat": "孤绝里的一丝不安",
         "setting_check": "采季站的补给周期被打断",
         "foreshadow": "被划掉的名字",
         "source": "user"},
        {"id": "ev_002", "label": "不该靠港的货船", "groups": ["g_001", "g_002"], "threads": ["t_001"],
         "happen": "他登上一艘不该靠港的货船",
         "conflict_shape": "货船不该靠港却靠了港",
         "hook_in": "名单被划掉这件事",
         "source": "user"},
        {"id": "ev_003", "label": "清场夜", "groups": [],
         "happen": "建议在坠舰之后加一场清场夜",
         "adoption": "pending"},
    ],
    "edges": [
        {"id": "e_001", "from_id": "ev_001", "to_id": "ev_002", "main": True},
    ],
    "groups": [
        {"id": "g_001", "name": "长夜", "goal": "活着离开采季站"},
        {"id": "g_002", "name": "坠舰", "goal": "三条人命换一次回执",
         "cost": "作者后来自己加的一格，模型里没有"},
    ],
    "threads": [
        {"id": "t_001", "name": "主角弧线"},
    ],
}

#: 一份**自述填满、大纲为零**的文件。换本体之前它钉的是"自述不算内容"（那时自述会被
#: 读进 `meta`）；今天这些键一个都不在模型里，于是同一件事换了个形状：
#: **系统没有格子放它们** ≠ **这本书没有大纲**。两半都得说，且都不许演空。
ONLY_SELFDESC_OUTLINE = {
    "version": "3.0.0",
    "updated_at": "2026-11-03T00:00:00",
    "title": "长夜无疆",
    "logline": "一个在名单上被划掉的人",
    "theme": "谁有资格决定谁算存在",
    "target_feel": "冷、硬、具体",
    "events": [],
    "edges": [],
    "groups": [],
    "threads": [],
}

#: 一份**故意超出预算**的大纲。预算那两条必须拿它跑：别的那几份都只有两三行，
#: 紧版与整版一样长，判据就在空转（这一族今天真的空转过一次，是它自己告出来的）。
#: ⚠️ 分组要够多：分组那一块是**多行**（标题 + 目标行），事件是**一行**——
#: 只有多行块才量得出"截断只许发生在块边界"，纯一行时半块与整块没有区别。
BIG_OUTLINE = {
    "version": "3.0.0",
    "updated_at": "2026-11-03T00:00:00",
    "groups": [
        {"id": f"g_{i:03d}", "name": f"第{i}卷",
         "goal": f"这一卷要达成的事{i}"}
        for i in range(1, 9)
    ],
    "events": [
        {"id": f"ev_{i:03d}", "groups": [f"g_{(i % 8) + 1:03d}"],
         "happen": f"这一场实际发生的事占了若干个字{i}",
         "conflict_shape": f"冲突的形态{i}",
         "hook_in": f"接住上一步留下的那笔账{i}",
         "hook_out": f"读者带着期待离开这一行{i}",
         "emotion_beat": f"读完之后停下的情绪{i}"}
        for i in range(1, 31)
    ],
}

#: **真书 `372bf698` 那一刻的形状**（2026-12-01 现量：注入段 316 字、0 字剧情信息）。
#: 判据不拿作者的书做夹具（要能自己跑），复刻的是那条读数的**结构**：
#: 5 张没名字也没内容的卡（一张都没标章）+ 4 个只起了名的分组 + 2 条没有一场挂上的线。
#: P1（空壳折叠）整族判据都跑这一份 —— 它不是编的极端形状，是作者此刻每天在付的那一份。
REAL_BOOK_SHAPE = {
    "version": "3.0.0",
    "events": [{"id": f"ev_{i:03d}", "happen": ""} for i in range(1, 6)],
    "edges": [],
    "groups": [{"id": f"g_{i:03d}", "name": n, "goal": ""}
               for i, n in enumerate(["开局", "第一卷", "转折", "收尾"], start=1)],
    "threads": [{"id": "t_001", "name": "主角弧线"}, {"id": "t_002", "name": "核心矛盾"}],
}

#: 折叠最容易犯的错不是折多了，是**顺手把写过字的行也折了**。这一份一半有内容一半是空壳，
#: 还有"名字起了但内容一格没填"那种（作者的正常动作：先占位），专门量边界。
HALF_FILLED_SHAPE = {
    "version": "3.0.0",
    "events": [
        {"id": "ev_001", "label": "清场夜", "happen": "他当着全栈的面把名字划掉",
         "hook_out": "为什么是他", "chapters": ["chapter_00008"], "threads": ["t_001"]},
        {"id": "ev_002", "happen": ""},
        {"id": "ev_003", "label": "先建后补", "happen": "   "},
    ],
    "edges": [{"id": "e_001", "from_id": "ev_001", "to_id": "ev_002", "main": True}],
    "groups": [
        {"id": "g_001", "name": "第一卷", "goal": "活着离开采季站"},
        {"id": "g_002", "name": "第二卷", "goal": ""},
    ],
    "threads": [{"id": "t_001", "name": "主角弧线"}, {"id": "t_002", "name": "空线"}],
}

#: 三种形状各代表一种来路：证物那份读不懂、新本体那份读得懂、能读出来的最小一份。
#: 「同一件事在每一层都要成立」这类判据一律**三份都跑**，只跑一份等于没量（契约 37 那一族）。
SHAPES = {
    "证物那份读不懂": AGENT_INVENTED_OUTLINE,
    "新本体那份": MODEL_SHAPED,
    "最小合法那份": HEALTHY_OUTLINE,
}


@pytest.fixture
def work(tmp_path):
    root = tmp_path / "书"
    (root / WB).mkdir(parents=True)
    WorldBibleManager.clear_cache()
    yield root
    WorldBibleManager.clear_cache()


def _write(root, doc):
    (root / WB / "outline.json").write_text(
        json.dumps(doc, ensure_ascii=False), encoding="utf-8"
    )
    return root


# ═════════════════ ① 读不懂不许演成没有（这整个产地的存在理由）═════════════════


def test_an_unreadable_outline_still_reaches_the_panel(work):
    """盘上那份模型读不进来，**界面照样必须拿到它**。

    反面就是那天：`GET /api/outline` 答 `volumes: []`，面板据此劝作者从零开始规划
    一部已经有六卷大纲的书 —— 他照点了，那六卷就是一次覆盖。
    """
    _write(work, AGENT_INVENTED_OUTLINE)
    view = read_outline_view(work)

    assert view.exists, "文件在，不许说没这份大纲"
    assert not view.parsable, "缺必填格却报成读得懂 ⇒ 下面三句全是空的，正是要防的那种绿"
    assert view.has_anything, "读不懂 ≠ 没有：这两态混起来就是那天那个病"
    assert not view.has_content, "读不懂时也不许伪称读出了内容"
    assert view.missing_cells, f"没指名是哪一条缺哪一格：{view.missing_cells}"
    assert view.unknown_keys, f"顶层那些模型外的键被静默吞了：{view.unknown_keys}"


def test_the_unreadable_names_the_row_not_just_the_file(work):
    """"读不懂"必须落到**哪一条、哪一格**。

    一句「结构对不上（6 处）」作者无从动手；`groups 第 1 条 › id` 他才改得动。
    这也是撤掉兼容层之后**替代**"尽力读出能读的"的那个东西：不猜内容，但说清下落。
    """
    view = project_outline({"events": [
        {"id": "ev_001", "happen": "有这一格"},
        {"id": "ev_002", "hook_in": "缺 happen 的是这一条"},
    ]})
    assert not view.parsable
    where = [w for w, _ in view.missing_cells]
    assert any(w.startswith("events 第 2 条") for w in where), where
    assert any("happen" in w for _, w in view.missing_cells), view.missing_cells
    assert not any("第 1 条" in w for w in where), f"没缺的也被点了名：{where}"


def test_the_endpoint_stops_serving_the_degraded_empty_model(work):
    """端点这一侧同一条：它以前交的是 `wb.outline.dict()`，也就是那份**空模型**。

    ⚠️ 与 `test_asset_unreadable.py::test_the_degradation_stops_inside_the_manager` 是一对，
    不重复：那一条钉的是 `manager` 内部仍然演空（写侧防线要依赖它"没登记来源"），
    这一条钉的是**那条演空不许顺着端点漏到作者眼前**。
    """
    _write(work, AGENT_INVENTED_OUTLINE)
    body = WorldBibleManager.get_instance(work)
    assert body.outline.groups == [], "manager 那一侧的降级不许动（写侧防线要它）"

    served = asyncio.run(get_outline(project_path=str(work), current_user=None, _=None))
    assert served.data["exists"] and not served.data["parsable"]
    assert served.data["missing_cells"], "端点把那 6 卷演成了「这本书还没有大纲」"


def test_a_broken_file_says_so_instead_of_being_silent(work):
    """读不出来时，那句话必须**进到念给模型的段落里**。

    「读不懂」和「没有」在 prompt 里也必须分得开 —— 否则模型会对作者说"你还没大纲"，
    而他的面板上挂着 9136 字。
    """
    (work / WB / "outline.json").write_text("{这不是 JSON", encoding="utf-8")
    view = read_outline_view(work)

    assert view.exists and not view.parsable and view.parse_error
    assert not view.has_anything, "读不出来时不许伪称读出了内容"
    text = render_for_prompt(view)
    assert "不是合法的 JSON" in text, f"模型那边只会看到空：{text!r}"
    assert "别据此说作者没写大纲" in text, text


# ═════════════════ ② 一格都不许多、都不许少 ═════════════════════


def _top_level_values(doc):
    """顶层那些**确实写了东西**的键。空列表 / 空串本来就没有内容，
    要求它们"要么读出来要么指名"是逼产地为一格空话编个下落。"""
    return {
        k for k, v in doc.items()
        if not (v is None or v == [] or v == {}
                or (isinstance(v, str) and not v.strip()))
    }


#: 什么算"外壳"必须由判据自己钉死一份名单。产地哪天图省事把一个**内容**键名加进
#: `Outline` 的字段里（于是它既不被念、也不进 `unknown_keys`），
#: "每个顶层键都要有下落"那条判据就会跟着它一起闭嘴 —— 那是把漏洞写进尺子的定义里。
SHELL_KEYS_WE_ALLOW = {"version", "updated_at", "updated_by", "created_at", "source"}


def test_what_counts_as_shell_is_declared_here_too():
    """产地认作顶层字段、却既不念也不指名的那些键，必须是判据认下的外壳。"""
    structural = {"events", "edges", "groups", "threads"}
    treated_as_shell = set(Outline.model_fields) - structural
    assert treated_as_shell <= SHELL_KEYS_WE_ALLOW, (
        f"产地把 {sorted(treated_as_shell - SHELL_KEYS_WE_ALLOW)} 当外壳跳过了——"
        "这些格子念出来是噪音还是丢了内容，得由这条判据说话，不能由产地单方认定"
    )


def _keys_the_view_touched(view: OutlineView) -> set:
    """投影**处理过**的顶层键：认成条目的两个列表、被指名放弃的模型外键、被点名的缺失格。"""
    touched = set()
    if view.events:
        touched.add("events")
    if view.edges:
        touched.add("edges")
    if view.groups:
        touched.add("groups")
    if view.threads:
        touched.add("threads")
    for key, _shape in view.unknown_keys:
        head, _, tail = key.partition(" › ")
        touched.add(tail.split(" 第 ")[0] if head == "顶层" else head)
    for where, _what in view.missing_cells:
        touched.add(where.split(" 第 ")[0])
    return touched


@pytest.mark.parametrize("shape", sorted(SHAPES))
def test_every_top_level_key_is_either_read_or_named(work, shape):
    """**三种形状**的每一个顶层键：要么被读成内容，要么**被指名放弃**。

    这是"不静默丢"的硬版本。只看 `unknown_keys` 非空是不够的 —— 那只证明它报了几条，
    不证明它报了**全部**：那天正是"6 处 ValidationError"报得出来、6 卷内容却整个不见了。

    ⚠️ 三份都跑：证物那份走的是"读不懂"那一支（键靠 `missing_cells`/`unknown_keys` 交代），
    新本体那份走的是"读得懂"那一支（键靠行交代）—— 产地里两个分支，只量一份时另一份可以随便坏。
    """
    _write(work, SHAPES[shape])
    doc = json.loads((work / WB / "outline.json").read_text("utf-8"))

    expected = _top_level_values(doc) - SHELL_KEYS_WE_ALLOW
    touched = _keys_the_view_touched(read_outline_view(work))
    missing = expected - touched
    assert not missing, f"{shape}：这些顶层键既没读出来也没被指名放弃（静默丢）：{sorted(missing)}"


def _scalar_text(value) -> str:
    """判据**自己**的一套"这格能念成什么话"，故意不 import 产地那套。
    若拿产地的 `_text` 去算"盘上原话"，产地把那格改成什么样判据都会跟着认——
    尺子读被量对象的手，量出来的是手的长度（契约 21 那一族）。
    """
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, bool):
        return "是" if value else "否"
    if isinstance(value, (int, float)):
        return str(value)
    return ""


def _disk_phrases(value) -> set:
    """盘上出现过的每一段可念的话：标量原样，列表再带一份"按顿号接起来"的整串。"""
    out = set()
    if isinstance(value, dict):
        for v in value.values():
            out |= _disk_phrases(v)
    elif isinstance(value, list):
        parts = []
        for v in value:
            out |= _disk_phrases(v)
            t = _scalar_text(v)
            if t:
                parts.append(t)
        if parts:
            out.add("、".join(parts))
    else:
        t = _scalar_text(value)
        if t:
            out.add(t)
    return out


def _made_of_disk_phrases(text: str, phrases: set) -> bool:
    """这句话是否**只由盘上原话拼成**（允许的连接符只有空格与顿号）。"""
    if text in phrases:
        return True
    pieces = [p for p in re.split(r"[ 、]+", text) if p]
    return bool(pieces) and all(p in phrases for p in pieces)


def _all_texts(view: OutlineView) -> List[str]:
    """投影交出的**全部可读文本**，给"不许丢、不许造"两条判据用。"""
    out = []
    for row in (*view.events, *view.groups, *view.threads):
        out.append(row.id)
        out.append(row.label)
        out.extend(row.groups)
        out.extend(row.threads)
        out.extend(text for _k, _n, text in row.cells if text)
    return [t for t in out if t]


@pytest.mark.parametrize("shape", sorted(SHAPES))
def test_the_projection_invents_no_content(work, shape):
    """交出的每一段文本都必须**只由盘上的原话拼成** —— 这一刀不重新解释作者的字。

    为什么必须钉：把一份散形状落成"接/因/写/果/递"五格，最省事的写法就是让投影顺手编几句
    像样的话填进格子（模型当年就是这么造出那份文件的）。
    一旦投影开始造话，"这一格是作者写的还是系统猜的"就永久问不出来了。

    ⚠️ 量的是**盘上解析后的值**，不是那份文件的字节。原来拿 `text in raw` 量，
    在"列表按顿号接起来"这种情形上会假红 —— 字节里根本没有那串话，而话确实是盘上的话拼的。
    """
    _write(work, SHAPES[shape])
    doc = json.loads((work / WB / "outline.json").read_text("utf-8"))
    phrases = _disk_phrases(doc)

    for text in _all_texts(read_outline_view(work)):
        assert _made_of_disk_phrases(text, phrases), (
            f"{shape}：投影造了盘上没有的话：{text[:60]!r}"
        )


def test_a_cell_that_does_not_fit_a_row_is_named(work):
    """行内那一格装不下时**必须指名**，不许蒸发。

    顶层每个键要么读出来要么指名，我盯得死死的；而第 2 刀重读产地时，**往下走一层**
    正是最容易只留顶层那道闸的地方（`v2` 那个 `cost` 就是这一格）。
    """
    view = project_outline(MODEL_SHAPED)
    named = [k for k, _ in view.unknown_keys]
    assert any(k.endswith(" › cost") for k in named), (
        f"行内一格被静默吞了：{view.unknown_keys}"
    )


def test_a_plain_list_cell_is_read_not_dropped(work):
    """正例（上一条的另一半）：`groups: ["g_001","g_002"]` 这种**真字段**不许误报成"放不下"。

    没这条的话，上一条会被实现成"凡是列表一律丢"，那是把作者的归属标签整格抹掉，
    而报错那句还说得很像真话。
    """
    view = project_outline(MODEL_SHAPED)
    row = next(r for r in view.events if r.id == "ev_002")
    assert row.groups == ("g_001", "g_002"), row.groups
    assert row.threads == ("t_001",), row.threads
    assert "groups" not in [k for k, _ in view.unknown_keys]


# ═════════════════ ③ 本体自己那几条定形（换本体那天立的，得有家）═════════════════


#: 每一行上都有的元数据格（不是内容，所以不算进"几格"那笔账）
#: ⚠️ `proposed_edit`（v1.28 的待采纳改法）属于这一族而不是内容格：它说的不是"这一行写了什么"，
#: 而是"有人想改这一行、作者还没点头"。把它算进内容，`GROUP_CELLS` 那笔账就会多出一格
#: 谁都没在画布上看见的东西 —— 这条判据存在的理由正是"名单与模型不许各说一套"。
METADATA_CELLS = {"source", "adoption", "created_at", "updated_at", "proposed_edit"}


def test_the_four_tables_are_what_the_author_settled():
    """作者定形 v3：事件九格不变；分组内容格 = 目标 ＋ 押；线只有名字；边只有 from/to/main。

    这一条是那句决定的落点。软上限"不要"也在这里 —— 表里不许长出 `max_events` 之类
    由系统替作者判断"这一卷拖不拖"的格子。

    ⚠️ 分组那一格 2026-12-01 由 **1 格改口成 2 格**（spec §十三 本体总账，实施顺序 P3）：
    `goal`（方向）＋ `bet`（押：这一段读者在等什么）。同一口刻意**没有**加「爆」「果」——
    那两样能从成员场现算，能现算的就是投影，把投影当事实存是本仓点过名最多的那族病。
    所以这一条断的是**等集**而不是"只有目标"：多一格少一格都会红。

    ⚠️ 这里刻意量**两次**：先量产地那两份名单常量，再量**模型自己**的字段集。
    只量常量的话，有人往 `Group` 里加第二格而**不**把它挂进
    `GROUP_CELLS`，判据照样绿 —— 新字段在界面上看不见、在 `edit_world_bible` 里却是合法字段，
    两边各说一套。
    """
    assert GROUP_CELLS == (
        ("goal", "目标", "这一段要把故事推到哪儿、这一卷凭什么存在"),
        ("bet", "押", "这一段读者在等什么——你欠下的一次兑现；兑现它的那场就是「爆」"),
    )
    assert THREAD_NAME_CELL == ("name", "线名", "这条线跟踪的变化叫什么——人物弧 / 矛盾 / 伏笔")
    assert EVENT_CELLS == (
        ("happen", "写", "这一场实际发生了什么，一句话就够（唯一必填）"),
        ("conflict_shape", "冲突形态", "什么在挡着他、怎么挡——阻力长在哪儿"),
        ("choice_cost", "选择代价", "他为了往前走，交出了什么"),
        ("info_gap", "信息差", "谁知道、谁不知道——读者手里比哪个角色多一张牌"),
        ("hook_in", "进钩", "这一场凭什么把读者接住——接的是上一场留下的哪个问题"),
        ("hook_out", "出钩", "读者带着哪个没答的问题离开这一场——他就是靠这个往下翻"),
        ("emotion_beat", "情绪落点", "读完这一场读者该是什么感觉：爽 / 紧张 / 憋屈 / 期待，一个词"),
        ("setting_check", "设定校验", "这一场用到或守住了哪条设定——有没有跟自己前面写的打架"),
        ("foreshadow", "伏笔标记", "这一场挖的坑或填的坑——写明是哪一条，别只写「伏笔」"),
    )

    group_fields = set(Group.model_fields) - {"id", "name", "color"} - METADATA_CELLS
    assert group_fields == {k for k, _n, _h in GROUP_CELLS}, (
        f"分组那一格的内容字段是 {sorted(group_fields)}，名单里却是 {sorted(dict(GROUP_CELLS))}"
        " —— 有一边说了谎：作者定的是「目标 ＋ 押」两格（spec §十三 本体总账）"
    )
    # 「果」不许顺手补成第三格（§十三：先只加 1 格；将来加是"再挂一格"另立一口）
    assert "payoff" not in group_fields and "result" not in group_fields, sorted(group_fields)
    thread_fields = set(Thread.model_fields) - {"id", "name", "color"} - METADATA_CELLS
    assert thread_fields == set(), "线不该有内容格：名字在身份格里，颜色是展示属性"
    event_fields = set(OutlineEvent.model_fields) - {"id", "groups", "threads", "chapters"} - METADATA_CELLS
    assert event_fields == {k for k, _n, _h in EVENT_ROW_CELLS}, (
        f"事件那一格的字段是 {sorted(event_fields)}，名单里却是 {sorted(dict(EVENT_ROW_CELLS))}"
    )
    # 身份格（卡片名）在前、九格内容在后 —— 与分组同一条规矩
    assert EVENT_ROW_CELLS[0] == EVENT_NAME_CELL == (
        "label", "卡片名", "这张卡在你自己眼里叫什么——空着界面上显示「未命名」")
    assert EVENT_ROW_CELLS[1:] == EVENT_CELLS, "身份格把「九格内容」挤掉了"

    # 九格的中文名只念在**当前章那一场**的详情里；索引行只念「写」。
    # 所以"九个名字都在产区里"量的是 `cell_labels`，不是默认渲染那一段。
    labels = project_outline(MODEL_SHAPED).to_api()["cell_labels"]["events"]
    for _key, label, _hint in EVENT_CELLS:
        assert label in {c["label"] for c in labels}


def test_the_event_card_name_is_a_cell_on_the_screen_but_not_on_the_content_list():
    """事件卡片名**能显示、也能改** —— 它进 `cells`，但**不进**「九格内容」。

    作者 2026-11-06 要的是「事件卡片名称要提供更改能力」：卡头画 `label`（空着由界面给"未命名"占位），
    抽屉里第一格就是它，改它走条目级写通路（`label` 是普通模型字段，不是身份）。
    """
    view = project_outline(MODEL_SHAPED)
    by_id = {row.id: row for row in view.events}
    assert by_id["ev_001"].label == "采季站的冬天"
    assert [key for key, _n, _t in by_id["ev_001"].cells][0] == "label", "投影第一格不是卡片名"
    assert by_id["ev_001"].cells[0][2] == by_id["ev_001"].label, "身份格与 label 说的不是同一个字"

    # 没起名字的那一条：`label` 就是空的 —— **不拿 id 顶替**（作者界面上显示"未命名"）
    unnamed = project_outline({"events": [{"id": "ev_9", "happen": "还没起名的一场戏"}]})
    assert unnamed.events[0].label == "", unnamed.events[0]
    assert unnamed.events[0].id == "ev_9"

    labels = view.to_api()["cell_labels"]["events"]
    assert [c["key"] for c in labels][0] == "label"
    # agent 面把名字念在《》里，不再重复念「卡片名：」（与分组名同一条规矩）
    text = render_for_prompt(view)
    assert "《采季站的冬天》" in text, text
    assert "卡片名：" not in text, "agent 面把卡片名念了两遍"


def test_the_group_name_is_a_cell_on_the_screen_but_not_on_the_content_list():
    """分组名必须**能显示、也能改** —— 它进 `cells`，但**不进**「内容格」（那是目标 ＋ 押）。

    后端把名字放在 `label` 里，而画布只认 `cells` ⇒ 名字要进投影的 cells 才改得动。

    三条一起钉（少一条都会退回去）：
    · 投影那一行的**第一格**是 `name`，值是 `label` 同一个字；
    · `cell_labels["groups"]` **也**以它开头（格名只有一个产地，画布照它渲染）；
    · 它**不在** `GROUP_CELLS` 里 —— 那份名单仍然是作者的「内容格」（目标、押），
      而 agent 面不重复念它（名字已经念在 `《》` 里）。
    """
    view = project_outline(MODEL_SHAPED)
    assert GROUP_NAME_CELL[0] == "name" and GROUP_NAME_CELL[1] == "分组名"
    assert GROUP_ROW_CELLS[0] == GROUP_NAME_CELL
    assert GROUP_ROW_CELLS[1:] == GROUP_CELLS, "身份格把「内容格」挤掉了"

    for row in view.groups:
        assert [key for key, _n, _t in row.cells][0] == "name", row.id
        assert row.cells[0][2] == row.label, "身份格与 label 说的不是同一个字"

    labels = view.to_api()["cell_labels"]["groups"]
    # 正例锚：内容格还在（否则"第一格是 name"可以靠"只剩一格"通过）
    assert [c["key"] for c in labels] == ["name", "goal", "bet"]
    assert "分组名：" not in render_for_prompt(view), "agent 面把分组名念了两遍"


def test_the_three_things_we_deliberately_do_not_store():
    """三样**刻意不存**的东西，每样都付过账 —— 谁想加回来，先在这儿把账翻出来。

    · `order`：叙事顺序由 `edges` 的 `main` 边决定。存了就有"字段说 3、位置在 5"那一天。
    · 事件的 `title`：条目身份顺位是 name→title→id，多一个 `title` 就等于把身份改成标题，
      而作者书里「清场夜」「坠舰」真被用过两次 ⇒ fill 会串条。
    · 章号/章节区间：章号是**显示顺序的投影**，绑在大纲条目上就是第二个家。
      2026-11-24 作者开了绑章那一案，但只绑**身份**（`chapters` 存 `chapter_00042`），
      仍不许出现 `chapter`（单值显示号）或任何区间字段；显示名一律现算。
    分组/线也不装着事件（不存切点 ⇒ 归属是事件身上的 groups/threads 标签，现算）。
    """
    banned_common = {"order", "chapter", "chapter_range",
                     "start_chapter", "end_chapter", "title"}
    assert not banned_common & set(OutlineEvent.model_fields), \
        f"事件行加回了不该有的格子：{sorted(banned_common & set(OutlineEvent.model_fields))}"
    assert "chapters" in set(OutlineEvent.model_fields), \
        "绑章那一案已落地：事件卡片上要有一格 `chapters`（规范章身份列表）"
    for cls in (Group, Thread):
        assert "title" not in set(cls.model_fields) - {"name"}, \
            "分组/线的身份认的是 name；再开一格 title 就有两个名字"
        assert not {"events", "event_ids", "cut_point", "max_events"} & set(cls.model_fields), \
            "分组/线是平表，不装着事件、不存切点、不替作者管软上限"
    assert "in_volumes" not in set(OutlineEvent.model_fields), \
        "归属标签已经换成 groups/threads，旧键 in_volumes 不许回来"


def test_the_door_and_the_identity_field_agree_with_the_shape():
    """条目身份：事件/边认 `id`、分组/线认 `name` —— 四种落法必须是**现推**出来的，不是手抄的。"""
    entries = entry_collections("outline")
    assert set(entries) == {"events", "edges", "groups", "threads"}, entries
    assert identity_field(entries["events"]) == "id"
    assert identity_field(entries["edges"]) == "id"
    assert identity_field(entries["groups"]) == "name"
    assert identity_field(entries["threads"]) == "name"


def test_membership_is_a_label_with_no_cap_and_no_check(work):
    """作者定形「不限制可能更好」：归属是**标签式**——0 个、1 个或多个都行。

    反面是把它实现成"每条事件必须恰好属于一个分组/一条线"：那会把作者真正会写的东西
    （一条事件跨两个分组、一条还没定分组）当场判成读不懂。

    ⚠️ "没定"这一档要量**两种**写法：写空列表与**整格不写**都要是合法下落。
    """
    view = project_outline(MODEL_SHAPED)
    by_id = {r.id: r for r in view.events}
    assert by_id["ev_001"].groups == ("g_001",)
    assert by_id["ev_002"].groups == ("g_001", "g_002"), "跨分组的标签被截断成一个了"
    assert by_id["ev_002"].threads == ("t_001",), "线的标签没读出来"
    assert by_id["ev_003"].groups == (), "写了空列表的事件被演成了缺失"
    assert view.parsable, "标签式归属不该产生任何 ValidationError"

    # 同一件事的另一半：**这一格根本没写**（不是写了空列表）
    omitted = project_outline({"events": [{"id": "ev_9", "happen": "还没定分组的一步"}]})
    assert omitted.parsable, f"整格不写就被判成读不懂：{omitted.missing_cells}"
    assert omitted.events[0].groups == (), omitted.events[0]
    assert omitted.events[0].threads == (), omitted.events[0]


def test_only_happen_is_required(work):
    """九格里**只有「写」必填**：其余八格空着是常态（作者就是按格子往回填的）。

    这条同时是"不许把空格读成读不懂"的另一半：如果产地把空格补成猜出来的话，
    `invents_no_content` 会红；如果必填放宽到零格，`readiness` 会把空行算成内容。
    """
    assert project_outline({"events": [{"id": "e1", "happen": "只有这一格"}]}).parsable
    assert not project_outline({"events": [{"id": "e1", "hook_in": "少了 happen"}]}).parsable


# ═════════════════ ④ 两面分开（这一刀收平的那条不对称）═════════════════


def test_the_author_face_shows_pending_rows_and_the_agent_face_does_not(work):
    """同一份读数，**作者看得见全部、模型只看得见已采纳的**。

    换本体之前这里是反的：`edit_world_bible` 说"agent 读不到自己刚建的那条"，
    常驻段却把它原样念给模型看 —— 两句相反的话同时在场（N39 记的就是这个不对称）。
    """
    _write(work, MODEL_SHAPED)
    view = read_outline_view(work)

    author_ids = [e["id"] for e in view.to_api()["events"]]
    assert "ev_003" in author_ids, "作者照着这一屏打标，看不见待打标那条就等于没这个动作"
    assert view.pending_rows and len(view.pending_rows) == 1

    text = render_for_prompt(view)
    assert "ev_003" not in text and "清场夜" not in text, \
        f"agent 面把待打标那条念出去了：{text}"
    assert "ev_001" in text, f"已采纳的反而没念：{text}"


def test_the_agent_face_declares_what_it_hid(work):
    """藏起来要**申报**。不申报，模型会把"念到的三条"当成这本书的全部。"""
    _write(work, MODEL_SHAPED)
    text = render_for_prompt(read_outline_view(work))
    assert "还没被作者采纳" in text, text
    assert "另有 1 条" in text, f"数没对上：{text}"


def test_visibility_has_exactly_one_criterion(work):
    """可见性判据只有一个产地（`models.is_adopted`），这一层**不再判一遍**。

    ⚠️ 顺带钉住本刀踩过的那个坑：`adoption` 那一格必须是**枚举成员或 None**，不能是
    `"pending"` 字符串 —— `is_adopted` 用的是身份比较，`"pending" is not AdoptionState.PENDING`
    为真 ⇒ 一条待打标的会被当成已采纳念给模型，而在任何"顺手 == 比一下"的写法里看不见。
    """
    _write(work, MODEL_SHAPED)
    view = read_outline_view(work)
    for row in (*view.events, *view.groups, *view.threads):
        assert row.visible_to_agent == is_adopted(row), row.id
        assert row.adoption is None or isinstance(row.adoption, AdoptionState), (
            f"{row.id} 的采纳态是 {type(row.adoption).__name__}，不是枚举"
        )
    assert project_outline({}).to_api()["events"] == []

    # 反向自核：字符串那一支必须真能被这条尺子抓到（尺子自己要有正例）。
    pretend = OutlineRow(id="e", label="e", cells=(("happen", "写", "x"),),
                         adoption=AdoptionState.PENDING)
    assert not pretend.visible_to_agent


def test_blanks_stay_visible(work):
    """空着的格子留在 `cells` 里而不是滤掉：作者要的正是"这一行有九个格子、还缺哪几个"。"""
    view = project_outline(MODEL_SHAPED)
    row = next(r for r in view.events if r.id == "ev_002")
    assert len(row.cells) == len(EVENT_ROW_CELLS), "格子被滤掉了"
    assert row.blanks == ["选择代价", "信息差", "出钩", "情绪落点", "设定校验", "伏笔标记"], row.blanks


# ═════════════════ ⑤ 预算：整块要么全念要么不念 ═════════════════


def _rows_only(text: str) -> List[str]:
    """只留**行本体**：小标题（`【`）、免责声明（`…`）、申报（`⚠️`）、段标题都不算行。

    这些噪音是**后附**在段落尾巴上的，混进块里会让"紧版是整版的前缀"这句话
    去比一堆本来就不该比的东西。
    """
    out = []
    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith(("【", "…", "⚠️", "## ")):
            continue
        out.append(line)
    return out


def _records(text: str) -> List[List[str]]:
    """把段落切成**块**：凡 `· ` 开头的行起一块，属于它的缩进行跟着它。

    这是本判据唯一借用的格式事实，而它不是"渲染规则"而是"分段线"——
    产地改了槽的写法（`key：value` 改成别的）这条照样成立。
    """
    out: List[List[str]] = []
    for line in _rows_only(text):
        if line.lstrip().startswith("·") or not out:
            out.append([line])
        else:
            out[-1].append(line)
    return out


#: 产地那句申报的三个数（顺序就是句子里的顺序：总数在前，念到的与差写在后面）
_CLAIM = re.compile(r"能念的有 (\d+) 条，上面\*\*整条念全\*\*的有 (\d+) 条，还差 (\d+) 条")


@pytest.mark.parametrize("budget", [200, 400, 700, 1100])
def test_the_budget_never_cuts_a_row_in_half(work, budget):
    """截断只许发生在**块边界**上：紧版的每一块都必须与整版那一块**一字不差**。

    留下半块比不念更坏：卷那一块是三行，模型看到"《第3卷》＋他以为"却没有"卷末赌注"，
    它会以为这一卷的赌注就是它看到的那样，而那一格其实是被预算切掉的。

    ⚠️ 参照版**不预算**（`10**9`）：拿默认 1200 那份当"整版"比的是两个都被切过的读数，
    那句"整版那一块"就名不副实（这一族当年就是这么虚了一半，是探针量出来的）。
    """
    _write(work, BIG_OUTLINE)
    view = read_outline_view(work)
    whole = _records(render_for_prompt(view, budget=10 ** 9))
    cut = _records(render_for_prompt(view, budget=budget))

    assert len(cut) < len(whole), f"预算 {budget} 一块都没少 ⇒ 这条在空转"
    assert cut == whole[:len(cut)], (
        f"预算 {budget}：紧版第 {len(cut)} 块不是整版那一块 —— 有块被切了一半\n"
        + "\n".join(f"  紧 {a!r} | 整 {b!r}"
                    for a, b in zip(cut[-1], whole[len(cut) - 1]) if a != b)[:400]
    )
    tight = render_for_prompt(view, budget=budget)
    match = _CLAIM.search(tight)
    assert match, f"切掉了却不申报差额：{tight[-200:]}"
    total, listed, skipped = (int(g) for g in match.groups())
    assert listed + skipped == total, f"三个数自己就对不上：{listed}+{skipped}≠{total}"
    assert listed == len(cut), f"申报念到 {listed} 条，段落里出现 {len(cut)} 块"


@pytest.mark.parametrize("budget", [200, 400, 700, 1100])
def test_the_clipped_count_is_not_hand_written(work, budget):
    """申报那个数不许是手写的近似：它必须等于段落里**真出现**的行数。

    第 2 刀写产地时我自己就把"几物理行"与"几条大纲"混过一次（卷那一块是三行物理行）。
    混一次的后果是模型拿到一句差一点的假数，而它无法自查。

    ⚠️ 这条原来只跑**一个**预算（700），是变异 N15 告出来的：那份变异让截断可以发生在
    块中间，而 700 那一档恰好切在一条单行事件前面（半块那一档落在别个预算上）⇒
    这一条整个没看见。**单一取样点的计数判据等于赌那一刀正好落在这里**。
    现在四个预算都跑，与上一条同一组取样点。
    """
    _write(work, BIG_OUTLINE)
    view = read_outline_view(work)
    tight = render_for_prompt(view, budget=budget)
    claim = _CLAIM.search(tight)
    assert claim, f"预算 {budget}：切掉了却没有那句申报"
    listed = int(claim.group(2))

    rows = [ln for ln in _rows_only(tight) if ln.lstrip().startswith("·")]
    assert listed == len(rows), f"报 {listed} 条，段落里实际出现 {len(rows)} 行"
    known = {r.id for r in (*view.events, *view.groups, *view.threads)} \
        | {r.label for r in (*view.groups, *view.threads)}
    assert all(any(k and k in ln for k in known) for ln in rows), "段落里出现了投影没有的行"


def test_a_healthy_outline_never_clips_itself(work):
    """误报的另一半：正常长度的大纲不许念到一半就停 —— 那等于把防线用成了噪音。"""
    _write(work, MODEL_SHAPED)
    text = render_for_prompt(read_outline_view(work))
    assert "预算到这里" not in text, text


# ═════════════════ ⑥ 空与不空：三种"看不见"各说一句 ═════════════════


def test_no_file_is_not_the_same_as_an_unreadable_file(work):
    """`not exists` 与 `exists and not parsable` 是两件事，念出来的话也是两句。"""
    assert render_for_prompt(read_outline_view(work)) == "", "还没有这份文件 ⇒ 不该占预算"

    _write(work, ONLY_SELFDESC_OUTLINE)
    view = read_outline_view(work)
    text = render_for_prompt(view)
    assert "没有格子放" in text, f"有字但装不进格子的这一档没说：{text}"
    assert view.has_anything and not view.has_content, (
        "自述那一档既不许读成大纲，也不许演成什么都没有"
    )

    _write(work, EMPTY_OUTLINE)
    empty = read_outline_view(work)
    assert not empty.has_anything and not empty.has_content, \
        f"空壳被读成了内容：{empty.unknown_keys}"
    assert empty.unknown_keys == [], "外壳（版本号那几格）被当成模型外的内容指出来了"


def test_an_empty_outline_does_not_leave_a_dangling_heading(work):
    """读得懂、里面一条都没有 ⇒ **整段不出**，不许留一个光秃秃的 `## 创作大纲`。

    这不是洁癖，是本格被治过的那个形状的**镜像**：N47 的现场是"常驻段先说
    「内容见创作大纲那一节」，模型翻过去是空的"。今天这份空大纲如果只交出一个标题，
    那就是同一件谎的轻量版 —— 而它此刻就在作者盘上（清完旧大纲之后必然是这个形状），
    所以这条判据的夹具不是编的，是那一份。

    "还没有一条内容"这句话**仍然要说**，但它的家在 `foundation_section` 的 `empty` 那一支
    （那里有别的四格并排、有计数），不在这个段落里说第二遍 —— 一条事实一个家。
    """
    _write(work, EMPTY_OUTLINE)
    view = read_outline_view(work)
    assert view.exists and view.parsable
    assert render_for_prompt(view) == "", f"空大纲交出了这一段：{render_for_prompt(view)!r}"

    # 反面对照（上一条的正例）：只要**有**东西可念 —— 哪怕只是模型外的键 —— 就得有那一段
    _write(work, ONLY_SELFDESC_OUTLINE)
    assert "## 创作大纲" in render_for_prompt(read_outline_view(work))


# ═════════════════ ⑦ 界面这一侧：读的必须是投影的键 ═════════════════

PANEL = APP_ROOT.parent.parent / "frontend-electron" / "src" / "components" / "outline" / "OutlinePanel.tsx"
API_FILE = APP_ROOT.parent.parent / "frontend-electron" / "src" / "api" / "world-bible.api.ts"
TYPES_FILE = APP_ROOT.parent.parent / "frontend-electron" / "src" / "types" / "outline.types.ts"


def _code_only(src: str) -> str:
    """去掉注释再量（块注释与 `//` 行注释都去）。

    这条封法当年**先红在自己头上**：面板头部注释里写着它以前读什么键，那是真话，不是违规。
    尺子若把说明文字一并量进去，作者为了不红只能把真话删掉 —— 那是最坏的一种修法。
    第 2 刀重写类型文件时它**又红在自己头上一次**：那份注释里点着旧形状那一串键名，
    而"这些键不许再出现"用的是子串搜索 ⇒ 量注释的尺子等于在禁止记录理由。所以只量代码。
    """
    src = re.sub(r"/\*.*?\*/", "", src, flags=re.S)
    return re.sub(r"//[^\n]*", "", src)


def test_the_panel_reads_the_projection_keys_not_the_old_shape():
    """面板只许读投影**现在**交出的键。

    ⚠️ 这一条跟着本体换过一次名单：以前禁的是 `.arcs`（那时投影不交它），
    今天 `volumes` 反而是**内容面**、必须读；被禁的是那些第 2 刀已经不存在的东西
    （三层树的 `parts`/`top_rows`/`dropped_keys`/`plot_points`）。
    封法仍然量**动作**而不是变量名：只要出现对这些键的读取就红，无所谓挂在谁身上。
    """
    src = _code_only(require_frontend_text(PANEL, "大纲面板"))

    forbidden = (r"\.arcs\b", r"\.plot_points\b", r"\.parts\b", r"\.top_rows\b",
                 r"\.dropped_keys\b", r"\.row_count\b", r"\.meta\b", r"\.slots\b",
                 r"\.volumes\b", r"\.in_volumes\b")
    for pat in forbidden:
        assert re.search(pat, src) is None, f"面板还在读旧形状 {pat}：那一格已经没有了"
    for must in ("events", "edges", "groups", "threads", "missing_cells", "unknown_keys",
                 "parsable", "exists", "cell_labels"):
        assert must in src, f"投影交出 `{must}` 而面板没接：这一格的内容会在界面上凭空消失"


def test_the_cell_labels_are_not_copied_into_the_frontend():
    """中文格子名只有一个产地：后端随读数交 `cell_labels`，前端**不许再拼一份**。

    抄一份出去，改一处忘一处，作者看到的和模型看到的早晚分叉。
    """
    src = _code_only(require_frontend_text(PANEL, "大纲面板"))
    for label in ("冲突形态", "目标"):
        assert f'"{label}"' not in src and f"'{label}'" not in src, \
            f"面板里硬写了格子名 {label}：产地在后端"


def test_the_api_layer_unwraps_exactly_two_layers():
    """`.data.data` 剥两层：少剥一层会以同样的方式再骗一次。

    这不是格式洁癖，是本口那个病的另一半 —— 面板拿到 `{success,data}` 时，
    `view.exists` 是 `undefined`（falsy），界面就会对着一部有 6 卷的书说"还没有大纲文件"。
    """
    src = require_frontend_text(API_FILE, "大纲的 api 层")
    block = src[src.index("async getOutline"):src.index("async getOutline") + 700]
    assert "response.data.data" in block, f"只剥了一层（或剥过头）：{block[:200]}"
    assert "Promise<OutlineView>" in block, "getOutline 没标明交回的是投影，接口就成了口头约定"


def test_the_types_declare_the_new_shape():
    """前端的类型必须声明**新本体**那两面：漏一格，界面上那一格就是 `undefined` 而不是"缺"。"""
    src = _code_only(require_frontend_text(TYPES_FILE, "大纲的类型文件"))
    for must in ("events", "edges", "groups", "threads", "missing_cells", "unknown_keys", "cell_labels"):
        assert must in src, f"类型里没有 {must}：面板读它等于读一个口头约定"
    for gone in ("plot_points", "dropped_keys", "top_rows", "volumes", "in_volumes"):
        assert gone not in src, f"类型还留着旧形状的 {gone}：TS 会让面板继续读一个恒空的键"


def test_the_panel_promises_nothing_it_cannot_do():
    """这块**只读列表**仍然不许摆出能改的姿态，而它必须把能改的地方指出去。

    旧面板带新建篇章、双击改标题、删除三套动作，走的六条子路由第 2 刀整条撤了。
    摆着它们等于让作者点一次失败一次，还以为是自己的操作有问题。

    ⚠️ **2026-11-03 同日改判过一次，这里记第二次**：
    · 第一次（第 2 刀）钉的是「面板只能看不能改」这句话必须在场 —— 那时全仓没有编辑口；
    · 现在画布那一刀把编辑口做出来了（`components/outline/canvas/`），那句实话随之过期，
      留着它就是**界面自己说假话**。所以正面钉两件事：
      ① 这块面板自己**一个写请求都不发**（旧那批方法名 + 画布那条 `patchEntry` 都不许出现在这里），
      ② 它得把作者引到真能改的那一屏去（「画布」那枚按钮与它的文案）。
    画布那一侧的射程由 `test_the_canvas_never_rebuilds_the_whole_document` 与
    `test_frontend_bible_routes.py::test_the_sealed_grids_are_exactly_the_five_the_panel_offers` 各钉一头。
    """
    src = _code_only(require_frontend_text(PANEL, "大纲面板"))
    for forbidden in ("createArc", "updateArc", "deleteArc", "createPlotPoint",
                      "updateOutline", "patchEntry", "saveOutline"):
        assert forbidden not in src, f"这块只读列表还在调 {forbidden}：它不该发写请求"
    assert re.search(r"onClick=\{onOpenCanvas\}", src), (
        "面板没把「画布」那枚按钮接到真能改的地方 —— 作者只能以为这里就是不能改。"
        "⚠️ 这里必须匹配**按钮那一次接线**，不是文件里出现过 `onOpenCanvas` 这个字样："
        "props 的类型声明里天然就有它，那种断言把 onClick 换成别的方法照样绿（本口变异 c19 抓的正是这个）"
    )
    assert "画布" in src, "同上：指路的话要说人话，别让作者猜那一屏叫什么"
    assert "只能看不能改" not in src, (
        "这句已经过期了：画布能做逐条编辑，这里再写它就是在自己脸上说谎"
    )


# ═════════════════ ⑧ 产地与端点的面 ═════════════════


def test_the_endpoint_serves_exactly_the_projections_face(work):
    """端点交出的**面**必须就是投影的面：不许它自己再拼一遍，也不许少带真话那几格。

    `exists / parsable / missing_cells / unknown_keys` 这几格是"界面能说真话"的依据——
    面板画不出"这些内容我放不进任何格子"，就等于没说。
    """
    _write(work, MODEL_SHAPED)
    served = asyncio.run(get_outline(project_path=str(work), current_user=None, _=None))
    face = set(read_outline_view(work).to_api())

    assert set(served.data) == face, (
        f"端点与产地交的面不一致 —— 少的那部分是界面读不到的真话，"
        f"多的那部分是端点自己造的：少={face - set(served.data)} 多={set(served.data) - face}"
    )
    for must in ("exists", "parsable", "missing_cells", "unknown_keys",
                 "events", "edges", "groups", "threads", "cell_labels"):
        assert must in served.data, f"真话那一格被丢了：{must}"


# ═════════════════ ⑨ 产地唯一 ═════════════════
#
# 「除产地与写盘那一处，不许再有第二处去开这份文件」这条**已有家**：
# `test_project_structure.py::test_the_outline_lives_in_exactly_one_place`（AST 量字符串常量，
# 比在本文件里做子串搜索强）。这一刀之后那边的名单换过一次：`builtin.py` 撤下、
# `outline_view.py` 补上——那是这条判据第一次**因本产地而搬家**，缘由写在那条的 docstring 里。
# 此处不重抄一遍弱版本：一条规则两个家，改一次要红两处，早晚会只改一处。


def test_the_other_four_partitions_are_untouched():
    """这一刀只动大纲。另外四格资产的读路必须一行没改 —— 别借"换本体"顺手把五格一起重做
    （那是把一场统一重构塞进另一条射程，v1.10 那条立场）。"""
    assert set(ASSET_MODULES) == {"characters", "conflicts", "foreshadowing",
                                  "worldbuilding", "outline"}
    src = (APP_ROOT / "services/world_bible/manager.py").read_text("utf-8")
    # 量的是**动作**不是词：manager 的注释里现在会提 `outline_view`（说清降级为什么可以留着），
    # 那不该判红；真正不许的是它去 import 投影 —— 那等于把降级那一支换掉。
    imported = []
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.ImportFrom) and node.module and "outline_view" in node.module:
            imported.append(node.module)
        if isinstance(node, ast.Import):
            imported.extend(a.name for a in node.names if "outline_view" in a.name)
    assert not imported, f"manager 把投影拖进来了（降级那一支被换掉）：{imported}"


# ═════════════════ ⑩ 绑章：事件卡片上的一格，与"读得懂整张图" ═════════════════


def test_chapters_take_canonical_identity_only():
    """`chapters` 只收规范章身份：显示号、缩写、文件路径一律拒。

    为什么不"顺手归一"：删过章的书里，作者嘴里的「第3章」与 `chapter_00003` 不相等
    （`chapter_identity` 的注释里那本实测是 `chapter_00014`）。猜一次就把这一场挂到一个
    这本里不存在的章上，而且读起来完全正常。
    """
    from pydantic import ValidationError

    event = OutlineEvent(
        id="ev_1", happen="x",
        chapters=["chapter_00003", "chapter_00003", " chapter_00004 "],
    )
    assert event.chapters == ["chapter_00003", "chapter_00004"], "重复与首尾空白没被归一"

    for bad in (["第3章"], ["chapter_3"], [3], ["chapter_00000"],
                ["chapters/chapter_00003.md"]):
        with pytest.raises(ValidationError):
            OutlineEvent(id="ev_1", happen="x", chapters=bad)


def test_the_agent_face_lists_events_in_real_main_order_not_file_order():
    """主线顺序由 `main` 边决定，**不是列表顺序**；支线场与支线边也要念到。

    旧渲染的标题写着「主线顺序」，实际按数组顺序念 —— 这一条量的是那个谎不再出现。
    """
    raw = {
        "events": [
            {"id": "ev_b", "happen": "B"},
            {"id": "ev_a", "happen": "A"},
            {"id": "ev_c", "happen": "C"},
            {"id": "ev_d", "happen": "支线那一场"},
        ],
        "edges": [
            {"id": "e1", "from_id": "ev_a", "to_id": "ev_b", "main": True},
            {"id": "e2", "from_id": "ev_b", "to_id": "ev_c", "main": True},
            {"id": "e3", "from_id": "ev_a", "to_id": "ev_d", "main": False},
        ],
    }
    view = project_outline(raw)
    assert view.main_chains() == [["ev_a", "ev_b", "ev_c"]]

    text = render_for_prompt(view)
    assert text.index("ev_a") < text.index("ev_b") < text.index("ev_c"), (
        "念出来的顺序不是主线顺序：" + text)
    assert "【主线之外】" in text and "ev_d" in text, f"支线场被漏掉：{text}"
    assert "【支线因果】ev_a → ev_d" in text, f"支线边没念：{text}"
    assert "主线顺序" not in text, "标题又在说那句按数组顺序念的假话"


def test_by_chapter_finds_main_and_branch_events():
    """按章反查：主线上的排在前面，主线外的也找得到（它们是"这一章写了什么"的一部分）。"""
    raw = {
        "events": [
            {"id": "ev_a", "happen": "A", "chapters": ["chapter_00003"]},
            {"id": "ev_b", "happen": "B", "chapters": ["chapter_00003"]},
            {"id": "ev_c", "happen": "C"},
        ],
        "edges": [
            {"id": "e1", "from_id": "ev_a", "to_id": "ev_b", "main": True},
            {"id": "e2", "from_id": "ev_a", "to_id": "ev_c", "main": False},
        ],
    }
    view = project_outline(raw)
    assert [r.id for r in view.by_chapter("chapter_00003")] == ["ev_a", "ev_b"]
    assert [r.id for r in view.by_chapter("chapter_00099")] == []


def test_the_current_chapter_gets_the_full_card_and_its_neighbours():
    """当前章那一场：九格全念 + 主线前后继；其余场只有一行索引。"""
    raw = {
        "events": [
            {"id": "ev_a", "label": "开场", "chapters": ["chapter_00003"],
             "happen": "开场发生的事", "hook_out": "留下的钩子"},
            {"id": "ev_b", "label": "下一场", "happen": "下一场发生的事",
             "hook_in": "接住的钩子"},
        ],
        "edges": [{"id": "e1", "from_id": "ev_a", "to_id": "ev_b", "main": True}],
    }
    view = project_outline(raw, {"chapter_00003": "第3章「清场夜」"})
    text = render_for_prompt(view, current_chapter="chapter_00003")

    assert "当前章：第3章「清场夜」（chapter_00003）" in text, text
    assert "【当前章这一场】" in text
    assert "还缺：" in text, "当前章那张卡没有把空着的格子说出来"
    assert "下一场：ev_b《下一场》 进钩：接住的钩子" in text, text


def test_a_deleted_chapter_is_named_as_such_not_hidden():
    """章被删了：引用**不自动摘**（资产的只标不改），读侧如实说"已不在书里"。"""
    raw = {"events": [{"id": "ev_a", "happen": "A", "chapters": ["chapter_00009"]}]}
    view = project_outline(raw, {"chapter_00003": "第3章「清场夜」"})
    text = render_for_prompt(view)
    assert "chapter_00009（已不在书里）" in text, text


def test_unbound_is_not_unwritten():
    """老书没有绑定：空 = 没有记录，**不许被念成"还没写"**。"""
    text = render_for_prompt(project_outline(MODEL_SHAPED))
    assert "【未标章】" in text and "不等于还没写" in text, text


def test_the_api_carries_chapters_and_display_names():
    """作者面：事件带 `chapters`（身份），顶层带章名映射（显示名只有一个产地）。"""
    raw = {"events": [{"id": "ev_a", "happen": "A", "chapters": ["chapter_00003"]}]}
    api = project_outline(raw, {"chapter_00003": "第3章「清场夜」"}).to_api()
    assert api["events"][0]["chapters"] == ["chapter_00003"]
    assert api["chapter_labels"] == {"chapter_00003": "第3章「清场夜」"}


# ═════════════════ ⑪ 空壳折叠（spec §十二 缺 2 · 实施顺序 P1）═════════════════
#
# 起点不是"段太长"，是**长的那一段里没有一句剧情**：作者那本真书 8 章正文、32 条未回收
# 伏笔，而大纲常驻段 316 字全是「这一格还空着」——每轮都付，按 518 发请求摊出去是 16.4 万字。
# 治法只在注入侧（§十二 那张表的第二行）：**折的是空壳的数量，不是空壳的内容**。
# 于是这一族判据两半都得钉：折得掉（下面 ①②③），且折不错（④⑤⑥⑦）。
# 写侧一格都不拦 —— 「先占个位、回头再补」是正当意图，拦 `happen=""` 是惩罚作者的正常动作。

#: P1 的验收数（spec §十五 2）：316 → **≤ 120 字**，且「未标章」那一行**原样保留**。
P1_TARGET_CHARS = 120


def _bullet_rows(text: str) -> List[str]:
    return [ln for ln in text.splitlines() if ln.lstrip().startswith("·")]


def test_the_shell_criterion_is_content_cells_not_the_name():
    """空壳 = **内容格全空**，与"名字起没起"无关（名字是身份格，不是内容）。

    这条判的是折叠的**边界**，不是文案：`《先建后补》` 那张卡一格内容都没写，
    它就是空壳；反过来只要有一格写过字（哪怕只有 `hook_out`），它就不许被折掉。
    ⚠️ 只认真实存在的空白形态：`""` 与 `"   "` 都算没写（作者面写路守的是键存在，
    实测 `{"happen": "   "}` 照样落盘，见 spec §十五 4·B）。
    """
    view = project_outline(HALF_FILLED_SHAPE)
    by_id = {r.id: r for r in view.events}
    assert not event_is_shell(by_id["ev_001"]), "写过字的那场被判成空壳了"
    assert event_is_shell(by_id["ev_002"]), "没名字没内容的卡没被认成空壳"
    assert event_is_shell(by_id["ev_003"]), "起了名但内容格全空（含只填空白字符）也是空壳"

    groups = {r.label: r for r in view.groups}
    assert not group_is_shell(groups["第一卷"]), "填了目标的分组不许折"
    assert group_is_shell(groups["第二卷"]), "只起了名的分组没被认成空壳"


def test_the_real_book_shape_folds_into_one_line(work):
    """真书那份形状折完：字数达标、逐行 id 不念、三个数都还在。"""
    _write(work, REAL_BOOK_SHAPE)
    view = read_outline_view(work)
    text = render_for_prompt(view)

    assert "还空着" not in text, f"空壳还在逐行占行：{text}"
    assert "还没填" not in text, f"空目标还在逐行占行：{text}"
    assert "【空壳】" in text, text
    for claim in ("5 场", "4 个分组", "2 条线"):
        assert claim in text, f"汇总里没报出 {claim}：{text}"
    for shell_id in ("ev_001", "ev_005", "g_004", "t_002"):
        assert shell_id not in text, f"{shell_id} 还在逐行列 id"
    assert len(text) <= P1_TARGET_CHARS, f"P1 验收没过：{len(text)} 字 > {P1_TARGET_CHARS}\n{text}"


def test_the_unbound_declaration_survives_the_fold(work):
    """「未标章 5 场」那一行**必须原样留着**（spec §十五 2 的 P1 验收后半句）。

    折叠管的是"重复的行"，不是"申报"。把未标章一起折掉，模型就再也问不出
    "这五场还没落到章上"——那是 T6（写完对齐）唯一的落点。
    """
    _write(work, REAL_BOOK_SHAPE)
    text = render_for_prompt(read_outline_view(work))
    assert "【未标章】5 场（空 = 没有记录，**不等于还没写**）" in text, text


def test_the_fold_never_eats_a_cell_that_has_words(work):
    """反面对照（这一族最容易自我误伤）：**写过字的行一个字都不许少**。

    没有这一条，"折叠"就退化成"少说话"——产地可以靠把有内容的场也折掉来达成字数目标，
    而字数判据照样绿。所以这里断的是内容，不只是长度：当前章那场**九格里填过的每一格**
    都得还在，而三样空壳各自只留一个数。
    """
    _write(work, HALF_FILLED_SHAPE)
    view = read_outline_view(work)
    text = render_for_prompt(view, current_chapter="chapter_00008")

    assert "写：他当着全栈的面把名字划掉" in text, "有内容的场被折掉了"
    assert "出钩：为什么是他" in text, "填过的 hook_out 没了"
    assert "活着离开采季站" in text, "填了目标的分组被折掉了"
    assert "《主角弧线》｜t_001" in text, "挂了场的线被折掉了"
    # 断的是**行**：`· ` 那些是逐条念的条目。空壳可以在别人的"下一场"里被指到
    # （那是引用，不是占行），但不许自己占一行。
    rows = "\n".join(_bullet_rows(text))
    for folded in ("《第二卷》", "《空线》", "《先建后补》"):
        assert folded not in rows, f"{folded} 还逐行念着\n{rows}"
    assert not any(ln.lstrip().startswith(("· ev_002", "· ev_003"))
                   for ln in _bullet_rows(text)), rows
    assert "2 场只有占位没写内容" in text, text
    assert "1 个分组只起了名" in text, text
    assert "1 条线没有一场挂上" in text, text


def test_a_thread_is_judged_by_the_cards_on_it_not_by_its_name():
    """线的空壳判据是**有没有一场挂在它上面**——`Thread` 只有名字和颜色，内容在别的表里。

    这条同时钉住一个反例：作者新建一条线想接下来排场（正当动作），今天它一个字都不该念；
    而一旦有场挂上，它的名字就得回来（那是"这本书有几条线在跑"的唯一读数）。
    """
    bare = project_outline({"threads": [{"id": "t_001", "name": "主角弧线"}]})
    assert "1 条线没有一场挂上" in render_for_prompt(bare)
    assert "《主角弧线》" not in render_for_prompt(bare)

    attached = project_outline({
        "events": [{"id": "ev_001", "happen": "他登船", "threads": ["t_001"]}],
        "threads": [{"id": "t_001", "name": "主角弧线"}],
    })
    text = render_for_prompt(attached)
    assert "《主角弧线》｜t_001" in text, text
    assert "没有一场挂上" not in text, text


def test_all_shells_never_become_no_outline(work):
    """整份大纲都是空壳 ≠ 这本书没有大纲：数量要说，`has_content` 也不许翻。

    这一条与 ⑥ 那两条（`test_an_empty_outline_does_not_leave_a_dangling_heading`）是一对：
    真空大纲整段不出，**有壳有名字**的这份必须出、且必须说得出它有几场。
    """
    _write(work, REAL_BOOK_SHAPE)
    view = read_outline_view(work)
    assert view.has_content, "五张卡被折叠判成了没有内容"

    text = render_for_prompt(view)
    assert "已采纳 5 场" in text, text
    assert "这本书还没有" not in text and "没有大纲" not in text, text


def test_a_chapter_whose_cards_are_all_shells_says_so():
    """当前章标了场、但那些场全是空壳 ⇒ 说一句"还是空壳"，既不念九行空白，也不说"没排进大纲"。"""
    raw = {"events": [{"id": "ev_001", "happen": "", "chapters": ["chapter_00008"]},
                      {"id": "ev_002", "label": "占位", "happen": "",
                       "chapters": ["chapter_00008"]}]}
    view = project_outline(raw, {"chapter_00008": "第8章「清场夜」"})
    text = render_for_prompt(view, current_chapter="chapter_00008")

    assert "还是空壳" in text, text
    assert "还没有哪一场标了它" not in text, f"说了假话：这一章明明标了场\n{text}"
    assert "【当前章这一场】" not in text, f"空壳也念了九格：{text}"
    assert text.count("还缺：") == 0, text


#: 一份**空壳与内容混在一起、且长到必被切**的大纲：12 场有内容 + 7 场空壳 + 6 个只起名的分组。
#: 只跑纯空壳那份量不出这条（整段三行，永远切不到），只跑 `BIG_OUTLINE` 也量不出（它没有空壳）。
SHELLY_BIG = {
    "version": "3.0.0",
    "events": [
        {"id": f"ev_{i:03d}", "label": f"第{i}场", "groups": [f"g_{(i % 6) + 1:03d}"],
         "happen": f"这一场真的写了东西{i}",
         "hook_out": f"这一场留下的问号{i}"}
        for i in range(1, 13)
    ] + [{"id": f"ev_{i:03d}", "happen": ""} for i in range(13, 20)],
    "edges": [{"id": f"e_{i:03d}", "from_id": f"ev_{i:03d}", "to_id": f"ev_{i + 1:03d}",
               "main": True} for i in range(1, 12)],
    "groups": [{"id": f"g_{i:03d}", "name": f"第{i}卷", "goal": ""} for i in range(1, 7)],
    "threads": [{"id": "t_001", "name": "一条空线"}],
}


@pytest.mark.parametrize("budget", [150, 230, 320])
def test_the_folded_totals_still_add_up(budget):
    """**有空壳的大纲**也必须过那两条自洽判据：三个数对得上，且念到的行数与申报一致。

    分母若还按 `readable_*` 全量算，折掉的那几行就变成一句永远对不上的"还差 N 条"——
    模型据此以为剩下 N 条有内容，而它们其实只是占位。取样点跑三个，理由与
    `test_the_clipped_count_is_not_hand_written` 相同（单一取样点等于赌那一刀正好落在这里）。
    """
    view = project_outline(SHELLY_BIG)
    tight = render_for_prompt(view, budget=budget)
    claim = _CLAIM.search(tight)
    assert claim, f"预算 {budget}：切掉了却没有那句申报\n{tight[-240:]}"
    total, listed, skipped = (int(g) for g in claim.groups())
    assert listed + skipped == total, f"{listed}+{skipped}≠{total}"

    rows = _bullet_rows(tight)
    assert listed == len(rows), f"报念到 {listed} 条，段落里出现 {len(rows)} 行"
    # 空壳既不在分母里，也不该在行里冒出来
    assert not any("ev_01" in ln and "还空着" in ln for ln in rows), rows
    assert "7 场只有占位没写内容" in tight, tight
    assert "6 个分组只起了名" in tight, tight


# ═════════════════ ⑫ 分组那一格「押」（spec §十三 本体总账 · 实施顺序 P3）═════════════════
#
# 六型拆完之后「押·爆·果」是全同的，唯一在盘上**没有家**的是「押」——
# 目标说方向，`hook_out` 说单场的问号，没有任何一格说"这一段读者在等什么"。
# 所以 P3 只加这一格，且三件事必须同时钉住：它写得进去（①）、它与 P1 的折叠判据不打架（②）、
# 它没有长成第五张表、也没被搬去线（③）。§十三 那条红线是这口的**存在理由**，不只是注释。

#: 「押」这一格的显示名（验收数：`cell_labels` 里念得出「押」）
BET_LABEL = "押"


def test_the_bet_is_writable_through_the_same_door_as_the_goal(work):
    """`bet` 是分组的一格**内容**：作者面写得进去，投影念得回同一个字，且不进 `unknown_keys`。

    ⚠️ 带一条反向自核：模型外那个键必须**仍然被拒** —— 否则"写得进去"这条绿
    可能只是"这一层什么都不拦"，而那是 N55 那一族（画布上看得见却改不动）的反面。
    """
    assert "bet" in editable_fields("groups"), "作者面不认这一格：画布上它改不动"

    wb = WorldBibleManager.get_instance(work)
    apply_outline_edit(wb, "groups", "create",
                       fields={"name": "长夜", "goal": "活着离开采季站", "bet": "读者等他当众说破"})
    wb.save_module("outline")

    view = read_outline_view(work)
    row = view.groups[0]
    cells = {key: (name, text) for key, name, text in row.cells}
    assert cells["bet"] == (BET_LABEL, "读者等他当众说破"), row.cells
    assert cells["goal"][1] == "活着离开采季站", row.cells
    assert "bet" not in [k for k, _ in view.unknown_keys], view.unknown_keys
    # 作者面：那一格带中文名交给前端，前端不许自己拼第二份（`GROUP_CELLS` 是唯一产地）
    api = view.to_api()
    assert {"key": "bet", "label": BET_LABEL} in [
        {k: v for k, v in c.items() if k in ("key", "label")} for c in api["cell_labels"]["groups"]]

    with pytest.raises(OutlineEditError):
        apply_outline_edit(wb, "groups", "update", entry_id=row.id, fields={"doom": "模型外的一格"})


def test_a_group_that_only_has_a_bet_is_not_an_empty_shell(work):
    """P1 与 P3 的交界：目标还空着、**押已经写了** ⇒ 这一行有内容，不许被折成一个数。

    折叠的判据是"内容格全空"，而内容格今天从一格变成两格 —— 这条判据钉的是
    那次改口**没有顺手把折叠判据改成"目标没填就算空壳"**（那样一折，作者刚写下的
    那句押就从每一轮的上下文里消失了，而这正是 P1 要避免的那种损失）。
    """
    _write(work, {"groups": [{"id": "g_001", "name": "长夜", "goal": "", "bet": "读者等他当众说破"}]})
    view = read_outline_view(work)
    assert not group_is_shell(view.groups[0]), "只填了押的分组被判成空壳，那句押就不进上下文了"

    text = render_for_prompt(view)
    assert "押：读者等他当众说破" in text, text
    assert "目标：（还没填）" in text, f"空格子不许被折掉 —— 那是作者要补的下家\n{text}"
    assert "个分组只起了名" not in text, text


def test_the_debt_stays_a_projection_not_a_fifth_table():
    """「债」不建实体、不搬去线：它只是 `Group.bet` ＋ 事件那两格 ＋ 账本的**一种读法**。

    现跑三件：
    · `models` 里没有 `Debt` / `Bet` 这种新条目类，圣经仍是那五格；
    · `Thread` 身上没有 `bet` —— 押是**这一段自己的**属性，不是跨段轨迹（当初被搬走的是
      核心矛盾/情绪弧线/人物弧线，那三样确实跨段；把押也搬走，段就没账可对，
      P6 那三条对账边当场失去左边）；
    · `Group` 的内容格仍是两格，没长出「爆」「果」。
    """
    invented = [n for n in vars(wb_models)
                if n.lower() in ("debt", "bet", "obligation") or n == "Debt"]
    assert not invented, f"「债」长成了一张新表：{invented}"
    assert set(ASSET_MODULES) == {"characters", "conflicts", "worldbuilding",
                                  "foreshadowing", "outline"}, ASSET_MODULES

    assert "bet" not in Thread.model_fields, "押被搬去线了（§十三：它是这一段自己的属性）"
    assert set(Group.model_fields) == {
        "id", "name", "color", "goal", "bet",
        "source", "adoption", "proposed_edit", "created_at", "updated_at"}, sorted(Group.model_fields)


# ═════════════════ ⑬ 每一格那句人话（2026-12-02：画布上「押」这类牌匾新人读不懂） ═════════════════
#
# 画布上那二十来个两三个字的格名（押 / 出钩 / 冲突形态 / 分组名…）说的是**这套本体的行话**，
# 不是作者会说的话。新作者打开画布看见「押」那一格，不知道它跟「目标」差在哪儿 ——
# 于是那一格恒空，而恒空的格子在 P1 那一口被折成一句申报，谁都看不见它欠着什么。
#
# 三条各防一种坏形状：
# ① 每一格都得带一句人话（漏一格就是又一枚"看不懂的牌匾"，正是 P3 加 `bet` 时的形状）；
# ② 那句人话与 guide §四 那张表**逐字**一致 —— 否则"文档讲一遍、界面讲一遍"就是两个产地，
#    而本仓为这类账付过的钱已经写满整页（P2 那口刚收的也是同一个词）；
# ③ hint **不进 agent 面**：模型那一侧已经付过两份学费（`models.py` 每格的中文说明 +
#    `bible_edit_tool` 那九条），再念一遍就是每轮白涨料 —— 而这条最容易在"顺手统一"时被破。

GUIDE_FILE = APP_ROOT.parent.parent / "docs" / "outline-canvas-guide.md"

#: 界面上看得见、也能改的每一格（身份格也算：它同样要填，也同样只有一块牌匾）
ALL_CELLS: List[Tuple[str, str, str]] = list(EVENT_ROW_CELLS) + list(GROUP_ROW_CELLS) + [THREAD_NAME_CELL]

#: 版面预算：抽屉里一格一行小灰字，超过这个数会把"正在填的那一格"挤出屏幕
HINT_MAX_CHARS = 40


def _cells_without_hint(cells) -> List[str]:
    return [f"{key}（{name}）" for key, name, hint in cells if not hint.strip()]


def _guide_section4() -> dict:
    """扫 guide §四 那张表：`key` → 「写什么」那一列（剥掉 markdown 的反引号与加粗）。"""
    text = GUIDE_FILE.read_text(encoding="utf-8")
    section = text.split("## 四、九格怎么写", 1)
    assert len(section) == 2, "guide 里那一节改了标题：这条对账的锚没了"
    body = section[1].split("\n## ", 1)[0]
    rows = {}
    for line in body.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 3 or not cells[0].startswith("`"):
            continue
        rows[cells[0].strip("`")] = cells[1].replace("*", "")
    return rows


def test_every_cell_carries_a_hint_in_plain_words():
    """三类实体的每一格都带着一句"这格在填什么"，且短到不挤版面。

    ⚠️ 带反向自核：把检查喂一份脏样本，它必须抓得到 —— 否则"零缺失"可能只是谓词写空了
    （本仓那条「没测到 ≠ 测到 0」的同一族）。
    """
    assert _cells_without_hint(ALL_CELLS) == [], "这些格子只有一块牌匾、没说清该填什么"
    # 身份格在前、内容格在后这条没被扩栏改坏（第三栏多了以后最容易在这里错位）
    assert EVENT_ROW_CELLS[1:] == EVENT_CELLS and GROUP_ROW_CELLS[1:] == GROUP_CELLS

    too_long = [(k, len(h)) for k, _n, h in ALL_CELLS if len(h) > HINT_MAX_CHARS]
    assert not too_long, f"这些 hint 长过版面预算（>{HINT_MAX_CHARS} 字）：{too_long}"

    # 反向自核：这一格漏了释义，上面那条就该抓
    assert _cells_without_hint([("x", "某格", ""), ("y", "某格 ", "   "), ("z", "某格", "有一句")]) == [
        "x（某格）", "y（某格 ）"], "检查本身写空了"


def test_the_hint_says_word_for_word_what_the_guide_says():
    """界面那句人话与 guide §四 那张表**逐字**相同 —— 一个概念不许有两个产地。

    文档改一个字而代码没跟上，界面上就说的是上一版的话；这正是本仓点过名最多的那族病
    （P2 那口收的「事件」也是同一个词在两处各有说法）。
    """
    table = _guide_section4()
    assert len(table) >= len(EVENT_CELLS), (
        f"只从 guide §四 扫到 {len(table)} 行：那张表改了形状，这条对账就成了空对空通过"
    )
    for key, name, hint in EVENT_CELLS:
        assert key in table, f"guide §四 少了 `{key}`（{name}）那一行"
        assert table[key] == hint, (
            f"`{key}`（{name}）界面上念「{hint}」，guide 里写「{table[key]}」—— 两处各说一套"
        )

    # 分组那两格也照同一把尺子（§四 末尾那两行散文式说明，取子串而不是整句）
    prose = GUIDE_FILE.read_text(encoding="utf-8").split("## 四、九格怎么写", 1)[1].split("\n## ", 1)[0]
    for key, name, hint in GROUP_CELLS:
        assert hint.split("——")[0].rstrip("；;") in prose or hint in prose, (
            f"guide §四 不再说 `{key}`（{name}）那句人话：{hint}"
        )


def test_the_hints_never_reach_the_model():
    """hint 只给作者看：注入段一个字都不念它 —— 模型那两份学费已经付过了。

    ⚠️ 这条的正例锚是"九格确实被念出来了"：夹具若整段没渲染，"文本里没有 hint"会以假绿通过
    （本仓那族「看不见 ≠ 没发生」的反面：**没渲染 ≠ 不需要**）。
    """
    view = project_outline({**MODEL_SHAPED, "events": [
        # 把那一场标上章：只有**当前章那一场**才九格全念，索引行只念「写」 ——
        # 拿默认那份去比，"没念 hint"会因为"整段九格都没念"而假绿。
        {**MODEL_SHAPED["events"][0], "chapters": ["chapter_00012"]},
        *MODEL_SHAPED["events"][1:],
    ]})
    text = render_for_prompt(view, current_chapter="chapter_00012")
    for name in ("冲突形态", "选择代价", "出钩", "情绪落点", "伏笔标记"):
        assert f"{name}：" in text, f"九格没被整段念出来（{name}）：下面的漏检断言就成了空对空"
    assert "目标：" in render_for_prompt(view), "分组那格连名字都不念，同上"
    leaked = [hint for _k, _n, hint in ALL_CELLS if hint in text]
    assert not leaked, f"hint 进了模型那一份（每轮白涨料）：{leaked}"

    api = view.to_api()
    for face in ("events", "groups", "threads"):
        assert all(set(c) == {"key", "label", "hint"} for c in api["cell_labels"][face]), (
            f"cell_labels[{face}] 的形状变了：界面拿不到 hint，或 hint 从第二条路进来"
        )
