"""AI 改已有章节的正文 ⇒ **改动已经在盘上** + **留下一条未处置账目**（2026-11-10 语义翻面）。

这个文件原来钉的是"按归属分级的自动落盘**放行判据**"（AI 自建、作者没碰过的章 ⇒ 直写不进
审阅；再补一条"作者此刻正开着这一章 ⇒ 一律不放行"的在场否决）。判据与闸门都已删除，理由见
`chapter_proposal.py` 模块头与 `docs/creation-scenarios.md` §6.9 的第三次修订：
推迟写入让 AI 看不见自己刚改的东西，同一轮内"改开头 → 按新开头改结尾"必然断链。

现在只剩一条没有任何例外的规则：**每一笔对已有章节正文的改动都必然落盘，且必然留下一条
作者尚未处置的账目**。于是这里钉的是翻面之后的六个事实：

1. **落盘 + 记账同时成立**（L）—— 只断言其一都放行半个错：只落盘不记账 = 静默改稿；
   只记账不落盘 = 翻面没做成，而且 AI 对自己刚写的字失忆。
2. **同轮内多次落盘**（M）—— 每一次落盘各记一条，各自带着自己的基线，因而各自可独立退回。
3. **同轮重复落盘的快照去重**（T）—— 中间版没有读者却各占一个里程碑名额，所以
   **同一轮同一章只保第一次的"动手前那一版"**；账本不受影响（去重只碰快照）。
   跨轮、跨会话、报不出归属的都不合并 —— 合并错了抹掉的是别人唯一的退路。
4. **不记账的两种情形**（N）—— 只改 H1（动的是结构不是内容）、新建一章（没有"改前"可言）。
5. **hunk 方向**（D）—— `h.old` 是 AI 写进去的字、`h.new` 是改前的原文。这一条最危险：
   方向写反时作者点"退回"会朝 AI 的方向**再走一遍**，而且界面上看着像成功了。
6. **作者改掉了某一处 ⇒ 那一处被自动摘掉，其余仍在**（P）—— 失效回收是逐处的，
   整份删掉会连带抹掉旁边几处作者还想处置的改动。
7. **封条**（S）—— 断言的方向与原来**相反**，见那条测试自己的 docstring。

测试全部走真实文件系统与真实的 `file_tools` 写盘路径（`edit_file` / `write_file` /
`create_chapter`），归属由**真的** `AgentRunContext` 提供：判据与取数方式本身就是被测对象，
monkeypatch 掉它们就等于把被测的那一层抽掉。
"""

import asyncio
from pathlib import Path

import pytest

from app.langgraph_agent.run_context import AgentRunContext
from app.novel_services.data import story_state
from app.services.chapter import change_task
from app.services.chapter.chapter_identity import format_id
from app.services.chapter.chapter_proposal import ChapterProposalStore, apply_hunks
from app.services.chapter.chapter_store import ChapterStore
from app.services.chapter.chapter_text import body_of
from app.tools.atomic import file_tools

SESS = "sess_land"

P1 = "作者原来的开头。"
P2 = "谁也没动过的一段。"
P3 = "作者写的结尾。"
BEFORE = f"{P1}\n\n{P2}\n\n{P3}"

AI_P1 = "AI 改写后的开头。"
AI_P2 = "AI 补在中间的一段。"
AI_P3 = "AI 改过的结尾。"


def call(coro):
    return asyncio.run(coro)


@pytest.fixture
def book(tmp_path, monkeypatch):
    """一本**真的**书（tmp_path 下建出来），第 1 章已有作者的正文。

    索引刷新在测试里会真起一次 LLM 提取，本文件不关心它的结果，拦住调度。
    """
    monkeypatch.setattr(
        story_state, "schedule_auto_update", lambda project, chapter_no, content: None
    )
    ChapterStore(tmp_path).create("第一章", BEFORE)
    return tmp_path


