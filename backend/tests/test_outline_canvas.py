"""大纲画布 ↔ 后端之间那条边（2026-11-03 画布那一刀的射程封条，同日组件化那一口改判）。

为什么这些判据住在后端而不是前端：它们量的不是"画布画得对不对"（那归前端化身测试
`src/components/outline/canvas/*.test.ts` 与 `src/components/outline/*.test.ts`），
而是**跨仓那几条边**与**组件与项目的边界**：

· 画布说它要动哪一格 —— 那个动作名必须由后端点头（两边各写一遍就会漂，
  与 `test_the_two_faces_share_one_collection_table` 同一个理由）；
· 画布不许绕过条目级通路去拼整份文档（那等于让"大纲的形状"在浏览器里有第二个家）；
· 展示层那个形状（坐标、折叠、视角）一个字节都不许走到这条边上 ——
  `outline_edit` 那侧有写侧闸门，这一侧钉的是"前端根本不发"；
· **组件化那一口新加的一条**：`canvas/` 那一目录**不许认识这个项目**。
  它一认识，作者要的"以后开源出去、项目里以组件形式调用"就是空话。
  这条用**双向**钉：组件目录里一个本体字面量都不许有，而胶水那一层必须**全都有** ——
  只钉一侧的话，扫描根写错了也会"通过"（本仓那一族假干净）。

⚠️ 全部**认动作不认文本提及**（`_code_only` 剥注释）：把调用删掉、注释留着，判据就该红。
这一条不是风格：第 2 刀的变异 `N23` 抓到的正是"判据读的文本里有产地现生成的一句"
（契约 44），而注释是最容易自己给自己作证的那一处。
"""
import re
from pathlib import Path

import pytest

from app.services.world_bible.outline_edit import ENTRY_ACTIONS
from tests.target_read import require_frontend_text

FRONTEND = Path(__file__).resolve().parents[2] / "frontend-electron" / "src"
CANVAS = FRONTEND / "components" / "outline" / "canvas"
OUTLINE = FRONTEND / "components" / "outline"
ELECTRON = FRONTEND.parent / "electron"
# 画布那扇窗口的根（与 `App.tsx` 平级：一扇窗口挂哪棵树由 `main.tsx` 读 hash 决定）
CANVAS_WINDOW = FRONTEND / "OutlineCanvasWindow.tsx"
# 那条 IPC 通道名（main / preload / lib 三处必须逐字一致）
OPEN_CANVAS_IPC = "open-outline-canvas-window"
CANVAS_ROUTE = "#/outline-canvas"

# 大纲本体的那些名字。它们**只许**出现在项目侧的胶水与插槽里。
ONTOLOGY = [
    "happen", "conflict_shape", "choice_cost", "info_gap", "hook_in", "hook_out",
    "emotion_beat", "setting_check", "foreshadow",
    "goal", "core_conflict", "emotion_arc", "character_arc", "in_volumes",
    "adoption", "pending", "approved", "volumes",
]

# 再窄一档：这些词**裸着出现**也算认识本体（`node.adoption` 这种属性读法不带引号，
# 只查字面量就放过它了）。`events` 与 `outline` 不在这一档里 —— 前者撞 DOM 的
# `KeyboardEvent`/`onClick` 那一族词根，后者是这块画布自己的名字（`OutlineCanvas`），
# 把它们列进来只会造出假红，而假红会把封条磨成噪音（本仓那一族教训）。
ONTOLOGY_BARE = [
    "happen", "conflict_shape", "choice_cost", "info_gap", "hook_in", "hook_out",
    "emotion_beat", "setting_check", "foreshadow",
    "goal", "core_conflict", "emotion_arc", "character_arc", "in_volumes",
    "adoption", "pending", "approved", "agent", "volume",
]


def _code_only(src: str) -> str:
    """只留代码：块注释与行注释都剥掉（认动作不认文本提及）。"""
    no_block = re.sub(r"/\*[\s\S]*?\*/", "", src)
    return re.sub(r"^\s*//.*$", "", no_block, flags=re.M)


def _read(path: Path) -> str:
    """契约 43 那批前端文件必须**在**；不在就是红（原先这里 skip，理由见 `tests/target_read.py`）。

    ⚠️ 原先那是一个叫 `_skip_if_absent` 的函数：读不到就 `pytest.skip`，理由还写着
    "这条 skip 不是通过"。话对，形状错——条件是"**仓里这个文件在不在**"，
    今天恒假；真触发那天（前端改名/搬目录）是整个文件的判据集体失声而套件照样念绿。
    函数名也不再留 `_skip_if_absent`：一个叫 skip 的东西不再 skip，
    等于把"这条判据会安静地失声"继续写在名字里。
    """
    return _code_only(require_frontend_text(path, "大纲画布（契约 43）那份前端文件"))


def _canvas_code(relative: str) -> str:
    return _read(CANVAS / relative)


def _frontend_code(relative: str) -> str:
    return _read(FRONTEND / relative)


def _canvas_sources() -> list[Path]:
    """组件目录里所有源文件（那份 CSS 也算：它里面写死一个 `happen` 同样是认识本体）。"""
    files = sorted(p for p in CANVAS.rglob("*") if p.suffix in {".ts", ".tsx", ".css"})
    assert len(files) >= 20, (
        f"`canvas/` 里只扫到 {len(files)} 只文件：目录被动过或扫描根写错了 —— "
        "这种时候『零本体词』那条判据是空对空通过，不是通过"
    )
    return files


# ═════════════ ① 两边共用那张动作表（现在分两头） ═════════════


def test_the_canvas_dispatches_exactly_the_actions_the_backend_recognises():
    """画布发出去的动作名必须**逐个**在后端 `ENTRY_ACTIONS` 里，且一个不多一个不少。

    这张表两边各抄一遍的坏形状很具体：前端多一个 `'rename'`，后端 400，
    而作者看到的是一句"操作失败"；前端少一个 `'delete'`，画布上删掉的那一条就再也落不了盘。

    ⚠️ 组件化之后这条边**换了产地**：那三个动作名仍住在组件里（那是它的能力清单），
    而"哪几列"的名字搬到了胶水 `outlineCanvasBridge.ts` —— 所以列名在这里核对的是**那一头**。
    """
    sent = set(re.findall(r"action:\s*'(\w+)'", _canvas_code("store/canvasCommands.ts")))
    assert sent == set(ENTRY_ACTIONS), (
        f"画布发的动作 {sorted(sent)} 与后端认的 {sorted(ENTRY_ACTIONS)} 不是一张清单"
    )

    bridge = _read(OUTLINE / "outlineCanvasBridge.ts")
    named = set(re.findall(r"'(events|edges|groups|threads|volumes|arcs|plot_points|parts|top_rows)'", bridge))
    assert named >= {"events", "edges", "groups", "threads"}, (
        f"四格里有一格没人点名了：{sorted(named)}"
    )
    # 旧形状的残留（`volumes`/`arcs`/`plot_points` 那种）一出现就该红 —— 它不是"多了一个可选值"，
    # 是那个已经撤掉的形状又从前端长回来。
    extra = named - {"events", "edges", "groups", "threads"}
    assert not extra, f"胶水点出了大纲没有的格：{sorted(extra)}"


# ═════════════ ② 组件不认识本体：双向钉 ═════════════


def test_the_canvas_directory_does_not_know_the_ontology():
    """`canvas/` 里（含它的化身测试）一个本体字面量都不许有。

    组件只认三个角色名（`event` / `group` / `thread`）、一份 `CanvasSchema`、一条 `WritePatch`。
    `happen` 是哪一格、归属那一格在补丁里叫什么、采纳态有几种 —— 那些全是胶水的事。
    这不是"整洁"问题：那些词一进来，这块画布就只能给这个工程用，
    而作者要的开源与"功能要和项目解耦"当场落空。
    """
    for path in _canvas_sources():
        code = _code_only(path.read_text(encoding="utf-8"))
        rel = path.relative_to(CANVAS).as_posix()
        for word in ONTOLOGY:
            assert f"'{word}'" not in code and f'"{word}"' not in code, (
                f"{rel} 的代码里出现了本体词 '{word}'"
            )
        for word in ONTOLOGY_BARE:
            # 裸着出现也算：`node.adoption`、`isPendingAdoption` 这种读法一个引号都没有，
            # 但它一样是在替组件回答"这一格是什么"
            assert not re.search(rf"\b{word}\b", code, flags=re.I), (
                f"{rel} 的代码里出现了本体词 {word}（裸写）：它就不通用了"
            )


def test_the_glue_layer_is_where_the_ontology_lives():
    """上面那条的**反面**：那些词必须在胶水与插槽里全都在场。

    只钉"组件里不许有"是不够的 —— 扫描根写错、文件被搬空、`rglob` 落空，
    都会得到一个漂亮的"零命中"（本仓那一族假干净）。这一条把参照物摆实：
    **逐只文件**点名它必须说出哪几个词，说少一个就是那条边没人接了。
    """
    must_name = {
        "outlineCanvasBridge.ts": ["happen", "name", "groups", "threads", "edges", "events", "adoption", "source"],
        "OutlineCanvasAdoption.tsx": ["adoption", "outline"],
        "canvasViewStorage.ts": ["outline-canvas"],
    }
    for name, words in must_name.items():
        code = _read(OUTLINE / name)
        for word in words:
            assert re.search(rf"\b{word}\b", code, flags=re.I), (
                f"{name} 不再点名 {word} 了：本体那一头没人接着说 —— 上面那条封条就是在空转"
            )


