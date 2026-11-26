"""标点形状这一刀：agent 那一侧拒收，编辑器这一侧确定性地做。

作者定形（2026-11-11）：「我更希望 agent 不要用来处理标点符号这种浪费资源的事情，
标点符号的格式交给编辑器来」。

这条规则的两半各自要成立的东西不一样，所以本文件分两组断言：

· **闸门**（`file_tools._punctuation_only_guard`）：整次改动只是在换标点形状 ⇒ 拒写，
  而且**拒在留底之前** —— 不许多出一份版本快照、不留改动账。这条与 v1.27 那道粒度闸门
  是同一条纪律（`test_the_gate_sits_in_front_of_the_baseline_lane` 那一族的兄弟）。
· **算法**（`punctuation.normalize_quotes`）：成对才转，判不准**就不动并回报**。
  规范化最坏的失败不是"没统一"，是把闭引号转成开引号 —— 那是一句语义错误的话，
  而屏幕上看起来完全正常。

还有一组是两头对齐：闸门拒写时点名的那枚控件，必须在前端真的存在；agent 自述里那句话，
必须与回执同词。这两条不是装饰 —— 「让模型去用一个不存在的动作」与"一个规矩两处各说一遍"
是本仓一直在清点的两类病。
"""

import asyncio
import re
from pathlib import Path
from typing import List

import pytest

from app.api.endpoints import project as project_endpoints
from app.novel_services.data import story_state
from app.services.chapter import punctuation
from app.services.chapter.chapter_proposal import ChapterProposalStore
from app.services.chapter.chapter_store import ChapterStore
from app.services.chapter.chapter_text import body_of, render
from app.novel_services.data.chapter_version_manager import ChapterVersionManager
from app.services.project.project_context import project_context
from app.tools.atomic import file_tools
from tests.target_read import require_frontend_text

SESS = "sess_punct"

# 作者的原文：半角双引号（这本书就是这个形状），里面还埋着一个时点 `04:37`
AUTHOR_BODY = (
    '吴把笔尖抬起来。"签收栏签了，指令就生效。"\n\n'
    '他翻到今天这一页，写一行：04:37 收到指令，暂停处置。\n\n'
    '程让看了一遍，抬手拍了两张照片。"复印一份。"'
)
# 同一段内容，引号换成中文弯引号（模型自己的书写默认）
CURLY_BODY = (
    '吴把笔尖抬起来。“签收栏签了，指令就生效。”\n\n'
    '他翻到今天这一页，写一行：04:37 收到指令，暂停处置。\n\n'
    '程让看了一遍，抬手拍了两张照片。“复印一份。”'
)


def call(coro):
    return asyncio.run(coro)


def disk_text(root: Path, chapter_no: int = 1) -> str:
    entry = ChapterStore(root).index.by_no(chapter_no)
    assert entry is not None, f"第{chapter_no}章不在索引里"
    return entry.path.read_text(encoding="utf-8")


def rel(root: Path, chapter_no: int = 1) -> str:
    return ChapterStore(root).index.by_no(chapter_no).path.relative_to(root).as_posix()


def accounts(root: Path, chapter_no: int = 1):
    return ChapterProposalStore(root).list_pending(chapter_no)


def snapshots(root: Path, chapter_no: int = 1) -> List[str]:
    cid = f"chapter_{chapter_no:05d}"
    folder = root / ".novelai" / "chapter_versions" / cid
    if not folder.is_dir():
        return []
    return sorted(p.name for p in folder.glob("v*.md"))


@pytest.fixture
def book(tmp_path, monkeypatch):
    """一本真的书：第 1 章已有作者的正文（半角引号），第 2 章空着备用。

    索引刷新在这里会真起一次 LLM 提取，本文件不关心它的结果，拦住调度。
    """
    monkeypatch.setattr(
        story_state, "schedule_auto_update", lambda project, chapter_no, content: None
    )
    monkeypatch.setattr(project_context, "is_project_open", lambda: True)
    monkeypatch.setattr(project_context, "get_project_path", lambda: tmp_path)
    monkeypatch.setattr(file_tools, "_get_project_path", lambda: tmp_path)
    ChapterStore(tmp_path).create("第一条", AUTHOR_BODY)
    return tmp_path


