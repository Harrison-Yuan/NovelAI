"""会话清单的血缘闸 —— 前端方案 P0-2（`docs/` 里那条"列表被子会话灌水"）。

一次真实委派实测后盘上的样子：3 条会话里 1 条是 `…_sub_94d963d8`，
而清单是无差别 `glob("*.jsonl")` —— 作者看到的是一条平级的"新对话"，
点进去只有一个工具在跑、没有他说过的一句话。子运行是父那一格的下属，
不是另一个会话。

钉住五件事：
1. 默认清单只含用户自己发起的会话（含用户主动分叉的，那不算子运行）；
2. `parent_session=` 能把子捞回来 —— "这条会话派了哪几个子"的唯一入口；
3. 清单读血缘走 `session_meta()` 那一份，不额外再读一次文件；
4. 端点把这两个查询参数如实传下去；
5. 每条都带着"删它会把几条没露面的下属一起带走"的数目 —— 确认框要说得出具体条数。
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, '.')

import pytest

from app.api.endpoints import project as api
from app.langgraph_agent.event_log import (
    SessionEventLog, open_delegated_child_log,
)
from app.services.project.project_context import project_context
from app.services.summary.storage_config import StorageConfig


def call(coro):
    return asyncio.run(coro)


@pytest.fixture
def work(tmp_path, monkeypatch):
    """开一部真作品（清单要扫的是盘上那个 events 目录）。"""
    root = tmp_path / "projects"
    root.mkdir()
    monkeypatch.setattr("app.core.paths.PROJECTS_ROOT", str(root))
    monkeypatch.setattr(project_context, "_state_file", tmp_path / "project_state.json")
    project_context.close_project()
    res = call(api.create_empty_project(
        api.CreateProjectRequest(work_name="清单测试"), db=None, current_user=None
    ))
    yield Path(res["project"]["path"])
    project_context.close_project()


def _user_session(project: Path, name: str, turns: int = 1) -> SessionEventLog:
    log = SessionEventLog(
        StorageConfig.get_project_storage_dir(project) / "agent" / "events" / f"{name}.jsonl",
        name,
    )
    log.path.parent.mkdir(parents=True, exist_ok=True)
    for i in range(turns):
        log.record_turn_start(f"作者说的第{i + 1}句")
        log.set_round(1)
        log.record_turn_end(status="completed", final_output=f"答{i + 1}")
    return log


def _delegated_child(project: Path, parent: SessionEventLog, tail: str) -> SessionEventLog:
    """走生产那条路径开子运行（不手搓血缘头）。"""
    child = open_delegated_child_log(project, parent, f"{parent.session_id}_sub_{tail}")
    child.record_turn_start("去写一章独立的内容")
    child.set_round(1)
    child.record_tool_call("read_file", {"file_path": "outline.md"}, call_id="c1")
    child.record_tool_result("read_file", True, result="大纲正文", call_id="c1")
    child.record_turn_end(status="completed", final_output="写完了")
    return child


def _legacy_seeded_child(
    project: Path, parent: SessionEventLog, name: str
) -> SessionEventLog:
    """**存量**分叉会话的形状（2026-11 之前 `fork()` 写出来的那种）。

    分叉入口已下线，但盘上已有的那种文件仍要按"用户自己开的会话"留在清单里 ——
    判据是血缘头里的具体 `boundary_seq`（带父历史 ≠ 委派子）。
    """
    child = SessionEventLog(
        StorageConfig.get_project_storage_dir(project) / "agent" / "events" / f"{name}.jsonl",
        name,
    )
    child.path.parent.mkdir(parents=True, exist_ok=True)
    child.record_session_created(
        parent_session=parent.session_id, boundary_seq=1, seed_length=1, delegation_depth=1
    )
    child.record_turn_start("分叉之后的第一句")
    child.record_turn_end(status="completed", final_output="分支答复")
    return child


def _ids(sessions) -> set:
    return {s["session_id"] for s in sessions}


# ═════════════════════ 1. 默认不灌子会话 ═════════════════════

def test_delegated_children_are_not_plain_entries_in_the_list(work):
    parent = _user_session(work, "session_1_A")
    kid = _delegated_child(work, parent, "94d963d8")
    son = _legacy_seeded_child(work, parent, "session_1_A_fork")  # 存量分叉：不是子运行

    listed = _ids(project_context.list_chat_sessions())
    assert parent.session_id in listed
    assert son.session_id in listed, "分叉是作者自己开的会话，收掉他就等于删了他的会话"
    assert kid.session_id not in listed, "子运行出现在平级清单里，就是这次要修的那个灌水"

    entry = next(s for s in project_context.list_chat_sessions()
                 if s["session_id"] == parent.session_id)
    assert entry["delegated"] is False and entry["parent_session"] is None
    assert entry["delegation_depth"] == 0


def test_the_gate_is_on_the_lineage_not_on_the_session_id(work):
    """判据必须读血缘，不能看 ID 里有没有 `_sub_`。

    改名、换 ID 生成器、或者作者自己起了个带 `_sub_` 的会话，三种都会让
    "押在 ID 形状上"的清单悄悄漏掉或多收会话 —— 而且不会有任何一条报错。
    """
    parent = _user_session(work, "session_1_B")
    oddly_named = _delegated_child(work, parent, "keepme")
    assert "_sub_" in oddly_named.session_id, "本条故意用生产那条 ID 的形状，才能证伪"

    assert oddly_named.session_id not in _ids(project_context.list_chat_sessions())

    # 反例：一个 ID 里带 _sub_ 但确实是用户自己发起的会话，必须留在清单里
    impostor = _user_session(work, "session_1_impostor_sub_0000")
    assert impostor.session_id in _ids(project_context.list_chat_sessions()), \
        "只看 ID 形状的话，这条会被误收掉"


# ═════════════════════ 2. 按需把子捞回来 ═════════════════════

def test_parent_query_returns_the_children_of_that_session(work):
    parent = _user_session(work, "session_1_C")
    first = _delegated_child(work, parent, "aaaa1111")
    second = _delegated_child(work, parent, "bbbb2222")
    unrelated = _user_session(work, "session_2_C")
    _delegated_child(work, unrelated, "cccc3333")

    children = project_context.list_chat_sessions(parent_session=parent.session_id)
    assert _ids(children) == {first.session_id, second.session_id}, \
        "父侧那一格点开时，既不能漏掉兄弟子运行，也不能把别人的子混进来"
    for child in children:
        assert child["delegated"] is True
        assert child["delegation_depth"] == 1
        assert child["parent_session"] == parent.session_id


def test_include_children_is_the_only_way_to_see_everything(work):
    parent = _user_session(work, "session_1_D")
    kid = _delegated_child(work, parent, "dddd4444")

    everything = _ids(project_context.list_chat_sessions(include_delegated=True))
    assert {parent.session_id, kid.session_id} <= everything


def test_endpoint_passes_the_query_params_through(work):
    parent = _user_session(work, "session_1_E")
    kid = _delegated_child(work, parent, "eeee5555")

    default = call(api.list_chat_sessions())
    assert kid.session_id not in _ids(default["data"]["sessions"])
    assert default["data"]["total"] == len(default["data"]["sessions"])

    drilled = call(api.list_chat_sessions(parent=parent.session_id))
    assert _ids(drilled["data"]["sessions"]) == {kid.session_id}

    with_children = call(api.list_chat_sessions(include_children=True))
    assert _ids(with_children["data"]["sessions"]) == {parent.session_id, kid.session_id}


# ═════════════════════ 3. 一次文件读 ═════════════════════

def test_meta_carries_lineage_without_reading_the_file_again(work, monkeypatch):
    """血缘是从 `session_meta()` 已经握在手里的那个首事件算出来的，不是二次读盘。

    清单每条会话都要读一次 meta；若"补血缘"的方式是再调一次 `seed_info()`，
    列表就是 O(2N) 次全文读，而它今天是随会话数线性增长的。
    """
    parent = _user_session(work, "session_1_F")
    kid = _delegated_child(work, parent, "ffff6666")

    reads = {"n": 0}
    original = SessionEventLog.iter_events

    def counting(self):
        reads["n"] += 1
        return original(self)

    monkeypatch.setattr(SessionEventLog, "iter_events", counting)
    meta = kid.session_meta()
    assert reads["n"] == 1, f"session_meta 读了 {reads['n']} 遍事件流，血缘不是顺手算的"

    assert meta["parent_session"] == parent.session_id
    assert meta["delegation_depth"] == 1
    assert meta["delegated"] is True
    # 与那条"唯一读血缘的路"逐字一致（清单不许自己再算一遍）
    assert meta["delegated"] == kid.seed_info()["delegated"]


# ═════════════════════ 4. 连带删除的条数 ═════════════════════

def _entry(session_id: str) -> dict:
    return next(
        s for s in project_context.list_chat_sessions() if s["session_id"] == session_id
    )


def test_the_list_counts_the_children_it_hides(work):
    """`descendant_count` 数的是**没进这份清单**的那些下属（含孙）。

    删除会把它们一起带走，而清单默认只列用户自己发起的会话 —— 少了这一格，
    确认框只能笼统地说"子对话也一起删"，作者无从知道自己按下确认要消失几个文件。
    删的是事实源，不可恢复。
    """
    parent = _user_session(work, "session_1_G")
    _delegated_child(work, parent, "g1")
    second = _delegated_child(work, parent, "g2")
    _delegated_child(work, second, "g3")  # 孙也算进来：删除是递归的
    _delegated_child(work, _user_session(work, "session_2_G"), "g4")

    assert _entry(parent.session_id)["descendant_count"] == 3
    assert _entry("session_2_G")["descendant_count"] == 1, "别人的子不许算到这条头上"


def test_a_forked_child_is_both_visible_and_counted(work):
    """存量分叉仍在清单里，同时计入连带数 —— 删父真的会把它带走。"""
    parent = _user_session(work, "session_1_H")
    fork = _legacy_seeded_child(work, parent, "session_1_H_fork")

    assert fork.session_id in {s["session_id"] for s in project_context.list_chat_sessions()}
    assert _entry(parent.session_id)["descendant_count"] == 1
    assert _entry(fork.session_id)["descendant_count"] == 0, "数方向别搞反：删子不带走父"


if __name__ == "__main__":
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "projects"
        root.mkdir()
        import app.core.paths as paths
        paths.PROJECTS_ROOT = str(root)
        project_context._state_file = Path(tmp) / "project_state.json"
        project_context.close_project()
        res = call(api.create_empty_project(
            api.CreateProjectRequest(work_name="清单测试"), db=None, current_user=None))
        w = Path(res["project"]["path"])
        test_delegated_children_are_not_plain_entries_in_the_list(w)
        test_the_gate_is_on_the_lineage_not_on_the_session_id(w)
        test_parent_query_returns_the_children_of_that_session(w)
        test_include_children_is_the_only_way_to_see_everything(w)
        test_endpoint_passes_the_query_params_through(w)
        project_context.close_project()
        print("🎉 会话清单血缘闸测试全部通过！")