def test_the_canvas_cell_names_come_from_the_backend_projection():
    """画布**不许自带一份九格名单**，收起时画哪一格也不许它自己挑。

    格名与中文名的唯一产地是后端 `outline_view.EVENT_CELLS` / `GROUP_CELLS` / `THREAD_NAME_CELL`，
    经投影的 `cell_labels` 交给胶水、再由 `CanvasSchema` 注进组件。
    ⚠️ `headline` 那一处是**版面选择**而不是内容判断（事件收起时画唯一必填那格、
    分组/线画它们的名字），版面选择也是判断，所以点名钉住：只许这一处、各一次。
    """
    bridge = _read(OUTLINE / "outlineCanvasBridge.ts")
    assert re.findall(r"headline:\s*'(\w+)'", bridge) == ["happen", "name", "name"], (
        "收起时画哪一格必须恰好是那三格，且只在胶水里点名一次"
    )
    for key in ("conflict_shape", "choice_cost", "info_gap", "hook_in", "hook_out",
                "emotion_beat", "setting_check", "foreshadow",
                "goal", "core_conflict", "emotion_arc", "character_arc"):
        assert f"'{key}'" not in bridge, f"胶水自己点名的 {key}：那份名单的家在后端投影里"


def test_the_cell_hints_have_exactly_one_home_and_reach_the_screen():
    """每一格那句人话（「这一段读者在等什么」）**只有一个产地**，而它真到了作者眼前。

    2026-12-02 那一口给格名单加了第三栏 `hint`。加一栏最容易长的不是 bug，是**第二个产地**：
    组件里"顺手"写一句解释、胶水里写一句、面板再写一句 —— 三句迟早分叉，而画布上说的
    就不再是 guide §四 那句。所以两头钉：

    · **不许有第二个产地**：组件目录与胶水里都不许出现任何一句 hint 原文（逐字比对产地）；
    · **不许停在类型里**：`hint` 必须真被传下去并被画出来 —— 认的是**调用与渲染那两处形状**，
      不是文件里出现过 `hint` 这个字样（props 声明里天然就有它，那种断言把接线删掉照样绿）。

    ⚠️ 反向自核带在开头：产地那份若非空而扫描落空（目录被搬走），这条会以"零命中"假绿。
    """
    from app.services.world_bible.outline_view import (
        EVENT_ROW_CELLS,
        GROUP_ROW_CELLS,
        THREAD_NAME_CELL,
    )

    hints = [h for _k, _n, h in list(EVENT_ROW_CELLS) + list(GROUP_ROW_CELLS) + [THREAD_NAME_CELL] if h]
    assert len(hints) >= 12, f"产地只扫到 {len(hints)} 句释义：那张表改了形状，这条就是空对空通过"

    for label, path in [("胶水", OUTLINE / "outlineCanvasBridge.ts"), ("面板", OUTLINE / "OutlinePanel.tsx")]:
        code = _read(path)
        leaked = [h for h in hints if h in code]
        assert not leaked, f"{label} 里硬写了释义：{leaked} —— 产地在后端那张格名单里"
    for path in _canvas_sources():
        code = _code_only(path.read_text(encoding="utf-8"))
        leaked = [h for h in hints if h in code]
        assert not leaked, (
            f"{path.relative_to(CANVAS).as_posix()} 里出现了释义原文：组件从此只认本项目"
        )

    # 正面：一路接到屏幕上（三处各认一个形状）
    drawer = _canvas_code("nodes/NodeDrawer.tsx")
    assert drawer.count("hint={cell.hint}") == 1 and "hint={nameCell?.hint}" in drawer, (
        "抽屉不再把释义传给那一格：扩了第三栏而屏幕上仍然只有那块牌匾"
    )
    lane = _canvas_code("chrome/LanePanel.tsx")
    assert "hint={cell.hint}" in lane, "分组与线那一栏没传：「押」那一格仍然只写着「押」"
    field = _canvas_code("nodes/NodeField.tsx")
    assert re.search(r"\{hint && !collapsed && <span className=\"oc-cell-hint\">\{hint\}</span>\}", field), (
        "那一行小字没画（或画成了无条件的一行）：无释义的嵌入方会看到一行空灰字"
    )
    card = _canvas_code("nodes/NodeCard.tsx")
    assert "title={lead.hint || undefined}" in card, "卡上那句悬停没了：扫图时看不见格名是什么意思"

    css = require_frontend_text(CANVAS / "styles" / "outline-canvas.css", "画布组件那份 CSS")
    # ⚠️ 认的是**行首那条独立选择器**，不是子串：上一版写 `".oc-cell-hint" in css`，
    # 变异把那条规则改名成 `.oc-cell-hint-x {` 之后判据照样绿（子串还在）—— 那是自己给自己作证。
    assert re.search(r"^\.oc-cell-hint \{", css, re.M), (
        "那一行被画出来却没有它的样式：它会跟着正文的字号抢版面（改名或删掉都算没了）"
    )


# ═════════════ ③ 不许拼整份文档、不许绕过 api 层 ═════════════


def test_the_canvas_never_rebuilds_the_whole_document():
    """画布与胶水都只走条目级通路，**不许**碰整份 PUT。

    整份 PUT 要求前端把作者面投影（`cells` 数组、带中文名、不带 `source`）
    倒推回模型形状 —— 那等于在浏览器里再养一份大纲的形状，
    而第 0 刀付过账的那件事故（作者点一次保存丢 8 个键）正是这么来的。
    """
    for label, src in (
        ("组件", _canvas_code("store/canvasStore.ts")),
        ("命令", _canvas_code("store/canvasCommands.ts")),
        ("根组件", _canvas_code("OutlineCanvas.tsx")),
        ("胶水", _read(OUTLINE / "outlineCanvasBridge.ts")),
        ("窗口容器", _read(CANVAS_WINDOW)),
    ):
        for forbidden in ("updateOutline", "put('/api/outline'", "PUT /api/outline"):
            assert forbidden not in src, f"{label} 里出现了 {forbidden}：不该整份盖写"
    api = _frontend_code("api/world-bible.api.ts")
    assert "patchEntry" in api and "/api/outline/entry" in api, "条目级那只方法没接上：画布就没法落盘"


def test_the_canvas_is_the_reader_of_the_route_it_needs():
    """那两条端点必须有读者 —— 否则它们就是本仓批评过的那批零读者影子。

    ⚠️ 组件化之后读者的**形状**变了：组件自己一条 HTTP 都不调（它只有一条注入的 `onPatch`），
    真正打端点的是容器 + 胶水。所以这里钉的是"这一族文件里真的接上了"，
    而不是"画布里有 fetch"（那正是解耦要拆掉的东西）。
    """
    api = _frontend_code("api/world-bible.api.ts")
    assert re.search(r"apiClient\.post\(\s*'/api/outline/entry'", api), "api 层没在打那条端点"

    window = _read(CANVAS_WINDOW)
    assert "patchEntry" in window, "画布窗口没把写通路注进画布：作者每一次编辑都落不了盘"
    assert re.search(r"onPatch=\{write\}", window), "窗口没把那条写通路**接上**（声明不算，认动作）"

    adoption = _read(OUTLINE / "OutlineCanvasAdoption.tsx")
    assert "<AdoptionFlipButton" in adoption and 'grid="outline"' in adoption, (
        "第 29 格那枚按钮没接进画布的插槽：打标那扇门又回到作者够不着的地方"
    )
    assert "<AdoptionStateLine" in adoption, "节点卡底下那句状态话不见了"


# ═════════════ ④ 版面与按键的主人 ═════════════


