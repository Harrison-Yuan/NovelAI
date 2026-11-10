"""静默丢稿闸门 —— 旧版没保住，就不许覆盖正文。

真缺陷（2026-10-16 在临时作品里实测复现，读数记在 docs/launch-checklist.md L0-5）：
`ChapterStore._backup` 原先在版本备份失败时只留一条 `logger.warning` 就返回，
`save_content` 紧接着 `_atomic_write` 覆盖正文。实测做法：把 `.novelai/chapter_versions`
做成存不下东西，再存一次 ⌘S —— 调用**不抛异常**、返回正常 entry、正文变成新稿、
版本目录里一版都没有。作者看到"章节已保存"，而先前那一版除了日志里一行字之外再无痕迹。

这道闸与 `test_chapter_write_gate.py` 同源（都在消灭"写成功了但没人看得见"），
方向相反：那边丢的是"没人看见的新稿"，这里丢的是"没人看见的旧稿"。
判据只有一条：**要被覆盖掉的那一版没存下来，就一个字都不许写**。
"""

import ast
import asyncio
import inspect
import os
import textwrap
from pathlib import Path
from typing import List

import pytest
from fastapi import HTTPException

from app.api.endpoints import project as api
from app.novel_services.data.chapter_version_manager import ChapterVersionManager
from app.services.chapter import change_task
from app.services.chapter.chapter_manifest import ChapterManifest
from app.services.chapter.chapter_proposal import ChapterProposalStore
from app.services.chapter.chapter_store import ChapterStore, VersionBackupFailed
from app.services.chapter.chapter_text import body_of, render
from app.services.project.project_context import project_context
from app.services.summary.storage_config import StorageConfig

CID = "chapter_00001"
FILE_NAME = "chapter_00001_开局.md"
OLD = "他推开门，走进雨里。"
NEW = "这次要覆盖上去的新稿。"
SESS = "sess_x"


def call(coro):
    return asyncio.run(coro)


def full_text(project: Path) -> str:
    """整份文件（含 H1）—— 断言"一字未动"要看的就是这一份"""
    return (project / "chapters" / FILE_NAME).read_text(encoding="utf-8")


def body(project: Path) -> str:
    return body_of(full_text(project))


@pytest.fixture
def book(tmp_path, monkeypatch):
    """一本只有一章、且那一章**已经有正文**的作品（旧稿就是我们要保的东西）"""
    monkeypatch.setattr(project_context, "is_project_open", lambda: True)
    monkeypatch.setattr(project_context, "get_project_path", lambda: tmp_path)
    (tmp_path / "chapters").mkdir(parents=True, exist_ok=True)
    ChapterManifest(tmp_path).register(1)
    (tmp_path / "chapters" / FILE_NAME).write_text(render("开局", OLD), encoding="utf-8")
    return tmp_path


def block_versions(project: Path) -> Path:
    """让版本库从此存不下任何东西 —— 坏在门口（连目录都建不出来）。

    用的是"路径上有个同名普通文件"，不是 `chmod 0o500`：后者在 root / CI 上会静默失效
    （照样写得进去），那条用例就退化成"其实没坏 ⇒ 保存当然成功"的假绿。
    """
    versions = StorageConfig.get_chapter_versions_dir(project, create=False)
    versions.parent.mkdir(parents=True, exist_ok=True)
    versions.write_text("挡路", encoding="utf-8")
    # 自我把关：挡不住就不许往下走，否则下面每条断言都是空跑
    with pytest.raises(Exception):
        ChapterVersionManager(project)
    return versions


def fail_version_writes(monkeypatch):
    """另一种坏法：目录建得出来、管理器也建得出来，只是快照落不了盘（ENOSPC）。

    与 `block_versions` 分成两条链是有必要的 —— 只验"坏在门口"那种，闸门改成
    "构造成功就放行" 照样全绿，而盘满这条最常见的原因就漏掉了。
    写成函数而不是夹具：有几条用例要**先正常存一版**再弄坏它。
    """

    def boom(self, *args, **kwargs):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(ChapterVersionManager, "save_version", boom)


# ==================== A. 判据本身：没保住旧版就不许覆盖 ====================


def test_the_body_is_not_overwritten_when_the_old_version_cannot_be_stored(book):
    block_versions(book)

    with pytest.raises(VersionBackupFailed):
        ChapterStore(book).save_content(1, NEW, force_version=True)

    assert full_text(book) == render("开局", OLD), "旧稿必须原样躺在盘上"


def test_a_snapshot_that_fails_halfway_refuses_too(book, monkeypatch):
    """坏在半路（盘满）与坏在门口（目录建不出来）必须是同一个结果：不写。"""
    fail_version_writes(monkeypatch)

    with pytest.raises(VersionBackupFailed):
        ChapterStore(book).save_content(1, NEW, force_version=True)

    assert full_text(book) == render("开局", OLD)


