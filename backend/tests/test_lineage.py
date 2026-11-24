"""会话血缘（lineage）契约测试 —— docs/transcript-projection.md §8。

会话分叉入口（`POST /sessions/{id}/fork`）与 `SessionEventLog.fork()` 已在 2026-11 下线：
它只复制对话、不动稿件，没有独有的写作场景（"换个写法"已有「撤回本轮」），
却让血缘、种子读取、清单与删除四处都要维护。

**血缘本身仍在用**（委派子运行），而且**存量分叉文件还要读得对**，所以这一组钉的是：

1. 血缘头**只有一个产地**（`session_created_header`）—— 两处字段清单必漏一处；
2. 头的字段写得出就读得回（`seed_info` 与写入方逐字对账，含 `delegation_depth`）；
3. 深度沿链续算，并有闸（超深度 / 成环 / 目标已有内容 三种拒绝都不留半截文件）；
4. 委派子不复制父历史；存量分叉文件（带种子的旧形状）仍按血缘读成"非委派"；
5. 种子的边界与 `session/end-seed` 的位置；子运行的轮次坐标从种子上续。
"""
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, '.')

import pytest

from app.langgraph_agent.event_log import (
    MAX_DELEGATION_DEPTH, EventType, SessionEventLog, session_created_header,
)


def _log(tmp: Path, name: str) -> SessionEventLog:
    return SessionEventLog(tmp / "events" / f"{name}.jsonl", name)


def _raw_lines(log: SessionEventLog):
    return [json.loads(x) for x in
            log.path.read_text(encoding="utf-8").splitlines() if x.strip()]


def _parent(tmp: Path, name: str = "sess_p", turns: int = 2) -> SessionEventLog:
    """一个有真实事件的用户会话（0 层）。"""
    p = _log(tmp, name)
    for i in range(turns):
        p.record_turn_start(f"第{i + 1}句")
        p.set_round(1)
        p.record_tool_call("read_file", {"file_path": f"a{i}.md"}, call_id=f"pc{i}")
        p.record_tool_result("read_file", True, result=f"正文{i}", call_id=f"pc{i}")
        p.record_turn_end(status="completed", final_output=f"答{i}")
    return p


def _legacy_forked_child(parent: SessionEventLog, new_id: str) -> SessionEventLog:
    """**存量**分叉会话的盘上形状（2026-11 之前 `fork()` 写出来的那种）。

    生产已经不再写这种文件，但读取侧（`read_lineage` / `craft_loading` / 会话清单）
    仍要认：带具体 `boundary_seq` = 带父历史（不是委派子），所以这里按旧形状造一份。
    """
    events = [e for e in parent.iter_events()
              if e.get("type") != EventType.SESSION_CREATED]
    boundary = max((e.get("seq", 0) for e in events), default=0)
    target = parent.path.parent / f"{new_id}.jsonl"
    with open(target, "w", encoding="utf-8") as f:
        f.write(json.dumps({
            "seq": 0,
            "ts": datetime.now().isoformat(),
            "type": EventType.SESSION_CREATED,
            "data": session_created_header(
                new_id, parent_session=parent.session_id,
                boundary_seq=boundary, seed_length=len(events),
                delegation_depth=parent.delegation_depth + 1,
            ),
        }, ensure_ascii=False) + "\n")
        for e in events:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
        f.write(json.dumps({
            "seq": boundary + 1,
            "ts": datetime.now().isoformat(),
            "type": EventType.SESSION_END_SEED,
            "data": {"seed_length": len(events)},
        }, ensure_ascii=False) + "\n")
    return SessionEventLog(target, new_id)


# ═════════════════════ 1. 产地与读回 ═════════════════════

