"""AI 改正文这件事，必须对作者**既看得见又否决得了**（§E5 的判据在 2026-11-10 换了形）。

这个文件原来钉的病灶是"一句兑现方不在模型手上的许诺"：闸门把改动扣在门外，回执只说
「作者逐处同意后才会写入」却**说不出地点**，而全仓 29 个工具零采纳入口 ——
实测 90 次成功写入有 81 次停在待审，作者每说一次「确认」，模型只能烧 15–27 次工具去核盘，
再把系统自己造成的矛盾当发现汇报回去。

翻面之后那套形态整块没了：AI 写正文**不等任何人点头就当场生效**，作者的否决改由
「未处置改动」这本账承载 —— 逐处「采纳」销账，逐处「撤销」把那几个字换回原文。
于是这里原来的主命题必须重述，否则会去钉一件已经不成立的事：

· 旧命题：「不存在一条作者没看过逐处 diff 就把改动写进正文的通道」——**已不成立**，
  现在每一笔改动都在作者看之前就先写进去了，这正是这次翻面要的效果（AI 看不见自己刚改的
  字，同一轮"改开头 → 按新开头改结尾"必然断链，见 `chapter_proposal.py` 模块头）。
· 新命题（现在还成立的那个形式）：**任何一笔 AI 正文改动，都必须在作者那一侧留下一条
  他看得见、且他能否决的账**。可见 = `GET /chapter/proposals` 能把那几处新旧对照摆出来，
  否决 = `POST /chapter/proposals/apply` 真能把那几个字换回原文。
  落盘与记账同时成立那一半由 `tests/test_auto_landing.py` 钉，这里钉的是**处置那两半**。

随之作废的还有 §E5 第二半那套"对话通道"：`pending_approval.py`、
`proposal_landing_tool.py`（`land_pending_proposals`）、`tests/test_pending_landing.py`、
以及请求体里那枚 `approve_land_pending` 授权凭据，**整块删除**。所以本文件后半的几条封条
断言方向与前身相反：前身断"这条通路存在且只有这几处产地"，现在断"它不存在，
而且谁把它加回来（哪怕只在文案里提一句）都会红"。

仍然有效的两条老规矩一条没丢：指路只许念**界面上真有的**控件；模型那一侧的每一句承诺
都必须有产地，且产地只有一处。
"""
import ast
import asyncio
import inspect
from pathlib import Path

import pytest

from app.api.endpoints import project as api
from app.api.endpoints import ws_agent
from app.langgraph_agent.nodes.agent_node import _verify_chapter_files
from app.novel_services.data import story_state
from app.prompt_registry import get_prompt_registry
from app.services.project.project_context import project_context
from app.tools.atomic import file_tools
from app.tools.registry import get_tool_registry

CID = "chapter_00001"
CHAPTER_REL = "chapters/chapter_00001_开局.md"
ORIGINAL_BODY = "他推开门，走进雨里。\n\n风很大，他裹紧了外套。"
LANDED_BODY = "他推开门，走进雨里。\n\n风很大，他攥紧了伞柄。"

#: 新语义下这句承诺的两半，缺一半就又是一句没有兑现方的话：
#: 前半"改动当场生效"（模型据此别再去核盘、别再为"让它生效"重写一遍），
#: 后半"生效 ≠ 作者认账"（模型据此别说"已保存 / 作者已确认"）。
LANDING_MARKERS = ("当场生效", "未处置改动", "生效不等于作者认账")
DISPOSAL_MARKERS = ("逐处", "撤销", "采纳")


@pytest.fixture
def book(tmp_path, monkeypatch):
    """一本已有一章正文的作品；索引刷新会真起一次 LLM 提取，本文件不关心它的结果。"""
    monkeypatch.setattr(project_context, "is_project_open", lambda: True)
    monkeypatch.setattr(project_context, "get_project_path", lambda: tmp_path)
    monkeypatch.setattr(file_tools, "_get_project_path", lambda: tmp_path)
    monkeypatch.setattr(
        story_state, "schedule_auto_update", lambda project, chapter_no, content: None
    )

    (tmp_path / "chapters").mkdir(parents=True)
    asyncio.run(api.create_chapter(api.CreateChapterRequest(title="开局")))
    asyncio.run(api.save_chapter_content(api.SaveChapterRequest(
        chapter_id=CID, content=ORIGINAL_BODY
    )))
    return tmp_path


def _system(delegated: bool) -> str:
    return get_prompt_registry().render(
        "agent.system", {"core": {}}, extra_vars={"delegated": delegated}
    ).content