def test_the_plain_debounce_save_is_refused_too(book):
    """⌘S 之外那条最常走的路：编辑器 3 秒防抖（force_version=False、不给来源）。

    闸门若只拦"明确要留版"的那几条，作者天天在走的自动保存仍旧会静默吃掉旧稿。
    """
    block_versions(book)

    with pytest.raises(VersionBackupFailed):
        ChapterStore(book).save_content(1, NEW)

    assert full_text(book) == render("开局", OLD)


def test_rename_is_refused_too(book):
    """改名要重写 H1，与覆盖丢的是同一份东西 ⇒ 没有理由对它更宽松。"""
    block_versions(book)

    with pytest.raises(VersionBackupFailed):
        ChapterStore(book).rename(1, "开棺之后")

    assert (book / "chapters" / FILE_NAME).exists(), "文件名不该跟着动"
    assert full_text(book) == render("开局", OLD)


def test_the_rejection_is_its_own_type_and_keeps_the_real_cause(book):
    """专用类型（不是 ValueError 靠字符串猜）+ 原始异常留在 __cause__ 里。

    没了 cause，运维只知道"没存下"，不知道是盘满、权限、还是路径坏了。
    """
    block_versions(book)

    with pytest.raises(VersionBackupFailed) as got:
        ChapterStore(book).save_content(1, NEW, force_version=True)

    assert type(got.value) is VersionBackupFailed
    assert not isinstance(got.value, ValueError), "混进 ValueError 就会被上层的字符串判据接走"
    assert got.value.chapter_id == CID
    assert got.value.__cause__ is not None


def test_the_refusal_does_not_cost_the_author_the_new_draft(book):
    """拒绝付得出代价的那一半：挡子拿掉后重存，新稿一个字没少、旧稿也进了历史。

    这条是"宁可拒也不覆盖"这个取舍的**成立条件** —— 若拒一次就丢掉手上这稿，
    闸门本身就变成新的丢稿源。
    """
    blocker = block_versions(book)
    with pytest.raises(VersionBackupFailed):
        ChapterStore(book).save_content(1, NEW, force_version=True)

    blocker.unlink()
    entry = ChapterStore(book).save_content(1, NEW, force_version=True)

    assert body(book) == NEW
    assert entry.word_count == len(NEW)
    stored = ChapterVersionManager(book).list_versions(CID)
    assert [v["source"] for v in stored] == ["manual_save"], "被覆盖掉的那一版必须留得下来"
    assert OLD in ChapterVersionManager(book).get_version_content(CID, stored[0]["version"])


# ==================== B. 封调用形状：防漂移 ====================


def _tree_of(fn) -> ast.Module:
    """方法源码的 AST（inspect 给的是带缩进的一段类体，得先脱一层）"""
    return ast.parse(textwrap.dedent(inspect.getsource(fn)))


def _self_calls(fn, name: str) -> List[int]:
    """某个方法里 `self.name(...)` 出现在哪些行"""
    lines = []
    for node in ast.walk(_tree_of(fn)):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == name
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "self"
        ):
            lines.append(node.lineno)
    return lines


@pytest.mark.parametrize("method", ["save_content", "rename"])
def test_the_backup_happens_before_anything_is_written(method):
    """顺序就是这道闸的全部：先保旧版，再动正文。反过来写等于闸门形同不存在。"""
    fn = getattr(ChapterStore, method)
    backups = _self_calls(fn, "_backup")
    writes = _self_calls(fn, "_atomic_write")

    assert len(backups) == 1 and len(writes) == 1, f"{method} 的备份/写盘次数变了，先看这里的规矩"
    assert backups[0] < writes[0]


def test_the_backup_funnel_never_swallows():
    """`_backup` 里每个 except 都必须 raise —— 这是"静默"两个字的物理防线。

    只断言行为挡不住有人把 raise 改回 `logger.warning`：那行代码看起来仍在"处理"失败，
    实测却正好回到本次要修的缺陷。封在形状上，改回来当场就红。
    """
    handlers = [
        n for n in ast.walk(_tree_of(ChapterStore._backup))
        if isinstance(n, ast.ExceptHandler)
    ]
    assert handlers, "_backup 没有异常处理了？那这条封条要连同判据一起重写"

    for h in handlers:
        assert any(isinstance(n, ast.Raise) for n in ast.walk(h)), (
            f"第 {h.lineno} 行的 except 吞掉了异常：备份失败一旦无声，覆盖就是丢稿"
        )


def test_the_refusal_type_carries_the_chapter_id():
    """接口层那句人话要说清是哪一章；没有这个字段，前端只能回一句"保存失败"。"""
    err = VersionBackupFailed(CID, OSError(28, "No space left on device"))
    assert err.chapter_id == CID
    assert CID in str(err)