def test_the_canvas_has_exactly_one_entry_and_it_is_a_separate_window():
    """画布只有一个入口（大纲面板头上那枚「画布」开的**独立窗口**），前两条通路必须撤干净。

    作者在同一天里改了两次版面，两次都记在这里，因为**留着旧通路才是那格债**：
    · 先要主区视图 ⇒ `currentView` 加过一档 `'outline-canvas'`；
    · 「画布使用弹窗形式，这样方便用户操作」⇒ 那一档整条撤、换 Radix 弹窗；
    · 「**我预期应该是以一个新窗口来展示大纲画布。这样才有更大更灵活的空间编辑大纲画布**」
      ⇒ 弹窗也撤了，画布住进一只真的 `BrowserWindow`。

    同一屏三条通路并存的话：其中一条改了快捷键/尺寸/头部说明，另两条不会跟着改，
    而作者只知道"我按那枚按钮出来的那张画布"。所以钉的是**只剩一条**：

    · 主编辑器那一棵树里不许再挂画布（`App.tsx` 不出现 `<OutlineCanvas`）；
    · 旧的两个容器文件都不许回来：`pages/OutlineCanvasPage.tsx`（主区那一版）与
      `components/outline/OutlineCanvasDialog.tsx`（弹窗那一版）；
    · `novel.store.ts` 的代码里不许有 `'outline-canvas'` 那一档（撤版面时漏撤它就是第二个家）；
    · 面板那枚按钮必须走注入的 `onOpenCanvas`，且不许自己切主区；
    · 画布窗口挂哪棵树由 `main.tsx` 读 hash 决定，且那一支**不挂 `App`**。
    """
    app = _frontend_code("App.tsx")
    assert "<OutlineCanvas" not in app, "主编辑器那棵树里还挂着画布 ⇒ 同一屏两个入口"
    assert "currentView === 'outline-canvas'" not in app, "主区里还留着画布那一档"
    # 版面收进工作台之后（bae39cb6c），那枚按钮住在 ToolWorkspace 里；App 只负责路由，
    # 不再直接持有开窗动作 —— 判据跟着入口搬家，但"只剩一条通路"这件事不变。
    workspace = _frontend_code("components/layout/ToolWorkspace.tsx")
    assert "openOutlineCanvasForWork(" in workspace, (
        "那枚按钮不再开窗口了（工作台这一头没接上）"
    )

    store = _frontend_code("stores/novel.store.ts")
    assert "'outline-canvas'" not in store, (
        "currentView 的类型里还留着画布那一档：三条入口早晚给出三张画布"
    )

    for gone in (FRONTEND / "pages" / "OutlineCanvasPage.tsx", OUTLINE / "OutlineCanvasDialog.tsx"):
        assert not gone.exists(), f"旧容器还在：{gone.name} —— 删掉它才叫换版面，留着它就是第二条通路"

    panel = _frontend_code("components/outline/OutlinePanel.tsx")
    assert re.search(r"onClick=\{onOpenCanvas\}", panel), (
        "面板那枚「画布」不再指路 ⇒ 作者只剩一块看得到动不了的字"
        "（匹配接线那一次，不是匹配类型声明里的那个字样 —— 后者恒真）"
    )
    assert "setCurrentView" not in panel, "面板自己去切主区了：入口的归属又长出第二处"

    root = _frontend_code("main.tsx")
    # 守的是"画布那一支不挂 `App`"，不是某一种换行/括号写法 ——
    # 原先钉 `route\.canvas \? <OutlineCanvasWindow … : <App />` 紧邻，画布窗口补上
    # `ToastContainer`/`FeedbackHost` 后被 fragment 包住，判红红的却不是封条要守的那件事。
    # 所以只看三元里 `?` 到 `<App />` 之间那一段：
    branch = re.search(r"route\.canvas\s*\?\s*(.*?)<App\s*/>", root, re.S)
    assert branch, (
        "`main.tsx` 不再按 hash 分叉 ⇒ 画布窗口会连编辑台外壳一起挂起来"
        "（两套启动副作用、两次『这本书归谁』）"
    )
    canvas_branch = branch.group(1)
    assert "<OutlineCanvasWindow" in canvas_branch, (
        "`route.canvas` 那一支没挂画布窗口，分叉形同虚设"
    )
    assert "<App" not in canvas_branch, (
        "画布那一支也挂了 `App` ⇒ 这扇窗得到第二个工作台"
    )


def test_the_canvas_window_lines_up_on_both_sides_of_the_bridge():
    """那条跨进程的边：路由串与 IPC 名必须**每一处逐字一致**，且画布窗口不许抢作品归属。

    三个名字（`#/outline-canvas`、`open-outline-canvas-window`、`openOutlineCanvasWindow`）
    各写一遍就会漂，而漂出来的现象是"那枚按钮按下去没反应"—— 最难查的一种失败：
    渲染进程以为成功了，主进程根本没收到，两边都不报错。

    ⚠️ "一作品一窗口"那条既有规矩在这里被**抄了一遍**（`canvasWindows`），抄就得对上：
    已有窗口就调到前台，而不是再开第二只 —— 两只画布窗口 = 同一份大纲的两份本地副本，
    各自逐条落盘会互相覆盖而后写的那一条赢。
    """
    main_js = _read(ELECTRON / "main.js")
    preload_js = _read(ELECTRON / "preload.js")
    route = _frontend_code("lib/outlineCanvasRoute.ts")
    lib = _frontend_code("lib/outlineCanvasWindow.ts")
    window = _read(CANVAS_WINDOW)

    assert f"ipcMain.handle('{OPEN_CANVAS_IPC}'" in main_js, "main.js 没有那条 ipcMain.handle"
    assert f"ipcRenderer.invoke('{OPEN_CANVAS_IPC}'" in preload_js, "preload.js 没有那条 ipcRenderer.invoke"
    assert f"export const OPEN_CANVAS_IPC = '{OPEN_CANVAS_IPC}'" in route, (
        "lib 里那个通道名与主进程那两处不再逐字相同"
    )
    assert f"export const CANVAS_ROUTE = '{CANVAS_ROUTE}'" in route, "路由串两头漂了"
    assert f"`{CANVAS_ROUTE}?work=" in main_js, (
        "主进程拼的那条 hash 与 lib 里 `CANVAS_ROUTE` 不再同源 ⇒ 窗口会开成编辑台"
    )
    assert "openOutlineCanvasWindow:" in preload_js and "bridge?.openOutlineCanvasWindow" in lib, (
        "那座桥暴露的方法名与 lib 调的不是一个 ⇒ 每次都静默走浏览器兜底"
    )
    # ⚠️ 那两只常量**只有一个产地**（`outlineCanvasRoute.ts`，一只零 import 的文件，
    # 为的就是 node 侧跑得动）。`outlineCanvasWindow.ts` 里再写一遍字面量是变异 `w16` 的形状：
    # 两头都"看起来对"，而漂的那一头没人读 —— 窗口开出来是编辑台外壳，且不报错。
    assert not re.search(r"export const (CANVAS_ROUTE|OPEN_CANVAS_IPC)\s*=", lib), (
        "lib 那一头自己声明路由/通道名了：产地变成两个（它只许转导 `outlineCanvasRoute.ts`）"
    )
    assert re.search(r"export \{[^}]*CANVAS_ROUTE[^}]*\} from '\./outlineCanvasRoute'", lib), (
        "lib 不再从那只零 import 的产地转导路由名了"
    )

    # 一书一画布窗：已开就调到前台（照 editorWindows 那条规矩）
    handler = main_js.split(f"'{OPEN_CANVAS_IPC}'")[-1][:1500]
    assert "canvasWindows.get(workId)" in handler and "focus()" in handler, (
        "画布窗口不再守一书一窗了：两只画布会各写各的同一份大纲"
    )
    assert "editorWindows" not in handler, "画布窗口开始抢作品归属了：两张表混成一张"

    # 这扇窗口不许认领作品归属、不许打开作品（理由见 `lib/outlineCanvasWindow.ts` 头部）
    for forbidden in ("loadWorkByPath", "loadWorkById", "setWindowWork", "/api/project/open"):
        assert forbidden not in window, f"画布窗口里出现了 {forbidden}：它会去抢那本书的归属"


def test_the_canvas_window_is_a_real_draggable_window():
    """画布那扇窗必须是**能整条拖走的顶层窗**，而不是"开出来推不走"的一块内容。

    两个相反的方向各有一种坏形状，而两种都不报错：
    · 主进程那一侧一旦给窗口加上 `modal` / `parent` / `alwaysOnTop`，它就退化成依附在正文窗上的一块面板
      —— 作者要的"拖到另一块屏、与正文并排"当场没了；
    · 渲染进程这一侧，本应用把 mac 与 Windows 的系统标题栏都藏掉了（`hiddenInset` /
      `hidden` + `titleBarOverlay`；Linux 保留系统原生标题栏），所以顶部那块 DOM **不会**自动变成可拖区域。
      编辑台那条拖动带住在 `layout/TabBar.tsx`（整条 `WebkitAppRegion: 'drag'`、只有真控件 `no-drag`），
      而画布窗口**不挂 `App`** ⇒ 那条带子对它根本不存在，必须在自己的头部再声明一次。
      ⚠️ 上一版就是这么漏的：窗口是开出来了，也确实是顶层窗，可顶部一条 DOM 把拖动区盖满 ⇒
      推不走，而作者要这件东西的**全部理由**就是把它拖走。
    ⚠️ 两端的让位数（mac 左让红绿灯 70px、Windows 右让三个系统按钮 140px）现在只有
    `lib/titleBar.ts` 一个产地，两条带子都从它取 —— 以前是手抄两遍、靠这条测试对账。
    """
    main_js = _read(ELECTRON / "main.js")
    window = _read(CANVAS_WINDOW)
    title_bar = _frontend_code("lib/titleBar.ts")

    # 主进程那一头：顶层窗 —— 正例锚先摆上，否则"没出现"可能只是整只文件读不到了
    assert "titleBarStyle: 'hiddenInset'" in main_js, (
        "读不到那条标题栏样式：这条判据的对象可能整段没了（不是它通过了）"
    )
    for forbidden in ("modal: true", "parent:", "alwaysOnTop"):
        assert forbidden not in main_js, (
            f"主进程给窗口加了 {forbidden}：那扇窗就不再是独立可拖走的顶层窗"
        )

    # 渲染进程那一头：拖动带必须真挂在那条头部上，而不是文件里提一句
    assert re.search(r"<header[\s\S]{0,400}?WebkitAppRegion:\s*'drag'", window), (
        "画布窗口的头部没声明拖动带：标题栏藏掉之后顶部 DOM 不会自动可拖 ⇒ 这扇窗开出来推不走"
    )
    assert re.search(r"WebkitAppRegion:\s*'no-drag'", window), (
        "可点的控件没让出拖动区：drag 带会把按钮吃掉（`TabBar.tsx` 那条注释写的正是这个坑）"
    )
    # 每一种下落都得带着这条带子（认不出路的那两扇窗同样要能拖走）
    assert re.search(r"function WindowShell[\s\S]{0,400}?<TitleBar", window), (
        "`WindowShell` 没带拖动带：认路失败那两种下落里这扇窗还是推不走"
    )

    # 那个让位数：唯一产地里的 mac 让位，必须真让得开红绿灯
    light = re.search(r"trafficLightPosition:\s*\{\s*x:\s*(\d+)", main_js)
    assert light, "读不到红绿灯位置那一站：这条对账就成了摆设"
    # 只认 mac 那一支（另一支是 Windows 的左内边距，与红绿灯无关）
    mac_inset = re.search(r"isMacTitleBar[\s\S]{0,60}?paddingLeft:\s*'(\d+)px'", title_bar)
    assert mac_inset, "`lib/titleBar.ts` 没声明红绿灯让位数：那条拖动带会被按钮压住"
    assert int(mac_inset.group(1)) > int(light.group(1)), "让位数比红绿灯的 x 还小：文字会被按钮压住"
    # Windows 那一侧：右边得让出系统按钮（右上角最小化/最大化/关闭），否则用户菜单被压住
    assert "paddingRight: '140px'" in title_bar, (
        "`lib/titleBar.ts` 没给 Windows 的系统按钮让位：右上角三个按钮会压住用户菜单"
    )