def body_on_disk(root: Path) -> str:
    from app.services.chapter.chapter_text import body_of

    return body_of((root / CHAPTER_REL).read_text(encoding="utf-8"))


def edit_in_turn(root: Path, old: str, new: str):
    """真走一次 `edit_file` 写盘（不走它，这条判据就只是在读一份我们自己造的账）。"""

    async def steps():
        from app.langgraph_agent.run_context import AgentRunContext

        async with AgentRunContext(session_id="sess_e5", project_path=root):
            return await file_tools._edit_file_fn(
                file_path=CHAPTER_REL, old_string=old, new_string=new
            )

    return asyncio.run(steps())


# ═════════════════ 1. resident 能力正文（每次作者对话都在场） ═════════════════

def test_the_resident_body_says_landing_is_not_the_same_as_acceptance():
    """作者那一支渲染出的 system 里必须同时有那两半话。

    位置仍选 `chapter-dialogue` 的 body 而不是 `agent_system.json`：§E4 已经定了
    "与作者对话的准则归这条能力"，写进 system 资产就是又开一处手抄散文。
    断的仍是**渲染产物**而不是源文件文本 —— 写在某个文件里的一句话，模型可能一个字都读不到。

    前身在这里钉的是「同意分**两次**」加四个把手名（编辑器顶部 / 全保留 / ✓ / 默认关闭）。
    那两次同意今天不再是"落地要点两次按钮"，而是"**执行已经发生 ≠ 认可已经发生**"——
    分界的句子换了，"必须把两半分开说"这件事一个字没变。
    """
    text = _system(delegated=False)

    assert "[改动怎么落地]" in text, "正文写了却没进 system = 模型一个字都读不到"
    for marker in LANDING_MARKERS + DISPOSAL_MARKERS:
        assert marker in text, f"正文缺了「{marker}」，剩下的再准也补不回这一处"
    assert "作者已确认" in text, "没写出「不许说作者已确认」，模型仍会把落盘报成作者的认可"


def test_the_body_says_the_landed_change_is_revertible_without_naming_a_dead_tool():
    """文案必须同时说清"改动已经生效"和"作者随时能逐处退回"，且不许再提那条已删的对话通道。

    前身这一条钉的是反面：`land_pending_proposals` **必须在场**（"有了落地工具却不告诉模型
    它存在 = 它只会去核盘"）。那套授权凭据整块删掉之后，同一个洞换了方向 ——
    正文里再留那个工具名，模型会去调一个注册表里不存在的工具，代价是每次「确认」都撞一次
    "工具不存在"，然后回到它唯一会做的动作：烧十几轮工具去核盘。这正是 §E5 登记的病灶本尊。
    """
    text = _system(delegated=False)

    assert "land_pending_proposals" not in text, "那条对话通道已经整块删除，提它就是教模型撞墙"
    assert "approve_land_pending" not in text
    assert "当场生效" in text and "撤销" in text, (
        "只说生效不说否决 = 模型以为落盘就是定稿；只说否决不说生效 = 它又会去核盘"
    )


def test_the_delegated_branch_does_not_carry_an_author_facing_guide():
    """子Agent 那支不许出现这段：它没有作者可指路（「没有确认，没有反馈，做完就交」）。

    反向也得成立，否则第 1 条断的只是"整份 system 里恰好有这几个字"。
    """
    text = _system(delegated=True)

    assert "[改动怎么落地]" not in text
    assert "当场生效" not in text, "给子 Agent 念作者那本账，是在教它以为自己能替作者处置"
    assert "全保留" not in text, "给子 Agent 念作者的按钮，是在教它以为自己能落地"