def rel(root: Path, chapter_no: int) -> str:
    """这一章在盘上的**真名**（模型也得先查再拼，这里不替它猜文件名）"""
    entry = ChapterStore(root).index.by_no(chapter_no)
    assert entry is not None, f"第{chapter_no}章不在索引里"
    return entry.path.relative_to(root).as_posix()


def disk_text(root: Path, chapter_no: int) -> str:
    return ChapterStore(root).index.by_no(chapter_no).path.read_text(encoding="utf-8")


def body_on_disk(root: Path, chapter_no: int) -> str:
    return body_of(disk_text(root, chapter_no))


def in_turn(root: Path, prompt: str, steps):
    """在**真的**运行上下文里跑 `steps`（一个 async 函数）。

    作品路径与归属（会话号 / 轮号）都由 `run_context` 的 contextvar 现取 —— 记账的
    "这是哪条会话第几轮干的"这件事必须在工具调用内盖上，所以这里真开一轮，
    不去 monkeypatch `_current_attribution` 那个名字。
    """

    async def go():
        async with AgentRunContext(session_id=SESS, project_path=root) as ctx:
            ctx.event_log.record_turn_start(prompt)
            return await steps()

    return call(go())


def edit_in_turn(root: Path, *pairs: tuple, prompt: str = "改一下第一章"):
    """一次 `edit_file` 落盘（多处就是 multi 模式：一份账、几处各自可退的那个形状）。"""

    async def steps():
        if len(pairs) > 1:
            return await file_tools._edit_file_fn(
                file_path=rel(root, 1), mode="multi",
                replacements=[
                    {"old_string": old, "new_string": new} for old, new in pairs
                ],
            )
        old, new = pairs[0]
        return await file_tools._edit_file_fn(
            file_path=rel(root, 1), old_string=old, new_string=new
        )

    result = in_turn(root, prompt, steps)
    assert result.success, f"夹具坏了：这次编辑没落盘（{result.error}）"
    return result


def accounts(root: Path, chapter_no: int = 1):
    return ChapterProposalStore(root).list_pending(chapter_no)


# ==================== L：落盘与记账必须同时成立 ====================


def test_rewrite_lands_on_disk_and_leaves_one_unresolved_account(book):
    """🔴 翻面的核心，两半一起断言：磁盘装的正是 AI 新写的那版，**而且**账上有一条未处置记录。

    少了后半句 = 静默改稿（作者看不见 AI 动了他的哪一段）；
    少了前半句 = 旧语义还活着（AI 读自己刚"改好"的章，读到的是原文，于是断链、重提、攒互斥稿）。
    """
    edit_in_turn(book, (P1, AI_P1))

    assert body_on_disk(book, 1) == f"{AI_P1}\n\n{P2}\n\n{P3}", "改动没落盘 = 翻面没做成"

    pending = accounts(book)
    assert len(pending) == 1, "落盘了却没留账 = 作者查不到这一处改动"
    assert pending[0].session_id == SESS, "账必须带会话归属，否则整轮撤回认不出它"
    assert pending[0].turn_seq == 1, "轮号必须在记账那一刻盖上（处置时读不到当轮）"


def test_whole_chapter_rewrite_lands_and_is_recorded(book):
    """`write_file` 整章盖掉走的是同一条规矩：照样先落盘、再记账。

    这条不是第一条的重复：两条写盘路径（`_write_file_fn` / `_apply_edit`）各有一处
    `_note_chapter_change` 埋点，漏接一处不会报错，只会让那一类改动静默地不进账。
    """
    new_body = f"{AI_P1}\n\n{AI_P2}\n\n{AI_P3}"

    async def steps():
        return await file_tools._write_file_fn(
            file_path=rel(book, 1), content=f"# 第一章\n\n{new_body}"
        )

    result = in_turn(book, "整章重写", steps)
    assert result.success, result.error

    assert body_on_disk(book, 1) == new_body
    pending = accounts(book)
    assert len(pending) == 1
    assert len(pending[0].hunks) == 3, "逐段拆开才谈得上逐处退回（同一段里的两处会并成一处）"