def test_the_escape_belongs_to_the_canvas_while_typing():
    """打字中那一次 Esc 必须**只**退编辑，不许同时把窗收掉。

    这条防的是一次按键两个主人。宿主那一侧（上一版是 Radix 弹窗，它在 `document` 上听 Esc，
    `hooks/useEscapeClose.ts` 的文件头把这件事记过一遍）会把往上冒的那一次按键拿去关窗，
    而那一格的提交**只发生在 `onBlur`**、组件被卸载时不会补发 —— 所以拦下它的唯一形状是
    画布在处理 `blur` 那一段里 `stopPropagation()`。
    ⚠️ 断言取的是**那一段 case**，不是整只文件：整只文件里 `stopPropagation` 出现在别处
    （比如拖拽那一段）也算过，那就是本仓记过好几次的"射程太宽导致顶包"。
    ⚠️ 组件化那一口把键位从根组件抽进 `hooks/useCanvasKeys.ts` ⇒ 锚点跟着搬
    （对象换了地方，判据不跟着搬就等于不再钉任何东西）。
    """
    src = _canvas_code("hooks/useCanvasKeys.ts")
    case = re.search(r"case 'blur':(.*?)(?=case |^\s*\}\s*$)", src, flags=re.S | re.M)
    assert case, "找不到处理 blur 的那一段 —— 打字中的 Esc 交给谁了？"
    assert "stopPropagation" in case.group(1), (
        "blur 那一段没拦住往上冒的按键：宿主会跟着关窗，"
        "而那一格的提交只发生在 onBlur（卸载不补发）⇒ 作者正在敲的半句被吃掉"
    )
    # 没接"收屏"这一件事时，Esc 不许被画布吞掉（一个按了没反应的键比一个不存在的键难查）
    assert re.search(r"intent\.type === 'close' && !onRequestClose", src), (
        "组件没接 `onRequestClose` 时照样吞 Esc ⇒ 别的使用者拿到的是一个静默失灵的键"
    )
    # 窗口这一头不许再自己听一遍键：Esc 归画布，容器只提供那个动作
    window = _read(CANVAS_WINDOW)
    for forbidden in ("onEscapeKeyDown", "addEventListener('keydown'", "onKeyDown={"):
        assert forbidden not in window, f"画布窗口自己也在听键（{forbidden}）：一次按键两个主人"
    assert re.search(r"onRequestClose=\{\(\) => closeCanvasWindow\(\)\}", window), (
        "画布说『这屏该收了』而窗口没接 ⇒ Esc 与「收起」那枚按钮从此没反应"
    )


def test_the_canvas_does_not_reach_into_the_project():
    """组件目录里不许有任何伸向项目的 import：这是"以组件形式调用"的那道硬闸。

    `@/...`（别名）与 `../../`（爬出目录）两种写法都算 —— 它们是同一种病的两个形状。
    顺带钉存储与网络：组件不许自己 `localStorage`、不许自己 `fetch`，
    读写两条通路都必须由外面注进来（否则"换一个数据源"就得改组件）。
    """
    for path in _canvas_sources():
        code = _code_only(path.read_text(encoding="utf-8"))
        rel = path.relative_to(CANVAS).as_posix()
        assert "from '@/" not in code, f"{rel} import 了项目模块（别名那一头）"
        assert not re.search(r"from ['\"]\.\./\.\./", code), f"{rel} 爬出组件目录去 import 了"
        for forbidden in ("localStorage", "sessionStorage", "indexedDB", "fetch(", "writeFileSync"):
            assert forbidden not in code, f"{rel} 里有 {forbidden}：读写的通路必须注入，不许自己伸手"
    # 反面（参照物摆实）：窗口与胶水**确实**在项目那一侧 import 别名
    assert "from '@/" in _read(CANVAS_WINDOW), "画布窗口的 import 别名没了？扫描根可能错了"


def test_the_canvas_ships_its_own_stylesheet():
    """样式归组件：一份自己的 CSS + `--oc-*` 变量，不骑在 Tailwind 或本仓 token 上。

    组件那侧不许出现本仓的类名（`text-ink-*` / `border-line-*` / `bg-white` / `dark:*`）——
    那等于"这份东西长什么样"的一半交给别人，换一个不带这套 Tailwind 配置的工程就画成一片透明。
    接回本仓设计标准的那一段写在 `src/index.css` 里**项目这一头**（`.oc-root { --oc-ink-1: var(--ink-primary) }`）。
    """
    css = CANVAS / "styles" / "outline-canvas.css"
    text = require_frontend_text(css, "画布组件那份 CSS")
    assert "--oc-accent" in text and ".oc-node" in text, "组件那份 CSS 不见了"
    assert re.search(r"import ['\"]\./styles/outline-canvas\.css['\"]", _canvas_code("OutlineCanvas.tsx")), (
        "根组件没带自己的样式（那份 CSS 就成了没人读的装饰）"
    )
    scanned = sorted(CANVAS.rglob("*.tsx"))
    assert scanned, f"画布组件目录里一个 .tsx 都没有（{CANVAS}）⇒ 这条判据的射程空了，不是通过"
    for path in scanned:
        code = _code_only(path.read_text(encoding="utf-8"))
        for forbidden in ("text-ink-", "border-line-", "bg-white", "dark:", "bg-warning"):
            assert forbidden not in code, f"{path.name} 里还有 Tailwind/本仓的类 {forbidden}"
    index = _read(FRONTEND / "index.css")
    assert ".oc-root" in index and "--oc-ink-1" in index, "项目这一头那段接法没了：画布会掉回缺省外观"


def test_the_project_reaches_the_canvas_through_its_public_entry():
    """项目侧拿组件必须走那只公共出口（`canvas/index.ts`），不许爬进内部目录。

    为什么只钉**值 import**：`import type` 在运行时会被剥掉，不构成依赖；
    而值 import 一旦指向 `canvas/store/…`、`canvas/chrome/…` 这类内部件，
    "整目录搬走 + 加一份 package.json"那一步就会当场断 —— 那正是本口要买的东西。

    豁免**一条**并写清理由：`canvasViewStorage.ts` 从 `canvas/store/viewState.ts` 取那两只
    纯函数（形状守卫）。走 `index.ts` 的话 node 侧的化身测试就得加载 `.tsx` 与 `.css`
    （`--experimental-strip-types` 不处理 JSX），一族判据直接跑不起来。
    """
    project_side = {
        "outlineCanvasBridge.ts": OUTLINE / "outlineCanvasBridge.ts",
        "canvasViewStorage.ts": OUTLINE / "canvasViewStorage.ts",
        "OutlineCanvasAdoption.tsx": OUTLINE / "OutlineCanvasAdoption.tsx",
        "OutlineCanvasWindow.tsx": CANVAS_WINDOW,
    }
    exempt = {("canvasViewStorage.ts", "store/viewState.ts")}
    for name, path in project_side.items():
        code = _read(path)
        for target in re.findall(r"^import \{([^}]*)\} from ['\"]\.{1,2}(?:[\w./-]*?)outline/canvas/([^'\"]+)['\"]", code, flags=re.M):
            _, module = target
            assert module == "index.ts" or (name, module) in exempt, (
                f"{name} 爬进了组件内部：outline/canvas/{module}"
            )
    window = _read(CANVAS_WINDOW)
    assert re.search(r"import \{ OutlineCanvas \} from '\./components/outline/canvas/index\.ts'", window), (
        "画布窗口不从公共出口拿组件了：那只出口就成了没人读的装饰"
    )


# ═════════════ ⑤ 展示层一个字节都不许走到这条边上 ═════════════


