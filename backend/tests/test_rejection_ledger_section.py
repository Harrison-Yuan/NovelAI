"""跨章退回台账（`rejection_ledger_section`）—— 只判**这一段**的形状。

R3 的读侧注解住在既有 `test_rejection_ledger.py`（40 条），本文件不重复；
这里判的是"提前到每一轮都在"那半边新长出来的东西：
1. 注册 + 挂载缺一不可（`quality_debt` 曾注册了没挂上，每轮白算、模型一个字没收到）。
2. 没有活账必须零 token（这段挂常驻能力，每一轮都在）。
3. 有活账要说清哪一章、几处、当时 AI 干了什么。
4. 不许把被退回的文字原样送回上下文（作者明确不要的东西，再递一次就是再犯一次）。
5. 作者把那段整个重写掉 ⇒ 账自动作废（不靠 TTL，与读侧同一个定义处）。
6. 正文读不到 ⇒ 念"没核对过"，不许念成"没有退回"。
7. 只核对最近 N 章 ⇒ 没盖到的部分必须说出来，包括窗口内一条都没列那种时刻。
8. 措辞对调只有一个产地：`author_facing_kind` 与 `proposal_view` 不许各写一遍。
9. `iter_rejected` 与 `list_all_pending` 同律：遍历盘上目录，已删章的账不许凭空消失。
10. 第二类原料（作者没点按钮的直接重写）在场时段同样不许沉默，且两类各给各的动词。
11. `inv_` 只数 `before_this_write` 那一档（AI 自己盖掉自己那一版不是作者的否决），
    且这一档同样不许把归属说死成作者 —— 只报"被改走了"＋动作。
"""
import pytest

from app.novel_services import chapter_utils
from app.prompt_registry import get_prompt_registry
from app.prompt_registry.providers import BUILTIN_SECTIONS
from app.prompt_registry.providers.builtin import (
    REJECTION_LEDGER_CHAPTERS,
    REJECTION_LEDGER_WINDOW,
    rejection_ledger_section,
)
from app.services.chapter.chapter_manifest import ChapterManifest
from app.services.chapter.chapter_proposal import (
    ChapterProposalStore,
    Hunk,
    Proposal,
    author_facing_kind,
    proposal_view,
)
from app.services.project.project_context import project_context

ORIGINAL = "风很大，他裹紧了外套。"
AI_WROTE = "风很大，他攥紧了伞柄。"
REWRITTEN = "雪压断了檐口的枯枝，他没有回头。"


@pytest.fixture
def book(tmp_path, monkeypatch):
    monkeypatch.setattr(project_context, "get_project_path", lambda: tmp_path)
    return tmp_path


def add_chapter(project, no, body=ORIGINAL):
    ChapterManifest(project).register(no)
    (project / "chapters").mkdir(parents=True, exist_ok=True)
    chapter_id = f"chapter_{no:05d}"
    (project / "chapters" / f"{chapter_id}_第{no}章.md").write_text(
        f"# 第{no}章\n\n{body}\n", encoding="utf-8"
    )
    return chapter_id


def reject(project, no, old=(AI_WROTE,), new=(ORIGINAL,)):
    """记一笔"作者把 AI 这处改动退回了原文"（落 `.novelai/proposals/…/rej_*.json`）"""
    record = Proposal(
        id=f"p{no}",
        chapter_no=no,
        hunks=(Hunk(old=tuple(old), new=tuple(new)),),
        source_tool="edit_file",
        created_at=1.0,
    )
    assert ChapterProposalStore(project).record_rejection(record, reason="author") is not None


# ═══════════════ 1：注册 + 挂载 ═══════════════


def test_registered_and_mounted():
    """注册了还得被挂上；两处都得有。

    挂载那一半读**注册表已经解析好的 metadata**，不在测试里再 parse 一遍文件：
    这些 `.json` 不是纯 JSON（frontmatter + 空行 + Jinja 正文，见 `registry._load_asset`），
    手抄一份解析会在正文那一行撞 `Extra data` —— 我第一次就错在这里。
    """
    assert "rejection_ledger" in [sid for sid, _fn in BUILTIN_SECTIONS]

    asset = get_prompt_registry().get("capability.chapter-dialogue")
    assert asset is not None, "常驻能力没注册：它的 context_sections 也就是空的"
    sections = (asset.metadata or {}).get("context_sections") or []
    assert "rejection_ledger" in sections, "段注册了却没被任何能力挂上（quality_debt 的下场）"
    assert sections.count("rejection_ledger") == 1, (
        "挂了两次：`select_context_sections` 折成集合会把它去掉，"
        "所以从注入清单里看不出来 —— 只能在这份声明上判"
    )


# ═══════════════ 2 & 5：稳态零 token / 账自动作废 ═══════════════