def test_the_handoff_names_only_controls_that_exist_on_screen():
    """指路里念的把手名必须是**盘上真有的**控件，不是我们顺手编出来的词。

    这条是本轮自己咬出来的：正文第一版写"逐处点「保留这一处」"，而界面上
    那两颗按钮当时**只有图标**（一排高亮块上到处摆着动词，比两个图标更难读），
    作者照文案去找一个界面上不存在的按钮，和告诉他"同意后才会写入"却不说出地点
    是**同一种失效**：话是真的，指是错的。
    2026-11-25 起逐处那一对把那句话收在按钮自己身上（`.proposal-fold` 横向推开），
    比对的对象于是从"title/aria-label"换成"按钮里的文案"—— 判的还是同一件事。

    翻面之后这条判据第一次真正咬得住：常驻能力正文说「撤销」「采纳」，
    于是判据可以拿这两个词去比对编辑器源码里的按钮标签 ——
    以前只能断"别编一个不存在的长句"，因为文案与控件两头都是旧词，对不对得上没人查。
    ⚠️ 两头改名必须同批：只改文案不改按钮，作者就会照着提示去找一个不存在的把手；
    只改按钮不改文案，模型说的还是上一轮的词。这里判的正是"别只改一头"。
    """
    ui = Path(__file__).resolve().parents[2] / "frontend-electron/src/components/editor"
    batch = (ui / "ProposalInlineBar.tsx").read_text(encoding="utf-8")
    per_hunk = (ui / "proposalDecorations.ts").read_text(encoding="utf-8")
    copy = _system(delegated=False)

    # 逐处那对图标：按钮上的字（`.proposal-fold` 展开出来的那一格）与 aria-label
    # 是作者唯一读得到的字
    assert "ICON_CHECK" in per_hunk, "逐处「采纳」图标被换掉了"
    for verb in ("采纳", "撤销"):
        assert verb in per_hunk, f"逐处按钮里找不到「{verb}」：文案还在教作者点一个不存在的把手"
        assert verb in copy, f"控件上有「{verb}」，正文却不提它 —— 作者不知道该点哪一颗"
        assert verb in batch, f"顶栏批量把手上没有「{verb}」，文案指的逐处与顶栏是两套词"

    # 摆向：两处都是「撤销在左、采纳在右」。判的是**挂载顺序**而不是文字先后 ——
    # 散文里哪个词先出现取决于句子怎么写，而作者要的是同一朝向的肌肉记忆
    # （采纳是默认出口，占右手那颗；撤销写盘，摆在左手）。
    assert per_hunk.index("iconButton(ICON_X") < per_hunk.index("iconButton(ICON_CHECK"), (
        "逐处那对按钮换了摆向：顶栏与正文不再同向"
    )
    assert batch.index("onClick={handleRevertAll}") < batch.index("runBatch('全部采纳'"), (
        "顶栏那两个按钮换了摆向：与正文里那一对不再同向"
    )

    # 旧口径的动词不许从任何一侧溜回来：它们在翻转后指向相反的动作
    for stale in ("保留这一处", "全保留", "同时保留本章"):
        assert stale not in copy, f"正文又出现旧语义那句「{stale}」"
        assert stale not in batch, f"顶栏又出现旧语义那句「{stale}」"

    # 2026-11-25 那次统一把屏幕与文案一起换成「采纳 / 撤销」。旧词在这一族里
    # 只许作为历史出现在注释外的地方（后端存储层仍说"撤销方向"），
    # 一旦回到把手上，作者照文案找的就是一个不存在的按钮。
    for old in ("收下", "退回"):
        assert old not in per_hunk, f"逐处把手又出现旧词「{old}」"
        assert old not in batch, f"顶栏把手又出现旧词「{old}」"
        assert f"「{old}」" not in copy, f"正文又用「{old}」称呼那枚已经不叫这个名字的把手"


def test_no_copy_promises_a_chat_side_authorization_the_backend_dropped(book):
    """那条"对话通道"整块没了：任何模型看得见的文案都不许再提那枚勾选框。

    前身这一条钉的是相反的一句话 —— 它断言那枚勾选框**就长在对话框里**
    （`checked={approveLandPending}`），并据此判"两个入口都在对话框之外"那句是谎。
    现在后端已经不认这个参数（`ws_agent.py` 把它从请求体里 pop 掉就丢），
    继续让文案提它，等于给作者准备一次"我勾了而什么都没发生"的点击。

    ⚠️ 这里刻意**不**去断前端那枚开关还在不在：桌面端/网页端的拆除与后端不同批，
    把它写成判据只会让这条测试跟着另一头的进度漂。判据认的是后端那一侧的既成事实：
    生成器的签名里没有那个形参，请求体里带着它也会被丢掉。

    那句「系统补记」（`agent_node._PENDING_ONLY_NOTE`）也**不在这里查**：它仍带着旧文案，
    但它已经不可达 —— 可达性由 `test_the_pending_only_note_can_never_fire_again` 钉，
    同一件事不在两处各判一遍。
    """
    params = inspect.signature(ws_agent.sse_event_generator).parameters
    assert "approve_land_pending" not in params, "那条对话通道又被接回来了"
    # 不再去源码里找那句 `body.pop("approve_land_pending", None)`：旧客户端多带的那个键
    # 从来不会被往下传（调用处是按形参逐个传的），删掉那行 pop 也不改变任何行为 ——
    # 判据只认签名这一个事实，认文案的行数是在给自己埋一条会随清理漂红的假判据。

    receipt = edit_in_turn(book, "他裹紧了外套", "他攥紧了伞柄").message
    for name, text in (
        ("能力正文", _system(delegated=False)),
        ("写入回执", receipt),
    ):
        assert "同时保留本章" not in text, f"{name}还在指一枚后端已经不认的勾选框"
        assert "替他点头" not in text, f"{name}又把授权说成系统能替作者做的事"