def _function_chunk(src: str, name: str) -> str:
    """取 `export function name(...) {...}` 那一段（到下一个 `export` 为止）。

    整只文件一起断言会互相顶包：`content: false` 明明该是三条视图命令各自的，
    只要文件里任何一处有它，全文件断言就恒真 —— 那是**一条不会红的判据**。
    """
    parts = src.split("export function ")
    for part in parts[1:]:
        if part.startswith(f"{name}("):
            return part
    raise AssertionError(f"没有这只函数：{name} —— 判据的对象不见了，不是它通过了")


def _rule_body(css: str, selector: str) -> str:
    """取**行首那条独立选择器**的规则体。

    不用 `css.split(".oc-cell-text {")`：同一个类名也会出现在
    `.oc-cell-field .oc-cell-text {` 这种后代选择器里，按子串切取到的第一块是**别人那一块**
    —— 判据于是会在样式其实还对着的时候误红，而最省事的"修法"就成了删掉样式。
    **判据认错对象比不判更糟。**
    """
    m = re.search(rf"^{re.escape(selector)} \{{(?P<body>.*?)\n\}}", css, re.M | re.S)
    if m is None:
        raise AssertionError(f"找不到 `{selector}` 那一块本体（要的是行首那条独立选择器）")
    return m.group("body")


@pytest.mark.parametrize("name", ["setPositions", "setCollapsed", "clearPositions"])
def test_no_view_state_is_ever_sent_to_the_backend(name: str):
    """坐标、折叠、整理排版那几条命令必须各自 `content: false` 且**不发任何补丁**。

    后端那侧有 `outline_edit._reject_invented` 拦得住（现跑判据在
    `test_outline_entry_edit.py::test_a_canvas_coordinate_is_refused_where_a_cell_is_accepted`），
    但只靠那一侧就等于"前端尽管发、后端负责骂" —— 作者会看见一堆他看不懂的 400。

    ⚠️ 这一族在"框选 + 批量"那一口改过名：`setPosition(id, from, to)` 变成
    `setPositions([{ id, from?, to }])`（一批位置 = 一条撤销），锚点跟着搬到新名字上 ——
    **名字换了，这几条闸一条没松**；`setCollapsedMany`（一次收起一批）同日加进来，同一个理由。
    ⚠️ v3 本体那一口把它**连同工具条上那枚「全部收起」一起删了**：分组与线从此是
    卡片上的 0/1/N 个标签，**不占排布、不是容器**，于是"一次收起所有分组"没有对象可收。
    这不是松开了一条闸 —— 单张的 `setCollapsed` 仍在名单上，闸的形状没变，
    变的是"有没有那条命令"。名单里留着它反而会让判据去追一只不存在的函数
    （`_function_chunk` 当场红，正是它该有的反应）。
    """
    body = _function_chunk(_canvas_code("store/canvasCommands.ts"), name)
    assert "content: false" in body, f"{name} 被当成内容改动 ⇒ 会往盘上发"
    assert "patchFor: () => []" in body, f"{name} 还在发补丁：{body[:160]}"


def test_the_view_state_has_exactly_one_home():
    """展示层那份东西**只有一个落点**，而且那个落点不在组件里。

    两半状态各一个家这件事，本仓是靠判据守的而不是靠自觉：
    · 内容 → 只有 `POST /api/outline/entry` 那一条路（①③两组钉过）；
    · 视图态 → 组件把它经 `onViewStateChange` 报出去，**只有 `canvasViewStorage.ts` 碰 localStorage**。
    第二半丢了就会出现"坐标一会儿在 localStorage、一会儿在组件 state、一会儿进了盘"——
    那三个地方各有各的过期时间，而没人能说出作者看到的布局依据的是哪一份。

    ⚠️ 组件化那一口把落点从组件里**搬到了项目侧**（组件不许认识存储），
    所以这里钉的正是"组件里搜不到 `localStorage`"（上一条已经钉过）+ "这一族里只有这一只文件有"。
    """
    family = [
        OUTLINE / "canvasViewStorage.ts",
        CANVAS_WINDOW,
        OUTLINE / "outlineCanvasBridge.ts",
        OUTLINE / "OutlineCanvasAdoption.tsx",
    ] + sorted(p for p in CANVAS.rglob("*") if p.suffix in {".ts", ".tsx"})
    holders = [p for p in family if "localStorage" in _code_only(p.read_text(encoding="utf-8"))]
    assert [p.name for p in holders] == ["canvasViewStorage.ts"], (
        f"视图态的落点不止一处（或一处都没有）：{[p.relative_to(FRONTEND).as_posix() for p in holders]}"
    )
    storage = _read(OUTLINE / "canvasViewStorage.ts")
    assert re.search(r"normalizeViewState\(", storage), (
        "落点那只文件不再**调用**形状守卫了（import 那句还在不算，认的是调用那一次）："
        "形状的产地就此长出第二个，而坏读数会直接把整片画布画成空白"
    )
    assert "from './canvas/store/viewState.ts" in storage, (
        "守卫不是从组件那一只文件拿的了：校验逻辑搬进落点 = 两处判形状"
    )
    # 键必须按作品分：换一本书不许带着上一本的布局来
    assert "PREFIX" in storage and "projectPath" in storage, "视图态不再按作品分键了"
    # 卸载那一下必须追报一次（防抖等不到关窗），这是"坐标静默丢掉"那一格的解法。
    # ⚠️ 认的是**那一条 useEffect 的注册形状**，不是 `flush` 这个词：词还挂在 `useCallback` 上
    # 而把卸载那一条删掉，判据就该红（契约：认动作不认文本提及）。
    sink = _canvas_code("hooks/useViewStateSink.ts")
    assert re.search(r"useEffect\(\(\) => \(\) => flush\(\)", sink), (
        "没有『卸载即追报』那一条：防抖那 400ms 等不到收窗，作者最后摆好的位置会静默丢掉"
    )
    debounce = [b for b in sink.split("useEffect(")[1:] if "DEBOUNCE_MS" in b]
    assert debounce, "找不到防抖那一条 useEffect：视图态还有出路吗？"
    assert "return () =>" not in debounce[0], (
        "防抖那条 effect 的 cleanup 里也发事件 ⇒ 每一次视图变化都立刻报一次，防抖形同不存在"
        "（这一处真写错过：当初 flush 就挂在它的 cleanup 上）"
    )


def test_the_canvas_never_claims_a_saved_state_it_has_not_earned():
    """界面上"已同步"那句话只能由 Store 的落盘下落给，不许在别处另判一遍。

    `看不见 ≠ 没发生` 的反面：**看不见变化 ≠ 已经保存**。这一族病在注入段
    演空、面板演空上犯过两次（N47），这次最容易长在"保存中/已保存"那枚字上。
    """
    toolbar = _canvas_code("chrome/Toolbar.tsx")
    assert "saving" in toolbar and "'toolbar.synced'" in toolbar, "工具条那句话不见了（措辞走 messages）"
    canvas = _canvas_code("OutlineCanvas.tsx")
    assert "saving={store.saving}" in canvas, "那句话的读数不是从 Store 拿的 —— 它就有第二个家了"
    for forbidden in ("savedAt", "lastSaved", "Date.now()"):
        assert forbidden not in canvas, f"画布自己记了一次保存时间：{forbidden}"

    # ⚠️ 后半是这一口补的：上一版横幅只画 `refused`，那句「已写进大纲」压根没地方显示
    # —— 一条永远看不见的读数就是零读者影子，而它还会让人以为成功也被处理过了。
    # 钉的是**渲染条件**（`notice &&`），不是那两个类名：把这一支删掉而类名留在死分支里，
    # 类名那条断言照样绿 —— 那是本仓反复记过的"顶包"。
    banner = _canvas_code("chrome/NoticeBanner.tsx")
    assert re.search(r"\{notice && \(", banner), (
        "下落横幅的渲染条件不再是『有没有下落』：两种下落里必有一种被咽掉了"
        "（`saved` 那句从此零读者，而它听起来像被处理过）"
    )
    assert banner.count("oc-notice-saved") == 1 and banner.count("oc-notice-refused") == 1, (
        "横幅不再两种下落各画一副：那一句『已写入』就没了落脚的地方"
    )


# ═════════════ ⑦ 卡片增删改查的手感：一件动作只许有一个家 ═════════════
#
# 这一族钉的不是"有没有这些功能"，而是**它们各自由谁发起**：多一只入口就多一份规矩
# （滚不滚、进不进编辑、删之前要不要确认），而那几份规矩迟早会漂。
# ⚠️ 全部认**调用形状**（`re.search` 抓 `xxx={` 那一处），不认组件里有没有出现过那个词：
# 把接线删掉、名字留在 props 声明里，判据就该红（本仓"顶包"那一族）。


