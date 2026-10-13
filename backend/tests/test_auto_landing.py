"""按归属分级的自动落盘（§6.9 第 6 步）：AI 自建、作者没碰过的章 ⇒ 直写不进审阅。

判据原话："这一章的写入历史里没有无法归属的写入 ⇒ 直接落盘"，首期只放 AI 自建的章。
判据复用 P0a 的归属层、反向当放行条件——这里钉三层：

1. **判据（P）**：两件证据（created 带归属 + 全历史写正文的快照都有归属）。
   方向性要钉准：判不准一律不放行（老章、作者章、被作者编辑过的 AI 章全回审阅）；
   里程碑快照（定稿/改名/回撤保护）不算"作者碰过"；别的会话的归属不拦——
   这条判据问的是"作者有没有碰过"，不是"是不是我"。
2. **闸门接线（G）**：eligible 的章 `_review_gate` 放行（返回 None 且不产生提案）；
   否则维持现状（扣成待审提案）。
3. **封条（S）**：放行判据只在 change_task 一处生成，file_tools 只是消费者——
   工具层自己判归属，就是"哪些算作者碰过"的第二个产地。
"""

import pytest

from app.services.chapter.change_task import auto_landing_eligible
from app.services.chapter.change_task import auto_landing_eligible_versions
from app.services.chapter.chapter_proposal import ChapterProposalStore
from app.services.chapter.chapter_store import ChapterStore
from app.tools.atomic.file_tools import _review_gate

SESS = "sess_ai"
BODY = "作者原来的正文。\n\n没动过的段落。"
NEW = "AI 改写后的正文。\n\n没动过的段落。"


def meta(v, source, session=None, turn=None, pinned=False):
    m = {"version": v, "source": source}
    if session:
        m["session_id"] = session
    if turn:
        m["turn_seq"] = turn
    if pinned:
        m["pinned"] = True
    return m


# ==================== P：判据（纯函数） ====================


def test_ai_created_clean_history_passes():
    versions = [
        meta(1, "created", SESS, 1),
        meta(2, "pre_write_backup", SESS, 2),
    ]
    assert auto_landing_eligible_versions(versions) is True


def test_chapter_created_by_author_never_passes():
    """证据一（AI 建章）不满足——作者自己建的章首期根本不进放行范围，
    哪怕之后全是 AI 写的。放宽它需要新判据，不是放宽这条。"""
    versions = [
        meta(1, "created"),                       # 端点建章，无归属
        meta(2, "pre_edit_backup", SESS, 3),
    ]
    assert auto_landing_eligible_versions(versions) is False


def test_no_created_at_all_is_not_evidence_of_an_ai_chapter():
    """只有带归属的改写快照、没有 created——"谁建的"没有证据就是没有证据。
    判据不许从"后来的写入都有归属"反推"这章是 AI 建的"：删掉 created 那条
    证据的放宽版本正是从这里漏进来的（created 的归属检查在循环里天然覆盖，
    前置那条是冗余——冗余要冗余得有证据可查，判据缺了证据一就是缺）。"""
    versions = [
        meta(1, "pre_write_backup", SESS, 9),     # 没有 created，全是 AI 的写入
        meta(2, "pre_edit_backup", SESS, 10),
    ]
    assert auto_landing_eligible_versions(versions) is False


def test_one_author_edit_demands_confirmation_forever():
    """作者碰过一次 = 那条无归属快照永远在历史里 = 此后每写必确认。
    诚实的方向是"回审阅"，判据不许为了少弹审阅而失忆。"""
    versions = [
        meta(1, "created", SESS, 1),
        meta(2, "user_edit"),                     # 作者在编辑器里保存了一下
        meta(3, "pre_edit_backup", SESS, 2),
    ]
    assert auto_landing_eligible_versions(versions) is False


def test_milestones_are_not_the_author_touching():
    """定稿/改名/回撤保护留快照但不写正文——与交叠保护同一条 _NON_BODY_SOURCES。
    误拦它们会把正常路径上的确认框堆成噪音，噪音告警等于没有告警。"""
    versions = [
        meta(1, "created", SESS, 1),
        meta(2, "finalized", pinned=True),
        meta(3, "rename"),
        meta(4, "pre_rollback"),
        meta(5, "pre_write_backup", SESS, 2),
    ]
    assert auto_landing_eligible_versions(versions) is True


def test_other_sessions_attribution_does_not_block():
    """FOREIGN 不拦：判据问"作者有没有碰过"。会话 A 建的章、会话 B 来续写，
    仍然没有一个字是作者的——放行与"谁的会话"无关。"""
    versions = [
        meta(1, "created", "sess_a", 1),
        meta(2, "pre_write_backup", "sess_b", 7),
    ]
    assert auto_landing_eligible_versions(versions) is True


