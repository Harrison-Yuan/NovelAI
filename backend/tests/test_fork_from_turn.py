"""「从这里继续」的接口面 —— 分叉按轮说话，seq 不再对外。

替代的是原来那个"会话分叉"弹窗：它把整条事件流摊给作者挑边界（`#42 工具调用`
`种子 42 条事件`），而作者心里想的从来只有一件事 —— "退回我说的那句话，换个方向再走"。
所以他点的是一**轮**，接口收的也该是一轮；把内部编号交给界面去猜，
猜错只是种子多一条少一条，没有一处会喊。

规格见 docs/harness-alignment.md（SessionStore.fork 的对齐）与
docs/transcript-projection.md §8（血缘与种子）。
"""
import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, '.')

import pytest
from fastapi import HTTPException

import app.api.endpoints.ws_agent_sessions as api
from app.api.endpoints import project as project_api
from app.langgraph_agent.event_log import EventType, open_session_event_log
from app.services.project.project_context import project_context


def call(coro):
    return asyncio.run(coro)


class _Request:
    """`await request.json()` 的那一层：本文件的边界全在参数上，不需要真 HTTP 栈。"""

    def __init__(self, payload):
        self._payload = payload

    async def json(self):
        return self._payload


USER = SimpleNamespace(id=1)


@pytest.fixture
def work(tmp_path, monkeypatch):
    root = tmp_path / "projects"
    root.mkdir()
    monkeypatch.setattr("app.core.paths.PROJECTS_ROOT", str(root))
    monkeypatch.setattr(project_context, "_state_file", tmp_path / "project_state.json")
    project_context.close_project()
    res = call(project_api.create_empty_project(
        project_api.CreateProjectRequest(work_name="分叉测试"), db=None, current_user=None
    ))
    yield Path(res["project"]["path"])
    project_context.close_project()


def _session(work: Path, name: str, closed_turns: int = 3, open_one_more: bool = False):
    """一部作品里的真实会话：每轮一句用户话 + 一段过程 + 一次收尾。"""
    log = open_session_event_log(work, name)
    for i in range(1, closed_turns + 1):
        log.record_chat_message("user", f"第{i}句：帮我改第{i}章")
        log.record_turn_start(f"第{i}句")
        log.set_round(1)
        log.record_tool_call("read_file", {"file_path": f"c{i}.md"}, call_id=f"cc{i}")
        log.record_tool_result("read_file", True, result="正文", call_id=f"cc{i}")
        log.record_turn_end(status="completed", final_output=f"答{i}")
        log.record_chat_message("assistant", f"答{i}")
    log.record_session_title(f"改稿到第{closed_turns}章")
    if open_one_more:
        log.record_chat_message("user", "第4句：还在跑的那句")
        log.record_turn_start("第4句")
        log.set_round(1)
        log.record_tool_call("read_file", {"file_path": "c4.md"}, call_id="cc4")
    return log


def _turns_of(work: Path, session_id: str):
    log = open_session_event_log(work, session_id)
    return [e for e in log.iter_events() if e.get("type") == EventType.TURN_START]


# ═════════════════════ 1. 边界按轮解析 ═════════════════════

def test_fork_from_a_turn_seeds_exactly_that_much(work):
    _session(work, "sess_f_1", closed_turns=3)

    res = call(api.fork_session("sess_f_1", _Request({"from_turn": 2}), USER))

    assert res["forked"] is True and res["parent_session"] == "sess_f_1"
    assert res["from_turn"] == 2
    assert "boundary_seq" not in res, "内部编号不该回到响应里 —— 它没有读者，只会引诱下一个人拿它当参数"
    assert _turns_of(work, res["session_id"]) and [
        t["data"]["turn"] for t in _turns_of(work, res["session_id"])
    ] == [1, 2], "从第 2 轮之后继续，新会话里就该正好带着 1、2 两轮"

    # 原会话一个字都不许变（append-only：分支不是回滚）
    assert len(_turns_of(work, "sess_f_1")) == 3


def test_fork_from_the_last_closed_turn_is_the_whole_conversation(work):
    _session(work, "sess_f_2", closed_turns=3)

    res = call(api.fork_session("sess_f_2", _Request({"from_turn": 3}), USER))
    assert [t["data"]["turn"] for t in _turns_of(work, res["session_id"])] == [1, 2, 3]