def test_the_lineage_header_has_one_origin():
    """血缘头的字段清单只能有一份（`session_created_header`）。

    历史上 `fork()` 往**新文件**里写头，走不到 `append()`，于是自己抄了一份 dict 字面量；
    两份清单不会同时报错，只会一份缺字段 —— 缺的还是"没人立刻读"的那格（深度）。
    分叉已下线，这条继续守着唯一的产地。判据用 AST 而不是数字符串：docstring 里也提到这些名字。
    """
    import ast
    import inspect

    module = sys.modules[SessionEventLog.__module__]
    tree = ast.parse(inspect.getsource(module))
    copies = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Dict):
            continue
        keys = {k.value for k in node.keys if isinstance(k, ast.Constant)}
        if {"parent_session", "seed_length"} <= keys:
            copies.append(node.lineno)
    assert len(copies) == 1, (
        f"血缘头的字段清单在模块里出现了 {len(copies)} 份（行 {copies}）："
        "加一格只会有一份被漏掉，而漏掉的那格不会报错"
    )


def test_delegation_depth_is_declared_by_the_header_origin():
    """产地必须申报 `delegation_depth`：它是深度闸唯一的输入。"""
    assert "delegation_depth" in session_created_header("s"), (
        "血缘头少了深度这一格，派子的闸就只能靠猜"
    )


def test_every_header_field_survives_the_round_trip(tmp_path):
    """写得出=读得回：`seed_info()` 的键必须恰好是"产地那些格 + 算出来的那两格"。

    反向也一样重要：产地新增一格而 `seed_info` 忘了读，等于那格从未存在过 ——
    而它现在读的是**产地那份默认值**，所以加字段这件事在读取侧结构上不可能漏。
    """
    child = _legacy_forked_child(_parent(tmp_path), "sess_child")
    info = child.seed_info()
    derived = {"forked", "delegated"}     # read_lineage 从产地那几格算出来的两个判据
    assert set(info) == set(session_created_header("x")) | derived, (
        f"读的那份与写的那份不是同一组字段：多 {set(info) - set(session_created_header('x')) - derived}，"
        f"少 {set(session_created_header('x')) - set(info)}"
    )
    assert info["parent_session"] == "sess_p"
    assert info["delegation_depth"] == 1
    assert info["forked"] is True


def test_a_legacy_seeded_child_and_a_delegation_read_back_different(tmp_path):
    """两条派子路径必须能只凭血缘头分开 —— 存量分叉要留在会话清单里。

    它们共用的字段太多（都有父、深度都 +1），唯一的本质差别是**带不带父历史**：
    带种子的 `boundary_seq` 是具体 seq，委派是 None。清单据此收掉子运行。
    """
    from app.langgraph_agent.event_log import open_delegated_child_log

    parent = _parent(tmp_path, turns=1)

    son = _legacy_forked_child(parent, "sess_son")
    assert son.seed_info()["boundary_seq"] is not None, "没落成具体 seq，两条路径就没法区分"
    assert son.seed_info()["forked"] is True
    assert son.seed_info()["delegated"] is False

    kid = open_delegated_child_log(tmp_path, parent, "sess_p_sub_deadbeef")
    assert kid.seed_info()["forked"] is True, "委派也是别人生的，这一点两条路径相同"
    assert kid.seed_info()["delegated"] is True, "不带种子的才是子运行"


# ═════════════════════ 2. 深度闸与环 ═════════════════════

def test_depth_gate_refuses_and_leaves_no_half_written_file(tmp_path):
    """超深必须拒绝，而且**不能留下一个空文件**。

    留半截文件的后果比拒绝本身重得多：下一次派子会撞"目标已有事件"，
    于是那层委派永久堵死，而报错信息指向一个根本不存在的会话。
    """
    from app.langgraph_agent.event_log import open_delegated_child_log

    chain = _parent(tmp_path)
    for d in range(1, MAX_DELEGATION_DEPTH + 1):
        chain = open_delegated_child_log(tmp_path, chain, f"sess_d{d}")
        assert chain.delegation_depth == d

    with pytest.raises(ValueError, match="深度"):
        open_delegated_child_log(tmp_path, chain, "sess_too_deep")
    assert not (tmp_path / "events" / "sess_too_deep.jsonl").exists(), (
        "拒绝之后不许留下占位文件"
    )