# ==================== D：账目方向（写反了最危险） ====================


def test_account_hunk_points_back_to_the_original_not_forward(book):
    """`h.old` = AI 写进去、此刻躺在盘上的字；`h.new` = 点"退回"之后会变回的原文。

    方向写反不会有任何报错：界面照样画出红绿，作者照样能点 —— 点下去稿子朝 AI 的方向
    **再走一遍**。所以这里不只读字段，还把这条 hunk 真打一遍：打出来的必须是改前那一版。
    """
    edit_in_turn(book, (P1, AI_P1))

    hunk = accounts(book)[0].hunks[0]
    assert hunk.old == (AI_P1,), "old 必须是此刻盘上的文字（AI 改成的那一版）"
    assert hunk.new == (P1,), "new 必须是退回目标（作者的原文）"

    reverted = apply_hunks(body_on_disk(book, 1), [hunk])
    assert reverted == BEFORE, "把这条账打回盘上 = 退回原文；变成 AI 那一版就是方向写反了"
    assert reverted != body_on_disk(book, 1)


# ==================== M：同轮多次落盘 ====================


def test_two_landings_in_one_turn_leave_two_independent_accounts(book):
    """同一轮里改两次 ⇒ 盘上是最新那一版，账上是**两条**（每次落盘动作各一条）。

    两条各记自己的基线，所以退回其中任何一条都只动它自己盖掉的那几段 ——
    这正是"记账单位 = 一次落盘动作"而不是"一轮的净改动"要买的东西：
    磁盘现在三方共用，AI 在改，作者也在改，一轮一份聚合稿会连作者的字一起抹掉。
    """
    async def steps():
        first = await file_tools._edit_file_fn(
            file_path=rel(book, 1), old_string=P1, new_string=AI_P1
        )
        second = await file_tools._edit_file_fn(
            file_path=rel(book, 1), old_string=P3, new_string=AI_P3
        )
        return first, second

    first, second = in_turn(book, "开头结尾各改一遍", steps)
    assert first.success and second.success

    assert body_on_disk(book, 1) == f"{AI_P1}\n\n{P2}\n\n{AI_P3}", "落盘必须是最新那一版"
    pending = sorted(accounts(book), key=lambda p: p.created_at)
    assert len(pending) == 2, "两次落盘只攒成一条 = 其中一次的基线被丢了"
    assert {p.turn_seq for p in pending} == {1}, "同一条会话的同一轮，两条都得记上"

    h_first, h_second = pending[0].hunks[0], pending[1].hunks[0]
    assert (h_first.old, h_first.new) == ((AI_P1,), (P1,)), "第一条记的是第一次落盘的基线"
    assert (h_second.old, h_second.new) == ((AI_P3,), (P3,)), "第二条记的是第二次落盘的基线"

    # 各自可独立退回：退第一条只把开头换回原话，结尾仍是 AI 后来改的那版
    only_first_back = apply_hunks(body_on_disk(book, 1), [h_first])
    assert only_first_back == f"{P1}\n\n{P2}\n\n{AI_P3}"
    only_second_back = apply_hunks(body_on_disk(book, 1), [h_second])
    assert only_second_back == f"{AI_P1}\n\n{P2}\n\n{P3}"


# ==================== T：同轮重复落盘的快照去重（节流里唯一有真收益的那条） ====================
#
# L1 索引那一侧**不需要**节流：`story_state.schedule_auto_update` 早就是 last-wins
# 合并 + 内容 hash 去重 + 单飞消费，再造一套就违抗了它注释里那句"不在这里另造第二套节流"。
# 这里管的是另一件有实际代价的事：每一次落盘都先存一份"被它盖掉的旧稿"，
# 而那些中间版没有读者（撤回的落点取本轮**最早**那一版，逐处退回读账本里的 hunk），
# 却每版都占一个不随时间衰减的里程碑名额。