def test_every_editing_action_has_a_mouse_entry_and_exactly_one_home():
    """新建/删除/查找都既有鼠标入口，又只有**一只**实现。

    这一口之前最坏的一处不是"没有按钮"，而是**两只按钮各走各的**：
    工具条那枚只 `select()` 不滚，卡片上那枚滚了又不进编辑 —— 作者按两次会看见两种结果，
    而他只会怀疑画布坏了。所以这里同时钉"入口齐了"与"通路只有一条"。
    """
    toolbar = _canvas_code("chrome/Toolbar.tsx")
    assert re.search(r"onClick=\{props\.onAddEvent\}", toolbar), "工具条那枚『新建事件』没接线"
    assert re.search(r"onClick=\{props\.onAddGroup\}", toolbar), "工具条那枚『新建分组』没接线"
    assert re.search(r"onClick=\{props\.onAddThread\}", toolbar), "工具条那枚『新建线』没接线"
    assert re.search(r"onClick=\{props\.onOpenSearch\}", toolbar), "工具条那枚『按内容找』没接线"

    canvas = _canvas_code("OutlineCanvas.tsx")
    # 新建事件有**三只**回调（工具条/键盘/空态一处、右键一处、连线松在空白一处），
    # 但"滚过去 + 直接进那一格"这一对动作每处都必须有 —— 最坏的形状是其中一处只 `select()` 不滚。
    # 其余三类新建各只有一只实现。
    assert canvas.count("actions.appendEvent(") == 3, "新建事件的入口数变了：请同步下面那两条『滚 + 进编辑』的判据"
    assert canvas.count("actions.addGroup(") == 1, "新建分组同上"
    assert canvas.count("actions.addThread(") == 1, "新建线同上"
    assert canvas.count("actions.removeOne(") == 1, "删某一条同上"
    # 连线：端口接线 + 两种落地（连到卡上 / 空白新建后再连）
    assert canvas.count("actions.addEdge(") == 2, "连线落地的那两处变了（连到卡上、空白新建后连）"
    assert "connect.start(node.id" in canvas, "卡片端口没接到连线的会话上"
    assert re.search(r"onSelectEdge=\{selectEdge\}", canvas), "边没接『可选中』：点不着就删不掉"
    for header, next_header in (
        ("const createEvent = useCallback(", "const createEventAt"),
        ("const createEventAt = useCallback(", "const createGroup"),
    ):
        chunk = canvas.split(header)[1].split(next_header)[0]
        assert "navigate.goTo(id, data.schema.event.headline)" in chunk, (
            f"{header.split(' = ')[0]} 建完那条没交回作者眼前（滚 + 进『写』那一格）"
        )
    # 只许**这一只**文件造节点（`canvasCommands` 里那只 `createNode` 由 action 用，视图层不许直接碰）
    for forbidden in ("createNode(", "deleteNode("):
        assert forbidden not in canvas, f"根组件绕过 action 直接造命令：{forbidden}"

    # 建完那一条必须**交回作者眼前**：滚过去 + 直接进调用方点名那一格。
    # 这一处最阴的形状是"三处入口只有一处记得滚"—— 于是作者按工具条有效、按卡片没反应。
    #
    # ⚠️ 名单在 v3 那一口从"五只新建回调 + 查找"改成**只数事件那五处**（工具条新建 /
    # 右键新建 / 线上插一场 / 查找跳转 / 抽屉里「上一场·下一场」）：分组与线从此**不是节点**，
    # 不占排布，`goTo` 追四帧之后静默放弃 —— 在那儿许一个"滚过去"等于兑现不了的动作。
    # 它们改走 `openLaneDraft`（打开左栏 + 展开 + 光标进名字格），下面**单独钉那一条**，
    # 免得有人看见计数变小就把 `goTo` 加回去、把那个静默失败的坑再挖开。
    assert canvas.count("navigate.goTo(") == 5, (
        f"跳某一条这件事的落点数变了（现在 {canvas.count('navigate.goTo(')} 处）："
        "新建三条 + 查找跳转 + 逐场导航各一处"
    )
    assert canvas.count("navigate.goTo(id, data.schema.event.headline)") == 3, (
        "新建事件那三条入口里有一条忘了把作者带回眼前：按工具条有效、按卡片没反应"
    )
    for add in ("addGroup", "addThread"):
        assert f"openLaneDraft(actions.{add}())" in canvas, (
            f"新建 {add} 不再打开左栏：建了就得当场能起名，否则每按一次多一条没人认领的空标签"
        )

    # 只读那一档不给"按不动的按钮"：入口在**传不传**那一层就断掉（不是 disabled 摆在那儿）
    # ⚠️ 取的是那个属性那一整段（格式化会把三元表达式拆成几行）：只认这一处赋值，不认全文出现过 undefined
    site = re.search(r"onDelete=\{(.*?)\}\n", canvas, flags=re.S)
    assert site, "卡片上那枚删除按钮的接线不见了：onDelete"
    body = site.group(1)
    assert "readOnly" in body and "undefined" in body, (
        "onDelete 在只读时仍被整枚递出去了：作者会看见一枚按不动的按钮"
    )
    # ⚠️ 这一条在"逐场改稿"那一口**反了方向**：从前是"藏起来只用透明度"
    # （`opacity: 0` + `pointer-events: none`，hover 才浮出），钉的是"不许看不见还按得到"。
    # 40 岁作者的可用性判据把它顶掉了：**动作常驻、带字**（NN/g 与 Apple HIG 同一条 ——
    # 只靠 hover 出现的控件对"看不见 ⇒ 那儿没东西"的心智模型就是不存在，
    # 而"看不见但按得到"更要命：他会在没看见按钮的位置上删掉一场戏）。
    # 现在根本不该有"看不见那一档"，所以下面钉的是**四个隐藏手段一个都不许出现**，
    # 外加"按钮上必须带着字"（图标单独一枚读不出是"插一场"还是"删掉"）。
    css = _canvas_code("styles/outline-canvas.css")
    hidden = _rule_body(css, ".oc-node-tools")
    for forbidden in ("display: none", "visibility: hidden", "opacity: 0", "pointer-events: none"):
        assert forbidden not in hidden, (
            f"那两枚又回到 hover 才出现（{forbidden}）：常驻动作被改回隐性动作"
        )
    card = _canvas_code("nodes/NodeCard.tsx")
    for label_key in ("node.insertAfterLabel", "node.deleteLabel"):
        assert label_key in card, f"就近那枚只剩图标没有字（{label_key}）：读不出它是干什么的"
    # 删卷**一次点击**：从前那条"撤不回来 ⇒ 要两下"的规矩，在这一口被**撤销真的成立**替代掉了
    # （重建成新号 + 用 `followUp` 把别处被摘掉的标签补回去）⇒ 待确认态必须一起撤掉，
    # 留着它就是"两次点击换一个已经存在的撤销"。
    assert "armedDelete" not in canvas, "删卷又长出待确认态：撤销已经成立，两次点击换不回任何东西"
    cmds = _canvas_code("store/canvasCommands.ts")
    delete_body = cmds.split("export function deleteNode(")[1].split("\nexport function ")[0]
    assert "followUp(" in delete_body, (
        "删卷没有后续补丁：撤销只能重建一个空卷，别处事件身上的标签回不来"
    )


def test_the_search_and_the_walk_are_fed_by_the_same_math_as_the_viewport():
    """"跳过去"与"滚到可见"只许用那一套矩阵，搜索的口径只许住在引擎层。

    这一处最容易被"顺手写一个差不多的"毁掉：在 hook 里另算一份 `x * scale + viewport.x`，
    于是滚轮那一头与跳转这一头会在某一天给出两个锚点 —— 现象是"跳过去之后还要手动挪一下"。
    """
    nav = _canvas_code("hooks/useCanvasNavigate.ts")
    assert "panToReveal(" in nav, "跳某一条没走那只最小平移：它会跳到半张卡在屏幕外"
    assert "worldToScreen" not in nav and ".scale" not in nav, (
        "那只 hook 里自己算了一次屏幕↔世界换算：矩阵从此有第二个家"
    )
    # 延到下一次提交再收尾（本帧的布局里还没有刚建那张卡）
    assert "useEffect(" in nav, "跳转没等下一次提交就动手：新建那条还不在这一帧的布局里"
    # 到位之后还要**进那一格**：这一段是"建完就能写"的后半，掉了它就变成"建完还得自己点一下"
    assert "phase: 'focus'" in nav and "focusCellNow(boxRef" in nav, (
        "跳过去那一段之后没有『进某一格』那一步了：新建一条要作者自己找到它、自己点进去"
    )
    assert '[data-node="' in nav, "那一格靠 `data-cell` 定位的那条查询不见了：进编辑会无处落"

    # 搜索与漫游的判断都在**引擎层**：视图层只把读数画出来（能被纯函数测试直接跑的那一族）
    search = _canvas_code("engine/canvasSearch.ts")
    assert "input.query.trim()" in search, "空输入不再等于零命中：它会被演成『全部匹配』"
    assert re.search(r"\.toLowerCase\(\)\.includes\(", search), "大小写不敏感那一条不在了"
    assert "schema" in search, "搜索不再只吃那份 schema 声明过的格：界面上看不见的东西也能跳过去"

    keys = _canvas_code("hooks/useCanvasKeys.ts")
    assert "navigate.focusStep(intent.direction)" in keys, "方向键不再交给那只纯函数：邻居是谁开始由视图层猜"
    assert re.search(r"intent\.type === 'search' && !onOpenSearch", keys), (
        "调用方没接查找时照样吞 ⌘F ⇒ 别的使用者拿到一个静默失灵的键"
    )
    # 查找框是一只 `<input>`：它不算"在打字"就会发生在里面按 Tab 凭空多出一条记录
    assert re.search(r"tag === 'INPUT'", keys), "『在打字』只认 contenteditable：查找框里的键会被画布抢走"
    assert "isTypingTarget(target)" in keys, "算 `editing` 时没读那一对判断"

    # 查找那一层**只**由"有没有打开"决定：它不改一个字节，把只读算进渲染条件就是不让看的人找东西
    canvas = _canvas_code("OutlineCanvas.tsx")
    assert re.search(r"\{searchOpen && \(\n\s*<SearchBar", canvas), (
        "查找那一层的渲染条件不再是『有没有打开』：只读那一档它本该照常能用"
    )
    bar = _canvas_code("chrome/SearchBar.tsx")
    assert "readOnly" not in bar, "查找框自己判起只读来了：那一档它不该拦"
    assert bar.count("stopPropagation") >= 3, (
        "框里那三把键（回车 / Esc / 上下）不再逐条拦住 ⇒ 事件冒到画布上：在框里按 Tab 会凭空多出一条记录"
    )
    # 用完一次查找要把焦点**交回**那块画布：画布那一路键挂在 `.oc-viewport` 上，
    # 而框一卸载焦点就落到 `body` —— 不交回去，"用完查找键盘就哑了"，作者只会以为画布坏了。
    close = canvas.split("const closeSearch = useCallback(")[1]
    assert "boxRef.current?.focus()" in close.split("}, [")[0], (
        "收起查找那一段没把焦点交回画布：那一路键位（Tab / Delete / 方向键）从此按了没反应"
    )

    # 工具条那两枚新建在只读时按不动（早看见），而查找那枚照常给：两件事分别钉
    toolbar = _canvas_code("chrome/Toolbar.tsx")
    assert toolbar.count("disabled={readOnly}") == 3, (
        f"工具条上按只读挡住的应当是那三枚新建（现在 {toolbar.count('disabled={readOnly}')} 处）"
    )
    assert re.search(r"onClick=\{props\.onOpenSearch\}\n", toolbar), "查找那枚不该被只读挡掉"

    # 高亮与聚焦都吃 `data-cell`，而**它不许是作者看得见的文字**（API 键名漏到界面上那一族）
    field = _canvas_code("nodes/NodeField.tsx")
    assert 'data-cell={cellKey}' in field, "某一格没有定位钩子了：跳过去之后高亮与聚焦都无处落"
    assert "title={cellKey}" not in field, "键名又挂回 `title` 上了：作者会看见 `happen` 那种 API 名字"