# ==================== C. 接口层：拒绝必须是一句人话 ====================


def test_the_save_endpoint_answers_with_a_human_sentence(book):
    block_versions(book)

    with pytest.raises(HTTPException) as got:
        call(
            api.save_chapter_content(
                api.SaveChapterRequest(chapter_id=CID, content=NEW, force_version=True)
            )
        )

    assert got.value.status_code == 409, "不是 500：盘满/权限是作者自己处理得了的外部状态"
    detail = got.value.detail
    assert detail["reason"] == "version_backup_failed"
    assert detail["chapter_id"] == CID
    assert "一个字没动" in detail["message"], "作者这一刻只关心手上这稿还在不在"
    assert full_text(book) == render("开局", OLD)


def test_the_rename_endpoint_answers_with_the_same_sentence(book):
    block_versions(book)

    with pytest.raises(HTTPException) as got:
        call(api.rename_chapter(api.RenameChapterRequest(chapter_id=CID, title="开棺之后")))

    assert got.value.status_code == 409
    assert got.value.detail["reason"] == "version_backup_failed"
    assert (book / "chapters" / FILE_NAME).exists()


def test_a_refused_rollback_endpoint_writes_nothing(book, monkeypatch):
    """退回更要拦：这一步的意义就是"先保住手上这稿再去拿旧稿"。"""
    ChapterStore(book).save_content(1, NEW, force_version=True)
    stored = ChapterVersionManager(book).list_versions(CID)
    target = stored[0]["version"]
    fail_version_writes(monkeypatch)

    with pytest.raises(HTTPException) as got:
        call(api.post_chapter_rollback(api.ChapterRollbackRequest(chapter_id=CID, version=target)))

    assert got.value.status_code == 409
    assert got.value.detail["reason"] == "version_backup_failed"
    assert body(book) == NEW, "退回被拒 ⇒ 当前稿原样留着"


def test_a_refused_revert_leaves_the_account_intact(book, monkeypatch):
    """「退回」被拒时账目**不能被消费**：否则作者修好磁盘后既退不回改动，也查不到这笔账。

    ⚠️ 这个动作在 2026-11-10 语义翻面之后叫**退回**（`/chapter/proposals/apply` 写回原文），
    前身那句"采纳被拒时提案不能被消费"说的是同一支闸门、反过来的动作。
    造账的方式也跟着翻：账目必须"先落盘、再登记"——前身那种 `store.create`
    只挂账不动磁盘，在新语义下是一条指向盘上不存在内容的假账，
    任何走 `prune_unapplicable` 的读路径都会当场把它摘掉（测试会表现为"账莫名消失"）。
    """
    ChapterStore(book).save_content(1, NEW, force_version=True)   # AI 那一版先落盘
    proposal = ChapterProposalStore(book).record_landed_change(
        1, prev_body=OLD, landed_body=NEW, source_tool="edit_file",
    )
    assert proposal is not None, "夹具坏了：这笔落盘没记下账"

    fail_version_writes(monkeypatch)

    with pytest.raises(HTTPException) as got:
        call(
            api.post_chapter_proposal_apply(
                api.ProposalApplyRequest(chapter_id=CID, proposal_id=proposal.id)
            )
        )

    assert got.value.status_code == 409
    assert got.value.detail["reason"] == "version_backup_failed"
    assert body(book) == NEW, "退回被拒 ⇒ AI 那一版原样留着（旧语义这里断的是「磁盘仍是原文」）"
    left = ChapterProposalStore(book).list_pending(1)
    assert [p.id for p in left] == [proposal.id]


# ==================== D. 整任务撤回：被拒要如实报，不能算成功 ====================


def test_a_refused_task_rollback_is_reported_as_blocked(book, monkeypatch):
    ChapterStore(book).save_content(
        1, NEW, force_version=True, version_source="pre_accept",
        version_attribution=(SESS, 1),
    )
    fail_version_writes(monkeypatch)

    result = change_task.rollback_task(book, SESS, turn=1, confirm_overlap=True)

    assert result.blocked == [CID], "旧稿没保住 ⇒ 这一章要如实报成被拦住，不许混进 restored"
    assert not result.restored
    assert body(book) == NEW, "被拦住的章一字未动"


def test_the_gate_still_lets_a_healthy_save_through(book):
    """反向对照：闸门不许把正常保存一起拦掉。
    没有这条，"永远拒绝"这种实现能让上面所有断言全绿。
    """
    entry = ChapterStore(book).save_content(1, NEW, force_version=True)

    assert body(book) == NEW
    assert entry.word_count == len(NEW)
    assert os.path.isdir(StorageConfig.get_chapter_versions_dir(book))


