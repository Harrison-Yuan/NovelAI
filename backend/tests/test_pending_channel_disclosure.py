"""待审改动的那次同意，必须被说成一条**有地点的通道**。

这是 `docs/harness-alignment.md` §E5 **第一半**的验收位（规格里的 T9）。
它登记的病灶不是"少一个按钮"，是一句**兑现方不在模型手上的许诺**：

· 实测 7 条会话流 / 84 轮 / 220 次请求：**闸门射程内 90 次成功写入章节正文，
  81 次（90%）停在待审**，而 29 个工具里**零采纳入口**（唯一的落地路径是
  作者点按钮的 `POST /chapter/proposals/apply`）；
· 闸门回执那一句是 `磁盘上仍是原文，作者逐处同意后才会写入`（原 `file_tools.py:330`）
  —— 句子是真的，但**没说出地点**；
· 全份 `agent_system.json` 里"闸门/提案"只出现在 **`delegated` 那一支**（讲给被派出去
  的子 Agent 听），作者对话那一支的 `[核心准则]` 四条（确认即执行 / 反馈识别 /
  指代绑定 / 提议要具体）**一条都没提审批通道在哪**；resident 能力正文里
  `提案` / `待审` / `保留` / `闸门` 四词零命中（grep 实测）。

⇒ **"确认即执行"这条准则被写在了一份根本没有确认通道的系统里。**
于是作者每在对话里说一次「确认」，模型只能烧 15–27 次工具去核盘，然后把
"我让你改的东西没落盘"这件系统自己造成的矛盾当成发现汇报回去
（真实第 15–16 轮：「确认」→ 15 次工具 → 答"7 处改动一处未落盘"；「我批了」→
27 次工具 → 答"全部 13 处已落盘"）。

还有一个比"少点几次"更值钱的**可达性**事实必须一起说：那根操作条
**只在作者打开那一章、且该章有待审项时才渲染**（`ProposalInlineBar.tsx:5-6`）。
作者没打开那一章，那个把手对他**不存在** —— 今天没有任何人告诉他这件事。

本文件钉三处文案（改哪与为什么见 §E5 那张表）：resident 能力正文、闸门回执、
`_PENDING_ONLY_NOTE`。断的都是**渲染产物**而不是源文件文本 —— 与 P3 那条
「注册 ≠ 挂载」同族：写在某个文件里的一句话，模型可能一个字都读不到。
"""
import asyncio
from pathlib import Path

import pytest

from app.api.endpoints import project as api
from app.langgraph_agent.nodes.agent_node import _PENDING_ONLY_NOTE
from app.prompt_registry import get_prompt_registry
from app.services.project.project_context import project_context
from app.tools.atomic import file_tools

CID = "chapter_00001"
CHAPTER_REL = "chapters/chapter_00001_开局.md"

# 一句"有地点的话"必须同时落到的三件事，缺一不可：
# ① 通道（编辑器顶部）② 具体把手名（作者真能看见的那两个词）③ 反面（没授权就落不了地）
CHANNEL_MARKERS = ("编辑器顶部", "全保留", "✓", "默认关闭", "替他点头")


@pytest.fixture
def book(tmp_path, monkeypatch):
    """一本已有一章正文、且该章由作者侧保存过（所以自动落盘放行不成立 ⇒ 必被扣成待审）。"""
    monkeypatch.setattr(project_context, "is_project_open", lambda: True)
    monkeypatch.setattr(project_context, "get_project_path", lambda: tmp_path)
    monkeypatch.setattr(file_tools, "_get_project_path", lambda: tmp_path)

    (tmp_path / "chapters").mkdir(parents=True)
    asyncio.run(api.create_chapter(api.CreateChapterRequest(title="开局")))
    asyncio.run(api.save_chapter_content(api.SaveChapterRequest(
        chapter_id=CID, content="他推开门，走进雨里。\n\n风很大，他裹紧了外套。"
    )))
    return tmp_path


def _system(delegated: bool) -> str:
    return get_prompt_registry().render(
        "agent.system", {"core": {}}, extra_vars={"delegated": delegated}
    ).content


# ═════════════════ 1. resident 能力正文（每次作者对话都在场） ═════════════════