# ═════════════════ 2. 写入回执（模型决定怎么回话的那一刻） ═════════════════

def test_the_write_receipt_lands_and_leaves_an_account_the_author_can_see_and_revert(book):
    """翻面后这条通路的全部承诺：改动**已经在正文里**，而作者看得见它、退得回它。

    前身钉的是闸门回执必须说出"谁在哪儿点"。闸门没了，回执只剩一句 `✅ 已编辑`；
    兑现方不再是"作者去点一次按钮才写入"，而是"作者随时能把已写入的那几字换回原文"。
    所以这里断三件事，缺一件就是新命题塌一半：
    ① 回执是成功回执，且 data 里不再有任何"这次没落盘"的键（`proposal_id` 那一族）；
    ② 盘上装的正是 AI 新写的那版（否则模型下一轮读回来仍是原文，§E5 那个核盘循环复活）；
    ③ `GET /chapter/proposals` 摆得出新旧对照，`POST /chapter/proposals/apply` 真能换回原文。
    """
    r = edit_in_turn(book, "他裹紧了外套", "他攥紧了伞柄")

    assert r.success, r.error
    assert r.message.startswith("✅ 已编辑"), f"回执说的不是「当场生效」：{r.message}"
    for stale_key in ("proposal_id", "hunk_count", "pending"):
        assert stale_key not in (r.data or {}), f"data 里又出现旧语义的 {stale_key}"

    assert body_on_disk(book) == LANDED_BODY, "改动没落盘 = 翻面没做成"

    listed = asyncio.run(api.get_chapter_proposals(chapter_id=CID))
    assert listed["success"] and len(listed["proposals"]) == 1, "作者那一侧查不到这笔账"
    hunk = listed["proposals"][0]["hunks"][0]
    assert set(hunk) == {"id", "kind", "landed", "original", "anchor", "added", "removed"}, (
        f"视图层的键漂了：{sorted(hunk)}（存储层那对 old/new 是退回方向，绝不能外泄）"
    )
    assert hunk["landed"] == ["风很大，他攥紧了伞柄。"], "landed 必须是此刻正文里的字"
    assert hunk["original"] == ["风很大，他裹紧了外套。"], "original 是点退回会变回的那句"

    back = asyncio.run(api.post_chapter_proposal_apply(
        api.ProposalApplyRequest(chapter_id=CID, proposal_id=listed["proposals"][0]["id"])
    ))
    assert back["success"] and back["applied"] == 1
    assert body_on_disk(book) == ORIGINAL_BODY, "「退回」退不回原文，作者就没有否决的那一半"
    assert asyncio.run(api.get_chapter_proposals(chapter_id=CID))["proposals"] == []


def test_the_write_receipt_no_longer_promises_an_approval_it_cannot_name(book):
    """旧措辞不许回来：**「作者逐处同意后才会写入」是一句没有兑现方的许诺**。

    这句话本身就是 §E5 那条病灶的产地。放宽它不需要谁作恶，只需要下一次
    "把回执改短一点"的顺手压缩 —— 所以断它的不在场，和断新句在场一样重要。
    新增的两句同样是旧语义的残留：它们说的都是"这一版还没进你的稿子"，而今天恰恰相反。
    """
    r = edit_in_turn(book, "他裹紧了外套", "他攥紧了伞柄")

    for stale in (
        "作者逐处同意后才会写入",
        "不要在对话框里等我点头",
        "保留这一处",
        "停在待审",
        "一个字都没有改变",
        "尚未生效",
    ):
        assert stale not in r.message, f"回执里又出现旧语义那句「{stale}」"


# ═════════════════ 3. 系统补记（作者唯一保证看见的那一行） ═════════════════

