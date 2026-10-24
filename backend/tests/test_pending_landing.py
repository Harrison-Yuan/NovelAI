"""§E5 第二半「接通」的契约测试 T1–T8 —— "作者批准了"必须是一件事实，不是模型的一句话。

钉的是 `docs/harness-alignment.md` §E5 的三条不变量与契约 1/2/4/5/7/8：

· 不变量 1（授权是作者的一次显式动作，落在他那条消息的 metadata 上）→ T1 / T3 / T6
· 不变量 2（凭据一次性、绑轮次）→ T3 / T4(c)
· 不变量 3（范围不由模型指定，也不跨章）→ T2(a) / T4(a)(b)
· 契约 1（端点与工具同调一处 `land_proposal`）→ T5
· 契约 2（版本归属用提案自带的那对 `(session_id, turn_seq)`）→ T6
· 契约 4（三态如实回，绝不半成功报成功）→ T7
· 契约 5（幂等：同一批落两次，第二次报"这批已不在待审"）→ T3
· 契约 7（不新增事件类型、不新增存储）→ T6（凭据只住 `user/message` 的 metadata）
· 契约 8（`decisions.py` 零改动即正确计数）→ T8

为什么每条都存在（实测，不是推论，原文见 §E5「病灶」）：审阅闸门 `_review_gate` 把已有章节
正文的每一次 `edit_file` / `write_file` 变成 `prop_*.json` 而不落盘 —— **闸门射程内 90 次成功
写入里 81 次停在待审（90%）**；而当时 `app/tools/` 那 29 个工具（本工具落地后是 30 个）里
**没有任何一个能采纳提案**（`apply_hunks` 在工具层零调用，唯一写盘路径是作者点按钮的
`POST /chapter/proposals/apply`）。于是作者每在对话里说一次「确认」，模型只能烧 15–27 次工具
去核盘，再把"我让你改的东西没落盘"这件**系统自己造成的矛盾**当成发现汇报回去。

为什么"没有凭据就落不下"（T1 / T2）是这一节的核心：授权若由模型转述 —— 哪怕只是引用作者的
原话 —— 它就能挑一句**作者确实说过、意思却无关**的话（实测现场：作者那句「把第 3 章再顺一遍」
被当成"批准落地当前章这 12 处"）。逐字存在性核对挡不住这个，因为"这句话作者说过"为真而
"这句话在批准这一批"为假。所以凭据只能由**传输层**在作者按下发送那一刻铸进 `user/message`
的 metadata（那条事件流模型没有任何写入工具），而工具只认它、**参数面是零**。
⇒ 一个在幻觉里认为"作者已经批准了"的模型，落不下任何一个字：它只能调一个被拒绝的工具，
然后照实说。这正是 T1 与 T2 断言的全部内容，也是 T4 用 AST 封住参数面的理由。
"""

import ast
import asyncio
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

import pytest

from app.api.endpoints import project as api
from app.langgraph_agent.run_context import AgentRunContext, current_attribution
from app.novel_services.data import story_state
from app.novel_services.data.chapter_version_manager import ChapterVersionManager
from app.services.analytics.decisions import ACCEPT_SOURCE, compute_author_decisions
from app.services.chapter import pending_approval
from app.services.chapter.chapter_identity import format_id
from app.services.chapter.chapter_proposal import PENDING_PREFIX, ChapterProposalStore
from app.services.chapter.chapter_text import render
from app.services.chapter.pending_approval import APPROVAL_KEY, mint
from app.services.chapter.proposal_landing import land_proposal
from app.services.project.project_context import project_context
from app.tools.atomic import file_tools
from app.tools.atomic.proposal_landing_tool import (
    _land_pending_proposals_fn,
    land_pending_proposals_tool,
)
from app.tools.base import ErrorCode

APP = Path(__file__).resolve().parents[1] / "app"
TOOLS = APP / "tools"

SESS = "sess_e5"
#: 提案自带的归属：作者侧那几处改动是**另一条会话的第 3 轮**提出来的。
#: T6 靠它与 `SESS` 这一轮故意错位 —— 落地时若现读当前轮，归属就会被盖错（契约 2）。
PROPOSAL_TURN = ("sess_A", 3)

CID = "chapter_00001"
REL1 = "chapters/chapter_00001_开局.md"
REL2 = "chapters/chapter_00002_夜雨.md"
# 三个段落：hunk 是按段落算的，同一段里的两处改动会**合成一处**（T6 要"3 处改动 / 2 份提案"
# 那个形状，就得让三处改动落在三个不同段落上 —— 否则 applied 数与提案数分不开）
BODY = "他推开门，走进雨里。\n\n风很大，他裹紧了外套。\n\n雨一直下到天亮。"
BODY2 = "她点上灯，窗外是雪。\n\n雪很急，她添了件衣。"
ORIGINAL = render("开局", BODY)
ORIGINAL2 = render("夜雨", BODY2)

#: 落地类符号：出现了就意味着"这个工具能把待审改动写进正文"
#: （`land_chapter_pending` 曾在这张名单里 —— 那个"整章全落"的入口已删，理由见
#:   `proposal_landing.py` 末尾那段注释：它的射程比凭据快照宽一档，留着就是误导。）
LANDING_SYMBOLS = {"land_proposal", "apply_hunks"}
#: 不变量 3 明令禁止由模型指定的那几个名字
RANGE_ARGUMENTS = {"proposal_id", "chapter_no", "chapter_id", "hunk_ids"}


def call(coro):
    return asyncio.run(coro)