def test_delegating_a_session_into_itself_is_refused(tmp_path):
    """自己派自己：血缘成环，第一件事就该被拒（而不是"目标已有事件"那种含混报错）。"""
    from app.langgraph_agent.event_log import open_delegated_child_log

    p = _parent(tmp_path)
    with pytest.raises(ValueError, match="自身"):
        open_delegated_child_log(tmp_path, p, p.session_id)


def test_existing_delegated_target_is_refused(tmp_path):
    from app.langgraph_agent.event_log import open_delegated_child_log

    p = _parent(tmp_path)
    open_delegated_child_log(tmp_path, p, "sess_kid")
    with pytest.raises(ValueError, match="已有事件"):
        open_delegated_child_log(tmp_path, p, "sess_kid")


# ═════════════════════ 3. 轮次坐标与种子读取 ═════════════════════

def test_turn_boundary_translates_a_turn_number_into_where_that_turn_ended(tmp_path):
    """撤回一轮靠它划区间：边界必须落在**那一轮的 `turn/end`** 那条上。

    为什么这件事非住在事件流这一层不可：轮号是作者看得见的，seq 是实现内部的。
    让调用方传 seq 就是让它猜内部编号 —— 猜错只多少剔一点，没有任何一处会报错。
    """
    p = _parent(tmp_path, turns=3)
    ends = [e["seq"] for e in _raw_lines(p) if e["type"] == EventType.TURN_END]
    assert len(ends) == 3

    assert [p.turn_boundary(n) for n in (1, 2, 3)] == ends, (
        "每一轮的边界就是它自己那条 turn/end，不多不少"
    )
    assert p.turn_boundary(4) is None, "没有第 4 轮，就没有'第 4 轮之后'这回事"
    assert p.turn_boundary(0) is None


def test_an_unclosed_turn_has_no_boundary_until_it_is_repaired(tmp_path):
    """正在跑的那一轮没有边界；崩溃修复补上 closer 之后才有。

    前半句让"撤回本轮"能干脆地拒绝（剔不出区间就不许剔）；后半句让被砍断的那轮
    不至于永远不可撤 —— 修复写的就是那条 `turn/end`。
    """
    p = _log(tmp_path, "sess_open")
    p.record_turn_start("说到一半的那句")
    p.set_round(1)
    p.record_tool_call("read_file", {"file_path": "a.md"}, call_id="oc1")

    assert p.turn_boundary(1) is None, "这一轮还没收尾，边界不该被凭空造出来"

    assert p.repair_interrupted_events(), "修复要先补上工具与轮次的 closer"
    assert p.turn_boundary(1) is not None, "补过 closer 的那一轮就该能撤回"


def test_child_continues_turn_numbering_from_the_seed(tmp_path):
    """存量分叉文件的轮次坐标从种子上续 —— 不然第 2 父轮的子工具会落回 turn 1。"""
    p = _parent(tmp_path, turns=2)
    son = _legacy_forked_child(p, "sess_son")
    assert son.current_turn == 2, "打开分叉文件时 turn 必须从种子里续接"
    son.record_turn_start("子辈的第一句")
    assert son.current_turn == 3
    coords = [(e["data"].get("turn"), e["type"]) for e in _raw_lines(son)
              if e["type"] == EventType.TURN_START]
    assert [c for c, _ in coords] == [1, 2, 3]


# ═════════════════════ 4. 委派那一路的写入方 ═════════════════════