# ==================== E. 基线闸门：屏幕那份已不是磁盘那份时，不许覆盖 ====================
#
# 这一族守的是 2026-11-10 实测到的那起事故的反面：AI 当场落盘，而编辑器停在旧稿，
# 作者一按保存就把 AI 那一整版从正文里换掉，全过程零提示（一轮 108 秒改写同一章 12 次，
# 屏幕一直是第 0 版）。上面的 D 族保的是"旧稿没保住不许写"，这里保的是
# **"你要覆盖的那一份，不是你手上那份的来处，就不许写"** —— 两个方向的静默丢稿。
# 判据只有一个产地：`project.py::_body_fingerprint`（交出去的和拿去比的是同一个函数，
# 这正是下面那条同源判据存在的全部理由）。

MINE = "作者手上那份还没保存的。"


def fp(text: str) -> str:
    return api._body_fingerprint(text)


def test_a_save_not_based_on_the_disk_copy_is_refused(book):
    ChapterStore(book).save_content(1, NEW, force_version=True)  # AI 先落盘

    with pytest.raises(HTTPException) as got:
        call(
            api.save_chapter_content(
                api.SaveChapterRequest(chapter_id=CID, content=MINE, base_hash=fp(OLD))
            )
        )

    assert got.value.status_code == 409
    assert got.value.detail["reason"] == "external_modification"
    assert body(book) == NEW, "一个字都不许写：盘上 AI 那一版就是这次要保护的东西"
    msg = got.value.detail["message"]
    # 作者这一刻只关心两件事：我的字还在不在、下一步该做什么。两句都得在。
    assert "还在编辑器里" in msg and "别继续按保存" in msg


def test_a_refused_save_consumes_no_version_slot(book):
    """被拒的发生在**备份之前**：一次没发生的覆盖不该吃掉一个版本名额。

    每章只有 10 个滚动名额，白占的后果是真正的历史被挤出窗口，
    而作者永远不会知道少了一版 —— 这条与 D 族"被拒绝的重写不该吃掉版本名额"同形。
    """
    ChapterStore(book).save_content(1, NEW, force_version=True)
    before = len(ChapterVersionManager(book).list_versions(CID))

    with pytest.raises(HTTPException):
        call(
            api.save_chapter_content(
                api.SaveChapterRequest(chapter_id=CID, content=MINE, base_hash=fp(OLD))
            )
        )

    assert len(ChapterVersionManager(book).list_versions(CID)) == before


def test_a_save_with_the_current_fingerprint_goes_through(book):
    """正向对照，缺了它上面几条全是假绿：基线对得上时必须**照样保存**。"""
    res = call(
        api.save_chapter_content(
            api.SaveChapterRequest(
                chapter_id=CID, content=MINE, force_version=True, base_hash=fp(OLD)
            )
        )
    )

    assert res["success"] is True
    assert body(book) == MINE


def test_a_save_without_a_baseline_is_not_blocked(book):
    """省略 `base_hash` = 不做校验。非编辑器发起的写入（导入、批量修复）走这一路，
    它们手上没有"屏幕那份"这个概念，硬要它们交基线只会把功能拦死。"""
    ChapterStore(book).save_content(1, NEW, force_version=True)

    res = call(
        api.save_chapter_content(api.SaveChapterRequest(chapter_id=CID, content=MINE))
    )

    assert res["success"] is True
    assert body(book) == MINE


def test_the_baseline_handed_out_is_the_one_the_guard_checks(book):
    """`GET /chapter` 交出的指纹，必须正好是保存时拿去比对的那个值。

    两处各算一遍（一个算整份文件、一个算剥完 H1 的正文，或干脆换了哈希算法）的表现形式
    不是"覆盖没拦住"，而是**作者什么也没做错、每次保存都被拒** —— 那比没有这道闸更糟：
    它把正常保存一起拦掉，而屏幕上只有一句"磁盘已经被改过"，改过的恰恰是他自己。
    """
    handed = call(api.get_chapter(chapter_id=CID))["chapter"]["content_hash"]
    assert handed == fp(body(book)), "交出去的基线必须来自磁盘那份正文（已剥 H1）"

    after = call(
        api.save_chapter_content(
            api.SaveChapterRequest(
                chapter_id=CID, content=MINE, force_version=True, base_hash=handed
            )
        )
    )
    # 保存回给客户端的新基线 == 此刻盘上那份。写成"按请求里的 content 算"就是拿推测当基线，
    # 下一次保存会自己拦下自己（save_content 会重建 H1、规范化分隔）。
    assert after["content_hash"] == fp(body(book))
    assert call(api.get_chapter(chapter_id=CID))["chapter"]["content_hash"] == after["content_hash"]