# ==================== 夹具 ====================


@pytest.fixture
def books(tmp_path, monkeypatch):
    """工厂：把 `tmp_path/<name>` 装成一本"已有若干章正文"的作品并返回它。

    闸门必须是死的（没有开关可关）：这些判据断的是"待审能不能落地"，
    一旦放行直写，每一条都会绿成恒真。
    """
    cell: Dict[str, Path] = {"root": tmp_path}
    monkeypatch.setattr(project_context, "is_project_open", lambda: True)
    monkeypatch.setattr(project_context, "get_project_path", lambda: cell["root"])
    monkeypatch.setattr(file_tools, "_get_project_path", lambda: cell["root"])
    # 提案的归属由闸门在创建那一刻盖上；这里定成 (sess_A, 3)，好让它与落地那一轮错位
    monkeypatch.setattr(file_tools, "_current_attribution", lambda: PROPOSAL_TURN)
    # 落地会调度索引刷新，那一步在测试里会真起 LLM 提取；本文件不关心它的结果
    monkeypatch.setattr(
        story_state, "schedule_auto_update", lambda project, chapter_no, content: None
    )

    def build(name: str, *chapters: Tuple[str, str]) -> Path:
        root = tmp_path / name
        cell["root"] = root
        (root / "chapters").mkdir(parents=True, exist_ok=True)
        for index, (title, text) in enumerate(chapters, start=1):
            call(api.create_chapter(api.CreateChapterRequest(title=title)))
            call(api.save_chapter_content(
                api.SaveChapterRequest(chapter_id=format_id(index), content=text)
            ))
        return root

    return build


@pytest.fixture
def book(books):
    root = books("book", ("开局", BODY))
    assert body(root) == ORIGINAL, "夹具坏了：这一章的正文没按 render 的形态落进盘上"
    return root


@pytest.fixture
def two_chapters(books):
    root = books("two", ("开局", BODY), ("夜雨", BODY2))
    assert body(root, REL2) == ORIGINAL2, "夹具坏了：第二章没落进盘上"
    return root


# ==================== 读盘的小工具 ====================


def body(root: Path, rel: str = REL1) -> str:
    return (root / rel).read_text(encoding="utf-8")


def pending_files(root: Path, chapter_no: int = 1) -> List[str]:
    """这一章目录里挂着的待审提案**文件名**（数盘上的文件，不数 store 的返回值 ——
    视图与台账各错各的，只比返回值比不出来）。"""
    directory = root / ".novelai" / "proposals" / format_id(chapter_no)
    if not directory.is_dir():
        return []
    return sorted(p.name for p in directory.iterdir() if p.name.startswith(PENDING_PREFIX))


def prop_bytes(root: Path, chapter_no: int = 1) -> Dict[str, bytes]:
    """{文件名: 原始字节}：T4(b) 断"另一章一字不动"用的是这个，不是可读文本。"""
    directory = root / ".novelai" / "proposals" / format_id(chapter_no)
    return {name: (directory / name).read_bytes() for name in pending_files(root, chapter_no)}


def versions(root: Path, chapter_id: str = CID) -> List[Dict[str, Any]]:
    return ChapterVersionManager(root).list_versions(chapter_id)


def accept_snapshots(root: Path, chapter_id: str = CID) -> List[Dict[str, Any]]:
    return [v for v in versions(root, chapter_id) if v.get("source") == ACCEPT_SOURCE]


def receipt(result) -> str:
    """把回执合成一句人话：成功时话在 `message`，被拒时 `fail()` 填的是 `error`。"""
    return " ".join(part for part in (result.message, result.error) if part)


# ==================== 作者那一条消息（唯一许可的凭据落点） ====================


def author_send(root: Path, text: str, *, approve: bool,
                chapter_id: str = CID) -> Optional[Dict[str, Any]]:
    """复刻 `sse_event_generator` 锁内那两步：先 `mint` 快照，再写一条 `user/message`。

    为什么不真跑整条生成器：`approve_land_pending=True` 那条分支做的**恰好就是这两件事**
    （`ws_agent.py:220-242`），而整条生成器还要 DB 会话与一次真 LLM 请求。
    通道没有换：凭据仍然经 `project_context.save_chat_message` 落进 `user/message` 事件 ——
    那是契约 7 唯一许可的落点（不新增事件类型、不新增存储）。
    """
    record = mint(root, chapter_id) if approve else None
    project_context.save_chat_message(SESS, {
        "role": "user",
        "content": text,
        "timestamp": "2026-10-24T10:00:00",
        **({"metadata": {APPROVAL_KEY: record}} if record else {}),
    })
    return record or None


def land_in_turn(root: Path, text: str, *, approve: bool, chapter_id: str = CID,
                 between=None) -> Tuple[Optional[Dict[str, Any]], Any]:
    """开一轮**真的**运行上下文：作者发一句话，然后调工具。

    工具的两份取数（作品路径、事件流）靠 `run_context` / `event_log` 的 contextvar，
    所以这里用 `AgentRunContext` 真开一轮，不去 monkeypatch 那两个名字 —— 被测的仍然是
    生产代码的取数方式本身。`between` 是"作者消息已落、工具未调"之间的异步钩子
    （模拟本轮里发生的事：作者自己改了原文，或模型又提了一份新改动）。
    """
    async def go():
        async with AgentRunContext(session_id=SESS, project_path=root) as ctx:
            record = author_send(root, text, approve=approve, chapter_id=chapter_id)
            ctx.event_log.record_turn_start(text)
            if between is not None:
                await between()
            return record, await _land_pending_proposals_fn()

    return call(go())


