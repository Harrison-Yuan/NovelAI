"""大纲画布 ↔ 后端之间那条边（2026-11-03 画布那一刀的射程封条）。

为什么这些判据住在后端而不是前端：它们量的不是"画布画得对不对"（那归前端化身测试
`src/components/outline/canvas/*.test.ts`），而是**跨仓那两条边**：

· 画布说它要动哪一格 —— 那个动作名必须由后端点头（两边各写一遍就会漂，
  与 `test_the_two_faces_share_one_collection_table` 同一个理由）；
· 画布不许绕过条目级通路去拼整份文档（那等于让"大纲的形状"在浏览器里有第二个家）；
· 展示层那个形状（坐标、折叠、视角）一个字节都不许走到这条边上 ——
  `outline_edit` 那侧有写侧闸门，这一侧钉的是"前端根本不发"。

⚠️ 全部**认动作不认文本提及**（`_code_only` 剥注释）：把调用删掉、注释留着，判据就该红。
这一条不是风格：第 2 刀的变异 `N23` 抓到的正是"判据读的文本里有产地现生成的一句"
（契约 44），而注释是最容易自己给自己作证的那一处。
"""
import re
from pathlib import Path

import pytest

from app.services.world_bible.outline_edit import ENTRY_ACTIONS

FRONTEND = Path(__file__).resolve().parents[2] / "frontend-electron" / "src"
CANVAS = FRONTEND / "components" / "outline" / "canvas"


def _skip_if_absent(path: Path) -> None:
    if not path.exists():
        pytest.skip(f"读不到 {path} —— 这条 skip 不是通过（契约 43）")


def _code_only(src: str) -> str:
    """只留代码：块注释与行注释都剥掉（认动作不认文本提及）。"""
    no_block = re.sub(r"/\*[\s\S]*?\*/", "", src)
    return re.sub(r"^\s*//.*$", "", no_block, flags=re.M)


def _canvas_code(name: str) -> str:
    path = CANVAS / name
    _skip_if_absent(path)
    return _code_only(path.read_text(encoding="utf-8"))


def _frontend_code(relative: str) -> str:
    path = FRONTEND / relative
    _skip_if_absent(path)
    return _code_only(path.read_text(encoding="utf-8"))


# ═════════════ ① 两边共用那张动作表 ═════════════


def test_the_canvas_dispatches_exactly_the_actions_the_backend_recognises():
    """画布发出去的动作名必须**逐个**在后端 `ENTRY_ACTIONS` 里，且一个不多一个不少。

    这张表两边各抄一遍的坏形状很具体：前端多一个 `'rename'`，后端 400，
    而作者看到的是一句"操作失败"；前端少一个 `'move'`，盘上顺序与画布顺序从此两个答案。
    """
    src = _canvas_code("canvasCommands.ts")
    sent = set(re.findall(r"action:\s*'(\w+)'", src))
    assert sent == set(ENTRY_ACTIONS), (
        f"画布发的动作 {sorted(sent)} 与后端认的 {sorted(ENTRY_ACTIONS)} 不是一张清单"
    )

    # 列表名：画布**只许**点名那两列。第三列（`arcs`/`plot_points` 那种层级残留）一出现就该红 ——
    # 它不是"多了一个可选值"，是那个已经撤掉的第三层又从前端长回来。
    named = set(re.findall(r"'(events|volumes|arcs|plot_points|parts|top_rows)'", src))
    assert named <= {"events", "volumes"}, f"画布点出了第三列的名字：{sorted(named)}"
    assert {"events", "volumes"} <= named, "两列里有一列画布不认了（`collectionOf` 那份映射被改了？）"


def test_the_canvas_cell_names_come_from_the_backend_projection():
    """画布**不许自带一份五格名单**。

    它读的是投影里那格 `cell_labels`（中文名与键名的唯一产地），
    所以本文件里没有 `hook/cause/happen/new_fact/reader_debt` 这串字面量 ——
    只有 `happen` 与 `name` 两个例外，它们是"收起时画哪一格"的版面选择，不是内容判断。
    ⚠️ 版面选择也是判断，所以那一处由下面那条判据点名钉住，不许悄悄扩散。
    """
    src = _canvas_code("OutlineCanvas.tsx")
    for key in ("hook", "cause", "new_fact", "reader_debt", "he_believes", "end_bet"):
        assert f"'{key}'" not in src, f"画布自己点名的 {key}：那份名单的家在后端投影里"
    headlines = re.findall(r"headlineKey=\{[^}]*'(\w+)'\s*:\s*'(\w+)'\}", src)
    assert headlines == [("happen", "name")], (
        f"收起时画哪一格必须恰好是那一格里唯一必填的那一格，且只此一处：{headlines}"
    )


# ═════════════ ② 不许拼整份文档 ═════════════


