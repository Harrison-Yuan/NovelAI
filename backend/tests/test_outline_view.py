"""大纲**读侧投影**（`world_bible/outline_view.py`）的判据。

起点是作者一句：「我现在没有编辑大纲和查看大纲的入口」。现跑之后那句要改口得更准：
入口（右工具条那枚、端点、面板组件）都在，是**从盘到界面这一条链上四处各说一套**：

```
storage._read_partition  : 盘上 6 卷缺 id/title ⇒ AuthorAssetUnreadable（12 处）  ← 这半是对的
manager._load            : 接住它 ⇒ 交回一份**空模型**，只落一行 warning
GET /api/outline         : 于是实答 volumes: []            ⇒ 面板画空态「点新建篇章开始规划」
outline_context_section  : 绕过模型自己 json.loads 走三层 ⇒ 渲染 0 字符，模型读不到大纲
builtin.foundation_section: 同一份文件被判成"有 6 条"，还写着"内容见「创作大纲」那一节"
```

⇒ 同一份 `outline.json` 在三个消费者那里得到**三种说法**，其中一处说"没有"、一处说"有 6 条"、
一处端出来是空的。本文件钉的是"只有一个产地"这件事，以及那个产地**不许犯的三种错**：
① 把读不懂演成没有（今天那个病）；② 演空的时候顺手把内容丢了；③ 为了好看重新解释作者写的字。

⚠️ 这里刻意**不**用真作品那 9136 字做夹具（判据要能自己跑），用的是
`test_asset_unreadable.py` 里那份**从真书缩出来的证物形状** `AGENT_INVENTED_OUTLINE`——
两处夹具同源，一处谎就两处红。
"""
import asyncio
import ast
import json
import re
from pathlib import Path
from typing import List

import pytest

from app.api.endpoints.outline import get_outline
from app.services.world_bible.assets import ASSET_MODULES
from app.services.world_bible.manager import WorldBibleManager
from app.services.world_bible.outline_view import (
    _SHELL_KEYS,
    OutlineView,
    project_outline,
    read_outline_view,
    render_for_prompt,
)
from tests.test_asset_unreadable import AGENT_INVENTED_OUTLINE, HEALTHY_OUTLINE

APP_ROOT = Path(__file__).resolve().parents[1] / "app"
WB = ".novelai/world_bible"

#: 一份空大纲（模型那份的骨架，一格内容都没有）
EMPTY_OUTLINE = {"version": "1.0.0", "updated_at": "2026-01-01T00:00:00", "volumes": []}

#: 系统**自己的**模型形状（`world_bible/models.py::Outline` 那三层）。
#: 它与作者那份自创形状必须都读得出来 —— 只调通一边，换本体那天另一边就空。
MODEL_NESTED = {
    "version": "1.0.0",
    "updated_at": "2026-11-02T10:00:00",
    "volumes": [
        {"id": "v1", "title": "第一卷", "description": "起步", "order": 1, "arcs": [
            {"id": "a1", "title": "第一篇", "description": "发报", "volume_id": "v1",
             "plot_points": [
                 {"id": "p1", "title": "采季", "description": "发报无回执",
                  "arc_id": "a1", "chapter_range": "1-5", "order": 1},
                 {"id": "p2", "title": "回潮", "description": "第一次代价",
                  "arc_id": "a1", "chapter_range": "6-11", "order": 2},
             ]},
        ]},
    ],
    "acts": [],
    "plot_threads": [],
}

#: 一份**自述填满、大纲为零**的文件。`EMPTY_OUTLINE` 那份只有外壳键，
#: 而外壳根本不进 `meta` ⇒ 拿它断"自述不算内容"是断在一份 `meta` 为空的样本上，
#: 那条错（`has_anything` 多带一个 `or self.meta`）当场测不出来（变异 M08 就是这么活的）。
ONLY_SELFDESC_OUTLINE = {
    "version": "1.0.0",
    "updated_at": "2026-11-02T00:00:00",
    "title": "长夜无疆",
    "logline": "一个在名单上被划掉的人",
    "theme": "谁有资格决定谁算存在",
    "target_feel": "冷、硬、具体",
    "volumes": [],
}