def in_turn(root: Path, steps):
    """在**真的**运行上下文里跑 `steps`（作品路径与归属都由 run_context 现取）。"""
    from app.langgraph_agent.run_context import AgentRunContext

    async def go():
        async with AgentRunContext(session_id=SESS, project_path=root) as ctx:
            ctx.event_log.record_turn_start("把引号统一一下")
            return await steps()

    return call(go())


def edit_in_turn(root: Path, *pairs: tuple):
    async def steps():
        if len(pairs) > 1:
            return await file_tools._edit_file_fn(
                file_path=rel(root), mode="multi",
                replacements=[
                    {"old_string": old, "new_string": new} for old, new in pairs
                ],
            )
        old, new = pairs[0]
        return await file_tools._edit_file_fn(
            file_path=rel(root), old_string=old, new_string=new
        )

    return in_turn(root, steps)


# ==================== P1：判据本身 —— 什么叫"整次只在换标点" ====================


def test_a_quote_shape_back_and_forth_is_punctuation_only():
    assert punctuation.change_is_punctuation_only(AUTHOR_BODY, CURLY_BODY) is True
    assert punctuation.change_is_punctuation_only(CURLY_BODY, AUTHOR_BODY) is True, \
        "来回必须是同一件事：agent 先写成弯的、再改回直的，那一刀就出在这第二半上"


def test_an_unchanged_write_is_not_reported_as_punctuation_only():
    """一字未动不是"纯标点改动"，那是空转 —— 空转由账本自己收敛，不该由闸门说话。"""
    assert punctuation.change_is_punctuation_only(AUTHOR_BODY, AUTHOR_BODY) is False


def test_a_word_change_let_through_even_next_to_a_quote_flip():
    mixed = CURLY_BODY.replace("拍了两张照片", "拍了三张照片")
    assert punctuation.change_is_punctuation_only(AUTHOR_BODY, mixed) is False, \
        "混合改动必须放行：闸门不许去替模型把标点还原"


def test_a_whole_new_paragraph_is_not_punctuation_only():
    """模型插入一整段新对话（哪怕里面全是弯引号）是**内容**改动，不是字形改动。"""
    landed = CURLY_BODY + "\n\n他把那张纸对折。“我等你。”\n"
    assert punctuation.change_is_punctuation_only(AUTHOR_BODY, landed) is False


def test_a_merged_paragraph_is_not_punctuation_only():
    """段落被合并 ⇒ 结构变了。剥掉标点后也许还相等，但那不是"换个形状"。"""
    merged = AUTHOR_BODY.replace("\n\n", " ")
    assert punctuation.change_is_punctuation_only(AUTHOR_BODY, merged) is False


def test_a_symbol_is_not_treated_as_punctuation():
    """`+` `=` 这类是 symbol 不是标点。把它们当可忽略字符，
    "把一个词改成一个符号"这种真改动会被判成纯标点而拒掉一次合法改写。"""
    assert punctuation.change_is_punctuation_only("他说：等于好", "他说：=好") is False


def test_full_width_space_counts_as_whitespace_not_as_content():
    assert punctuation.change_is_punctuation_only("写得很慢。", "写得很慢。　") is True, \
        "全角空格落在 Unicode Zs，正文里它确实只是空白"


# ==================== E：闸门 —— 拒写，而且拒在留底之前 ====================


def test_a_quote_only_edit_is_refused_and_the_disk_is_untouched(book):
    result = edit_in_turn(book, ("\"签收栏签了，指令就生效。\"",
                                "“签收栏签了，指令就生效。”"))
    assert not result.success, "整次只在换引号，闸门必须拒"
    assert disk_text(book) == render("第一条", AUTHOR_BODY), "盘上一个字节都不许动"
    assert "标点" in (result.error or "") and "统一标点" in (result.error or ""), \
        "回执要指路：告诉模型这件事由谁做，只说不许等于把它逼去猜"