def test_the_canvas_never_rebuilds_the_whole_document():
    """画布只走条目级通路，**不许**碰整份 PUT。

    整份 PUT 要求前端把作者面投影（`cells` 数组、带中文名、不带 `source`）
    倒推回模型形状 —— 那等于在浏览器里再养一份大纲的形状，
    而第 0 刀付过账的那件事故（作者点一次保存丢 8 个键）正是这么来的。
    """
    for name in ("OutlineCanvas.tsx", "canvasStore.ts", "canvasCommands.ts", "projection.ts"):
        src = _canvas_code(name)
        for forbidden in ("updateOutline", "PUT /api/outline", "put('/api/outline'"):
            assert forbidden not in src, f"{name} 里出现了 {forbidden}：画布不该整份盖写"
    api = _frontend_code("api/world-bible.api.ts")
    assert "patchEntry" in api and "/api/outline/entry" in api, "条目级那只方法没接上：画布就没法落盘"


def test_the_canvas_is_the_reader_of_the_route_it_needs():
    """那条新端点必须有读者 —— 否则它就是本口刚批评过的那批零读者影子。

    上一刀明写过"等作者在面板上要逐条改事件时，那一条路连同它的判据一起补"；
    这一条钉的是**这次真的补了读者**：画布（经 api 层）在调它。
    容器从主区视图换成弹窗那天，读者换成了 `OutlineCanvasDialog.tsx`（账见下面那条单入口封条）。
    """
    api = _frontend_code("api/world-bible.api.ts")
    assert re.search(r"apiClient\.post\(\s*'/api/outline/entry'", api), "api 层没在打那条端点"
    page = _frontend_code("components/outline/OutlineCanvasDialog.tsx")
    assert "patchEntry" in page, "弹窗没把写通路注进画布：作者每一次编辑都落不了盘"
    assert "bibleAdoptionApi" in page, "第 29 格那枚按钮没接上打标那扇门"


def test_the_canvas_has_exactly_one_entry_and_it_is_a_dialog():
    """画布只有一个入口（大纲面板头上那枚「画布」开的弹窗），主区那一档必须已经撤干净。

    作者先要的是主区视图，同一天改口「**画布使用弹窗形式，这样方便用户操作**」。
    换版面本身是小改动，**留着旧通路才是那格债**：`currentView` 里那一档 `'outline-canvas'`
    与弹窗开关并存，会得到两个入口指同一屏 —— 其中一条改了尺寸/快捷键，另一条不会跟着改，
    而作者只知道"我按那枚按钮出来的那张画布"。所以这里钉的是**只剩一条**：

    · `App.tsx` 必须渲染弹窗并接住开关；`currentView === 'outline-canvas'` 那一种写法不许在场；
    · `novel.store.ts` 的**代码**里（剥掉注释）不许再出现 `'outline-canvas'` 那一档 ——
      注释里讲这段历史是允许的，代码里留着就是第二个家；
    · 面板那一侧必须走注入的 `onOpenCanvas`，不许自己再去切主区；
    · 旧容器文件 `pages/OutlineCanvasPage.tsx` 不许回来（它一在，两条通路就都能跑）。
    """
    app = _frontend_code("App.tsx")
    assert "<OutlineCanvasDialog" in app, "画布弹窗没挂上去：那枚按钮点不出东西"
    assert "currentView === 'outline-canvas'" not in app, "主区里还留着画布那一档 ⇒ 同一屏两个入口"

    store = _frontend_code("stores/novel.store.ts")
    assert "'outline-canvas'" not in store, (
        "currentView 的类型里还留着画布那一档：撤版面时漏撤了它，两处入口早晚给出两张画布"
    )

    panel = _frontend_code("components/outline/OutlinePanel.tsx")
    assert re.search(r"onClick=\{onOpenCanvas\}", panel), (
        "面板那枚「画布」不再指路 ⇒ 作者只剩一块看得到动不了的字"
        "（匹配接线那一次，不是匹配类型声明里的那个字样 —— 后者恒真）"
    )
    assert "setCurrentView" not in panel, "面板自己去切主区了：入口的归属又长出第二处"

    assert not (FRONTEND / "pages" / "OutlineCanvasPage.tsx").exists(), (
        "旧的主区容器还在：删掉它才叫换版面，留着它就是第二条通路"
    )