# ==================== 造待审提案（走闸门，不走后门） ====================


async def apropose(old: str, new: str, rel: str = REL1) -> str:
    """经审阅闸门登记一份待审改动（作者侧那一章的正文因此一字不动）。"""
    result = await file_tools._edit_file_fn(file_path=rel, old_string=old, new_string=new)
    assert result.success and result.data.get("proposal_id"), \
        f"夹具坏了：这一处改动没被扣成待审（{receipt(result)}）"
    return result.data["proposal_id"]


async def apropose_multi(pairs: Sequence[Tuple[str, str]], rel: str = REL1) -> str:
    """一份提案、多处改动（内联审阅里逐处各有 ✓/✕ 的那个形状）。"""
    result = await file_tools._edit_file_fn(
        file_path=rel, mode="multi",
        replacements=[{"old_string": o, "new_string": n} for o, n in pairs],
    )
    assert result.success and result.data.get("proposal_id"), \
        f"夹具坏了：这一批改动没被扣成一份待审提案（{receipt(result)}）"
    return result.data["proposal_id"]


def propose(old: str, new: str, rel: str = REL1) -> str:
    return call(apropose(old, new, rel))


def propose_multi(pairs: Sequence[Tuple[str, str]], rel: str = REL1) -> str:
    return call(apropose_multi(pairs, rel))


# ==================== AST 层的两把尺子 ====================


def calls_by_name(path: Path) -> Dict[str, List[Tuple[str, int]]]:
    """模块里的调用点：{被调名: [(所在最内层函数, 行号)]}。

    按 AST 而不是按文本数：`decisions.py` 的 docstring 里就写着
    `version_source="pre_accept"`，用子串数会多出一处假产地。
    """
    tree = ast.parse(path.read_text(encoding="utf-8"))
    out: Dict[str, List[Tuple[str, int]]] = {}

    def walk(node: ast.AST, where: str) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                walk(child, child.name)
                continue
            if isinstance(child, ast.Call):
                func = child.func
                name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
                out.setdefault(name, []).append((where, child.lineno))
            walk(child, where)

    walk(tree, "<module>")
    return out