def test_a_delegated_child_writes_its_header_through_append(tmp_path):
    """子运行（全新上下文、不复制父历史）走的是 `record_session_created` 这一条。"""
    child = _log(tmp_path, "sess_delegated")
    child.record_session_created(
        parent_session="sess_p", boundary_seq=None, seed_length=0, delegation_depth=1)
    child.record_turn_start("去做一件独立的事")
    child.record_turn_end(status="completed")

    info = child.seed_info()
    assert info["forked"] is True and info["parent_session"] == "sess_p"
    assert info["delegation_depth"] == 1 and info["seed_length"] == 0
    assert info["delegated"] is True


def test_sessions_without_a_header_or_without_depth_read_as_depth_zero(tmp_path):
    """没有头的普通会话、以及有头但没深度格的旧文件，一律读成 0 层。

    旧文件不是异常数据：那批会话本来就是用户直接发起的。把它们读成 0 是语义，
    不是兜底 —— 而读成 None 会让 `+ 1` 当场炸在第一次派子上。
    """
    plain = _parent(tmp_path, name="sess_plain", turns=1)
    assert plain.seed_info()["forked"] is False
    assert plain.delegation_depth == 0

    legacy = _log(tmp_path, "sess_legacy")
    legacy.append(EventType.SESSION_CREATED, {
        "session_id": "sess_legacy", "parent_session": "sess_old",
        "boundary_seq": None, "seed_length": 0,     # 旧版三格 + parent，没有深度
    })
    assert legacy.delegation_depth == 0
    assert legacy.seed_info()["forked"] is True
    kid = _legacy_forked_child(legacy, "sess_legacy_kid")
    assert kid.delegation_depth == 1, "旧文件的深度未知按 0 处理，而不是把链子打断"


# ═════════════════════ 5. 聚合读：子流与父流同型 ═════════════════════

def test_the_child_stream_folds_with_the_same_projector(tmp_path):
    """血缘头是"沉默事件"：它对作者不可见，但绝不能折出一个空轮次卡。

    §8 的验收标准是"父侧聚合读 = 对子的 session 调同一个 `fold()`"。
    这条是它的最小化身：一份带血缘头、带种子的生产事件流，
    用全仓唯一那个 fold 折得动，且节点里只有真实发生过的事。
    """
    from app.langgraph_agent.transcript import ToolNode, fold_session

    son = _legacy_forked_child(_parent(tmp_path, turns=1), "sess_son")
    son.record_chat_message("user", "子辈自己说一句")
    son.record_turn_start("子辈自己说一句")
    son.set_round(1)
    son.record_tool_call("grep", {"pattern": "星纹"}, call_id="sc1")
    son.record_tool_result("grep", True, result="命中 2 处", call_id="sc1")
    son.record_turn_end(status="completed", final_output="子辈的答复")

    tr = fold_session(son)
    last = tr.turns[-1]
    assert last.user_text == "子辈自己说一句"
    assert [(n.name, n.state) for n in last.nodes if isinstance(n, ToolNode)] == [
        ("grep", "ok")]
    assert tr.diagnostics == (), f"血缘头/种子标记不该冒诊断：{tr.diagnostics}"


def test_the_depth_gate_has_one_origin_and_one_caller():
    """派子只剩委派一条路，但闸仍然只能有一处。

    阈值这种东西一旦有两份实现就会漂移，而"能派多深"是 runaway 唯一的防线。
    这条封条不测数字，测"判据只出现一次、且真的被那条入口调了"。
    """
    import ast
    import inspect

    module = sys.modules[SessionEventLog.__module__]
    src = inspect.getsource(module)
    assert src.count("depth > MAX_DELEGATION_DEPTH") == 1, (
        "深度判据只许写一次；多出来的那一处就是某条派子路径自己另立的闸"
    )
    tree = ast.parse(src)
    callers = set()
    for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef)]:
        for call in (ast.walk(fn) if fn.name != "child_delegation_depth" else []):
            if isinstance(call, ast.Call) and getattr(call.func, "id", "") == "child_delegation_depth":
                callers.add(fn.name)
    assert callers == {"open_delegated_child_log"}, f"派子入口与闸的接线：{callers}"