def test_the_escape_belongs_to_the_canvas_while_typing():
    """打字中那一次 Esc 必须**只**退编辑，不许同时把窗收掉。

    这条防的是一次按键两个主人：Radix 的 `DialogContent` 自己在 `document` 上听 Esc
    （`hooks/useEscapeClose.ts` 的文件头把这件事记过一遍），而 React 的根容器在它下面 ——
    所以拦下它的唯一形状是画布在处理 `blur` 那一段里 `stopPropagation()`。
    ⚠️ 断言取的是**那一段 case**，不是整只文件：整只文件里 `stopPropagation` 出现在别处
    （比如拖拽那一段）也算过，那就是本仓记过好几次的"射程太宽导致顶包"。
    """
    src = _canvas_code("OutlineCanvas.tsx")
    case = re.search(r"case 'blur':(.*?)(?=case |^\s*\}\s*$)", src, flags=re.S | re.M)
    assert case, "找不到处理 blur 的那一段 —— 打字中的 Esc 交给谁了？"
    assert "stopPropagation" in case.group(1), (
        "blur 那一段没拦住往上冒的按键：Radix 会跟着关窗，"
        "而那一格的提交只发生在 onBlur（卸载不补发）⇒ 作者正在敲的半句被吃掉"
    )
    dialog = _frontend_code("components/outline/OutlineCanvasDialog.tsx")
    assert "onEscapeKeyDown" not in dialog, (
        "容器把 Radix 的 Esc 整个拦掉了：焦点不在画布卡上时（刚开窗、焦点在窗本身）"
        "按 Esc 会什么都不发生 —— 那扇窗就关不掉了"
    )


# ═════════════ ③ 展示层一个字节都不许走到这条边上 ═════════════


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


@pytest.mark.parametrize("name", ["setPosition", "setCollapsed", "clearPositions"])
def test_no_view_state_is_ever_sent_to_the_backend(name: str):
    """坐标、折叠、整理排版那三条命令必须各自 `content: false` 且**不发任何补丁**。

    后端那侧有 `outline_edit._reject_invented` 拦得住（现跑判据在
    `test_outline_entry_edit.py::test_a_canvas_coordinate_is_refused_where_a_cell_is_accepted`），
    但只靠那一侧就等于"前端尽管发、后端负责骂" —— 作者会看见一堆他看不懂的 400。
    """
    body = _function_chunk(_canvas_code("canvasCommands.ts"), name)
    assert "content: false" in body, f"{name} 被当成内容改动 ⇒ 会往盘上发"
    assert "patchFor: () => []" in body, f"{name} 还在发补丁：{body[:160]}"


def test_the_view_state_has_exactly_one_home():
    """展示层那份东西**只有一个落点**：`viewStorage.ts`（localStorage）。

    两半状态各一个家这件事，本仓是靠判据守的而不是靠自觉：
    · 内容 → 只有 `POST /api/outline/entry` 那一条路（①②两组钉过）；
    · 视图态 → 只有这一只文件碰 localStorage，别处想存都得经由它。
    第二半丢了就会出现"坐标一会儿在 localStorage、一会儿在组件 state、一会儿进了盘"——
    那三个地方各有各的过期时间，而没人能说出作者看到的布局依据的是哪一份。
    """
    storage = _canvas_code("viewStorage.ts")
    assert "localStorage" in storage, "视图态没有落点：作者摆的坐标一次刷新就没"
    assert "from '@/" not in storage.replace("from '@/types/outline.types'", ""), (
        "视图态存取器开始 import 别的东西（它应当只认自己那三个形状）"
    )
    for name in ("canvasStore.ts", "canvasCommands.ts", "OutlineCanvas.tsx", "CanvasNode.tsx"):
        src = _canvas_code(name)
        assert "localStorage" not in src, f"{name} 自己写 localStorage：落点就有了第二个家"
    # 容器那一层（弹窗）也一样：它拿得到 projectPath，最"顺手"就越过 viewStorage 直接写盘
    dialog = _frontend_code("components/outline/OutlineCanvasDialog.tsx")
    assert "localStorage" not in dialog, "画布容器自己写 localStorage：视图态就有了第二个落点"
    for name in ("viewStorage.ts", "canvasCommands.ts", "canvasStore.ts"):
        src = _canvas_code(name)
        assert "writeFileSync" not in src and "fetch(" not in src, f"{name} 绕过了 api 层"


def test_the_canvas_never_claims_a_saved_state_it_has_not_earned():
    """界面上"已同步"那句话只能由 Store 的落盘下落给，不许在别处另判一遍。

    `看不见 ≠ 没发生` 的反面：**看不见变化 ≠ 已经保存**。这一族病在注入段
    演空、面板演空上犯过两次（N47），这次最容易长在"保存中/已保存"那枚字上。
    """
    toolbar = _canvas_code("CanvasToolbar.tsx")
    assert "saving" in toolbar and "已同步" in toolbar, "工具条那句话不见了"
    canvas = _canvas_code("OutlineCanvas.tsx")
    assert "saving={store.saving}" in canvas, (
        "那句话的读数不是从 Store 拿的 —— 它就有第二个家了"
    )
    for forbidden in ("savedAt", "lastSaved", "Date.now()"):
        assert forbidden not in canvas, f"画布自己记了一次保存时间：{forbidden}"