def literal_keyword_sites(keyword: str, value: str) -> List[Tuple[str, int]]:
    """全 app/ 里以字面量 `keyword=value` 调函数的地方（相对路径, 行号）。"""
    hits: List[Tuple[str, int]] = []
    for path in sorted(APP.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            for kw in node.keywords:
                if kw.arg == keyword and isinstance(kw.value, ast.Constant) and kw.value.value == value:
                    hits.append((path.relative_to(APP).as_posix(), node.lineno))
    return hits


def _static_parameter_names(node: Optional[ast.AST]) -> Optional[List[str]]:
    """从 `parameters=[ToolParameter(name="x", ...)]` 静态取出参数名；取不出来返回 None。

    取不出来必须显式失败（而不是"那就不断了"）：一条读不到清单的封条是恒真的封条。
    """
    if not isinstance(node, ast.List):
        return None
    names: List[str] = []
    for element in node.elts:
        if isinstance(element, ast.Call):
            for kw in element.keywords:
                if kw.arg == "name" and isinstance(kw.value, ast.Constant):
                    names.append(str(kw.value.value))
        elif isinstance(element, ast.Dict):
            for key, val in zip(element.keys, element.values):
                if isinstance(key, ast.Constant) and key.value == "name" and isinstance(val, ast.Constant):
                    names.append(str(val.value))
        else:
            return None
    return names


def tool_declarations(root: Path) -> List[Dict[str, Any]]:
    """解析 `app/tools/**` 里每一处 `Tool(...)` 声明：名字、静态参数清单、实现函数的形参与调用。

    为什么按 AST 而不是读运行期注册表：注册表里的 `parameters` 是**已经构造好的对象**，
    读它只能证明"今天这一份是空的"；而这条封条要防的是"有人给这个工具加一个 `proposal_id`
    形参"——那是一次源码改动，只有源码级封条看得见（手法同 `test_the_analytics_layer_never_writes`）。
    """
    out: List[Dict[str, Any]] = []
    for path in sorted(root.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        functions = {
            node.name: node
            for node in ast.walk(tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        }
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Call) and getattr(node.func, "id", "") == "Tool"):
                continue
            kwargs = {kw.arg: kw.value for kw in node.keywords}
            name = kwargs["name"].value if isinstance(kwargs.get("name"), ast.Constant) else "<动态>"
            declared = _static_parameter_names(kwargs.get("parameters"))
            implementation = kwargs.get("function")
            impl_name = getattr(implementation, "id", "") if isinstance(implementation, ast.Name) else ""
            definition = functions.get(impl_name)
            formal: List[str] = []
            called: Set[str] = set()
            if definition is not None:
                args = definition.args
                formal = [a.arg for a in [*args.posonlyargs, *args.args, *args.kwonlyargs]]
                if args.vararg:
                    formal.append(args.vararg.arg)
                if args.kwarg:
                    formal.append(args.kwarg.arg)
                for inner in ast.walk(definition):
                    if isinstance(inner, ast.Call):
                        func = inner.func
                        called.add(
                            func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
                        )
            out.append({
                "name": str(name),
                "file": path.relative_to(root).as_posix(),
                "parameters": declared,
                "function": impl_name,
                "formal": formal,
                "calls": called,
            })
    return out


# ═══════════════════════ T1｜没有凭据就落不下 ═══════════════════════


def test_without_a_credential_nothing_lands(book):
    """T1｜直接调工具（作者那句话没带凭据）⇒ 拒绝、零写入、零版本快照、提案一份不少。

    这一条是 §E5 第二半存在的理由本身：模型认为"作者已经批准了"时，它手上唯一能做的是
    **调一个会被拒绝的工具**。若这里落下了任何一个字，不变量 1 就整体作废，
    而"作者没看 diff 就点头"会变成常态。
    """
    first = propose("他裹紧了外套", "他攥紧了伞柄")
    second = propose("他推开门", "他侧身让开")
    props_before = prop_bytes(book)
    total_before = len(versions(book))

    record, result = land_in_turn(book, "确认，全部保留", approve=False)

    assert record is None, "夹具坏了：作者没勾开关却铸出了一份凭据"
    assert result.success is False, "作者没授权却报成功 —— §E5 的核心保证当场失效"
    assert result.error_code == ErrorCode.PERMISSION_DENIED, \
        f"拒绝必须是 PERMISSION_DENIED（模型据此停止重试），实际是 {result.error_code}"
    assert body(book) == ORIGINAL, f"被拒的一轮里正文被改了字：{body(book)!r}"
    assert prop_bytes(book) == props_before, "被拒时不许消费任何一份提案：它们照原样挂在待审里"
    assert len(versions(book)) == total_before, "一次拒绝吃掉了作者一个版本名额"
    assert not accept_snapshots(book), "被拒的一轮里出现了 pre_accept 快照 = 真落过盘"
    assert {p.id for p in ChapterProposalStore(book).list_pending(1)} == {first, second}, \
        "两份待审提案读回来必须还认得这两个 id，不只是文件名还在"

    text = receipt(result)
    assert "没有授权" in text and "一个字都没写" in text, \
        f"回执没把'为什么没动'说出来，模型会翻译成'系统坏了'：{text}"
    # 被拒的那一刻是模型唯一会去指路的时刻：两个入口缺一个，作者就永远找不到那枚开关
    assert "编辑器顶部" in text and "全保留" in text, f"回执没指按钮那一个入口：{text}"
    assert "勾上" in text and "同时保留本章" in text and "处待审改动" in text, \
        f"回执没指'下一次发消息时勾选'这一个入口（界面写的是「同时保留本章 N 处待审改动」）：{text}"
    assert "不要重复提交" in text, "没拦'重提同一处来绕过闸门'这句话，模型会去再 edit 一遍"


# ═══════════════════ T2｜模型引用作者原话不等于授权 ═══════════════════


def test_the_tool_has_no_argument_surface_to_plead_with():
    """T2｜工具**根本没有**任何参数：它连"转述作者原话"的接口都没有（§E5 不变量 1/3）。

    这条断的是形状而不是行为，因为形状才是根子：只要参数面上还有一个能装"作者说了什么"
    或"要落哪一份"的口子，裁决权就交回了模型手上 —— 它不必说谎，只需挑一句真的话。
    """
    assert land_pending_proposals_tool.parameters == [], \
        f"参数面不再为空：{[p.name for p in land_pending_proposals_tool.parameters]}"
    schema = land_pending_proposals_tool.to_schema()["function"]["parameters"]
    assert schema["properties"] == {} and schema["required"] == [], \
        f"发给模型的 function schema 里长出了字段：{schema}"
    with pytest.raises(TypeError):
        call(_land_pending_proposals_fn(proposal_id="prop_x"))  # 想指定范围也无门


def test_quoting_the_authors_own_words_is_not_a_credential(book):
    """T2｜作者**真的说过**「确认，全部保留」这句话，但那条消息没带凭据 ⇒ 仍然落不下。

    这就是本节核心那句"存在性核对为真、授权核对为假"的实体：`user/message` 里确实躺着
    那句原话（测试先断它在，否则这条断的是"没有消息"而不是"没有凭据"），
    而落地判的是 metadata 上那份快照，不是正文里那串字。
    """
    pid = propose("他裹紧了外套", "他攥紧了伞柄")

    async def scenario():
        async with AgentRunContext(session_id=SESS, project_path=book) as ctx:
            author_send(book, "确认，全部保留", approve=False)
            ctx.event_log.record_turn_start("确认，全部保留")
            quoted = [m for m in ctx.event_log.conversation() if m.get("role") == "user"]
            assert [m["content"] for m in quoted] == ["确认，全部保留"], \
                "作者那句原话必须真的在流里，否则这条断的不是'引用不等于授权'"
            # 模型再把这句话转述进对话历史（assistant/message），一样不算授权
            ctx.event_log.record_chat_message(
                "assistant", "作者已确认「全部保留」，我现在把这 1 处落进正文。"
            )
            assert pending_approval.read(ctx.event_log) is None, \
                "读凭据的入口居然从正文里认出了授权 —— 不变量 1 被从读侧绕开"
            return await _land_pending_proposals_fn()

    result = call(scenario())

    assert result.success is False and result.error_code == ErrorCode.PERMISSION_DENIED
    assert body(book) == ORIGINAL, "作者说过这句话 ≠ 他点过那枚开关：一个字都不该写"
    assert ChapterProposalStore(book).get(1, pid) is not None, "被引用出来的'授权'不该消费提案"


# ═══════════════════ T3｜凭据一次性、绑轮次 ═══════════════════


def test_the_same_credential_cannot_land_the_batch_twice(book):
    """T3｜同一轮连调两次：第二次不许再写一个字，且必须**报成功**说"这批已不在待审"。

    契约 5。模型重试是常态，报错会诱导它"换个方式再试一次"（那是重提同一处改动），
    而这里的正确动作就是别再试。
    """
    pid = propose("他裹紧了外套", "他攥紧了伞柄")

    async def scenario():
        async with AgentRunContext(session_id=SESS, project_path=book) as ctx:
            record = author_send(book, "确认，全部保留", approve=True)
            ctx.event_log.record_turn_start("确认")
            first = await _land_pending_proposals_fn()
            landed = body(book)
            second = await _land_pending_proposals_fn()
            return record, first, landed, second, body(book), len(accept_snapshots(book))

    record, first, landed, second, after, snapshot_count = call(scenario())

    assert record["proposal_ids"] == [pid] and record["chapter_no"] == 1, \
        f"凭据快照坏了：{record}"
    assert first.success and first.data["applied"] == 1, f"第一次没落地：{receipt(first)}"
    assert second.success is True, "幂等这条不许变成报错（契约 5）：" + receipt(second)
    assert "已不在待审" in second.message, f"第二次没说出'这批已不在待审'：{second.message}"
    assert second.data["applied"] == 0, f"第二次又写了一遍：{second.data}"
    assert after == landed, "同一份凭据第二次来把正文重写了一遍（两次写入会吃掉作者的手改）"
    assert snapshot_count == 1, "一次凭据写出两个 pre_accept 快照 = 采纳被重计（口径见 T8）"
    assert ChapterProposalStore(book).get(1, pid) is None


def test_the_next_author_message_does_not_inherit_the_credential(book):
    """T3｜凭据不跨轮：下一轮那句没勾开关的话，落不了上一批遗留的任何待审。

    第一轮授权只覆盖 P1；本轮模型又提了 P2（P2 不在快照上 ⇒ 落不了，见 T4(c)），
    于是第二轮开始时章里**还挂着待审项**。作者第二句话不带凭据 ⇒ 必须整批拒。
    """
    propose("他裹紧了外套", "他攥紧了伞柄")

    async def new_change():
        return await apropose("他推开门", "他侧身让开")

    async def scenario():
        async with AgentRunContext(session_id=SESS, project_path=book) as ctx:
            author_send(book, "确认，全部保留", approve=True)
            ctx.event_log.record_turn_start("确认")
            leftover = await new_change()
            first = await _land_pending_proposals_fn()
            after_first = body(book)
            versions_after_first = len(versions(book))
            # 下一轮：作者换了一句话，那枚开关没勾
            author_send(book, "再把结尾顺一遍", approve=False)
            ctx.event_log.record_turn_start("顺结尾")
            second = await _land_pending_proposals_fn()
            return first, second, leftover, after_first, body(book), versions_after_first

    first, second, leftover, after_first, final_body, version_count = call(scenario())

    assert first.success and first.data["applied"] == 1
    assert second.success is False and second.error_code == ErrorCode.PERMISSION_DENIED, \
        "上一轮的凭据被下一轮继承了（不变量 2 的'绑轮次'作废）"
    assert final_body == after_first, f"新一轮没授权却动了正文：{final_body!r}"
    assert len(versions(book)) == version_count
    assert pending_files(book) == [f"{leftover}.json"], \
        f"本轮新提的那份必须还挂在待审里：{pending_files(book)}"


# ═════════════ T4｜范围不可指定（AST 封条）、也不跨章 ═════════════


def test_no_landing_tool_takes_a_scope_parameter():
    """T4(a)｜AST 级封条：凡是调落地符号的工具，参数面里不许出现 proposal_id / chapter / hunk。

    只看 `app/tools/**`：HTTP 端点本来就要收 `proposal_id`（`project.py` 的
    `ProposalApplyRequest`），那是作者点按钮时的参数，不是模型的参数面 —— 把 app/ 整个圈进来
    只会得到一条永远为假、于是被顺手放宽的判据。
    """
    declarations = tool_declarations(TOOLS)
    assert declarations, f"没解析出任何工具声明：{TOOLS}"
    by_name = {d["name"]: d for d in declarations}
    assert "land_pending_proposals" in by_name, \
        f"解析不到落地工具声明，这条封条就成了恒真：{sorted(by_name)}"

    landing = [d for d in declarations if d["calls"] & LANDING_SYMBOLS]
    assert [d["name"] for d in landing] == ["land_pending_proposals"], (
        f"全 app/tools 里能落地的工具应当只有这一个，实际是：{[d['name'] for d in landing]}；"
        "多一个就多一份采纳实现（契约 1）"
    )
    for tool in landing:
        assert tool["parameters"] is not None, \
            f"{tool['name']} 的 parameters= 是动态构造的，静态读不出来：{tool['file']}"
        assert tool["parameters"] == [], (
            f"{tool['name']} 的参数面不再为空 —— 禁收的范围参数是 {sorted(RANGE_ARGUMENTS)}，"
            f"实际收到 {tool['parameters']}（模型能指定对象，就等于替作者猜意思）"
        )
        assert tool["formal"] == [], \
            f"{tool['name']} 的实现函数 {tool['function']} 有形参 {tool['formal']}，" \
            "那等于给'替作者猜意思'留了一个入口（不变量 3）"


def test_a_credential_anchored_in_one_chapter_does_not_reach_the_next(two_chapters):
    """T4(b)｜两章都挂着待审，凭据锚在第 1 章 ⇒ 第 2 章那份 `prop_*.json` 逐字节不变。

    这就是 `creation-scenarios.md` §6.7 那条成文决定的守门测试（"一处改动要不要，
    只有对着那一段的作者能判断"）。射程被锁成"作者当前打开那一章"，为的是复现
    作者按下发送时他眼前的那块红绿；一旦有人把它扩成"这一轮改过的所有章一起落"，
    作者面前就只剩一串计数，那条决定就翻了。
    """
    in_one = propose("他裹紧了外套", "他攥紧了伞柄")
    in_two = propose("她添了件衣", "她推开窗", rel=REL2)
    chapter_two_before = prop_bytes(two_chapters, 2)
    body_two_before = body(two_chapters, REL2)
    assert in_one != in_two and pending_files(two_chapters, 2) == [f"{in_two}.json"], \
        "夹具坏了：两章都该挂着一份待审"

    record, result = land_in_turn(two_chapters, "确认，全部保留", approve=True)

    assert record["chapter_no"] == 1 and record["proposal_ids"] == [in_one], f"锚错了：{record}"
    assert result.success and result.data["applied"] == 1, f"当前章那批没落地：{receipt(result)}"
    assert "他攥紧了伞柄" in body(two_chapters), "当前章该落的没落"
    assert prop_bytes(two_chapters, 2) == chapter_two_before, \
        f"第二章的提案被消费/改写了：{pending_files(two_chapters, 2)} vs {list(chapter_two_before)}"
    assert body(two_chapters, REL2) == body_two_before, "跨章落盘：作者没打开的那一章被改了字"
    assert ChapterProposalStore(two_chapters).get(2, in_two) is not None, \
        "第二章那份提案必须还挂在待审里，等作者自己对着它点头"
    assert "已落地 1 处改动（第 1 章，1 份提案）" in result.message, \
        f"回执没把射程说成「只有当前章那一份」：{result.message}"


def test_the_snapshot_only_covers_what_hung_there_when_the_author_pressed_send(book):
    """T4(c)｜一次性的实质：授权覆盖的是"按下发送那一刻悬着的那一批"，不是"本轮我做的所有事"。

    凭据是快照而不是旗标（`pending_approval.mint` 的 docstring）。若它只是一个 `true`，
    模型就能在同一轮里再提一批作者从没看过 diff 的改动，让那批跟着这句话落盘 ——
    那正是"作者没看 diff 就点头"变成常态的那条路。
    """
    authorized = propose("他裹紧了外套", "他攥紧了伞柄")
    raised: Dict[str, str] = {}

    async def raised_later():
        raised["id"] = await apropose("他推开门", "他侧身让开")

    record, result = land_in_turn(book, "确认", approve=True, between=raised_later)

    assert record["proposal_ids"] == [authorized] and record["hunks"] == 1, \
        f"快照只该覆盖按下发送那一刻悬着的那一份：{record}"
    assert result.success and result.data["applied"] == 1, f"回执：{receipt(result)}"
    assert "他攥紧了伞柄" in body(book), "授权的那一处该落进正文"
    assert "他侧身让开" not in body(book), "本轮新提的那一处跟着落了地：作者没看过它的 diff"
    assert "他推开门" in body(book), "正文被整章覆写了：落地只该写点中的那几处"
    assert pending_files(book) == [f"{raised['id']}.json"], \
        f"没在授权清单上的那一份必须还挂在待审里：{pending_files(book)}"
    assert result.data["remaining"] == 1, f"没授权的那一份该报成剩余待审：{result.data}"


# ═══════════════════ T5｜单一采纳实现 ═══════════════════


def test_endpoint_and_tool_land_through_the_same_service_function(book, monkeypatch):
    """T5｜两条通道都经由 `land_proposal`（契约 1）：数调用次数，不看源码里提没提它。

    patch 打在**生产模块的属性**上（`app.services.chapter.proposal_landing.land_proposal`）：
    端点与工具都是在函数体内 `from ... import land_proposal`，取的就是那一刻的模块属性，
    所以这样能抓到真调用。若哪条通道一条都没记上，它走的就是别的实现（第二份采纳逻辑）。
    """
    seen: List[Tuple[int, str]] = []
    real = land_proposal

    def spy(project_path, chapter_no, proposal_id, hunk_ids=None):
        seen.append((chapter_no, proposal_id))
        return real(project_path, chapter_no, proposal_id, hunk_ids)

    monkeypatch.setattr("app.services.chapter.proposal_landing.land_proposal", spy)

    by_button = propose("他裹紧了外套", "他攥紧了伞柄")
    call(api.post_chapter_proposal_apply(
        api.ProposalApplyRequest(chapter_id=CID, proposal_id=by_button)
    ))
    assert seen == [(1, by_button)], \
        f"HTTP 端点没经由唯一服务函数落地（它自己实现了一遍）：{seen}"

    by_dialogue = propose("他推开门", "他侧身让开")
    _, result = land_in_turn(book, "确认，全部保留", approve=True)
    assert result.success, f"对话通道没落地：{receipt(result)}"
    assert seen == [(1, by_button), (1, by_dialogue)], \
        f"工具没走 land_proposal（走了第二份采纳实现）：{seen}"


def test_the_endpoint_no_longer_carries_a_second_apply_implementation():
    """T5｜AST 封条：`project.py` 里**不再出现**对 `apply_hunks` 的直接调用。

    实测（写这条时跑的）：全 `app/` 只剩两处直接调用 —— 服务层唯一写盘点
    `proposal_landing.land_proposal`，以及 `chapter_proposal.hunk_is_applicable`
    （它拿 `apply_hunks` 试定位一遍来判"这一处还落得了地吗"，不落盘、也不是采纳实现）。
    这条判据把"落地只剩一处"钉住：多一处，冲突判据就有两份，同一个提案会
    点按钮成功、走对话半写。
    """
    endpoint = calls_by_name(APP / "api" / "endpoints" / "project.py")
    assert endpoint.get("apply_hunks", []) == [], \
        f"端点里又自己实现了一遍采纳（第二份冲突判据）：{endpoint['apply_hunks']}"
    assert endpoint.get("land_proposal", []) != [], \
        "采纳端点没调 land_proposal：契约 1 要求的'同调一处'已经断了"

    producers: Dict[str, List[str]] = {}
    for path in sorted(APP.rglob("*.py")):
        hits = calls_by_name(path).get("apply_hunks")
        if hits:
            producers[path.relative_to(APP).as_posix()] = [where for where, _line in hits]
    assert set(producers) == {
        "services/chapter/chapter_proposal.py",
        "services/chapter/proposal_landing.py",
    }, f"`apply_hunks` 的调用点变成了：{producers}"
    # 写盘性质的那一次只许有一个函数持有它；另一处是失效判据（试定位，不落盘）
    assert producers["services/chapter/proposal_landing.py"] == ["land_proposal"], \
        f"服务层里写盘性质的 apply_hunks 调用不止 land_proposal 一处：{producers}"
    assert producers["services/chapter/chapter_proposal.py"] == ["hunk_is_applicable"], (
        f"'这一处还落得了地吗'有了第二个答案（它必须与 apply 同源）：{producers}"
    )


# ═══════════════ T6｜真链：落地、快照、归属不许盖成当前轮 ═══════════


def test_a_credential_lands_the_batch_and_keeps_the_proposals_own_attribution(book):
    """T6｜带凭据的作者消息 ⇒ 那批 `prop_*.json` 消失、正文变成期望文本、
    `pre_accept` 快照在、且**快照的归属是提案自带的那一对**。

    契约 2 的实体。这里故意造成错位：提案由 `sess_A` 第 3 轮产生，而落地时**当前**
    运行上下文是 `SESS` 的第 1 轮。若落地那一刻现读当前轮（`current_attribution()`），
    作者的一次点击就被记到别人那轮头上（`chapter_proposal.py:167-171` 明令禁止的那件事）
    —— 后果不是报错，是"整体撤回这次任务"退错版本，而界面看着全成功。
    """
    single = propose("他裹紧了外套", "他攥紧了伞柄")
    batch = propose_multi([("他推开门", "他侧身让开"), ("雨一直下到天亮", "雨下到四更才停")])
    expected = render("开局", "他侧身让开，走进雨里。\n\n风很大，他攥紧了伞柄。\n\n雨下到四更才停。")

    async def scenario():
        async with AgentRunContext(session_id=SESS, project_path=book) as ctx:
            record = author_send(book, "确认，全部保留", approve=True)
            ctx.event_log.record_turn_start("确认")
            live = current_attribution()
            result = await _land_pending_proposals_fn()
            return record, live, result

    record, live, result = call(scenario())

    assert sorted(record["proposal_ids"]) == sorted([single, batch]), f"快照没盖住整批：{record}"
    assert live == (SESS, 1) and live != PROPOSAL_TURN, \
        f"错位没造成（当前轮是 {live}）：那这条判据断不到'归属被盖错'那件事"
    assert result.success and result.data["applied"] == 3, f"回执：{receipt(result)}"
    assert pending_files(book) == [], f"那批 prop_*.json 没消失：{pending_files(book)}"
    assert body(book) == expected, f"磁盘正文不等于期望的新文本：{body(book)!r}"

    snapshots = accept_snapshots(book)
    assert len(snapshots) == 2, f"两份提案该留两版 pre_accept 快照：{snapshots}"
    for snapshot in snapshots:
        assert (snapshot.get("session_id"), snapshot.get("turn_seq")) == PROPOSAL_TURN, (
            f"归属被盖成落地那一刻的当前轮 {live} 了：这一版记的是 {snapshot.get('session_id')}"
            f" 第 {snapshot.get('turn_seq')} 轮，撤回任务时会退错版本（契约 2）"
        )
    manager = ChapterVersionManager(book)
    # 两份提案谁先落地由 `list_pending` 的 (created_at, id) 排序决定，不假设先后：
    # 对的内容是"每一次落地都存下它将要覆盖的那一版"，所以**必有一版是落地前的原稿**，
    # 而没有任何一版是落地后的成品（成品在盘上，另存一份就是第二份事实）。
    contents = [manager.get_version_content(CID, s["version"]) for s in snapshots]
    assert ORIGINAL in contents, \
        f"第一份落地没把'它要覆盖掉的那一版'存下来：{contents}"
    assert all(text != expected for text in contents), \
        "某版快照存的是落地**之后**的正文：那它就不是 pre_accept，撤回会退过头"


# ═══════════════════════ T7｜冲突三态 ═══════════════════════


def test_a_conflicting_proposal_is_not_written_and_stays_pending(book):
    """T7｜落地前作者把那一处原文改掉了 ⇒ 回 `conflict`，正文不被覆盖，提案仍在。

    契约 4：三态如实回，绝不半成功报成功。编辑器 3 秒防抖自动保存与 Agent 改盘并存，
    拿提案盖掉作者自己的改动是静默丢稿 —— 这里唯一不可原谅的失败。
    """
    pid = propose("他裹紧了外套", "他攥紧了伞柄")
    hunk_id = ChapterProposalStore(book).get(1, pid).hunks[0].id
    authored = "他推开门，走进雨里。\n\n风很大，她自己重写了这句。\n\n雨一直下到天亮。"

    async def author_saves():
        await api.save_chapter_content(
            api.SaveChapterRequest(chapter_id=CID, content=authored)
        )

    record, result = land_in_turn(book, "确认，全部保留", approve=True, between=author_saves)

    assert record["proposal_ids"] == [pid], f"夹具坏了：凭据没盖住那一份 {record}"
    assert result.success is True, f"conflict 不是故障，不该整体报错：{receipt(result)}"
    assert result.data["applied"] == 0 and result.data["landed"] == 0, \
        f"半成功被报成了成功：{result.data}"
    assert result.data["blocked"] == 1, f"那一处冲突没被申报出来：{result.data}"
    assert "conflict" in result.message, f"回执里读不到三态之一：{result.message}"
    assert "已落地 0 处" in result.message, \
        f"落地 0 处却说了别的成绩：{result.message}"
    states = result.data["results"][0]
    assert (states["status"], states["proposal_id"], states["hunk_id"]) == \
        ("conflict", pid, hunk_id), f"没带出是哪一份的哪一处：{states}"

    text = body(book)
    assert "她自己重写了这句" in text, f"作者自己的改动被盖掉了：{text!r}"
    assert "他攥紧了伞柄" not in text, "冲突的那一处被硬写进正文了"
    assert pending_files(book) == [f"{pid}.json"], \
        f"conflict 的那份提案被顺手消费掉了（作者再也点不到它）：{pending_files(book)}"
    assert not accept_snapshots(book), "冲突的一轮里写了 pre_accept 快照 = 盘上真被动过"


# ═══════════════════ T8｜作者决策读数口径不变 ═══════════════════


def test_the_new_channel_needs_no_new_bucket_in_the_decisions_reading(book):
    """T8｜同一份事件流，在走对话通道落地前后各跑一次 `compute_author_decisions`：
    accepts 不重计也不漏计，且这条新通道**不需要新增任何桶**（契约 8）。

    对照组是同一条链上另一条已有通道：作者点按钮走 HTTP 端点。两条通道各落一份提案，
    读数应当是 2 —— 一份不多（把一次采纳数成两次，作者的真实决定被灌水）、一份不少
    （对话通道落的改动没进读数，"作者到底点了什么"就缺一截）。
    若这里数不对，按 §E5 的说法**先回去修契约 2**（版本归属），而不是补一个桶。
    """
    by_button = propose("他裹紧了外套", "他攥紧了伞柄")
    by_dialogue = propose("他推开门", "他侧身让开")

    before = compute_author_decisions(book)
    assert before.accepted == 0, f"落地之前就该没有采纳：{before.accepted}"
    buckets_before = dict(before.writes_by_bucket)

    call(api.post_chapter_proposal_apply(
        api.ProposalApplyRequest(chapter_id=CID, proposal_id=by_button)
    ))
    mid = compute_author_decisions(book)
    assert mid.accepted == 1, "对照组坏了：按钮那次采纳没被读到"

    record, result = land_in_turn(book, "确认，全部保留", approve=True)
    assert record["proposal_ids"] == [by_dialogue], \
        f"对话通道授权的该是剩下那一份，实际快照是 {record}"
    assert result.success and result.data["applied"] == 1, f"对话通道没落地：{receipt(result)}"
    assert ChapterProposalStore(book).get(1, by_dialogue) is None, "对话通道那份提案没被消费"

    after = compute_author_decisions(book)
    assert after.accepted == 2 == mid.accepted + 1, (
        f"对话通道这次采纳没进读数（漏计），或被重计：{mid.accepted} → {after.accepted}。"
        "读数不对先查契约 2（pre_accept 快照的归属与份数），别新增桶"
    )
    assert after.accepted == len(accept_snapshots(book)), \
        "采纳次数与盘上 pre_accept 快照条数不一致：一份采纳既不该多存一版也不该漏存"
    assert dict(after.writes_by_bucket) == buckets_before, (
        f"为这条新通道多出了一个桶：{buckets_before} → {after.writes_by_bucket}。"
        "落进正文的改动不是「AI 动了账本」，它该只被算成一次采纳"
    )
    assert "manuscript" not in after.writes_by_bucket, \
        "章节正文落盘被折成了非章节写入：那一桶本来就是用来暴露'正文绕过闸门'的"


def test_the_accept_label_is_written_in_exactly_one_place():
    """T8 的另一半：`version_source="pre_accept"` 这个标签现在只由服务层那唯一一处落地写。

    读数靠的就是这个字符串（`ACCEPT_SOURCE`）。它的产地从端点搬进 `land_proposal` 是 T5
    那次抽取的结果 —— 抽取时若漏搬，或在别处又写一遍，`decisions.py` 就会**静默**停止计数
    或双计，而界面一切正常。这里按 AST 数（docstring 里也写着这个字面量，子串数会得出假产地）。
    """
    sites = literal_keyword_sites("version_source", ACCEPT_SOURCE)
    assert {rel for rel, _line in sites} == {"services/chapter/proposal_landing.py"}, \
        f"`pre_accept` 标签出现了新的产地或已消失：{sites}"
    assert pending_approval.APPROVAL_KEY == "land_pending_approval", \
        "凭据键名改了：写侧（传输层）与读侧（工具）必须一起改，这里只有一处定义"