def test_a_quote_only_edit_costs_no_snapshot_and_no_account(book):
    """🔴 拒在留底之前 ⇒ 版本快照与改动账都不许多出一份。

    留了底就等于宣布"有一次改动发生过"，而盘上什么都没有；记了账更糟 ——
    作者会在改动流里看到一处"AI 改了他的引号"，点开却发现稿子跟他自己写的一模一样。
    """
    before = snapshots(book)
    result = edit_in_turn(
        book,
        ("\"签收栏签了，指令就生效。\"", "“签收栏签了，指令就生效。”"),
        ("\"复印一份。\"", "“复印一份。”"),
    )
    assert not result.success
    assert snapshots(book) == before, "被拒的这次写入不该吃掉一个快照名额"
    assert accounts(book) == [], "被拒的改动不该进账本"


def test_a_quote_only_whole_chapter_write_is_refused_too(book):
    """整章覆盖那一侧同样在射程内：两道写盘口共用同一个判据，漏一道的表现是
    "换一种工具就能绕过这条规矩"。"""
    result = in_turn(book, lambda: file_tools._write_file_fn(
        file_path=rel(book), content=render("第一条", CURLY_BODY)))
    assert not result.success
    assert disk_text(book) == render("第一条", AUTHOR_BODY)
    assert accounts(book) == []


def test_a_mixed_edit_still_lands_and_still_leaves_one_account(book):
    """混合改动照落、照记账 —— 这一条断言的是"闸门不牵连"。

    只断"落盘了"不够：真正会坏的是记账（落盘了却没账 = 静默改稿）。
    """
    old = '程让看了一遍，抬手拍了两张照片。"复印一份。"'
    new = '程让看了一遍，抬手拍了三张照片。“复印一份。”'
    result = edit_in_turn(book, (old, new))
    assert result.success, f"混合改动不该被拒：{result.error}"
    assert body_of(disk_text(book)) == AUTHOR_BODY.replace(old, new), \
        "落盘的必须正是模型交上来的那一份：闸门不许顺手把别的引号也'改回去'"
    assert len(accounts(book)) == 1, "落盘的这次改动必须留下一条可退回的账"


def test_a_new_chapter_written_with_curly_quotes_is_not_refused(book):
    """新建的一章没有"改前那一版"，射程与 `_note_chapter_change` 必须一致：不判、放行。

    走 `create_chapter` 而不是 `write_file`：编号由顺序表发放，自己拼文件名会被
    章节身份闸门先拒掉（那是另一道闸门的正确行为，别让这条测试误撞上去）。
    """
    result = in_turn(book, lambda: file_tools._create_chapter_fn(
        title="第二条", content=CURLY_BODY))
    assert result.success, result.error
    assert punctuation.count_straight_quotes(body_of(disk_text(book, 2))) == 0


def test_the_guard_does_not_stop_the_work_it_is_not_for(book):
    """正例必须在**还开着的那扇门**上量：正常的文字改写不受这一刀牵连。"""
    result = edit_in_turn(book, ("他翻到今天这一页", "他翻到今天这一页，笔尖在纸上打滑"))
    assert result.success, result.error
    assert "打滑" in body_of(disk_text(book))


# ==================== N：算法 —— 成对才转，判不准就不动 ====================


def test_pairs_are_converted_and_the_run_is_idempotent():
    new, report = punctuation.normalize_quotes(AUTHOR_BODY)
    assert new == CURLY_BODY
    assert report.converted == 2 and report.uncertain_count() == 0
    again, second = punctuation.normalize_quotes(new)
    assert again == new, "再跑一次必须一字不动（幂等 —— 否则作者按两遍会越按越乱）"
    assert second.converted == 0


def test_the_time_code_and_paragraph_breaks_survive_untouched():
    """这一刀只做引号：`04:37` 里的半角冒号是**合法的**，段落边界与空行更不许"顺手整理"。"""
    body = '他说"走"。\n\n\n第二段：04:37 收到指令，暂停处置。\n'
    new, _report = punctuation.normalize_quotes(body)
    assert "04:37" in new
    assert new.count("\n") == body.count("\n"), "换行与空行数一根手指都不许碰"