def test_the_resident_body_names_the_channel_where_approval_happens():
    """作者那一支渲染出的 system 里必须出现**有地点**的指路。

    位置选 `chapter-dialogue` 的 body 而不是 `agent_system.json`：§E4 已经定了
    "与作者对话的准则归这条能力"，写进 system 资产就是又开一处手抄散文。
    """
    text = _system(delegated=False)

    assert "[改动怎么落地]" in text, "正文写了却没进 system = 模型一个字都读不到"
    for marker in ("编辑器顶部", "全保留", "✓ 图标", "默认关闭", "替他点头"):
        assert marker in text, f"指路缺了{marker}，剩下的再准也补不回这一处"
    # 那三个词在改前于该正文里**零命中**（grep 实测）；这里断它们现在在场，
    # 就是断 §E5 那条前置事实不再成立 —— 而不是断一句恒真的漂亮话。
    assert "同意分**两次**" in text, "没把两次同意分开的指路等于没指"


def test_the_body_names_the_new_channel_without_losing_the_distinction():
    """第二半开了一条对话通道之后，文案必须同时说清"有这条路"和"不是他想落就能落"。

    这条判据防的是两种相反的写歪：
    · 只写"有 land_pending_proposals 可以落" ⇒ 模型会以为作者说了「确认」就能调它，
      那正是 §E5 T2 要挡的那次越权（把存在性核对当成授权核对）；
    · 只写"必须作者点按钮" ⇒ 新通道成了暗道，作者永远不知道有那枚开关，
      而第一半买掉的那个可达性缺口会原地复活。
    """
    text = _system(delegated=False)

    assert "land_pending_proposals" in text, "有了落地工具却不告诉模型它存在 = 它只会去核盘"
    assert "勾上" in text and "默认关闭" in text, "没说清授权来自作者那次勾选，工具就成了自作主张的入口"
    assert "本轮里你新提的改动不在里面" in text, "一次性这条不写出来，模型会以为凭据能覆盖整轮"


def test_the_handoff_names_only_controls_that_exist_on_screen():
    """指路里念的把手名必须是**盘上真有的**控件，不是我们顺手编出来的词。

    这条是本轮自己咬出来的：正文第一版写"逐处点「保留这一处」"，而界面上
    逐处根本没有文字标签 —— `proposalDecorations.ts:293-296` 是两个图标按钮
    （title 才叫「保留这处改动」/「撤回这处改动」），而 196 行写明了为什么不摆字
    （"一排绿块上到处摆着'保留/撤回'四个字，比两个图标更难读"）。
    让作者去找一个界面上不存在的按钮，和告诉他"同意后才会写入"却不说出地点
    是**同一种失效**：话是真的，指是错的。
    """
    ui = Path(__file__).resolve().parents[2] / "frontend-electron/src/components/editor"
    batch = (ui / "ProposalInlineBar.tsx").read_text(encoding="utf-8")
    per_hunk = (ui / "proposalDecorations.ts").read_text(encoding="utf-8")

    assert "全保留" in batch, "批量把手改名了：文案里的「全保留」成了幽灵词"
    assert "ICON_CHECK" in per_hunk and "保留这处改动" in per_hunk, "逐处图标那对按钮被动过"

    for text in (_system(delegated=False), _PENDING_ONLY_NOTE.format(gated=1)):
        assert "保留这一处" not in text, "文案在教作者点一个界面上不存在的文字按钮"


def test_the_copy_does_not_claim_the_send_checkbox_is_outside_the_chat(book):
    """第二半那枚勾选框**就长在对话框里**（`ChatInputBar.tsx` 输入区上方），
    所以"点头的两个入口都在对话框之外"这句第一半的话在第二半落地后是**谎**。

    它不会自己报错：文案不是编译产物。判据（上一条）只钉得住"这句话在场"，
    钉不住"这句话还真"。⇒ 这里反向钉那句已失效的措辞不许回来，并把"入口之一
    在对话框里"这件事实钉成一条机器检查 —— 认的是前端那个文件真的在渲染这枚
    开关（`checked={approveLandPending}`），不是认我们自己的注释。
    """
    bar = (
        Path(__file__).resolve().parents[2]
        / "frontend-electron/src/components/chat/ChatInputBar.tsx"
    ).read_text(encoding="utf-8")
    assert "checked={approveLandPending}" in bar, "那枚开关不在对话框里了？文案得重写"

    receipt = asyncio.run(file_tools._edit_file_fn(
        file_path=CHAPTER_REL, old_string="他裹紧了外套", new_string="他攥紧了伞柄"
    )).message
    for name, text in (
        ("能力正文", _system(delegated=False)),
        ("补记", _PENDING_ONLY_NOTE.format(gated=1)),
        ("闸门回执", receipt),
    ):
        assert "都在对话框之外" not in text, f"{name}还在说两个入口都在对话框外"
        assert "不在对话框里" not in text, f"{name}把第二条入口（发送时勾选）说没了"
        # 控件名照上一条的规矩：界面写的是「同时保留本章 N 处待审改动」（带处数）
        assert "同时保留本章" in text, f"{name}没说出那枚勾选框，作者找不到入口"