def test_no_ledger_costs_nothing(book):
    add_chapter(book, 1)
    assert rejection_ledger_section({}) == ""


def test_a_rewritten_passage_voids_the_account_without_a_ttl(book):
    """作者把那段整个重写掉 ⇒ 两侧都找不到 ⇒ 这笔账自己作废。

    "过期"只有 `reverted_change_is_live` 一个定义处；这里再加一份时间窗就是第二个答案。
    """
    add_chapter(book, 1, body=REWRITTEN)
    reject(book, 1)
    assert rejection_ledger_section({}) == ""


# ═══════════════ 3 & 4：说什么、不说什么 ═══════════════


def test_a_live_rejection_names_the_chapter_and_the_shape(book):
    add_chapter(book, 1)
    reject(book, 1)
    text = rejection_ledger_section({})
    assert "chapter_00001" in text, text
    assert "1 处仍然生效" in text, text
    assert "AI 改写的段落被改回" in text, text
    assert "不要再把它们改回去" in text, text


def test_it_never_reships_the_rejected_wording(book):
    """被退回的措辞是 AI 写的、作者明确不要的东西 —— 原样送回等于再递一次。

    把 `AI_WROTE` 递进上下文的下场不是啰嗦，而是模型照着它再写一遍、作者再退一次
    （R3 那个循环的原样复发）。
    """
    add_chapter(book, 1)
    reject(book, 1)
    assert AI_WROTE not in rejection_ledger_section({})


def test_repeated_rejections_of_one_passage_count_once(book):
    """同一处退两遍是台账上两条记录，盘上仍只有一处别去动它（按 hunk id 去重）。"""
    add_chapter(book, 1)
    reject(book, 1)
    store = ChapterProposalStore(book)
    first = store.list_rejected(1)[0]
    store.record_rejection(
        Proposal(
            id="p1-again",
            chapter_no=1,
            hunks=first.hunks,
            source_tool="edit_file",
            created_at=2.0,
        ),
        reason="author",
    )
    assert len(store.list_rejected(1)) == 2, "前置条件：这确实该是两条记录"
    assert "1 处仍然生效" in rejection_ledger_section({}), (
        "按记录行数报数 = 最该说准的时候说得最离谱"
    )


# ═══════════════ 6：读不到 ≠ 没有 ═══════════════


def test_an_unreadable_chapter_says_not_checked(book, monkeypatch):
    add_chapter(book, 1)
    reject(book, 1)
    monkeypatch.setattr(chapter_utils, "read_chapter", lambda project, no: None)
    text = rejection_ledger_section({})
    assert "没核对" in text, text
    assert "没有退回" not in text, "把「读不到」念成「没有」"


# ═══════════════ 7：窗口必须自陈 ═══════════════


def test_a_ledger_outside_the_window_is_not_silently_dropped(book):
    """唯一那笔账落在窗口之外时**不许返回空串**。

    空串在这里读作"全书没人退回过"，而真相是"这里只看了最近 N 章" ——
    本段自己立的那条律要防的就是这个形状。
    """
    for no in range(1, REJECTION_LEDGER_WINDOW + 3):
        add_chapter(book, no)
    reject(book, 1)                                    # 最老那一章，落在窗口外
    text = rejection_ledger_section({})
    assert f"只核对了最近 {REJECTION_LEDGER_WINDOW} 章" in text, text
    assert "1 章退回记录" in text, text


def test_the_cap_on_listed_chapters_is_disclosed(book):
    """只列最近 5 章是**篇幅取舍**，被舍掉的那些必须说出来。

    不说出来的话，这段读起来就是"这本书的退回就这些了"，而模型接下来会去改
    第 6、7 章那些同样被撤过的地方 —— 症状与没有这段一模一样。
    """
    for no in range(1, REJECTION_LEDGER_CHAPTERS + 3):   # 比预算多两章
        add_chapter(book, no)
        reject(book, no)
    text = rejection_ledger_section({})
    listed = [line for line in text.splitlines() if "仍然生效" in line]
    assert len(listed) == REJECTION_LEDGER_CHAPTERS, text
    assert "另有 2 章（比上面这些更早）也有退回记录" in text, text


# ═══════════════ 8：措辞只有一个产地 ═══════════════


@pytest.mark.parametrize(
    "hunk, want",
    [
        (Hunk(old=(), new=("原文",)), "delete"),       # AI 删掉了它，退回是插回去
        (Hunk(old=("新段",), new=()), "insert"),       # AI 新增了它，退回是删掉
        (Hunk(old=("改后",), new=("原文",)), "replace"),
    ],
)
def test_the_wording_switch_has_one_origin(hunk, want):
    proposal = Proposal(
        id="p", chapter_no=1, hunks=(hunk,), source_tool="edit_file", created_at=1.0
    )
    assert author_facing_kind(hunk) == want
    assert proposal_view(proposal)[0]["kind"] == want