def test_an_unbalanced_paragraph_is_left_alone_and_reported():
    """一段里数出单数个引号 ⇒ 它跨段了。按奇偶交替硬配会把**闭引号转成开引号** ——
    那比不统一糟得多，所以整段不动并回报。"""
    body = '他喊了"两句话，没闭\n\n另一段"这里也是单数\n'
    new, report = punctuation.normalize_quotes(body)
    assert new == body
    assert report.odd_runs == 2 and "¶1" in report.spots[0]
    assert report.converted == 0


def test_a_paragraph_already_mixing_both_shapes_is_left_alone():
    body = '他说"走。“可是”我不想去\n'
    new, report = punctuation.normalize_quotes(body)
    assert new == body, "作者在这一段里两种形状都用过，机器猜哪个是他要的就是替他改稿"
    assert report.mixed == 1


def test_an_empty_quote_pair_is_left_alone():
    new, report = punctuation.normalize_quotes('这里有个空的对：""不该被转弯。\n')
    assert new == '这里有个空的对：""不该被转弯。\n'
    assert report.suspicious == 1


def test_a_pair_without_chinese_inside_is_left_alone():
    """英文书名、代码里的半角引号变弯是**把 ASCII 语境搬进中文标点**。"""
    body = '书架上那本 "Song of the South" 他没翻开\n'
    new, report = punctuation.normalize_quotes(body)
    assert new == body
    assert report.no_cjk == 1


def test_the_report_reads_like_a_person_explaining_what_it_did_not_touch():
    """回执必须念出"没动"与位置 —— 只报"转了 N 对"是半句真话。

    取一个真的判不准现场：两段各只有单数一个引号（跨段漏了半边），一处都不许转。
    """
    _new, report = punctuation.normalize_quotes('他喊了"一句没闭\n\n另一段"也是单数\n')
    assert report.converted == 0
    text = report.summary()
    assert "没动" in text and "不成对" in text, text
    assert "¶" in text, "要给出位置，否则作者只知道『没全转』却不知道去哪看"


# ==================== S：编辑器那一扇门（端点） ====================


def test_the_endpoint_normalizes_the_whole_book_and_reports_counts(book):
    ChapterStore(book).create("第二条", '程让说"复印机在二楼。"\n')
    result = call(project_endpoints.normalize_punctuation())
    assert result["success"] is True
    assert result["fixed"] == 2, result
    assert result["converted_pairs"] == 3, result
    assert result["errors"] == [] and result["blocked_by_pending"] == []
    assert punctuation.count_straight_quotes(body_of(disk_text(book))) == 0
    assert punctuation.count_straight_quotes(body_of(disk_text(book, 2))) == 0


def test_a_chapter_with_unresolved_accounts_is_skipped_and_named(book):
    """🔴 有未处置改动的章一律跳过。

    理由不是"保守"，是这条链上已经发生过的一次自伤：任何改到"已高亮那一段字形"的整章变换，
    都会让对应 hunk 被 `prune_unapplicable` 判成退不回去而回收 —— 拿标点规范化冲掉作者
    还没看的真改动，是这本账最不能犯的错误。
    """
    ChapterProposalStore(book).record_landed_change(
        1, prev_body=AUTHOR_BODY,
        landed_body=AUTHOR_BODY.replace("拍了两张照片", "拍了三张照片"),
        source_tool="edit_file", session_id=SESS, turn_seq=1,
    )
    assert len(accounts(book)) == 1
    result = call(project_endpoints.normalize_punctuation())
    assert result["blocked_by_pending"] == [1], result
    assert result["fixed"] == 0
    assert body_of(disk_text(book)) == AUTHOR_BODY, "跳过必须是真跳过，不是转了又不认"
    assert len(accounts(book)) == 1, "跳过的那一章，作者那几条账一处都不许少"