def pre_backups(root: Path, chapter_no: int = 1):
    """这一章「动手前那一版」族的快照。

    名单**读注册表**（`PRE_LANDING_BACKUP_SOURCES`），不在测试里另列一遍字符串：
    名单漂开了这条判据就恒过，而它恒过的表现是"去重悄悄不生效"。
    """
    from app.novel_services.data.chapter_version_manager import (
        PRE_LANDING_BACKUP_SOURCES,
        ChapterVersionManager,
    )

    versions = ChapterVersionManager(root).list_versions(format_id(chapter_no))
    return [m for m in versions if m.get("source") in PRE_LANDING_BACKUP_SOURCES]


def test_the_second_landing_in_one_turn_keeps_only_the_first_safety_copy(book):
    """同一轮里第二次落盘**不再**重复保一份"动手前那一版"，但账照记两条。

    三条一起断才封得住这次的取舍：
    · 只有一份备份 ⇒ 去重生效（名额不再被中间版灌满）；
    · 那一份装的必须是**本轮动手之前**的原文 ⇒ 撤回的落点读的就是它，
      去重没有把唯一有读者的那一版一起省掉；
    · 账目仍是两条 ⇒ 去重只碰快照，不碰"作者必须知道"的那本账。
      省掉一条账 = 省掉作者一次否决权，那是另一类错，本条不许顺手犯。
    """

    async def steps():
        first = await file_tools._edit_file_fn(
            file_path=rel(book, 1), old_string=P1, new_string=AI_P1
        )
        second = await file_tools._edit_file_fn(
            file_path=rel(book, 1), old_string=P3, new_string=AI_P3
        )
        return first, second

    in_turn(book, "开头结尾各改一遍", steps)

    copies = pre_backups(book)
    assert len(copies) == 1, f"一轮里落盘两次却保了两版：{[c['source'] for c in copies]}"
    from app.novel_services.data.chapter_version_manager import ChapterVersionManager

    kept = ChapterVersionManager(book).get_version_content(
        format_id(1), copies[0]["version"]
    )
    assert body_of(kept) == BEFORE, "留下的必须是最早那一版（落点算法读的就是它）"
    assert len(accounts(book)) == 2, "去重只许动快照，不许动账本"


def test_two_writes_from_different_landing_paths_still_share_one_copy(book):
    """`edit_file`（局部替换）之后接一次 `write_file`（整章覆盖）⇒ 仍只有一份。

    这条是上一条的**名单**测试：两个写入面各用一个 source 名
    （`pre_edit_backup` / `pre_write_backup`），判据漏认任何一种，
    那一族的去重就悄悄不生效 —— 没有任何报错，只是名额继续被灌。
    """

    async def steps():
        await file_tools._edit_file_fn(
            file_path=rel(book, 1), old_string=P1, new_string=AI_P1
        )
        return await file_tools._write_file_fn(
            file_path=rel(book, 1),
            content=f"# 第一章\n\n{AI_P1}\n\n{AI_P2}\n\n{AI_P3}",
        )

    in_turn(book, "先局部改一句再整章重写", steps)

    copies = pre_backups(book)
    assert len(copies) == 1, "两个写入面各保了一份：那一族的名单少认了一种"
    assert {c["source"] for c in copies} == {"pre_edit_backup"}, "保的是第一次那一条"


def test_a_later_turn_gets_its_own_safety_copy(book):
    """**跨轮绝不合并**：下一轮必须重新保一份它自己动手之前的那一版。

    合并的判据是"同一条会话的同一轮"。轮号一漂，省掉的就是另一轮唯一的退路 ——
    作者退第 2 轮时拿到的会是第 1 轮之前的稿子，中间那一轮的工作整轮蒸发。
    """
    edit_in_turn(book, (P1, AI_P1), prompt="第一轮改开头")
    edit_in_turn(book, (P3, AI_P3), prompt="第二轮改结尾")

    copies = pre_backups(book)
    assert len(copies) == 2, "两轮共用了一份备份 = 有一轮没有退路了"
    assert sorted(c["turn_seq"] for c in copies) == [1, 2], "两份各属于哪一轮要认得出来"