# ═════════════════════ 2. 拒绝的三种形状 ═════════════════════

def test_a_turn_still_running_cannot_be_continued_from(work):
    """正在跑的那轮没有"之后"，拒绝要说人话。

    旧实现这时候让调用方自己挑 seq，于是"挑在轮次中间"是个合法请求 ——
    新会话带着半轮过程开局，而没有任何一处说这不对劲。

    ⚠️ 这里必须真的把这一轮标成"有活写入方"（生产里就是那次运行的取消令牌）：
    `open_session_event_log` 打开一条**没有**活写入方的会话时会跑崩溃修复，
    给半截轮次补上 `turn/end` —— 那时它是**有**边界的（那是"被砍断的一轮"，
    另一件事，见 test_lineage 里那条）。不立令牌就测不到"还在跑"这个状态本身。
    """
    from app.langgraph_agent.cancellation_manager import get_cancellation_manager

    _session(work, "sess_f_3", closed_turns=2, open_one_more=True)
    mgr = get_cancellation_manager()
    mgr.create_token("sess_f_3")
    try:
        with pytest.raises(HTTPException) as box:
            call(api.fork_session("sess_f_3", _Request({"from_turn": 3}), USER))
        assert box.value.status_code == 400
        assert "还没结束" in box.value.detail, f"该说的是人话，不是一句实现术语：{box.value.detail}"
    finally:
        mgr.cleanup("sess_f_3")


@pytest.mark.parametrize("bad", [
    pytest.param({"from_turn": "2"}, id="字符串轮号"),
    pytest.param({"from_turn": True}, id="bool 不是第 1 轮"),
    pytest.param({"from_turn": 0}, id="轮次从 1 起"),
    pytest.param({"from_turn": -1}, id="负数"),
    pytest.param({}, id="不传（旧默认=全部分叉）"),
])
def test_from_turn_is_required_and_must_be_a_turn_number(work, bad):
    """"缺省 = 全部分叉"这一格也被删掉了：它让一次误传变成一条悄悄的全量复制。

    界面上没有"整条会话另开一份"这个动作（要另开走「新对话」），
    所以缺参数就是编程错误，该拒绝而不是替它猜一个语义。
    """
    _session(work, "sess_f_4", closed_turns=2)

    with pytest.raises(HTTPException) as box:
        call(api.fork_session("sess_f_4", _Request(bad), USER))
    assert box.value.status_code == 400
    assert "from_turn" in box.value.detail


def test_a_turn_that_never_happened_is_refused(work):
    _session(work, "sess_f_5", closed_turns=2)

    with pytest.raises(HTTPException) as box:
        call(api.fork_session("sess_f_5", _Request({"from_turn": 9}), USER))
    assert box.value.status_code == 400


# ═════════════════════ 3. 标题：不发明措辞 ═════════════════════

def test_the_branch_inherits_the_parents_title(work):
    """同一件事的另一条路，还是那个名字 —— 界面上靠 ↳ 说清它是分支。

    刻意不在这里再生成一次标题：命名规则住在消息写入口，两处就会各起各的名。
    """
    _session(work, "sess_f_6", closed_turns=2)

    res = call(api.fork_session("sess_f_6", _Request({"from_turn": 1}), USER))
    assert res["title"] == "改稿到第2章"

    son = open_session_event_log(work, res["session_id"])
    assert son.session_meta()["title"] == "改稿到第2章", (
        "响应里报了标题而盘上没有：那标题就是假的"
    )


def test_an_explicit_title_wins(work):
    _session(work, "sess_f_7", closed_turns=2)

    res = call(api.fork_session(
        "sess_f_7", _Request({"from_turn": 2, "title": "换个方向写结尾"}), USER))
    assert res["title"] == "换个方向写结尾"


# ═════════════════════ 4. 挑 seq 那条路已经拆掉 ═════════════════════

def test_the_raw_event_timeline_endpoint_is_gone(work):
    """/events 随分叉弹窗一起删除 —— 它存在的唯一理由是"给界面挑边界"。

    留着它就留着第二条"前端决定复制到哪"的路，而这次改动全部的意义就是撤掉这条路。
    """
    paths = {getattr(route, "path", "") for route in api.router.routes}
    assert "/sessions/{session_id}/events" not in paths, f"{sorted(paths)}"
    assert "/sessions/{session_id}/fork" in paths