def test_the_named_chapters_are_ordinals_not_identities(book):
    """🔴 念给作者的那一串是**章位**（`order`），拿来寻址的那一串才是身份号。

    这一本删过章 ⇒ 两套号当场错开（实测《第九条》`chapter_nos: [12, 13, 14]` =
    作者的第 1/2/3 章）。事故就是这么来的：作者让 agent 改第 3 章，屏幕上写着"第13章"。
    回执里 `blocked_by_pending` 是"去清哪几章的账"，作者按侧栏上那个数去找稿子 ——
    念身份号等于指一个这本里不存在的章号；`changed_chapters` 相反，它比对的是
    当前打开那一章的身份，念出来就错了，所以它留 `chapter_no` 且一个字都不进句子。
    """
    store = ChapterStore(book)
    store.create("第二条", AUTHOR_BODY)
    store.create("第三条", AUTHOR_BODY)
    assert store.delete(1) is True
    listed = ChapterStore(book).index.entries()
    assert [e.chapter_no for e in listed] == [2, 3], listed
    assert [e.order for e in listed] == [1, 2], listed

    ChapterProposalStore(book).record_landed_change(
        3, prev_body=AUTHOR_BODY,
        landed_body=AUTHOR_BODY.replace("拍了两张照片", "拍了三张照片"),
        source_tool="edit_file", session_id=SESS, turn_seq=1,
    )
    result = call(project_endpoints.normalize_punctuation())
    assert result["blocked_by_pending"] == [2], result
    assert 3 not in result["blocked_by_pending"], "把身份号念成了第几章"
    assert result["changed_chapters"] == [2], result


def test_the_untouched_spots_are_located_by_ordinal_too(book):
    """判不准的位置那句 `第N章 ¶3` 同样只许念章位（它是给作者去翻稿子的路标）。"""
    store = ChapterStore(book)
    store.create("第二条", '程让说"复印一份。"\n\n他又补了一句："没别的。"\n')
    # 不成对的一段（引号数为奇数）⇒ 算法判不准、不动、报位置
    store.create("第三条", '吴把笔尖抬起来。"签收栏签了，指令就生效。\n')
    assert store.delete(1) is True

    result = call(project_endpoints.normalize_punctuation())
    assert result["uncertain"] >= 1, result
    assert any(s.startswith("第2章") for s in result["uncertain_spots"]), result
    assert not any(s.startswith("第3章") for s in result["uncertain_spots"]), result


def test_the_normalization_is_the_authors_own_hand_not_the_agents(book):
    """归属这一格不能含糊：按按钮的是作者 ⇒ 落成编辑器的版本档，**且不记改动账**。

    改动账记的是"AI 改了、作者可退回"。作者自己的手没有"退回 AI"这一说，
    给它记一条账等于让他去处置自己刚刚按下的那枚按钮。
    """
    before = accounts(book)
    call(project_endpoints.normalize_punctuation())
    assert accounts(book) == before, "规范化不该产出一条可退回 AI 的账"
    made = snapshots(book)
    assert made, "但必须留下版本快照（批量写入绕过备份就是把作者的撤销余地抹掉）"
    manifest = ChapterVersionManager(book)
    versions = manifest.list_versions(f"chapter_{1:05d}")
    latest = versions[-1] if versions else None
    assert latest is not None and latest["source"] == "user_edit", latest
    assert not latest.get("session_id") and not latest.get("turn_seq"), \
        "无归属才是真话：这一版不是任何一轮 AI 干的"


def test_an_already_clean_book_changes_nothing(book):
    call(project_endpoints.normalize_punctuation())
    made = snapshots(book)
    result = call(project_endpoints.normalize_punctuation())
    assert result["fixed"] == 0 and result["converted_pairs"] == 0, result
    assert snapshots(book) == made, "一字未动的章不该吃快照名额"


# ==================== X：两头对齐与产地 ====================


def _read_frontend(rel_path: str) -> str:
    """前端那份文件**必须在**（不在 ⇒ 红，原先 skip 的理由见 `tests/target_read.py`）。"""
    root = Path(__file__).resolve().parents[2]
    return require_frontend_text(root / "frontend-electron" / "src" / rel_path,
                                 f"标点那一族的前端文件 {rel_path}")