def test_a_lane_card_has_no_lane_of_its_own():
    """分组的标签**不产生归属动作**：改归属只作用于事件，拖分组卡不许发"给事件改归属"。

    v3 里归属（分组 / 线）不再靠"拖进哪一道"改 —— 那是标签操作（`setTags`），
    只作用于**事件**。两处各有一道闸（只钉一处等于另外一处随便谁改回来就复发）：
    · 动作层那只回调（非事件卡进来直接返回）；
    · 命令层（`id` 不在事件表里 ⇒ `apply` 什么都不改、`patchFor` 空、`store` 连"已写入"都不许报）。
    """
    actions = _canvas_code("hooks/useCanvasActions.ts")
    for fn in ("setGroups", "setThreads"):
        body = actions.split(f"const {fn} = useCallback(")[1].split("}, [")[0]
        assert "columnOf(id) !== 'event'" in body, f"动作层那只 {fn} 没有这道闸（第一道）"

    cmds = _canvas_code("store/canvasCommands.ts")
    body = cmds.split("export function setTags(")[1].split("\nexport function ")[0]
    assert "if (!found) return []" in body, "命令层不再判「这一条在不在事件表里」（第二道）"
    assert re.search(r"if \(!row\) return", body), "`apply` 在找不到那一条时仍会往下改本地"
    # 兜底：一个补丁都发不出去的内容命令，不许报「已写入」（否则作者以为盘上也变了）
    store = _canvas_code("store/canvasStore.ts")
    assert re.search(r"if \(!command\.patchFor\('apply'\)\.length\) return Promise\.resolve\(\)", store), (
        "兜底那一支没了：一次什么都没做的动作会进撤销栈、举脏标记、并报一句「已写入」"
    )


def test_the_blank_canvas_and_the_blank_spot_are_both_actionable():
    """空画布给一只可点的起点，点空白取消选区 —— 那两件事都在"没有东西可指"的那一片。

    漏前一条：第一趟只能靠记住键盘（而那时还没有选区，`Tab` 恰好也翻不出意图）。
    漏后一条：右上角那排浮着的动作指的是**上一条**，而作者刚点的是别处，读起来像在说眼前这片。
    """
    canvas = _canvas_code("OutlineCanvas.tsx")
    assert re.search(r"\{isEmpty && \(", canvas), "空态那个起点不见了（`isEmpty` 还活着但没人画它）"
    assert re.search(r"onClick=\{createEvent\}", canvas), "空态那只按钮没接到新建事件那条通路"
    # 右键 = 弹"新建"菜单（事件 / 分组 / 线），而**双击创建已删**。认的是那一路的动作：
    # 只钉 `onContextMenu=` 存在的话，接线换成一句空话也不会红。
    assert "onDoubleClick" not in canvas, "双击创建又回来了：右键菜单是它的替代，两处都留就是两个入口"
    assert "onContextMenu={" in canvas, "右键入口不见了"
    ctx = canvas.split("onContextMenu={")[1].split("}}")[0]
    assert "preventDefault()" in ctx, "右键没拦掉浏览器默认菜单：那一层会把我们这层盖掉"
    assert "if (readOnly) return" in ctx, "只读那一档还能右键建一条"
    # 菜单里那三枚调的是**同一组**回调（createEventAt / createGroup / createThread），不是新造的第二处
    assert "oc-context-menu" in canvas, "右键菜单那块 UI 不见了"
    assert "createEventAt(" in canvas, "菜单那枚『新建事件』没接到新建事件那条通路（且要落在鼠标点的那一处）"
    assert "createGroup()" in canvas, "菜单那枚『新建分组』没接到 createGroup 那条通路"
    assert "createThread()" in canvas, "菜单那枚『新建线』没接到 createThread 那条通路"

    # 卡片上那两枚的渲染条件是"有没有传"，不是"是不是只读"：闸只留一处（在传不传那一层）
    card = _canvas_code("nodes/NodeCard.tsx")
    assert re.search(r"\{\(onInsertAfter \|\| onDelete\) && \(", card), (
        "那两枚的渲染条件不再是『有没有传进来』：只读那一档会在卡片上长出按不动的按钮"
    )

    drag = _canvas_code("hooks/useDragSession.ts")
    branch = drag.split("session.target.kind === 'canvas'")[-1]
    assert "select(null)" in branch, "点空白不再取消选区：那排动作会继续指一条已经点走的地方"
    # ⚠️ 阈值要钉在**动手之前**那一段：它是在 `select(null)` 之前算出来的，
    #  按"canvas 那一支之后"取范围就会把它整段取掉（第一条能红、后面几条永远空转）——
    #  所以下面三条一律在整只文件上认**那一处比较**与**那一次返回**。
    # ⚠️ 钉的是 `Math.abs(...) > CLICK_SLOP` 这一处比较，不是"文件里出现过 CLICK_SLOP"：
    #  只查标识符的话，把 `> CLICK_SLOP` 改成 `>= 0` 也算过（声明还在那儿）
    #  —— 本仓"认文本不认动作"的第五种形状（变异 s33 抓到的正是这一处）。
    assert re.search(r"Math\.abs\(moved\.x - session\.origin\.x\) > CLICK_SLOP", drag), (
        "取消选区之前没判那几步阈值：拖过半屏也算点了一下"
    )
    assert drag.count("CLICK_SLOP") == 3, (
        f"那几步阈值该被用两次（取消选区与不造挪位命令各一处），现在出现 {drag.count('CLICK_SLOP')} 次"
    )
    assert re.search(r"if \(!dragged\) \{", drag), (
        "点与拖之间没了那几步阈值：手抖一次就多一条『挪位置』的撤销，而 ⌘Z 得先撤掉它"
    )
    # 没拖过的那一支必须**直接收手**：它只许打开编辑抽屉，不许走到 `onCommit`（那会造出一条挪位命令）。
    click_branch = drag.split("if (!dragged) {")[1].split("}")[0]
    assert "return" in click_branch and "onCommit" not in click_branch, (
        f"一次点击走进了落盘那一支（会多一条『挪位置』的撤销）：{click_branch}"
    )
    assert "onCardClick" in click_branch, (
        "点一下卡不再打开编辑抽屉：卡上没有可编辑的格子了，作者就没有地方写这一场戏"
    )