def test_only_attributed_snapshots_count_as_this_turns_copy(book):
    """判据本身的两半：别的轮不算、别的来源不算。

    这里直接问管理器，不绕写盘路径 —— 被测的就是"这一轮保过没有"这个问句本身。
    两个"不算"各有代价形状：错认别的轮 → 抹掉别人的退路；
    错认 `pre_accept`（作者点退回之前那一版）→ 把作者唯一能反悔的那一版当成自己的。
    """
    from app.novel_services.data.chapter_version_manager import ChapterVersionManager

    edit_in_turn(book, (P1, AI_P1))
    mgr = ChapterVersionManager(book)
    cid = format_id(1)

    assert mgr.has_pre_landing_backup_for_turn(cid, SESS, 1) is True
    assert mgr.has_pre_landing_backup_for_turn(cid, SESS, 2) is False, "别的轮不算这一轮"
    assert mgr.has_pre_landing_backup_for_turn(cid, "sess_other", 1) is False, "别的会话不算"
    # 报不出归属就等于不知道：宁可多保一版，也不能替作者省掉他的退路
    assert mgr.has_pre_landing_backup_for_turn(cid, None, 1) is False
    assert mgr.has_pre_landing_backup_for_turn(cid, SESS, None) is False

    mgr.save_version(chapter_id=cid, content=BEFORE, source="pre_accept")
    empty = ChapterVersionManager(book)
    assert empty.has_pre_landing_backup_for_turn(cid, "no_such", 9) is False


# ==================== N：两种不该记账的情形 ====================


def test_title_only_change_is_not_recorded(book):
    """只动 H1、正文一字未变 ⇒ 不记账。

    动的是结构不是内容：标题的权威是 H1，改标题走 PUT /chapters/rename，永远不进这本账。
    记一条"AI 改了正文"而正文一个字没变，作者点开看的那一瞬就学会不信任这本账。
    """
    new_h1 = "# 第一章 换个标题"

    async def steps():
        return await file_tools._write_file_fn(
            file_path=rel(book, 1), content=f"{new_h1}\n\n{BEFORE}"
        )

    result = in_turn(book, "只把标题改一下", steps)
    assert result.success, result.error

    assert body_on_disk(book, 1) == BEFORE, "正文不许被一次改标题顺带动到"
    assert disk_text(book, 1).startswith(new_h1)
    assert accounts(book) == [], "正文没变就不该留下一条「AI 改了稿子」的账"


def test_new_chapter_is_not_recorded(book):
    """新建一章 ⇒ 不记账。没有"改前的那一版"，记一条"从无到有"是假账。

    新章的存在由章节列表、`created` 版本快照与任务改动卡（`kind = new_chapter`）说话，
    作者看得见；撤回它 = 删掉整章（`change_task` 的 created 分支），不需要逐处处置。
    """

    async def steps():
        return await file_tools._create_chapter_fn(title="第二章", content="AI 新写的一章。")

    result = in_turn(book, "再写一章", steps)
    assert result.success, result.error
    new_no = result.data["chapter_no"]

    assert body_on_disk(book, new_no) == "AI 新写的一章。", "新建的章本来就该在盘上"
    assert ChapterProposalStore(book).list_all_pending() == [], \
        "新章没有基线，账上出现一条就是在断言一件不存在的事"


# ==================== P：作者改掉一处 ⇒ 只摘那一处 ====================