def test_the_pending_only_note_is_gone_and_stays_gone():
    """那句「全部停在待审，磁盘上的正文一个字都没有改变」连同它的判据**整块删了**。

    前身钉的是这句话的**文案**（必须说出地点、必须够硬）。翻面之后那句话本身成了谎
    —— 改动恰恰已经写进正文。中间一版改钉"可达性"（`summarize_turn_writes(...)["gated"] > 0`
    永远不成立所以它出得来不了），那已经是绕着死码做文章；今天把死码删干净，
    判据跟着升级成**存在性**：这套"宣布完成但其实没生效"的检测机制不许还留在文件里。

    为什么值得钉成存在性而不是留个恒假的分支：那句谎的代价是作者的信任，而一段
    恒不执行的分支就是给下一个人准备好的错 —— 他只要往 `tool_calls_log` 里补一个
    "没落盘"的旗标，那行早就没人核对过的文案就会重新出现在作者眼前，
    而它说的每一件事今天都是反的。（同 `app/core/timezone.py` 那条教训。）

    三条一起断，少一条都放行半个错：
    · 符号本身不许再被**定义**（`_PENDING_ONLY_NOTE` / `summarize_turn_writes`）——
      注释里提到它们的名字是翻面证词，必须允许，否则判据连"我们删过它"这件事都写不下；
    · `tool_calls_log` 的 append 里不许出现 `gated` 键 —— 那是那句话唯一的燃料；
    · 那句谎的**文案**不许以字符串常量的形式还留在文件里（注释里复述它不算）。
    """
    src = Path(inspect.getsourcefile(_verify_chapter_files) or "").read_text(encoding="utf-8")
    tree = ast.parse(src)

    live = {
        n.name
        for n in ast.walk(tree)
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
    } | {
        t.id
        for n in ast.walk(tree)
        if isinstance(n, ast.Assign)
        for t in n.targets
        if isinstance(t, ast.Name)
    }
    for dead in ("_PENDING_ONLY_NOTE", "summarize_turn_writes"):
        assert dead not in live, f"「{dead}」又被定义回来了：那段谎随时可能重新点亮"

    said = [
        n.value
        for n in ast.walk(tree)
        if isinstance(n, ast.Constant) and isinstance(n.value, str)
    ]
    assert not any("全部停在待审" in s for s in said), (
        "那句「全部停在待审」的文案还作为字符串活着 —— 它说的每一件事今天都是反的"
    )

    written_keys = []
    for call in ast.walk(tree):
        if (isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute)
                and call.func.attr == "append"
                and isinstance(call.func.value, ast.Name)
                and call.func.value.id == "tool_calls_log"
                and call.args and isinstance(call.args[0], ast.Dict)):
            written_keys.extend(
                k.value for k in call.args[0].keys if isinstance(k, ast.Constant)
            )
    assert "gated" not in written_keys, (
        "`tool_calls_log` 又开始写 `gated` 旗标了：那是那句谎唯一的燃料"
    )


# ═════════════════ 4. 封条不是摆设 ═════════════════

def test_the_landing_promise_has_one_source_and_the_dead_channel_stays_dead():
    """反向确认：这句承诺今天只该活在一个产地，而被删掉的那套授权凭据不许有残留。

    判据若断的是一个到处都有的词，它就恒过 —— 而恒过的封条会在下一次改动里永远绿着。
    前身把产地集合钉成**恰好四个文件**（含 `tools/atomic/file_tools.py` 的闸门回执、
    `tools/atomic/proposal_landing_tool.py` 的被拒指路）；那两个产地随闸门与对话通道
    一起没了，今天真正说出「当场生效」的只剩常驻能力正文那一处。
    少一个产地就是某处文案被删了，多一个就是同一个承诺长出第二份手抄 —— 两个都要红。

    后半条是这次删除的**存在性**封条：`pending_approval.py`、`proposal_landing_tool.py`、
    `tests/test_pending_landing.py` 都已整块删除，`land_pending_proposals` 既不在常驻能力
    的工具清单里、也不在工具注册表里。它们不是"暂时没接上"，而是**判据本身作废** ——
    一条"作者还没逐处看过就能替他把改动收下"的工具，在新语义下没有正当用途。
    """
    app = Path(file_tools.__file__).resolve().parent.parent.parent
    owners = sorted(
        p.relative_to(app).as_posix()
        for p in app.rglob("*")
        if p.is_file() and p.suffix in {".py", ".json"}
        and "当场生效" in p.read_text(encoding="utf-8", errors="ignore")
    )

    assert owners == [
        "prompt_registry/prompts/capabilities/chapter-dialogue.json",
    ], f"说出「当场生效」的那句话多了/少了产地：{owners}"

    for gone in (
        app / "services" / "chapter" / "pending_approval.py",
        app / "tools" / "atomic" / "proposal_landing_tool.py",
        app.parent / "tests" / "test_pending_landing.py",
    ):
        assert not gone.exists(), f"那条对话通道的文件又出现了：{gone}"

    registered = {spec.name for spec in get_tool_registry().list_tools()}
    assert "land_pending_proposals" not in registered, "那个替作者收下的工具又注册回来了"
    capability_body = (
        app / "prompt_registry" / "prompts" / "capabilities" / "chapter-dialogue.json"
    ).read_text(encoding="utf-8")
    assert "land_pending_proposals" not in capability_body, "能力工具清单又列了它"