#: 一份**故意超出预算**的大纲（作者真书是 46 行 9136 字，判据里不能依赖那个文件）。
#: 预算那两条必须拿它跑：证物那份只有 6 行，紧版与整版一样长，判据就在空转
#: —— 这条今天真的空转过一次，是它自己告出来的。
BIG_OUTLINE = {
    "title": "长书",
    "logline": "一句话",
    "volumes": [
        {"no": i, "name": f"第{i}卷", "what_happens": "一件不可逆的事占了若干个字",
         "he_wants": "要的东西", "he_believes": "他以为", "he_loses": "代价",
         "end_bet": "卷末赌注", "opponent": "对手", "chapters": [i, i + 1, i + 2]}
        for i in range(1, 41)
    ],
}

#: 三份形状各代表一种来路：作者自创的扁平 6 卷、模型那份三层、能读出来的最小一份。
#: 「同一件事在每一层都要成立」这类判据一律**三份都跑**，只跑一份等于没跑。
SHAPES = {
    "作者自创那份": AGENT_INVENTED_OUTLINE,
    "模型那份三层": MODEL_NESTED,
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


def _row_texts(rows):
    out = []
    for r in rows:
        out.append(r.heading)
        out.append(r.text)
        out.extend(f"{k}={v}" for k, v in r.slots)
    return out


def _all_texts(view: OutlineView):
    """投影交出的**全部可读文本**，给"不许丢、不许造"两条判据用。"""
    out = [f"{k}={v}" for k, v in view.meta]
    for p in view.parts:
        out.append(p.title)
        out.extend(f"{k}={v}" for k, v in p.notes)
        out.extend(_row_texts(p.rows))
    out.extend(_row_texts(view.top_rows))
    return [t for t in out if t]


# ═════════════════ ① 读不懂不许演成没有（这整个产地的存在理由）═════════════════


def test_an_unreadable_outline_still_reaches_the_panel(work):
    """盘上那份模型读不进来，**界面照样必须拿到它**。

    反面就是今天：`GET /api/outline` 答 `volumes: []`，面板据此劝作者从零开始规划
    一部已经有六卷大纲的书 —— 他照点了，那六卷就是一次覆盖（写侧 409 只挡得住"没读进来
    就整份 PUT"，挡不住他先在空态上建立自己的信心）。
    """
    _write(work, AGENT_INVENTED_OUTLINE)
    view = read_outline_view(work)

    assert view.exists and view.parsable, "文件在、是合法 JSON ⇒ 不许走到'读不出来'那一支"
    assert view.row_count >= 6, f"六卷一行都没交出去：{view.row_count}"
    assert view.has_anything, "读不懂 ≠ 没有：这两态混起来就是本次那个病"


def test_the_endpoint_stops_serving_the_degraded_empty_model(work):
    """端点这一侧同一条：它以前交的是 `wb.outline.dict()`，也就是那份**空模型**。

    ⚠️ 这条与 `test_asset_unreadable.py::test_the_panel_sees_empty_without_crashing`
    是一对，不重复：那一条钉的是 `manager` 内部仍然演空（写侧防线要依赖它"没登记来源"），
    这一条钉的是**那条演空不许顺着端点漏到作者眼前**。两者同时成立才是这次改的口。
    """
    _write(work, AGENT_INVENTED_OUTLINE)
    body = WorldBibleManager.get_instance(work)
    assert body.outline.volumes == [], "manager 那一侧的降级不许动（写侧防线要它）"

    served = asyncio.run(get_outline(project_path=str(work), current_user=None, _=None))
    assert served.data["row_count"] >= 6, "端点把降级演到了作者眼前"
    assert served.data["parsable"] is True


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
    assert "读不出来" in text, f"模型那边只会看到空，看不出是没写还是没读进来：{text!r}"


# ═════════════════ ② 一格都不许多、都不许少（两侧名单求并集）═════════════════


def _top_level_values(doc):
    """顶层那些**确实写了东西**的键。空列表 / 空对象 / 空串本来就没有内容，
    要求它们"要么读出来要么指名"是逼产地为一格空话编个下落。"""
    return {
        k for k, v in doc.items()
        if not (v is None or v == [] or v == {}
                or (isinstance(v, str) and not v.strip()))
    }


def _scalar_text(value) -> str:
    """判据**自己**的一套"这格能念成什么话"，故意不 import 产地那套。
    若拿产地的 `_as_text` 去算"盘上原话"，产地把那格改成什么样判据都会跟着认——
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


#: 什么算"外壳"必须由判据自己钉死一份名单。产地的 `_SHELL_KEYS` 一旦被塞进一个内容键名
#: （哪天有人图省事把 `status` 之类加进去），那条键就会**既不被念也不被指名**，
#: 而"每个顶层键都要有下落"那条判据会跟着它一起闭嘴 —— 那是把漏洞写进尺子的定义里。
SHELL_KEYS_WE_ALLOW = {"id", "order", "version", "updated_at", "updated_by",
                       "created_at", "source", "volume_id", "arc_id"}


def test_what_counts_as_shell_is_declared_here_too():
    """产地的外壳名单不许悄悄变宽（见上面那段注释）。"""
    assert set(_SHELL_KEYS) <= SHELL_KEYS_WE_ALLOW, (
        f"产地把 {sorted(set(_SHELL_KEYS) - SHELL_KEYS_WE_ALLOW)} 当外壳跳过了——"
        "这些格子念出来是噪音还是丢了内容，得由这条判据说话，不能由产地单方认定"
    )


def _keys_the_view_touched(view: OutlineView) -> set:
    """投影**处理过**的顶层键：认成行的来源键、认成组的来历、自述里的键、被指名放弃的键。"""
    touched = {k for k, _ in view.meta}
    touched |= {r.from_key for r in view.top_rows}
    touched |= {p.origin for p in view.parts}
    touched |= {k.split(" 第 ")[0] for k, _ in view.dropped_keys}
    touched |= {k.split(" › ")[0] for k, _ in view.dropped_keys}
    return touched


@pytest.mark.parametrize("shape", sorted(SHAPES))
def test_every_top_level_key_is_either_read_or_named(work, shape):
    """**三种形状**的每一个顶层键：要么被读成内容，要么**被指名放弃**。

    这是"不静默丢"的硬版本。只看 `dropped_keys` 非空是不够的 —— 那只证明它报了几条，
    不证明它报了**全部**：今天正是"12 处 ValidationError"报得出来、6 卷内容却整个不见了。

    ⚠️ 三份都跑而不是只跑证物那份：作者那份是扁平的（顶层直接成行），模型那份套了三层
    （顶层只能成组）—— 两者走的是产地里**两个不同的分支**，只量一份时另一份可以随便坏。
    """
    _write(work, SHAPES[shape])
    doc = json.loads((work / WB / "outline.json").read_text("utf-8"))

    expected = _top_level_values(doc) - SHELL_KEYS_WE_ALLOW
    touched = _keys_the_view_touched(read_outline_view(work))
    missing = expected - touched
    assert not missing, f"{shape}：这些顶层键既没读出来也没被指名放弃（静默丢）：{sorted(missing)}"


@pytest.mark.parametrize("shape", sorted(SHAPES))
def test_the_projection_invents_no_content(work, shape):
    """交出的每一段文本都必须**只由盘上的原话拼成** —— 这一刀不重新解释作者的字。

    为什么必须钉：下一步要把这份自创形状迁成"接/因/写/果/递"五格，
    最省事的写法就是让投影顺手编几句像样的话填进格子（模型当年就是这么造出这份文件的）。
    一旦投影开始造话，"这行是作者写的还是系统猜的"就永久问不出来了。

    ⚠️ 量的是**盘上解析后的值**，不是那份文件的字节。原来我拿 `text in raw` 量，
    在"标题由两格拼成"（`chapter` + `title`）与"列表按顿号接起来"这两种情形上
    都会假红 —— 字节里根本没有那串话，而话确实是盘上的话拼的。
    """
    _write(work, SHAPES[shape])
    doc = json.loads((work / WB / "outline.json").read_text("utf-8"))
    phrases = _disk_phrases(doc)

    for text in _all_texts(read_outline_view(work)):
        head = text.split("=", 1)[-1] if "=" in text else text
        assert _made_of_disk_phrases(head, phrases), (
            f"{shape}：投影造了盘上没有的话：{head[:60]!r}"
        )


def test_the_models_own_shape_is_not_left_behind(work):
    """正例：系统自己那三层 `Volume → Arc → PlotPoint` 必须读得出组**和**行。

    ⚠️ 这条是今天写产地时**真的翻过一次**的地方：只拿真书那份自创形状调通了判据，
    现跑模型那三层却读出 0 行 —— 那等于第 2 刀一换本体，面板立刻又空一遍。
    **尺子只量一个形状，就是没量**（契约 37 那一族的镜像）。
    这里同时看 `part_count` 与 `row_count`：只要行数不为 0 而组数为 0，说明卷与篇章
    掉成了匿名行，作者一样看不出哪一行属于哪一卷。
    """
    _write(work, MODEL_NESTED)
    view = read_outline_view(work)
    assert view.part_count >= 2, f"卷与篇章没读成组：{view.part_count}"
    assert view.row_count >= 2, f"情节点没读成行：{view.row_count}"
    assert {p.depth for p in view.parts} == {0, 1}, (
        f"层级丢了，卷与篇章念成同级：{[(p.title, p.depth) for p in view.parts]}"
    )
    texts = _all_texts(view)
    assert any("采季" in t for t in texts), texts
    assert any("发报无回执" in t for t in texts), texts
    assert any("1-5" in t for t in texts), f"区间那一格没念出来（它不是外壳）：{texts}"


def test_a_title_is_not_smeared_with_the_machine_id(work):
    """`id` 不许混进标题：念出「采季 p1」这种半人半机器的名字，作者认不出是哪一行。"""
    view = project_outline(MODEL_NESTED)
    headings = [r.heading for p in view.parts for r in p.rows] + [
        r.heading for r in view.top_rows
    ]
    assert "采季" in headings, f"标题被污染或没读出来：{headings}"


def test_a_cell_that_does_not_fit_a_row_is_named(work):
    """行内那一格念不下来时（值是对象），**必须指名**，不许蒸发。

    这条是本口最后一处补上的洞：顶层每个键要么读出来要么指名，我盯得死死的；
    而 `slots` 那层原来把 dict 与列表值一并滤掉就完事了 —— **同一件病往下走一层就没闸**。
    作者那份真书里 `volumes[*].hard_numbers`、`protagonist_arc` 里再嵌一层，就是这个位置。
    """
    view = project_outline({"volume_1_chapters": [
        {"chapter": "第8章", "title": "回潮",
         "cost": {"灵石": 3, "里程": 40}},        # 一行念不下的一格
    ]})
    named = [k for k, _ in view.dropped_keys]
    assert any(k.endswith(" › cost") for k in named), (
        f"行内一格被静默吞了：dropped={view.dropped_keys} rows={view.top_rows}"
    )


def test_a_plain_list_cell_is_read_into_a_slot(work):
    """正例（上一条的另一半）：`[1,2,3]` 这种**散装标量列表**是能念的，不许误报成"放不下"。

    没这条的话，上一条会被实现成"凡是列表一律丢"，那是把作者写的区间整格抹掉，
    而报错那句还说得很像真话。
    """
    view = project_outline({"volumes": [
        {"name": "第一卷", "what_happens": "起步", "chapters": [1, 2, 3]}]})
    slots = {k: v for r in view.top_rows for k, v in r.slots}
    assert slots.get("chapters") == "1、2、3", (
        f"区间那格没读成槽：{slots} / dropped={view.dropped_keys}"
    )


def test_an_outline_with_only_metadata_is_not_read_as_filled(work):
    """正例（外壳与自述都不算内容）：**有自述、没大纲**的一份，不许报成"有内容"。

    没这条的话，"读不懂不许演空"会被实现成"什么都不演空"，
    于是新书第一次打开就被判成"你已经写了大纲"——那是 `readiness` 纪律 2 登记过的另一种谎。

    ⚠️ 这条今天换过夹具，缘由记在这：原来拿 `EMPTY_OUTLINE`（只有 version/updated_at）跑，
    而那两个键是外壳、根本不会进 `meta` ⇒ 样本里 `meta` 是**空的**，
    于是"把自述算成内容"这一类错误（`has_anything` 里多写一个 `or self.meta`）
    在这份夹具上**测不出来**（变异 M08 当场存活）。否定式断言必须有正例撑着：
    这里给一份自述填满、大纲为零的文件，让 `meta` 真的非空再断"不算有内容"。
    """
    _write(work, ONLY_SELFDESC_OUTLINE)
    view = read_outline_view(work)
    assert view.meta, "夹具失效：这份样本本来就是要拿来自述非空的"
    assert not view.has_anything, f"自述被读成了大纲内容：{view.meta} / {view.top_rows}"
    assert view.row_count == 0 and view.part_count == 0

    _write(work, EMPTY_OUTLINE)
    empty = read_outline_view(work)
    assert not empty.has_anything, f"空壳被读成了内容：{empty.meta} / {empty.top_rows}"
    assert empty.meta == [], (
        f"外壳被当成自述交出去了：{empty.meta} —— 这几格念给模型是纯噪音，"
        "而界面会画出一节「这份大纲的自述」里面全是版本号"
    )


def test_the_prompt_keeps_the_levels_apart():
    """层级要在段落里**看得出来**：篇章那一线必须比它所属的卷缩进更深。

    这条不是排版洁癖。`_collect_part` 是**扁平**交出所有组的（视图本来就是一条队列），
    所以"哪一行属于哪一卷"这件事在数据里只剩 `depth` 一个证据；渲染一旦把它抹平
    （我第一版顺手 `.strip()` 过，depth 那一整列当场白算），模型看到的就是一串同级要点，
    它会照着这个扁平序列安排章节，而作者写的是有层级的。
    """
    view = project_outline(MODEL_NESTED)
    lines = [ln for ln in render_for_prompt(view, budget=10 ** 6).splitlines() if ln.strip()]

    def indent_of(needle: str) -> int:
        for ln in lines:
            if needle in ln:
                return len(ln) - len(ln.lstrip())
        raise AssertionError(f"「{needle}」整段都没念出来：{lines}")

    assert indent_of("采季") > indent_of("第一卷"), (
        "情节点与卷念成同级 ⇒ 层级在段落里丢了，模型只能按扁平序列排章"
    )
    assert indent_of("第一篇") > indent_of("第一卷"), lines


# ═════════════════ ③ 预算：整行要么全念要么不念 ═════════════════


def _records(text: str) -> List[List[str]]:
    """把段落切成**块**：凡 `· ` 开头的行起一块，后面的缩进行归它。

    这是本判据唯一借用的格式事实，而它不是"渲染规则"而是"分段线"——
    产地改了槽的写法（`key：value` 改成别的）这条照样成立。
    """
    out: List[List[str]] = []
    for line in text.splitlines():
        if line.lstrip().startswith("·") or not out:
            out.append([line])
        else:
            out[-1].append(line)
    return out


def _drop_disclaimer(text: str) -> str:
    return "\n".join(
        line for line in text.splitlines()
        if "整行念全" not in line and "没有格子放" not in line
    )


@pytest.mark.parametrize("budget", [200, 400, 700, 1100])
def test_the_budget_never_cuts_a_row_in_half(work, budget):
    """截断只许发生在**块边界**上：紧版的每一块都必须与整版那一块**一字不差**。

    ⚠️ 这条今天换过判法，换的理由是**现跑量出来的**（`/tmp/n_probe_prefix.py`：把 M12b 那个
    "逐行 emit、放不下就停在半行"的变异同时喂给两种尺子；整版 = 不带预算的那一份，
    BIG 那份 40 行渲染成 645 物理行 / 82 块）：

    ```
    预算      旧尺子（行前缀）    新尺子（块前缀）   紧版最后那块
      200     放过（绿）          抓到（红）         第1卷 + 6 个槽（缺 chapters）
      400     放过（绿）          抓到（红）         第2卷 + 2 个槽
      700     放过（绿）          抓到（红）         第3卷 + 3 个槽
     1100     放过（绿）          抓到（红）         第4卷 + 1 个槽
    ```

    ⇒ "紧版是整版的**行**前缀"这句话**放过了半行**：一行被切成"标题 + 头几个槽"时，
    那几行仍老老实实排在整版最前面，前缀照样成立。块前缀抓得到（半行会让最后一块比
    整版那块短）。⚠️ 两处不许含糊：①这不等于"变异替我告出来的"—— M12 那组是在换了尺子
    之后才跑的，顺序反了就是编故事；②这个探针**第一版是拿默认预算 1200 当"整版"**的，
    那本身就被切过，读数是"两条都抓到"，看着像旧尺子够用 —— 换成不带预算的整版才量出
    上面这张表。**参照物自己得先是真的**，否则尺子比尺子比的是谁的刀口钝。

    留下半行比不念更坏：模型会以为这一卷的赌注就是它看到的那样，
    而那一格其实是被预算切掉的。
    """
    _write(work, BIG_OUTLINE)
    view = read_outline_view(work)
    # 参照版**不预算**（`10**9`）：拿默认 1200 那份当"整版"，比的是两个都被切过的读数，
    # 那句"整版那一块"就名不副实（这条今天就是这么虚了一半，是探针量出来的）。
    whole = _records(_drop_disclaimer(render_for_prompt(view, budget=10 ** 9)))
    cut = _records(_drop_disclaimer(render_for_prompt(view, budget=budget)))

    assert len(cut) < len(whole), f"预算 {budget} 一块都没少 ⇒ 这条在空转"
    assert cut == whole[:len(cut)], (
        f"预算 {budget}：紧版第 {len(cut)} 块不是整版那一块的前半截之外的东西 —— "
        "有行被切了一半\n"
        + "\n".join(f"  紧 {a!r} | 整 {b!r}"
                    for a, b in zip(cut[-1], whole[len(cut) - 1]) if a != b)[:400]
    )
    tight_text = render_for_prompt(view, budget=budget)
    if view.has_anything:
        assert "整行念全" in tight_text, "切掉了却不申报差额"
        claimed = int(tight_text.split("整行念全**的有 ")[1].split(" 行")[0])
        assert 0 <= claimed < view.row_count, (
            f"申报 {claimed}，总行 {view.row_count} —— 数对不上"
        )


def test_the_clipped_rows_are_exactly_the_ones_counted(work):
    """申报那个数不许是手写的近似：它必须等于段落里**真出现**的行数。

    今天我在产地里就把"几物理行"与"几行大纲"混过一次（分组头和槽行不是大纲的行）。
    混一次的后果是模型拿到一句差点的假数，而它无法自查。
    """
    _write(work, BIG_OUTLINE)
    view = read_outline_view(work)
    tight = render_for_prompt(view, budget=400)
    claimed = int(tight.split("整行念全**的有 ")[1].split(" 行")[0])

    # 数法：紧版里每一条 `· ` 开头的行，若它的正文能在投影里找到同名行 ⇒ 算一行大纲。
    known = {r.heading for r in view.top_rows} | {
        r.heading for p in view.parts for r in p.rows
    }
    hits = [
        line for line in tight.splitlines()
        if line.lstrip().startswith("·")
        and any(h and line.lstrip().lstrip("·").strip().startswith(h) for h in known)
    ]
    assert claimed == len(hits), f"报 {claimed} 行，段落里实际出现 {len(hits)} 行"


# ═════════════════ ④ 界面这一侧：读的必须是投影的键 ═════════════════

PANEL = APP_ROOT.parent.parent / "frontend-electron" / "src" / "components" / "outline" / "OutlinePanel.tsx"
API_FILE = APP_ROOT.parent.parent / "frontend-electron" / "src" / "api" / "world-bible.api.ts"


def _code_only(src: str) -> str:
    """去掉块注释再量。

    这条封条今天**先红在自己头上**：面板头部注释里写着"它以前读 `outline.arcs`"，
    那是真话，不是违规。尺子若把说明文字一并量进去，作者为了不红只能把真话删掉——
    那是最坏的一种修法。所以只量代码。
    """
    return re.sub(r"/\*.*?\*/", "", src, flags=re.S)


def test_the_panel_reads_the_projection_keys_not_the_models():
    """面板只许读投影交出的键。

    今天它是 `outline?.arcs` —— 那个键在**两层里都不存在**（后端包了一层
    `ApiResponse{success,data}`，模型那份顶层又叫 `volumes`），于是恒为 `undefined`、
    恒画空态。

    ⚠️ 这条封法量的是**动作**而不是那个变量名：第一版封的是 `outline?.arcs` 这个字面形状，
    变异一落（把状态改名成 `view` 再读 `.arcs`）就照样绿 —— 那等于封了个拼写。
    现在只要面板里出现 `.arcs` / `.volumes` 任一读取就红：投影**不交**这两个键，
    读了必空，无所谓它挂 in 谁身上。
    """
    if not PANEL.exists():
        pytest.skip(f"读不到面板（{PANEL}）——这条 skip 不是通过")
    src = _code_only(PANEL.read_text(encoding="utf-8"))

    assert re.search(r"\.(arcs|volumes)\b", src) is None, \
        "面板又在读 arcs/volumes：投影不交这两个键，读了恒空"
    for must in ("parts", "top_rows", "dropped_keys", "parsable", "exists"):
        assert must in src, f"投影交出 `{must}` 而面板没接：这一格的内容会在界面上凭空消失"
    assert "slots" in src, "槽没接 ⇒ 每卷那五格（他要/他以为/…）在界面上又没了"


def test_the_api_layer_unwraps_exactly_two_layers():
    """`.data.data` 剥两层：少剥一层会以同样的方式再骗一次。

    这条看着像格式洁癖，其实是本口那个病的另一半 —— 面板拿到 `{success,data}` 时，
    `view.exists` 是 `undefined`（falsy），界面就会对着一部有 6 卷的书说"还没有大纲文件"。
    """
    if not API_FILE.exists():
        pytest.skip(f"读不到 api 层（{API_FILE}）——这条 skip 不是通过")
    src = API_FILE.read_text(encoding="utf-8")
    block = src[src.index("async getOutline"):src.index("async getOutline") + 700]
    assert "response.data.data" in block, f"只剥了一层（或剥过头）：{block[:200]}"
    assert "Promise<OutlineView>" in block, "getOutline 没标明交回的是投影，接口就成了口头约定"


def test_the_panel_promises_nothing_it_cannot_do():
    """界面不许摆出"这里可以编辑"的姿态 —— 这一刀只做了读侧。

    旧面板带新建篇章、双击改标题、删除三套动作，走的三条路今天**全都通不了**
    （`POST /arcs` 缺必填 `volume_id` ⇒ 422；`PUT/DELETE /arcs/{id}` 的 id 投影根本不交）。
    摆着它们等于让作者点一次失败一次，还以为是自己的操作有问题。
    """
    if not PANEL.exists():
        pytest.skip("读不到面板——这条 skip 不是通过")
    src = PANEL.read_text(encoding="utf-8")
    for forbidden in ("createArc", "updateArc", "deleteArc", "createPlotPoint", "updateOutline"):
        assert forbidden not in src, f"面板还在调 {forbidden}：那条通路还没接，界面不该装作能改"
    assert "只能看不能改" in src, "读侧单独上线时，界面必须自己说清射程"


# ═════════════════ ⑤ 产地唯一 ═════════════════
#
# 「除产地与写盘那一处，不许再有第二处去开这份文件」这条**已有家**：
# `test_project_structure.py::test_the_outline_lives_in_exactly_one_place`（AST 量字符串常量，
# 比在本文件里做子串搜索强）。这一刀之后那边的名单换过一次：`builtin.py` 撤下、
# `outline_view.py` 补上——那是这条判据第一次**因本产地而搬家**，缘由写在那条的 docstring 里。
# 此处不重抄一遍弱版本：一条规则两个家，改一次要红两处，早晚会只改一处。


def test_the_endpoint_serves_exactly_the_projections_face(work):
    """端点交出的**面**必须就是投影的面：不许它自己再拼一遍，也不许少带真话那几格。

    `exists / parsable / dropped_keys` 三格是"界面能说真话"的依据 ——
    面板画不出"这些内容我放不进任何格子"，就等于没说。
    """
    _write(work, AGENT_INVENTED_OUTLINE)
    served = asyncio.run(get_outline(project_path=str(work), current_user=None, _=None))
    face = set(read_outline_view(work).to_api())

    assert set(served.data) == face, (
        f"端点与产地交的面不一致 —— 少的那部分是界面读不到的真话，"
        f"多的那部分是端点自己造的：少={face - set(served.data)} 多={set(served.data) - face}"
    )
    for must in ("exists", "parsable", "dropped_keys", "row_count"):
        assert must in served.data, f"真话那一格被丢了：{must}"


def test_the_other_four_partitions_are_untouched():
    """这一刀只动大纲。另外四格资产的读路必须一行没改 —— 别借"读不懂要如实说"
    顺手把五格一起重做（那是把一场统一重构塞进另一条射程，v1.10 那条立场）。"""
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