def test_a_drag_does_not_paint_the_other_cards_text():
    """拖一张卡不许把别的卡上的字一起涂蓝（作者的原话："拖事件 4，前 3 个事件内的文字都被选中"）。

    两处各有一道闸，缺一处就会复发：
    · **样式层**：画布根上关掉默认选区，正文那一格单独放开 ——
      一起关死，那一格就点不进编辑（改稿与复制都废了）；
    · **行为层**：`selectstart` 的起点不在正文/输入框上时一律拦下 ——
      样式会被调用方覆写（那正是这套组件的承诺），而"拖一张、选走三张的字"是行为，不是配色。
    """
    css = _canvas_code("styles/outline-canvas.css")
    # ⚠️ 锚一律**认行首那条独立选择器**，不用 `split(".oc-cell-text {")`：
    # 抽屉那一口加了 `.oc-cell-field .oc-cell-text {` 这类后代选择器，
    # 按子串 split 取到的第一块是**后代那一块**（它没有 `user-select`），
    # 于是这条闸会在正文那一格明明还放开选区的时候当场误红 ——
    # 判据认错对象比不判更糟：它会教下一个人"把样式删了才绿"。
    root = _rule_body(css, ".oc-root")
    assert "user-select: none" in root, (
        "画布根上又把默认选区放开了：拖动会顺手把经过的那几张卡的字一起选中"
    )
    cell = _rule_body(css, ".oc-cell-text")
    assert "user-select: text" in cell, (
        "正文那一格跟着根上一起关死了：改稿时连自己的字都选不了（关选区不是删功能）"
    )

    drag = _canvas_code("hooks/useDragSession.ts")
    assert "addEventListener('selectstart'" in drag, (
        "行为层那道闸不见了：换一套主题（或调用方覆写了样式）就复发"
    )
    guard = drag.split("const onSelectStart")[1].split("addEventListener('selectstart'")[0]
    assert "preventDefault()" in guard, "`selectstart` 只监听了、没有拦下：那一笔照样拉出一段选区"
    assert 'input, textarea, [contenteditable="true"]' in guard, (
        "那道闸没把正文与输入框放出去：那一格里选字是改稿与复制，拦掉就是删功能"
    )

    # 指针事件比一帧密得多：移动攒到一帧只落一次，松手前把最后一笔补上（否则落点差一小段）
    assert "requestAnimationFrame(" in drag, "移动又变成每一笔都改一次状态：高回报率鼠标下会一顿一顿"
    up = drag.split("const onPointerUp = useCallback(")[1].split("const session = sessionRef.current")[0]
    assert "flushMove()" in up, "松手前没补最后一帧：落点会差一小段，而那一小段正是松手的那一格"


# ═════════════ ⑧ 对作者只有一个词：场（2026-12-02 P2 术语收口） ═════════════
#
# 「事件」在这里是一个词两个所指：大纲里的一场戏（`OutlineEvent`），和每章 L1 里那几十个
# 更小的动作（真书实测每章约 5.6 个）。两个数不同单位、不同粒度，共用一个名字，
# 后面每一句口径（"几章一还""一段铺几场"）都得先解释一遍那个词指的是哪一个。
# 所以：画布对作者一律说**场 / 一场戏**，L1 那个数对模型改口念**动作数**，且不进画布。
# 口径的产地是 `docs/outline-canvas-guide.md` §〇；两张话术表（`zhCN` 与项目那份覆盖）
# 由前端化身测试 `outlineCanvasBridge.test.ts` 钉**值**，这里钉的是**表之外**那几处：
# 面板、窗口、标章插槽里就地的字面，与后端念回给作者的那两句拒绝话。


def _py_code(path: Path) -> str:
    """后端那几只文件：只剥**整行** `#` 注释（`_code_only` 是 JS 那套，
    拿它扫 Python 会把 SQL / 正则里的 `/* … */` 当成块注释，一口气吃掉两万字 —— 判据就此失明）。"""
    return re.sub(r"^\s*#.*$", "", path.read_text(encoding="utf-8"), flags=re.M)


def test_the_canvas_family_never_says_event_to_the_author():
    """画布那一族（措辞两张表之外）对作者的话里不许出现「事件」，也不许出现「动作数」。

    ⚠️ 认的是**代码里的字面**（`_read` 剥注释）：DOM 那一族「吞事件 / 指针事件」全写在注释与
    标识符里，把注释留着一起扫，这条会在没人说话的时候误红 —— 而误红的下家照例是"删掉那句
    话"（本仓"判据认错对象比不判更糟"那一条）。
    """
    files = {
        "只读面板": (OUTLINE / "OutlinePanel.tsx", ("一场戏", "${view.event_count} 场）")),
        "画布窗口": (CANVAS_WINDOW, ("场戏", "{view.event_count} 场戏")),
        "标章与打标插槽": (OUTLINE / "OutlineCanvasAdoption.tsx", ("一场戏可以对应多章",)),
    }
    for label, (path, anchors) in files.items():
        code = _read(path)
        # 扫描根得有料：读到空文件 / 目录搬走，"零命中"是空对空通过，不是通过
        assert len(code) > 2000, f"{label} 只读到 {len(code)} 字符：文件被搬空或扫描根错了"
        # 正面参照物：收口是把词换成「场」并**仍把那个数念给作者**，不是把那几句删掉（删了同样"零命中"）
        for anchor in anchors:
            assert anchor in code, f"{label} 里『{anchor}』不见了：那句话是被换了词，还是被整句删掉？"
        for word in ("事件", "动作数"):
            hits = [ln.strip()[:90] for ln in code.splitlines() if word in ln]
            assert not hits, f"{label} 在说『{word}』（P2 已收口成「场」）：{hits}"

    # 谓词的反面自核：同一把尺子量一份脏样本必须量得出东西
    assert "事件" in _code_only('const a = "这本书还有 12 场事件"'), "谓词抓不住字面，上面那几条是假的"


def test_the_refusal_the_endpoint_reads_back_to_the_author_says_scene():
    """模板套用被拒时，作者在那扇窗里看到的**后端原话**也说「场戏」。

    `OutlineCanvasWindow` 直接把 `detail` 念出来（`setPreviewError(e?.backendMessage)`），
    所以这两句的家在后端，射程却在画布上 —— 只收前端文案等于漏了拒绝那条路径。
    """
    src = (Path(__file__).resolve().parents[1] / "app" / "api" / "endpoints" / "outline.py").read_text(
        encoding="utf-8"
    )
    start = src.index("async def apply_outline_template")
    nxt = re.search(r"^@router", src[start + 10:], re.M)
    body = src[start:start + 10 + (nxt.start() if nxt else len(src) - start)]
    doc = re.search(r'"""[\s\S]*?"""', body)
    body = body[:doc.start()] + body[doc.end():] if doc else body
    body = re.sub(r"^\s*#.*$", "", body, flags=re.M)
    # `description=` 是请求模型的字段说明（OpenAPI / 模型那一面），不在这口的射程里
    spoken = "\n".join(ln for ln in body.splitlines() if "description=" not in ln)
    assert "事件" not in spoken, f"那两句拒绝话里还有「事件」：{[ln.strip()[:80] for ln in spoken.splitlines() if '事件' in ln]}"
    assert "场戏" in spoken, "改口没落到端点上：这一句现在说的是别的词"


def test_the_l1_count_is_named_after_actions_and_never_enters_the_canvas():
    """L1 那个数在模型耳朵里只有一个名字：**动作数**；而这个名字不许出现在画布那一族里。

    两头一起钉才成立：只钉"端点改口"，画布上随时能长出第二句「动作数」，
    作者就会拿一章里的动作数去数大纲的场 —— 那正是本口要拆掉的歧义。
    ⚠️ 禁的字面列**三种**写法（`事件数` / `- 事件:` / `无高强度事件`）：
    只禁第一种的话，把那句改回 `- 事件: 12 条` 一样悄悄回来（变异 M7 抓到的就是这个洞）。
    """
    backend = Path(__file__).resolve().parents[1]
    for relative in (
        "app/tools/atomic/file_tools.py",
        "app/tools/knowledge/l1_tools.py",
        "app/tools/knowledge/structure_analysis_tool.py",
    ):
        code = _py_code(backend / relative)
        assert "动作数" in code, f"{relative} 不再念「动作数」了：那个数的名字没有产地"
        for banned in ("事件数", "- 事件:", "无高强度事件"):
            assert banned not in code, f"{relative} 又把 L1 那个数念成 {banned}：一个词两个所指回来了"
    # 画布那一族（含两张话术表）不许出现 L1 的名字
    for label, path in (
        ("只读面板", OUTLINE / "OutlinePanel.tsx"),
        ("画布窗口", CANVAS_WINDOW),
        ("胶水（措辞产地）", OUTLINE / "outlineCanvasBridge.ts"),
        ("组件缺省表", CANVAS / "messages.ts"),
    ):
        assert "动作数" not in _read(path), f"{label} 里冒出了「动作数」：L1 那个数进了画布"


def test_the_refusal_the_canvas_shows_about_a_dangling_edge_says_scene():
    """连边被拒时那句理由也说「场」——它是画布横幅直接念出来的原话。

    `graph_rules.edge_problem` 交回的句子走 `notice.detail` 上屏（后端是唯一产地，
    组件只是复述），所以收口收到这里；模块 docstring 里那句"每个事件至多一个主线后继"
    是工程侧说法，不在射程（判据只认代码里的字面）。
    """
    code = _py_code(Path(__file__).resolve().parents[1] / "app" / "services" / "world_bible" / "graph_rules.py")
    assert "已存在的事件" not in code, "那句拒绝话又回到「已存在的事件」：作者会拿它去数 L1 的动作"
    assert "一场戏" in code, "那句拒绝话不再谈「场」了：改口没落到端点这一侧"