# ═══════════════ 9：遍历目录，不按章节清单 ═══════════════


def test_iter_rejected_keeps_the_ledger_of_a_deleted_chapter(book):
    """删掉的章那笔账仍在盘上：`iter_rejected` 必须数得出它（与 `list_all_pending` 同律）。

    台账段不列它（那章不存在了，模型动不了），但也不能悄悄归零。
    """
    add_chapter(book, 9)
    reject(book, 9)
    assert [no for no, _ in ChapterProposalStore(book).iter_rejected()] == [9]

    (book / "chapters" / "chapter_00009_第9章.md").unlink()
    assert [no for no, _ in ChapterProposalStore(book).iter_rejected()] == [9], "账凭空消失了"
    # 册子被删空了：这时念"核对了最近 40 章"是假话（一章都没得核对），措辞另有分支
    text = rejection_ledger_section({})
    assert "没有在册章节可核对" in text, text
    assert "1 章退回记录" in text, text


# ═══════════ 10：第二类原料——作者没点按钮的直接重写（`inv_`，N62） ═══════════


def rewritten(project, chapter_no):
    """走真链路记一笔「AI 落盘后，那段在下次写入之前就已经不在稿子里了」（`inv_`）。

    不人造记录：`record_landed_change` → 作者改掉那段 → 下一次落盘的
    `prune_unapplicable` 摘账留痕。归因必须落进 `before_this_write`，
    否则这段念出来的就是"作者否过"，而盘上记的其实是 AI 自己盖的。
    """
    store = ChapterProposalStore(project)
    assert store.record_landed_change(
        chapter_no, prev_body=ORIGINAL, landed_body=AI_WROTE, source_tool="edit_file",
    ) is not None, "夹具坏了：这次落盘没记下账"
    dropped, pruned = store.prune_unapplicable(
        chapter_no, REWRITTEN, previous_body=REWRITTEN
    )
    assert (dropped, pruned) == (1, 1), "摘账形状变了，这个夹具就不再生成 inv_"
    assert store.list_invalidated(chapter_no)[0].invalidated_by == "before_this_write"


def test_a_rewrite_alone_makes_the_section_speak(book):
    """只有重写、一条撤销都没有时这段不许沉默。

    这是最常见也最没人听见的一次否决：作者懒得点工具条上那个按钮，直接动手改字。
    N62 之前它连痕迹都不留，所以这段今天能说出它，全靠那条留痕。
    """
    add_chapter(book, 1)
    rewritten(book, 1)

    text = rejection_ledger_section({})
    assert "后来被改走了" in text, text
    assert "先读现文" in text, text
    assert "chapter_00001" in text, text


def test_it_does_not_invent_the_author_as_the_one_who_did_it(book):
    """措辞不许把归属说死成作者：`before_this_write` 只到"这次写入之前就不在盘上了"。

    另一轮任务、一次导入同样会留下这一档。要的动作（先读现文）不依赖是谁动的，
    所以这里可以少说一句归属，但不能替作者编一句他没表过的态 —— 模型照假归属动手时，
    比这段什么都没说更坏。
    """
    add_chapter(book, 1)
    rewritten(book, 1)

    text = rejection_ledger_section({})
    assert "可能是作者重写" in text and "也可能是另一轮改动" in text, text
    assert "作者**直接重写" not in text and "是自己动的手" not in text, text


def test_the_two_kinds_do_not_merge_into_one_instruction(book):
    """撤销与被改走各给各的动词。合并成一句"别再改"，模型就会拿现文去和记忆对齐。

    两者的正确反应相反：撤销是"别把这些换回去"，被改走是"你记着的那版已经不在稿子里，
    先读现文"。混成一句，得到的正是当年那次整段替换作者手稿的事故形状。
    """
    add_chapter(book, 1)
    add_chapter(book, 2)
    reject(book, 1)          # 撤销：退回之后正文就是原文 ⇒ 这笔账仍然生效
    rewritten(book, 2)       # 被改走：另一章，作者没点按钮

    text = rejection_ledger_section({})
    assert "仍然生效" in text and "后来被改走了" in text, text
    assert "不要再把它们改回去" in text and "先读现文" in text, text
    assert "chapter_00002" in text, text


def test_the_rewrite_line_never_reships_the_ai_wording(book):
    """重写那一族同样不许把 AI 的原话送回上下文（它本来也没存正文）。"""
    add_chapter(book, 1)
    rewritten(book, 1)

    assert AI_WROTE not in rejection_ledger_section({})