def test_the_delegated_branch_does_not_carry_an_author_facing_guide():
    """子Agent 那支不许出现这段：它没有作者可指路（「没有确认，没有反馈，做完就交」）。

    反向也得成立，否则第 1 条断的只是"整份 system 里恰好有这几个字"。
    """
    text = _system(delegated=True)

    assert "[改动怎么落地]" not in text
    assert "全保留" not in text, "给子 Agent 念作者的按钮，是在教它以为自己能落地"


# ═════════════════ 2. 闸门回执（模型决定怎么回话的那一刻） ═════════════════

def test_gate_receipt_says_who_must_click_and_where(book):
    """回执是模型**唯一**在这一刻看得见的线索，它必须把兑现方与通道一起说出来。"""
    r = asyncio.run(file_tools._edit_file_fn(
        file_path=CHAPTER_REL, old_string="他裹紧了外套", new_string="他攥紧了伞柄"
    ))

    assert r.success and r.data["proposal_id"], "夹具坏了：这一次写入没被扣成待审"
    hits = [m for m in CHANNEL_MARKERS if m in r.message]
    assert len(hits) >= 3, f"回执只说了一半的诺，兑现方还是不清楚：{r.message}"
    assert "编辑器顶部" in r.message and "全保留" in r.message


def test_gate_receipt_no_longer_promises_an_approval_it_cannot_name(book):
    """旧措辞不许回来：**「作者逐处同意后才会写入」是一句没有地点的许诺**。

    这句话本身就是 §E5 那条病灶的产地。放宽它不需要谁作恶，只需要下一次
    "把回执改短一点"的顺手压缩 —— 所以断它的不在场，和断新句在场一样重要。
    """
    r = asyncio.run(file_tools._edit_file_fn(
        file_path=CHAPTER_REL, old_string="他裹紧了外套", new_string="他攥紧了伞柄"
    ))

    assert "作者逐处同意后才会写入" not in r.message
    assert "不要在对话框里等我点头" not in r.message, "把同意挪回对话框 = 同一个洞换个写法"
    assert "保留这一处" not in r.message, "那是个界面上不存在的文字按钮（见上一组用例）"


# ═════════════════ 3. 系统补记（作者唯一保证看见的那一行） ═════════════════

def test_pending_only_note_tells_the_author_where_to_click():
    """那句署着名的实话必须自带地点 —— 否则作者照着在对话框里回「确认」。"""
    note = _PENDING_ONLY_NOTE.format(gated=3)

    assert "全部停在待审" in note, "原来那句硬话不许变软：稿子没动时「完成」不许被单独读到"
    assert "编辑器顶部" in note and "全保留" in note
    assert "只在你打开这一章时才出现" in note, "可达性缺口没说，作者会去找一个不在的按钮"
    assert "「确认」不会替你" in note


# ═════════════════ 4. 封条不是摆设 ═════════════════

def test_the_channel_phrase_lives_in_exactly_those_places():
    """反向确认："编辑器顶部"这句话今天只该活在这四处文案里。

    判据若断的是一个到处都有的词，它就恒过 —— 而恒过的封条会在下一次改动里
    永远绿着。所以这里把它的**产地集合**钉成恰好四个文件：多一个要解释，
    少一个就是某处文案被删了。

    第 4 个产地是 §E5 第二半加的（`land_pending_proposals` 被拒时那句指路）——
    集合从 3 长到 4 是**结构真的变了**，不是把判据调宽去迁就新代码：
    被拒的回执必须说清两个入口，否则模型只会把"没有授权"翻译成"系统坏了"。
    """
    app = Path(file_tools.__file__).resolve().parent.parent.parent
    owners = sorted(
        p.relative_to(app).as_posix()
        for p in app.rglob("*")
        if p.is_file() and p.suffix in {".py", ".json"}
        and "编辑器顶部" in p.read_text(encoding="utf-8", errors="ignore")
    )

    assert owners == [
        "langgraph_agent/nodes/agent_node.py",
        "prompt_registry/prompts/capabilities/chapter-dialogue.json",
        "tools/atomic/file_tools.py",
        "tools/atomic/proposal_landing_tool.py",
    ], f"说出通道的那句话多了/少了产地：{owners}"