def test_author_editing_one_paragraph_prunes_only_that_account(book):
    """一份账两处改动，作者把其中一处的原话重写了 ⇒ 那一处被 `prune_unapplicable` 摘掉，另一处仍在。

    逐处摘而不是整份删：另外那一处还在等作者点头，连着一起丢就是拿"撤回"造出第二次丢失。
    摘掉的时机也在真的落盘路径上（记账入口顺手回收），不是靠谁另开一次清理。
    """
    edit_in_turn(book, (P1, AI_P1), (P3, AI_P3))
    first = accounts(book)
    assert len(first) == 1 and len(first[0].hunks) == 2, "一次落盘两处改动 = 一份账、两处"
    first_id, first_turn = first[0].id, first[0].turn_seq

    # 作者自己动手把开头那一段重写了：AI 那一版已经不在这份正文里，退不回去了
    ChapterStore(book).save_content(
        1, f"{P1}（作者自己重写）\n\n{P2}\n\n{AI_P3}", force_version=True
    )
    assert len(accounts(book)) == 1, "作者的手改不该悄悄把整份账摘掉（回收发生在下一次落盘）"

    # AI 再动中间那段 —— 记账入口先按"此刻盘上的正文"回收落不了地的旧账
    edit_in_turn(book, (P2, AI_P2), prompt="再顺一句")

    pending = accounts(book)
    assert len(pending) == 2, f"该摘掉一处、留下另一处，再记下这一次：{[(p.id, len(p.hunks)) for p in pending]}"
    survivor = next(p for p in pending if p.id == first_id)
    assert survivor.turn_seq == first_turn, "摘掉一处不能把这份账的归属一起洗掉（否则整轮退不掉）"
    assert len(survivor.hunks) == 1, "作者改掉的那一处被摘掉，另一处必须还挂着"
    assert survivor.hunks[0].old == (AI_P3,), "留下的必须是还没被作者动过的那一处"
    assert apply_hunks(body_on_disk(book, 1), survivor.hunks) == (
        f"{P1}（作者自己重写）\n\n{AI_P2}\n\n{P3}"
    ), "剩下那一处仍然退得回去，且只退回它自己那一段"


# ==================== S：封条（断言方向已反转） ====================


# 判据的名字在这里**拆开写**：这条封条要在源码里搜这个符号，而它自己也算一次命中。
# 拼字符串不是障眼法 —— 它让"全仓零命中"这件事连同这份测试文件一起成立。
_ELIGIBILITY_NAMES = ("auto" + "_landing" + "_eligible",
                      "auto" + "_landing" + "_eligible_versions")


def test_the_eligibility_predicate_no_longer_exists_anywhere():
    """放行判据已经**不存在**了，这条封条因此把原来的断言方向整个反过来。

    原来这一条钉的是"放行判据只在 `change_task` 一处生成，`file_tools` 只是消费者"，
    防的是同一个问题长出两个产地。2026-11-10 语义翻面把判据本身删掉了：改动照常落盘 +
    必然记账之后，"这一章能不能静默直落"不再是一个需要回答的问题 —— 答案永远是"不能静默"。
    于是"只有一个产地"已经不足以保护任何事，该钉的是**根本不许再有产地**：
    谁把它加回来（哪怕只加在一处、写得再干净），这条就红。

    留一条比不留更具体的理由：放行判据一旦被加回来，效果不是报错，是**某一章的改动
    悄悄不进账** —— 作者看不见，撤回也看不见，而那正是这次翻面要根治的那件事。
    """
    app_root = Path(__file__).resolve().parents[1] / "app"

    hits = []
    for module in sorted(app_root.rglob("*.py")):
        text = module.read_text(encoding="utf-8")
        for name in _ELIGIBILITY_NAMES:
            if name in text:
                hits.append(f"{module.relative_to(app_root)}:{name}")
    assert not hits, f"放行判据又长回来了（生产代码里查得到它的名字）：{hits}"

    for name in _ELIGIBILITY_NAMES:
        assert not hasattr(change_task, name), f"`change_task` 又导出了放行判据：{name}"
        assert not hasattr(file_tools, name), f"工具层又导出了放行判据：{name}"