def test_a_rewrite_outside_the_window_is_disclosed_not_dropped(book):
    """只有窗口外那笔被改走时同样不许返回空串；披露那句还得把它单列出来。"""
    for no in range(1, REJECTION_LEDGER_WINDOW + 3):
        add_chapter(book, no)
    rewritten(book, 1)

    text = rejection_ledger_section({})
    assert "1 章 AI 稿被改走的记录" in text, text
    assert "合计" not in text, "窗口外那些不该被列成正文，只该被说出来"
    assert "先读现文" not in text, text


def test_at_most_three_rewritten_chapters_are_named(book):
    """列 3 章同样是篇幅取舍，被舍掉的那些必须自己报数。"""
    for no in (1, 2, 3, 4, 5):
        add_chapter(book, no)
        rewritten(book, no)

    text = rejection_ledger_section({})
    assert len([line for line in text.splitlines() if "后来被改走了" in line]) == 1
    assert "另有 2 章同样有被改走的段落" in text, text


def test_the_disclosure_skips_the_kind_with_nothing_out_there(book):
    """披露句只念真有数的那一类。"0 章退回记录"不指挥任何动作，只是凑篇幅。"""
    for no in range(1, REJECTION_LEDGER_WINDOW + 3):
        add_chapter(book, no)
    rewritten(book, 1)

    text = rejection_ledger_section({})
    assert "被改走的记录" in text, text
    assert "退回记录" not in text, text
    assert "0 章退回" not in text and "0 章 AI 稿" not in text, text


# ═══════════ 11：另两档失效**不是**作者的表态（N65） ═══════════


def overwritten_by_ai(project, chapter_no):
    """走真链路记一笔「AI 连着改写同一章，把它自己上一版盖掉了」（`this_write`）。

    这是**最常见**的一类失效：模型一轮里改两遍、或者下一轮接着改同一章。
    盘上确实多了一条"AI 那一版已经退不回去了"，可作者一个字都没动过。
    """
    store = ChapterProposalStore(project)
    assert store.record_landed_change(
        chapter_no, prev_body=ORIGINAL, landed_body=AI_WROTE, source_tool="edit_file",
    ) is not None
    assert store.record_landed_change(
        chapter_no, prev_body=AI_WROTE, landed_body=REWRITTEN, source_tool="edit_file",
    ) is not None
    got = [r.invalidated_by for r in store.list_invalidated(chapter_no)]
    assert got == ["this_write"], f"夹具坏了：这一档归因变了（{got}）"


def unattributed_invalidated(project, chapter_no):
    """没传 `previous_body` 的那次摘账：盘上只说"失效了"，说不出是谁动的手。"""
    store = ChapterProposalStore(project)
    assert store.record_landed_change(
        chapter_no, prev_body=ORIGINAL, landed_body=AI_WROTE, source_tool="edit_file",
    ) is not None
    assert store.prune_unapplicable(chapter_no, REWRITTEN)[1] == 1
    got = [r.invalidated_by for r in store.list_invalidated(chapter_no)]
    assert got == [""], f"夹具坏了：这一档归因变了（{got}"


def test_ai_overwriting_its_own_draft_is_not_an_author_veto(book):
    """`this_write` 一条也不许念成"作者直接重写成他自己的话"。

    这段的每一句都会被模型照着动手。念错一次的代价不是统计偏一点，而是它从此
    以为作者否过这一版 —— 要么不敢再改那一章，要么反过来拿这份假反馈解释自己的行为。
    只有作者没表态这一件事可以说，其余一律别说。
    """
    add_chapter(book, 1)
    overwritten_by_ai(book, 1)

    assert ChapterProposalStore(book).list_invalidated(1), "前置条件：盘上确实留了一条 inv_"
    assert rejection_ledger_section({}) == "", (
        "AI 自己盖掉自己那一版，被这段当成了作者的否决"
    )


def test_the_unattributed_bucket_is_not_spoken_as_an_author_veto(book):
    """无归因（没对照）同样不是作者的表态 —— "不知道"不许念成"作者否过"。"""
    add_chapter(book, 1)
    unattributed_invalidated(book, 1)

    assert rejection_ledger_section({}) == "", "没对照的那档被当成作者动过手了"


def test_only_the_author_bucket_is_counted_when_both_kinds_share_a_book(book):
    """同一本书里两类失效并存时，处数与章位都只能来自作者那一档。

    这里第 2 章那条 `this_write` 是最容易混进去的形状：它和第 1 章那条长得一样
    （都是 `inv_*.json`），只有 `invalidated_by` 分得开。
    """
    add_chapter(book, 1)
    add_chapter(book, 2)
    rewritten(book, 1)
    overwritten_by_ai(book, 2)

    text = rejection_ledger_section({})
    assert "合计 1 处" in text, text
    assert "chapter_00001" in text, text
    assert "chapter_00002" not in text, "AI 自己盖的那一章也被点名了"