def test_p0a_history_without_tags_never_passes():
    """P0a 之前建的章（created 无标）没有证据可言——没证据就不放行。"""
    versions = [
        meta(1, "created"),
        meta(2, "pre_write_backup"),
    ]
    assert auto_landing_eligible_versions(versions) is False


def test_no_history_at_all_does_not_pass():
    assert auto_landing_eligible_versions([]) is False


def test_turn_seq_without_session_is_not_attribution():
    """有轮号没会话号 = 证不了归属（跨会话同号是必然的）——与撤回同一侧收紧。"""
    versions = [
        {"version": 1, "source": "created", "turn_seq": 1},
    ]
    assert auto_landing_eligible_versions(versions) is False


# ==================== G：闸门接线 ====================


@pytest.fixture
def book(tmp_path):
    return tmp_path


def _gate(book, chapter_no, old_body, new_body, tool="edit_file", existed=True):
    return _review_gate(
        book, chapter_no, existed,
        f"# 第{chapter_no}章\n\n{old_body}", f"# 第{chapter_no}章\n\n{new_body}", tool,
    )


def test_eligible_chapter_lands_without_a_proposal(book):
    """AI 建的章、谁也没碰过 ⇒ 闸门放行：不产生提案，正文由正常写路径落盘。"""
    ChapterStore(book).create("第一章", BODY, created_attribution=(SESS, 1))
    assert auto_landing_eligible(book, 1) is True

    assert _gate(book, 1, BODY, NEW) is None
    assert ChapterProposalStore(book).list_pending(1) == [], "放行却不留提案才算真放了"


def test_ineligible_chapter_still_gated(book):
    """作者建的章：现状保持不变——扣成待审提案，一个字不写盘。"""
    ChapterStore(book).create("第一章", BODY)  # 端点建章，无归属

    result = _gate(book, 1, BODY, NEW)
    assert result is not None and result.success
    pending = ChapterProposalStore(book).list_pending(1)
    assert len(pending) == 1


def test_author_touch_flips_chapter_back_to_review(book):
    """放行 → 作者编辑一版 → 回审阅：分级的"级"就体现在这条翻转上。
    走 store 层真实落一版无归属快照（作者 ⌘S 的形状）。"""
    ChapterStore(book).create("第一章", BODY, created_attribution=(SESS, 1))
    ChapterStore(book).save_content(1, "作者自己改过的正文。", force_version=True)

    assert auto_landing_eligible(book, 1) is False
    assert _gate(book, 1, BODY, NEW) is not None, "被作者碰过的章不许还在放行名单上"


def test_gate_still_never_touches_new_chapters_or_non_chapter_files(book):
    """放行改动没有触碰原有边界：新建章不拦（没有基线），非章文件不拦（那是账本）。
    这条测试钉的是"改闸门别把别的分支一起改了"。"""
    assert _gate(book, 99, "", NEW, tool="create_chapter", existed=False) is None
    # 非章节文件：放行判据不许顺手把它变成"拦"（它今天只是多记一笔 nonchapter/write 事实，
    # 由 test_author_decisions 逐条锁；这里只管闸门仍返回 None）。
    assert _review_gate(book, None, False, "x", "y", "write_file") is None


def test_identical_body_still_lands(book):
    """正文一字不差仍然直接放行落盘——放行判据加在 body 比较之后，顺序不许反。"""
    ChapterStore(book).create("第一章", BODY)  # 作者建的章本不放行

    assert _gate(book, 1, BODY, BODY) is None, "无正文改动扣下来只会让补 H1 的护栏原地打转"


# ==================== S：产地封条 ====================


def test_the_eligibility_is_decided_in_exactly_one_module():
    """`file_tools` 只消费放行判据，不许自己读归属字段——
    "什么算作者碰过"长第二份，审阅就会在同一章上一会儿拦一会儿不拦。"""
    from pathlib import Path

    root = Path(__file__).resolve().parents[1] / "app"
    consumers, deciders = [], []
    for p in root.rglob("*.py"):
        rel = str(p.relative_to(root))
        text = p.read_text(encoding="utf-8")
        if "auto_landing_eligible" in text:
            consumers.append(rel)
        if "def auto_landing_eligible_versions" in text:
            deciders.append(rel)
    assert deciders == ["services/chapter/change_task.py"], f"判据的函数定义出现多处：{deciders}"
    assert set(consumers) <= {
        "services/chapter/change_task.py",
        "tools/atomic/file_tools.py",
    }, f"放行判据出现了新的消费者：{set(consumers) - {'services/chapter/change_task.py', 'tools/atomic/file_tools.py'}}"