def test_the_control_named_in_the_refusal_actually_exists_on_screen():
    """拒写回执点名的那枚控件必须在前端真的存在 —— 让模型去指一个不存在的动作，
    比不指路更糟（这一族判据的兄弟见 `test_the_handoff_names_only_controls_that_exist_on_screen`）。

    ⚠️ 判的是**形状**不是写法：命令名的产地在前端（`lib/punctuationNotice.ts` 那个常量），
    面板引常量而不是重打字面量 —— 那正是本仓"措辞只有一个产地"的规矩。所以这里两头都核：
    产地那一头的值逐字等于回执里念的名字，面板那一头真的把这个名字挂上了屏。
    """
    name = re.search(r"「([^」]+)」", punctuation.PUNCTUATION_ONLY_REFUSAL)
    assert name, punctuation.PUNCTUATION_ONLY_REFUSAL
    wanted = name.group(1)

    notice = _read_frontend("lib/punctuationNotice.ts")
    declared = re.search(r"PUNCTUATE_COMMAND_LABEL\s*=\s*'([^']+)'", notice)
    assert declared, "前端那个常量没找到：命令名的产地搬走了，这条判据要跟着搬，不许删"
    assert declared.group(1) == wanted, f"回执念「{wanted}」，界面上的名字叫「{declared.group(1)}」"

    palette = _read_frontend("components/layout/CommandPalette.tsx")
    assert "PUNCTUATE_COMMAND_LABEL" in palette or wanted in palette, \
        f"「{wanted}」没上屏：回执指路到一枚屏幕上没有的命令"
    assert "normalize-punctuation" in _read_frontend("api/project.api.ts")


def test_the_agent_rule_and_the_guard_say_the_same_thing_once():
    """一句话只有一个产地：准则里那句话与闸门回执必须同词，且各只出现一次。

    两处各写一遍"标点不归你管"，迟早变成"回执说交给编辑器、准则说你自己别改"两种口径 ——
    而模型两边都会读到。
    """
    phrase = "标点形状不归 agent 处理"
    system_prompt = (Path(__file__).resolve().parents[1] / "app" / "prompt_registry" /
                     "prompts" / "agent" / "agent_system.json").read_text(encoding="utf-8")
    assert phrase in system_prompt, "核心准则里没这句话：闸门拒了动作却没告诉模型该由谁做"
    assert system_prompt.count(phrase) == 1
    assert punctuation.PUNCTUATION_ONLY_REFUSAL.count("标点的形状不归 agent 处理") == 1, \
        "回执与准则同词而不是一句抄两遍：产地在 `punctuation.PUNCTUATION_ONLY_REFUSAL`"


def test_the_refusal_sentence_has_exactly_one_producer():
    hits = []
    root = Path(__file__).resolve().parents[1] / "app"
    for path in root.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        if "PUNCTUATION_ONLY_REFUSAL" in text:
            hits.append(path.name)
    assert hits.count("punctuation.py") == 1
    assert sorted(set(hits)) == ["file_tools.py", "punctuation.py"], f"消费者漂了：{hits}"


def test_the_judgement_has_exactly_one_consumer():
    """判据只有一个消费者（闸门），算法只有一个消费者（端点）。

    两处都判"这是不是纯标点改动"就会长出"闸门拒了、账本却记了"那种裂缝。
    """
    root = Path(__file__).resolve().parents[1] / "app"
    users = []
    for path in root.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        if "change_is_punctuation_only" in text and path.name != "punctuation.py":
            users.append(path.name)
    assert users == ["file_tools.py"], users
    callers = []
    for path in root.rglob("*.py"):
        if path.name == "punctuation.py":
            continue
        text = path.read_text(encoding="utf-8")
        if "normalize_quotes" in text:
            callers.append(path.name)
    assert callers == ["project.py"], callers


def test_the_scope_of_this_knife_is_chapter_manuscripts_only():
    """射程要说清楚：这一刀只管 `chapters/*.md`。

    资产层那五份 JSON 早在 v1.27 被条目级通路接管，而 `world_bible/*.md` 那一层今天仍是
    "条目级通路不存在"的那条路（见 §6.9 的三条刻意边界）—— 把闸门扩到那里等于禁绝那条路。
    """
    assert punctuation.manuscript_scope("chapters/chapter_00014_第九条.md") == "chapter"
    assert punctuation.manuscript_scope("world_bible/character_state.md") is None
    assert punctuation.manuscript_scope("world_bible/outline.json") is None
