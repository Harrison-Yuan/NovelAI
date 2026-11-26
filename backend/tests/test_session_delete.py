"""删除会话：连带子会话、运行中拒绝、不碰无关会话。

子会话（fork 的与委派的）是独立的事件流文件，只删父文件会在清单里留下
一串指向不存在父级的 `↳`；委派的子甚至不进清单，变成谁也看不见的孤儿。
血缘头是唯一的判据 —— 这组测试钉的就是「按血缘递归删」这件事。
"""

import asyncio

import pytest

from app.api.endpoints import ws_agent_sessions as api
from app.langgraph_agent.event_log import EventType, SessionEventLog
from app.services.project.project_context import project_context


class _User:
    id = "tester"


@pytest.fixture
def project(tmp_path, monkeypatch):
    # 会话路径与清单都读 `_current_project_path`；只补 `get_project_path` 的话
    # `is_project_open()` 仍是假，端点会直接 400。
    monkeypatch.setattr(project_context, "_current_project_path", tmp_path)
    monkeypatch.setattr(project_context, "get_project_path", lambda: tmp_path)
    yield tmp_path


def call(coro):
    return asyncio.run(coro)


def delete(session_id):
    return call(api.delete_chat_session(session_id, current_user=_User()))


def _events_dir(root):
    return root / ".novelai" / "agent" / "events"


def _make_session(root, session_id, *, parent=None, boundary_seq=1, delegated=False):
    path = _events_dir(root) / f"{session_id}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    log = SessionEventLog(path, session_id)
    log.record_session_created(
        parent_session=parent,
        boundary_seq=None if delegated else boundary_seq,
        delegation_depth=1 if parent else 0,
    )
    log.append(EventType.USER_MESSAGE, {"content": "第一句"})
    assert log.session_meta()["created_at"], "夹具没有写出合法的事件流"
    return path


def test_deleting_a_parent_takes_forked_and_delegated_children(project):
    parent = _make_session(project, "sess_parent")
    forked = _make_session(project, "sess_forked", parent="sess_parent", boundary_seq=3)
    delegated = _make_session(project, "sess_sub", parent="sess_parent", delegated=True)
    grandchild = _make_session(project, "sess_forked_2", parent="sess_forked", boundary_seq=1)
    unrelated = _make_session(project, "sess_other")

    data = delete("sess_parent")

    assert data["deleted"] is True
    assert set(data["deleted_ids"]) == {
        "sess_parent", "sess_forked", "sess_sub", "sess_forked_2",
    }
    for path in (parent, forked, delegated, grandchild):
        assert not path.exists(), f"子会话没被连带删掉：{path.name}"
    assert unrelated.exists(), "删一条会话波及了无关会话"


def test_deleting_a_leaf_does_not_touch_its_parent(project):
    parent = _make_session(project, "sess_parent")
    child = _make_session(project, "sess_child", parent="sess_parent", boundary_seq=2)

    delete("sess_child")

    assert not child.exists()
    assert parent.exists(), "删子会话把父会话也删了"


def test_a_running_child_blocks_deleting_the_parent(project, monkeypatch):
    _make_session(project, "sess_parent")
    _make_session(project, "sess_child", parent="sess_parent", boundary_seq=2)

    from app.langgraph_agent import cancellation_manager as cm

    monkeypatch.setattr(
        cm.get_cancellation_manager(), "get_active_sessions", lambda: {"sess_child"}
    )

    with pytest.raises(api.HTTPException) as caught:
        delete("sess_parent")

    assert caught.value.status_code == 409
    assert "sess_child" in str(caught.value.detail), caught.value.detail
    # 拒绝时一个文件都不许少
    assert (_events_dir(project) / "sess_parent.jsonl").exists()
    assert (_events_dir(project) / "sess_child.jsonl").exists()


def test_unknown_session_is_404(project):
    with pytest.raises(api.HTTPException) as caught:
        delete("sess_ghost")

    assert caught.value.status_code == 404


def test_the_count_the_list_promises_is_the_count_delete_takes(project):
    """界面上那句"连同它派生的 N 条子对话"必须与真删掉的条数一字不差。

    数的产地是 `list_chat_sessions` 的 `descendant_count`，删的产地是
    `_session_and_descendants`。两边都从同一份血缘头算，但只要有一处漏了孙、
    或漏了没收进清单的委派子，作者看到的就是"说 1 条、带走 4 条" ——
    不可恢复的操作最怕这种落差，所以把它钉成一条等式。
    """
    _make_session(project, "sess_parent")
    _make_session(project, "sess_forked", parent="sess_parent", boundary_seq=3)
    _make_session(project, "sess_sub", parent="sess_parent", delegated=True)
    _make_session(project, "sess_grand", parent="sess_forked", boundary_seq=1)
    _make_session(project, "sess_other")

    promised = next(
        s["descendant_count"]
        for s in project_context.list_chat_sessions()
        if s["session_id"] == "sess_parent"
    )
    taken = len(delete("sess_parent")["deleted_ids"]) - 1

    assert promised == taken == 3, f"确认框说 {promised} 条，实际带走 {taken} 条"


def test_deleted_files_are_gone_from_the_session_list(project):
    _make_session(project, "sess_parent")
    _make_session(project, "sess_child", parent="sess_parent", boundary_seq=2)

    delete("sess_parent")

    assert list(_events_dir(project).glob("*.jsonl")) == []
    assert project_context.list_chat_sessions() == []
