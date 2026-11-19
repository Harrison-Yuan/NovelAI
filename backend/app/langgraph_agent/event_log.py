"""SessionEventLog — 会话事件流（append-only，唯一事实源）

对齐 DeepSeek Harness 的会话事件理念：
- 「模型可见即已记录」：所有到达模型的内容都能从事件流重建
- append-only JSONL：追加式写入，天然支持回放 / fork / 遥测
- 派生视图：conversation / trajectory / session_meta
  全部从事件流计算——不维护任何平行的中间产物

本模块是会话数据的**唯一写入口**（谁调用哪个 record_* 要说清，否则"事实源"会被
误当成"只有一个写入方"）：
- user/message → ws_agent（"这句话到达过"只有传输层知道）
- assistant/message → agent_node 收尾时（答案的产生者写自己的答案）
- agent 生命周期 → record_turn_start / record_turn_end / record_notice / record_attempt
- LLM 客户端层 → record_llm_request / record_llm_response
- 工具注册表 → record_tool_call / record_tool_result

事件域（对齐 dsh session/event）：
- session/created            会话创建（血缘头：fork/resume 的父会话信息）
- session/end-seed          种子结束标记（fork/resume 区分父历史与子工作）
- session/title              会话标题
- turn/start, turn/end       轮次生命周期
- user/message, assistant/message   对话消息（跨轮上下文事实源）
- assistant/attempt          一轮里模型说的与想的（过程正文，不进上下文）
- llm/request, llm/response  模型请求/响应（含 token 用量）
- tool/call, tool/result      工具调用/结果（call 记在派发时刻）
- subagent/spawn             这次调用派生了哪条子会话（同为派发时刻）
- goal/change                目标变更（fold_goal 派生当前目标）
- notice                     系统提示（给作者看的话术）

存储：{project_path}/.novelai/agent/events/{session_id}.jsonl
"""
from __future__ import annotations

import json
import contextvars
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Optional, Tuple

from app.core.clock import unique_stamp
from app.core.logging_config import get_logger

logger = get_logger(__name__)


# 会话 id 白名单：它直接成为文件名，所以判据与 `open_session_event_log` 住在一起
# （见那里的说明）。`endpoints/ws_agent_sessions.py` 用的是同一份，不再自己抄一条。
# 必须**以字母数字或下划线开头**：否则 `..` 这种纯点号能过 `[\w.\-]`，
# 而拼出来的 `...jsonl` 虽然不是越界，却是个没人能解释的文件名。
_SESSION_ID_RE = re.compile(r"^[A-Za-z0-9_][\w.\-]{0,127}$")


# ═══════════════════════════════════════════════════════════
# 事件类型常量
# ═══════════════════════════════════════════════════════════

class EventType:
    SESSION_CREATED = "session/created"
    SESSION_END_SEED = "session/end-seed"
    SESSION_TITLE = "session/title"
    TURN_START = "turn/start"
    TURN_END = "turn/end"
    # 作者把某一轮**作废**了（今天唯一的产地是"整体撤回这次任务"）。
    # 它是 append-only 的一条新事实，**不是**对那一轮的删除 —— 事实源一字不改。
    # 要"清掉这轮"是错的解法：撤回是系统里唯一保证可逆的动作，一个可逆的动作
    # 顺手做一次不可逆的删除，这个组合本身就自相矛盾；而且"作者拒绝过这个方向"
    # 恰恰是这条会话里最有价值的信息之一（见 creation-scenarios §6.4 R3 那条教训）。
    # 正确的切法是把两件事拆开：**让模型忘掉那一轮的内容，让作者记得它存在过。**
    # 前者靠 `context_messages()` 按区间剔除，后者靠投影把那一轮画成已作废。
    TURN_VOIDED = "turn/voided"
    USER_MESSAGE = "user/message"
    ASSISTANT_MESSAGE = "assistant/message"
    LLM_REQUEST = "llm/request"
    LLM_RESPONSE = "llm/response"
    TOOL_CALL = "tool/call"
    TOOL_RESULT = "tool/result"
    GOAL_CHANGE = "goal/change"
    # 某条垂直能力的 L2 正文被装载/卸下（`use_capability` 唯一写入方）。
    # 它进事实源而不是进内存字典，理由与 goal 同构：**激活状态必须跨轮活着**。
    # 工具轮的中间消息不进 `conversation_history`（那是"根治工具结果污染"那次改造），
    # 于是正文在下一轮就没了 —— 而"我正在写短篇"这件事恰恰要一直生效，
    # 否则模型会在第 4 轮悄悄改用长篇的续写流程，作者看到的是"写着写着调子变了"。
    CAPABILITY_CHANGE = "capability/change"
    # 系统提示一等事件（取代"塞进正文流的 roundless push_content"，P3 解）。
    # 与 notices.py 的"外部环境变化通知"不是一回事：那个是给**模型**看的
    # 项目文件变化（项目级 jsonl + 消费游标），这个是给**作者**看的系统话术。
    NOTICE = "notice"
    # 一轮里模型说的话与想的。以前这些字只活在 `assistant/message.reasoning_steps`
    # 这个副块里（§2.1：同一份过程在同一个文件里被写两次的现场），
    # 而 assistant/message 的正文才是模型上下文的事实源 —— 副块升格成正事件，
    # 才谈得上"过程有唯一权威表示"。
    ASSISTANT_ATTEMPT = "assistant/attempt"
    SUBAGENT_SPAWN = "subagent/spawn"   # 这次调用派生了哪条子会话（派发时刻就有）
    # AI 改了**非章节的记账文件**：设定 / 大纲 / 账本 / 索引 / 追踪。
    # 这一类写入不进取章正文的审阅闸门（那是"作品"，这些是"账本"），既不拦也不播报 ——
    # 于是它是全项目唯一"AI 动了地基而作者无从回看"的写入面（§八 R5、S14）。
    # 本事件是**先记不拦**的第一份数据：要判断该不该上护栏、护栏该圈哪几个目录，
    # 依据只能是真实流量，不是读码时的想象（§6.1 末自陈：排序判据至今全是代码事实）。
    # 刻意做成"沉默事件"（投影不画它）：今天它只被统计投影读，不进作者界面。
    NONCHAPTER_WRITE = "nonchapter/write"


# ═══════════════════════════════════════════════════════════
# 血缘（lineage）：一个会话是谁生的、生在第几层
# ═══════════════════════════════════════════════════════════

# 委派深度上限。分叉与委派都可以嵌套，但"子派孙、孙派重孙"没有闸就会长成
# 一次无人负责的 runaway（每一层都在花真钱、每一层都不再是那个人发起的意图）。
# 3 = 用户直接发起的会话（0）→ 子（1）→ 孙（2）→ 曾孙（3）。
MAX_DELEGATION_DEPTH = 3


def session_created_header(
    session_id: str,
    parent_session: Optional[str] = None,
    boundary_seq: Optional[int] = None,
    seed_length: int = 0,
    delegation_depth: int = 0,
) -> Dict[str, Any]:
    """血缘头（`session/created` 的 data）的**唯一产地**。

    为什么要收成一个函数：`record_session_created` 走 `append()`，`fork()` 却在
    新建文件的裸 `f.write` 里**又写了一份同样的 dict**。两份字段清单意味着
    "给血缘加一个字段，只有一处会漏"——而血缘这种东西漏了不会报错，
    只会让恢复时把子工作当成父历史（`seed_info()` 读到 None 一样能跑）。
    """
    return {
        "session_id": session_id,
        "parent_session": parent_session,
        "boundary_seq": boundary_seq,
        "seed_length": seed_length,
        "delegation_depth": delegation_depth,
    }


def read_lineage(session_id: str, first_event: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """从一条会话的**首事件**读出血缘；没有血缘头就还一份"用户直接发起"的默认值。

    字段的唯一清单是 `session_created_header`：只从它的键里取值，读不到的保持默认。
    这是 `seed_info()` 与 `session_meta()` 共用的一条路 —— 两边各写一遍覆盖循环，
    就是这条函数自己的 docstring 警告的那个病根（加一个血缘字段只有一处会漏）。
    """
    lineage = session_created_header(session_id)
    if first_event and first_event.get("type") == EventType.SESSION_CREATED:
        data = first_event.get("data") or {}
        for key in lineage:
            if key != "session_id" and key in data:
                lineage[key] = data[key]
    lineage["forked"] = bool(lineage["parent_session"])
    # `delegated` 区分两条派子路径，用的正是那条路径自己的定义而非取名约定：
    # 分叉带走种子（血缘头里 `boundary_seq` 落成具体 seq），委派什么也不带（那格是 None）。
    # 会话清单据此收掉子运行 —— 判据若写成"id 里含 _sub_"，就把规矩押在了 ID 生成器上。
    lineage["delegated"] = bool(lineage["parent_session"]) and lineage["boundary_seq"] is None
    return lineage


def child_delegation_depth(
    parent_depth: int, parent_session: str, child_session: str
) -> int:
    """下一层的深度，以及"不许往下派"的判据（分叉与委派**共用这一处闸**）。

    两条派子路径（`fork()` 与 one-shot 子运行）各自写一遍深度判据，
    就一定会长出不一致的阈值 —— 而"哪条路径能派到第几层"这件事，
    是 runaway 唯一的防线。

    Raises:
        ValueError: 成环（父子同一个会话）/ 超出 `MAX_DELEGATION_DEPTH`
    """
    if parent_session == child_session:
        raise ValueError("不能从会话自身分叉（血缘会成环）")
    depth = parent_depth + 1
    if depth > MAX_DELEGATION_DEPTH:
        raise ValueError(
            f"委派深度已达上限 {MAX_DELEGATION_DEPTH}（本会话深度 {parent_depth}）："
            "再往下派，就没有人能为结果负责了"
        )
    return depth


# ═══════════════════════════════════════════════════════════
# 体积控制阈值（仅对 LLM 请求轨迹/工具结果生效；对话消息不裁剪）
# ═══════════════════════════════════════════════════════════

_LLM_REQUEST_MSG_MAX = 2000   # llm/request 单条消息最大记录长度
_TOOL_RESULT_MAX = 4000       # tool/result 单条结果最大记录长度
_FINAL_OUTPUT_MAX = 4000      # turn/end 最终输出最大记录长度
_NOTICE_MAX = 500             # notice 单条最大长度（系统话术，超了就不是提示而是正文）
# attempt 内联阈值。刻意与 _TOOL_RESULT_MAX 同量级：thinking 模式下单轮 reasoning
# 可达数万字符（本仓实测一次 turn 的 completion 达 30991 token），不设闸就是
# 每轮膨胀几十 KB。外置 blob（*_ref）等实测逼出来再加。
_ATTEMPT_MAX = 8000


def _clip(text: Any, limit: int) -> str:
    """裁剪长内容（保留头尾 + 中间省略标记）。

    `limit`  bound 的是**保留下来的正文**（头 limit/2 + 尾 limit/2），不是返回值长度：
    那句 `...[中间省略 N 字符]...` 是额外加上去的，所以裁过的串会比 limit 长出二十来字符。
    别拿 `len(_clip(s, N)) <= N` 当断言 —— 那条恒不等式不存在。
    """
    if text is None:
        return ""
    s = str(text)
    if len(s) <= limit:
        return s
    half = limit // 2
    return f"{s[:half]}\n...[中间省略 {len(s) - limit} 字符]...\n{s[-half:]}"


def _msg_summary(msg: Any) -> Dict[str, Any]:
    """将消息转为可序列化摘要（支持 dict 与 LLMMessage）"""
    if isinstance(msg, dict):
        entry: Dict[str, Any] = {
            "role": msg.get("role", ""),
            "content": _clip(msg.get("content", ""), _LLM_REQUEST_MSG_MAX),
        }
        tool_calls = msg.get("tool_calls")
        if tool_calls:
            entry["tool_calls"] = [
                {
                    "id": tc.get("id") if isinstance(tc, dict) else getattr(tc, "id", None),
                    "name": (tc.get("function", {}).get("name")
                             if isinstance(tc, dict) and isinstance(tc.get("function"), dict)
                             else getattr(tc, "name", "")),
                    "arguments": _clip((tc.get("function", {}).get("arguments", "")
                                        if isinstance(tc, dict) and isinstance(tc.get("function"), dict)
                                        else json.dumps(getattr(tc, "arguments", {}), ensure_ascii=False)),
                                       1000),
                }
                for tc in tool_calls
            ]
        # 🔥 只记回传思考的长度，不记全文：工具调用轮必须把 reasoning_content
        # 原样回传 DeepSeek（否则 400），它因此是"本轮真实上下文成本"的一部分；
        # 但全文落进事件流会让 jsonl 每轮膨胀数万字符，而复核用量只需要长度。
        rc = msg.get("reasoning_content") or ""
        if rc:
            entry["reasoning_chars"] = len(rc)
        return entry
    rc = getattr(msg, "reasoning_content", "") or ""
    entry = {
        "role": getattr(msg, "role", ""),
        "content": _clip(getattr(msg, "content", ""), _LLM_REQUEST_MSG_MAX),
        "tool_call_id": getattr(msg, "tool_call_id", None),
    }
    if rc:
        entry["reasoning_chars"] = len(rc)
    return entry


# ═══════════════════════════════════════════════════════════
# SessionEventLog — 事件流核心
# ═══════════════════════════════════════════════════════════

class SessionEventLog:
    """会话事件流（append-only）

    职责：
    - 追加式写入事件（每行一条 JSON，中断不丢失）
    - 顺序号自增（seq），保证回放顺序
    - 派生视图：conversation / trajectory / session_meta
    """

    def __init__(self, events_file: Path, session_id: str):
        self._path = events_file
        self._session_id = session_id
        self._seq = 0
        # 🔥 轮次坐标续接：turn = 本会话第几个用户轮，等于文件中 turn/start 的条数。
        # tool/* 事件靠它归轮，而**每轮都会新建一个 SessionEventLog 打开同一文件**
        # （见下方 seq 续接的注释），不续接的话第 2 轮之后的工具全部落在 turn 1。
        self._turn = 0
        # 内层工具轮（agent 的 round_num）。None = 当前不在任何工具轮内
        # （用户消息处理、turn 收尾等），此时 tool/* 事件不带 step。
        self._round: Optional[int] = None
        # 每条落地事件的回调槽（SSE 投影挂这里）；见 set_sink 的说明
        self._sink: Optional[Callable[[Dict[str, Any]], None]] = None
        events_file.parent.mkdir(parents=True, exist_ok=True)
        # 🔥 seq 续接：已有文件从最后一条事件的 seq 继续，
        # 避免跨轮恢复（每轮新建 SessionEventLog 打开同一文件）时 seq 重复。
        try:
            if events_file.exists() and events_file.stat().st_size > 0:
                last_seq = 0
                turns = 0
                with open(events_file, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            record = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        last_seq = record.get("seq", last_seq)
                        if record.get("type") == EventType.TURN_START:
                            turns += 1
                self._seq = last_seq
                self._turn = turns
        except Exception as e:
            logger.warning(f"事件流 seq 恢复失败: {e}")

    @property
    def current_turn(self) -> int:
        """当前用户轮序号（1 起）。"""
        return self._turn

    @property
    def current_round(self) -> Optional[int]:
        """当前内层工具轮序号；None = 不在工具轮内。"""
        return self._round

    def set_round(self, round_num: Optional[int]) -> None:
        """设置当前内层工具轮，供此后 tool/* 事件盖章。

        轮次由 agent 循环告知事件流，而不是让 tool/call 的参数一路穿三层
        （agent_node → tool_runner → registry）带下来：这三层谁都不生产这个数，
        穿过去只是把搬运成本变成第二套真相。真正必须穿的是 call_id —— 它由模型
        铸造，除模型之外没人知道。
        """
        self._round = round_num

    @property
    def path(self) -> Path:
        return self._path

    @property
    def session_id(self) -> str:
        return self._session_id

    def append(self, event_type: str, data: Dict[str, Any]) -> int:
        """追加一条事件，返回事件 seq"""
        self._seq += 1
        record = {
            "seq": self._seq,
            "ts": datetime.now().isoformat(),
            "type": event_type,
            "data": data,
        }
        try:
            with open(self._path, "a", encoding="utf-8") as f:
                f.write(json.dumps(record, ensure_ascii=False) + "\n")
        except Exception as e:
            logger.warning(f"事件流写入失败: {e}")
        if self._sink is not None:
            try:
                self._sink(record)
            except Exception as e:
                # 投影挂在落盘之后：它失败只意味着"这一次实时看不见"，
                # 刷新时照样能从事实源折回来。绝不能让它把写入本身带崩 ——
                # 写崩了才是真的永久丢信息。
                logger.warning(f"事件投影失败（不影响已落盘的事件）: {e}")
        return self._seq

    def set_sink(self, sink: Optional[Callable[[Dict[str, Any]], None]]) -> None:
        """装一个"每条落地的事件都回调一次"的槽位（传 None 摘掉）。

        用途只有一个：SSE 推的是**投影节点**，而投影由这些事件喂出来。
        挂在 `append` 而不是挂在各个 `push_*` 调用点，是因为后者要求每个写事件的人
        都记得"顺便推一份" —— 忘一处就是 P12（刷新后才有）。挂在这里，
        落进事实源的东西**结构上不可能不出流**。
        """
        self._sink = sink

    def get_sink(self) -> Optional[Callable[[Dict[str, Any]], None]]:
        """当前挂着的回调（嵌套运行时用来把上一层还回去）。"""
        return self._sink

    # ── 记录方法 ──

    def record_session_created(
        self,
        parent_session: Optional[str] = None,
        boundary_seq: Optional[int] = None,
        seed_length: int = 0,
        delegation_depth: int = 0,
    ) -> int:
        """记录会话创建事件（血缘头，fork / 委派子运行时携带父会话信息）

        字段清单不在这里写，走 `session_created_header()`（唯一产地）。
        这条写入方今天只有"委派一个全新上下文的子运行"会用到（父会话不需要
        回答"我是谁生的"），但它与 `fork()` 共用一处的意义正是：**加一个字段只有一处会漏**。
        """
        return self.append(EventType.SESSION_CREATED, session_created_header(
            self._session_id, parent_session=parent_session, boundary_seq=boundary_seq,
            seed_length=seed_length, delegation_depth=delegation_depth,
        ))

    def record_goal_change(self, op: str, goal_id: str, **fields: Any) -> int:
        """记录目标变更事件（goal/change）

        op ∈ create / update / pause / resume / complete / block；
        其余字段（title/description/status/progress/rounds_started/note 等）
        作为 goal 状态快照随事件入流——fold_goal 据此派生当前目标。
        """
        data: Dict[str, Any] = {"op": op, "goal_id": goal_id}
        data.update(fields)
        return self.append(EventType.GOAL_CHANGE, data)

    def record_capability_change(self, op: str, capability_id: str) -> int:
        """记录能力正文的装载/卸下（capability/change）。

        op ∈ activate / release；`capabilities.fold_active_capabilities` 据此派生
        "当前开着哪几条"，与 goal 一样是纯函数派生，没有第二份可变状态。
        """
        return self.append(EventType.CAPABILITY_CHANGE, {
            "op": op, "capability_id": capability_id,
        })

    def record_session_title(self, title: str) -> int:
        return self.append(EventType.SESSION_TITLE, {"title": _clip(title, 200)})

    def record_turn_start(self, user_input: str, model: str = "") -> int:
        self._turn += 1
        return self.append(EventType.TURN_START, {
            "turn": self._turn,
            "user_input": _clip(user_input, 500),
            "model": model,
        })

    def record_turn_voided(self, turn: int, reason: str = "") -> Optional[int]:
        """把第 N 轮作废。返回事件 seq；**那一轮还没收尾时返回 None 且什么都不写**。

        为什么宁可不写也不写：区间判据靠 `turn/end` 划终点，没有终点的轮次剔不出区间。
        若在这里"那就剔到文件末尾"，一次撤第 3 轮会把第 4、5 轮的对话一起抹出上下文 ——
        **撤回的代价从来不该是别人失忆。** 少做一次作废是可以补救的（作者再说一遍即可），
        多删几轮是静默丢东西。界面据此禁用按钮，这里只如实返回 None。

        ⚠️ 什么时候才会真的走到 None：**只有还在写的那一条流**。被中断/崩溃留下的轮次
        在 `open_session_event_log` 时就补过 `turn/end` 了（见那里的 `has_live_writer`），
        所以它在这里是有边界的、可以作废 —— 而那正是最该作废的一种轮次：作者半路掐掉
        又退掉了稿子，模型却还记着那句没交付完的需求。

        `reason` 是给人读的一句（目前唯一取值是 "rollback"），不进判据。
        """
        if self.turn_boundary(turn) is None:
            logger.warning(f"⚠️ 第 {turn} 轮尚未收尾，不作废（剔不出它的 seq 区间）")
            return None
        return self.append(EventType.TURN_VOIDED, {
            "turn": int(turn),
            "reason": (reason or "")[:80],
        })

    def voided_turns(self) -> set:
        """被作废的轮号集合。同一轮作废多次只算一个 —— 剔的是轮号，不是事件条数。

        事实源仍然留着那几条 `turn/voided`（点过两次是真发生过两次），
        这里收成集合只是为了 `conversation()` 与投影两侧取的是同一个判据。
        """
        out = set()
        for event in self.iter_events():
            if event.get("type") == EventType.TURN_VOIDED:
                raw = (event.get("data") or {}).get("turn")
                if isinstance(raw, int) and not isinstance(raw, bool):
                    out.add(raw)
        return out

    def turn_spans(self) -> Dict[int, Tuple[int, int]]:
        """轮号 → 它在事件流里占的 seq 区间（左开右闭）。只收**已收尾**的轮次。

        为什么区间是 `(上一轮的 turn/end, 本轮的 turn/end]` 而不是 `turn/start` 起算：
        `user/message` 落在 `turn/start` **之前**（传输层先写用户那句，agent 后开轮次），
        从 `turn/start` 起算会把作者自己那句话留在上下文里 —— 只剩答案被删。
        那比不删更糟：模型会看见一句没人回答过的需求，并以为它还没处理。

        这个翻译住在这一层与 `turn_boundary` 同一个理由：**轮号→seq 只有事件流自己会算。**
        """
        spans: Dict[int, Tuple[int, int]] = {}
        current: Optional[int] = None
        floor = 0
        for event in self.iter_events():
            etype = event.get("type")
            if etype == EventType.TURN_START:
                raw = (event.get("data") or {}).get("turn")
                current = raw if isinstance(raw, int) and not isinstance(raw, bool) else None
                # floor 不动：它一直等于"至此为止最后一条 turn/end 的 seq"，
                # 而那正是本轮的左开界。轮号连不连续、中间有没有断，都不用管。
            elif etype == EventType.TURN_END and current is not None:
                seq = event.get("seq")
                if isinstance(seq, int):
                    # 同一轮若有多条 end（崩溃修复补写过），认最后那条 —— 与 turn_boundary 同口径
                    spans[current] = (floor, seq)
                    floor = seq
        return spans

    def record_turn_end(self, status: str = "completed", final_output: str = "") -> int:
        return self.append(EventType.TURN_END, {
            "status": status,
            "final_output": _clip(final_output, _FINAL_OUTPUT_MAX),
        })

    def record_chat_message(
        self,
        role: str,
        content: str,
        *,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> int:
        """记录对话消息（user/assistant，跨轮上下文事实源）

        content 不裁剪 —— 对话消息是会话历史的一部分，必须完整可回放。

        形参刻意收窄成"只有 metadata"，不再 `**extra` 透传。这不是洁癖：
        `logs` 与 `reasoning_steps` 两个副块当初就是从那个 `**extra` 一路畅通
        写进事件的，于是同一份过程在 `assistant/message` 里又存了一份劣化副本，
        而事件流本身早就有了 `tool/*`、`notice`、`assistant/attempt`。
        过程 belongs 在事件流里，一条消息的"附件"不该由调用方想塞什么塞什么 ——
        签名收窄之后，第二份副本没有入口。要加新字段，先想清楚它是不是事件。
        """
        etype = EventType.ASSISTANT_MESSAGE if role == "assistant" else EventType.USER_MESSAGE
        data: Dict[str, Any] = {"content": content}
        if metadata:
            data["metadata"] = metadata
        return self.append(etype, data)

    def record_llm_request(
        self,
        messages: List[Any],
        tools: Optional[List[Dict[str, Any]]] = None,
        model: str = "",
    ) -> int:
        """记录模型请求（模型可见即已记录）"""
        return self.append(EventType.LLM_REQUEST, {
            "model": model,
            "messages": [_msg_summary(m) for m in messages],
            "tools_available": [
                (t.get("function", {}).get("name") if isinstance(t, dict) else "")
                for t in (tools or [])
            ],
        })

    def record_llm_response(self, response: Any) -> int:
        """记录模型响应（content / tool_calls / token 用量）"""
        tool_calls = getattr(response, "tool_calls", None)
        data: Dict[str, Any] = {
            "content": _clip(getattr(response, "content", ""), _LLM_REQUEST_MSG_MAX),
            "finish_reason": getattr(response, "finish_reason", None),
            "usage": {
                "prompt_tokens": getattr(response, "prompt_tokens", None),
                "completion_tokens": getattr(response, "completion_tokens", None),
                "cache_hit_tokens": getattr(response, "cache_hit_tokens", None),
                "cache_miss_tokens": getattr(response, "cache_miss_tokens", None),
            },
        }
        if tool_calls:
            data["tool_calls"] = [
                {
                    "name": tc.name,
                    "arguments": _clip(json.dumps(tc.arguments, ensure_ascii=False), 1000),
                }
                for tc in tool_calls
            ]
        # 🔥 思考长度（不存全文）：thinking 模式下 reasoning_content 与正文共享
        # completion 预算，"为什么这轮没输出正文"只能靠这个字段复核。
        # 有了它 + usage.completion_tokens，就能算出思考实际吃掉多少预算。
        reasoning = getattr(response, "reasoning_content", "") or ""
        if reasoning:
            data["reasoning_chars"] = len(reasoning)
        return self.append(EventType.LLM_RESPONSE, data)

    def record_attempt(
        self,
        text: str = "",
        reasoning: str = "",
        turn: Optional[int] = None,
        step: Optional[int] = None,
    ) -> int:
        """记录这一轮模型**说了什么、想了什么**（过程正文的事实源）。

        替代 `assistant/message.reasoning_steps` 副块里的 thought/reply 两份散文。
        之所以值得单独成事件而不留在副块：副块与 tool/* 事件描述的是同一轮，
        两边各写一次就必然对不上（§2.1）；而它又不是"交付给作者的答案"，
        不能并进 assistant/message —— 那条是跨轮上下文的来源，混进去等于
        把每轮的过渡碎语都喂回模型。

        全文内联，超阈值裁并申报（`*_truncated` + `total_*_chars`）。
        外置 blob（`*_ref`）等实测体积逼出来再加，不预先建第二套引用。
        """
        body = str(text or "")
        think = str(reasoning or "")
        clip_body = _clip(body, _ATTEMPT_MAX)
        clip_think = _clip(think, _ATTEMPT_MAX)
        return self.append(EventType.ASSISTANT_ATTEMPT, {
            "turn": self._turn if turn is None else turn,
            "step": self._round if step is None else step,
            "text": clip_body,
            "text_truncated": len(body) > _ATTEMPT_MAX,
            "total_text_chars": len(body),
            "reasoning": clip_think,
            "reasoning_truncated": len(think) > _ATTEMPT_MAX,
            "total_reasoning_chars": len(think),
        })

    def record_nonchapter_write(
        self,
        *,
        path: str,
        tool: str,
        operation: str = "",
        baseline: str = "",
        turn: Optional[int] = None,
        step: Optional[int] = None,
    ) -> int:
        """AI 改了一个**非章节的记账文件**（设定 / 大纲 / 账本 / 追踪…）。

        存的是原始事实（相对路径 + 哪个工具 + 哪种操作），**不存分类**：
        "这是人设还是索引"是派生量，算它的那一处（`services/analytics/decisions.py`）
        才是唯一判据；把标签写进事件里，日后改目录口径就得回头改历史。

        `baseline` 是**可复原的落点**：改前那一份在 `world_bible/.history/` 里的文件名。
        它是坐标不是内容 —— 差异是两份快照的派生值，谁要展示谁现算（与章节侧同一条规矩）。
        空串把两种情况并成一格，而且**这一格对写侧**不需要区分它们：「这个文件不是作者资产（没有
        基线这回事）」与「这是新建，没有改前可言」对读者都只意味着"没有改前可看"。
        **但空串永远不会意味着"基线没存下"** —— 那种覆盖在落盘前就被中止了，根本不会有事件。

        ⚠️ 消费方注意（v5.4 只读终验实测）：**盘上的历史不会跟着新版本一起重写**。
        刀 1 之前落的那些事件整个没有 `baseline` 这个键（真实作品里 8/8 条资产写入都如此），
        它与"键在而值为空串"是两件不同的事：后者是写侧明说的"没有改前"，前者是"系统说不出
        改前是哪一版"。把两者并成一格，改动卡就会在一份早就存在的大纲上写一句「本轮新建」。
        分档的判据住在 `services/world_bible/changes.py::_coordinate_of`，这里只登记这个事实。

        没有"是否被采纳"这种字段：这一类写入今天根本不进闸门，改就是改了。
        """
        return self.append(EventType.NONCHAPTER_WRITE, {
            "path": path,
            "tool": tool,
            "operation": operation,
            "baseline": baseline,
            "turn": self._turn if turn is None else turn,
            "step": self._round if step is None else step,
        })

    def record_notice(
        self,
        kind: str,
        text: str,
        turn: Optional[int] = None,
        step: Optional[int] = None,
    ) -> int:
        """记录一条系统提示（notice）—— 说给作者听、不由模型叙述的话。

        kind 是**这件事是什么**，不是**它听起来多严重**：
        budget（成本熔断）/ overflow（上下文溢出压缩）/ handoff（上下文交接重置）/
        limit（撞到轮次或输出预算上限并因此停下）/ quality（审查与审计发现）/
        style（文风基线漂移）/ failure（这轮炸了）/ info（其余状态播报）。
        语气从主题派生很容易，反过来不行 —— 存 `warn` 就永远不知道它 warn 的是什么，
        前端也就没法给"成本熔断"配已花费金额、给"撞到上限"配「继续」按钮。

        以前这类话走 `push_content(不带 round)`，于是它们被前端按 round 排序顶到
        整条链最前（P3），并且和模型正文共用一个通道 —— 作者分不清哪句是 Agent 说的、
        哪句是系统说的。错误尤其致命：`❌ 处理失败` 以前长得像正文（P8）。

        turn / step 与 tool/* 同源（事件流自持坐标），所以一条 notice 天然知道它发生在
        哪一轮，前端不需要靠"有没有 round"猜。

        超阈值的处理与 `record_attempt` **刻意不同**：那边是"裁了就在事件里申报"
        （`text_truncated` 一路到 UI 画成"（已截断）"），这边是"裁了就当场喊"。
        理由：notice 是我们自己写的固定话术，`_NOTICE_MAX = 500` 超了说明这条
        已经不再是提示而是正文 —— 那是要改文案的人当场知道，不是让作者在一格
        UI 上看见"这句话本来就这么短"。而为一个今天零发生的场景先铺一条
        `truncated` 上线通道，就是本轮清理正在删的那类东西（零读者的字段）。
        """
        notice_text = str(text or "")
        if len(notice_text) > _NOTICE_MAX:
            logger.warning(
                f"⚠️ notice 超过 {_NOTICE_MAX} 字符被裁断（kind={kind}）："
                f"系统提示不该承载正文，请改走投影节点或工具结果。原文 {len(notice_text)} 字符"
            )
        return self.append(EventType.NOTICE, {
            "kind": kind,
            "text": _clip(notice_text, _NOTICE_MAX),
            "turn": self._turn if turn is None else turn,
            "step": self._round if step is None else step,
        })

    def record_tool_call(
        self,
        tool_name: str,
        arguments: Dict[str, Any],
        call_id: str,
        turn: Optional[int] = None,
        step: Optional[int] = None,
    ) -> int:
        """记录一次工具**派发**（不是完成）。

        ⚠️ 调用时点很关键：必须在工具真正跑起来**之前**。这样
        `tool/call` 就是"派发时刻"的记录，于是
        - running = 有 call 无配对 result
        - lost（派发后卡死/被取消）= 同上且 turn 已收尾
        两个状态都能从事件流派生，不需要另设 tool/start 事件。
        反过来，若在结果出来之后才记，卡死的工具就零痕迹，而一次调用还会
        在日志里留下两条事件 —— 那正是本次重构要消灭的"过程被记录两次"。
        理由见 docs/transcript-projection.md §6.3。

        arguments 原样落盘（不再做"仅标量"过滤）：嵌套结构正是 UI 要展示的，
        而过滤会让 write_file 的 content、glob 的 pattern 在日志里凭空消失。

        turn / step 缺省取事件流自己的当前坐标（`record_turn_start` / `set_round`
        维护）：这两个数调用方也是"转述者"，不传比传了更不容易错。
        """
        return self.append(EventType.TOOL_CALL, {
            "name": tool_name,
            "call_id": call_id,
            "turn": self._turn if turn is None else turn,
            "step": self._round if step is None else step,
            "arguments": arguments,
        })

    def record_tool_result(
        self,
        tool_name: str,
        success: bool,
        result: str = "",
        duration_ms: float = 0,
        error: str = "",
        *,
        call_id: str,
        turn: Optional[int] = None,
        step: Optional[int] = None,
        error_code: Optional[str] = None,
        synthesized: bool = False,
    ) -> int:
        """记录一次工具的结果。

        任何一条 tool/call 都必须配一条 tool/result —— 包括"工具不存在 / 参数校验
        失败 / 重复调用拦截 / 被 pre-execute 策略拒绝 / 抛异常"这些**没有真的跑起来**
        的路径。它们同样是作者该看见的结果（"这次调用被拒了，原因是参数无效"），
        而旧实现里这些路径整条不产生事件，于是"这一轮到底调了几次工具"这个问题
        从事实源里就答不出来。

        truncated / total_chars 是**强制申报**：UI 不得把局部画成全部，
        所以裁剪发生时必须留痕裁了多少。

        synthesized=True 表示这条 result 是崩溃修复补写的，工具真实结果**未知**
        （既可能成功了没来得及记，也可能根本没执行完）。投影据此把节点画成 lost
        而非 failed —— 让 UI 去认 error 文案等于把结论重新变成散文解析。

        这里**没有**委派指针：一次调用派生了哪条子会话，写在 `subagent/spawn` 里
        （派发时刻就有），不写在结果里（那要等到子跑完）。见 `record_subagent_spawn`。
        """
        text = str(result or "")
        clipped = _clip(text, _TOOL_RESULT_MAX)
        data: Dict[str, Any] = {
            "name": tool_name,
            "call_id": call_id,
            "turn": self._turn if turn is None else turn,
            "step": self._round if step is None else step,
            "success": success,
            "result": clipped,
            "truncated": len(text) > _TOOL_RESULT_MAX,
            "total_chars": len(text),
            "duration_ms": round(duration_ms, 2),
            "error": _clip(error, 1000) if error else None,
            "error_code": error_code,
            "synthesized": synthesized,
            # 这里曾有 "meta"：编辑类工具把 unified diff 塞进来（对齐 harness meta.diffs），
            # 全仓零读者。写操作的可解释性走版本快照 + read_chapter_version_diff，
            # 事件流只记"调了哪个工具、结果如何"这一份事实。
        }
        return self.append(EventType.TOOL_RESULT, data)

    def record_subagent_spawn(
        self,
        child_session_id: str,
        delegation_depth: int,
        call_id: Optional[str] = None,
        turn: Optional[int] = None,
        step: Optional[int] = None,
    ) -> int:
        """记录"这一次工具调用派生了哪条子会话" —— 在**派发时刻**，不是子跑完时。

        为什么是独立一条事件，而不是塞进 `tool/result`：那条结果要等子把一整章写完
        才落盘，而父侧那一格最需要指针的恰恰是那段还在转圈的时间（作者要能点开看
        子的实时进度）。载体一换，指针的到达时间就从"子结束时"变成"派发时"。

        为什么这里**没有**子的结局（state）：子怎么收尾由子自己的 `turn/end` 说话，
        父侧那一格的成败由 `tool/result` 说话。这里再记一份就是第三处真相，
        而它必然与另外两处不同步（父侧那份在子继续跑时先变成假话）。

        `call_id` 是这条指针的**归属凭据**：缺它，事件落进了流却找不到属于哪一格
        （投影因此报 `unattached_delegation`，而不是静默丢掉）。它必须由发起调用的
        那一层（`tools.registry.current_call_id`）带下来，不能在这一层猜。
        """
        return self.append(EventType.SUBAGENT_SPAWN, {
            "call_id": call_id,
            "turn": self._turn if turn is None else turn,
            "step": self._round if step is None else step,
            "child_session_id": child_session_id,
            "delegation_depth": delegation_depth,
        })

    # ── 分叉 / 修复 / 血缘（对齐 harness SessionStore.fork + interruptedTurnClosers） ──

    def fork(self, new_session_id: str, boundary_seq: Optional[int] = None) -> "SessionEventLog":
        """从本会话分叉出新会话（对齐 harness SessionStore.fork）

        - 复制本会话到 boundary_seq（含）为止的事件作为种子（父历史）
        - 目标文件 = session/created（血缘头）→ 父事件 → session/end-seed（种子结束标记）
        - 血缘信息供恢复/回放区分「父历史」与「子工作」（seed_info()）

        Args:
            new_session_id: 新会话 ID（必须未存在）
            boundary_seq:   分叉边界（复制到该 seq；None = 全部，落盘时解析成末条 seq）

        Returns:
            新会话的 SessionEventLog

        Raises:
            ValueError: 目标已存在 / 分叉给自己 / 超出委派深度上限

        ⚠️ 父自己的血缘头**不复制**：一个文件里只能有一条 `session/created`，
        否则 `seed_info()`（读首事件）看到的会是祖父的谱系，而"这段历史是父的已完成轮次"
        这个判据也就断了。继承的是**深度**（`delegation_depth + 1`），不是那张头。
        """
        depth = child_delegation_depth(
            self.delegation_depth, self._session_id, new_session_id)

        target_path = self._path.parent / f"{new_session_id}.jsonl"
        if target_path.exists():
            raise ValueError(f"目标会话已存在: {new_session_id}")

        seed_events = [
            e for e in self.iter_events() if e.get("type") != EventType.SESSION_CREATED
        ]
        if boundary_seq is not None:
            seed_events = [e for e in seed_events if e.get("seq", 0) <= boundary_seq]
        else:
            # "全部分叉"也要落成**具体** seq：把 None 原样写上盘，"带没带种子"
            # 就没法从血缘头读出来了 —— 而 `read_lineage()` 区分分叉与委派、
            # 会话清单据此收掉子运行，判的就是这一格。
            boundary_seq = max((e.get("seq", 0) for e in seed_events), default=0)

        with open(target_path, "w", encoding="utf-8") as f:
            # 血缘种子头（seq=0，不参与正常事件序列）
            f.write(json.dumps({
                "seq": 0,
                "ts": datetime.now().isoformat(),
                "type": EventType.SESSION_CREATED,
                "data": session_created_header(
                    new_session_id, parent_session=self._session_id,
                    boundary_seq=boundary_seq, seed_length=len(seed_events),
                    delegation_depth=depth,
                ),
            }, ensure_ascii=False) + "\n")
            # 复制父事件（原样保留 seq 与内容）
            for e in seed_events:
                f.write(json.dumps(e, ensure_ascii=False) + "\n")
            # 种子结束标记（seq 续接父事件末尾）
            f.write(json.dumps({
                "seq": (seed_events[-1].get("seq", 0) + 1) if seed_events else 1,
                "ts": datetime.now().isoformat(),
                "type": EventType.SESSION_END_SEED,
                "data": {"seed_length": len(seed_events)},
            }, ensure_ascii=False) + "\n")

        return SessionEventLog(target_path, new_session_id)

    @property
    def delegation_depth(self) -> int:
        """本会话在委派/分叉链上的深度：用户直接发起的会话是 0。

        旧文件没有这个字段（血缘头曾只有三格），读不到就是 0 —— 这不是兜底，
        是它本来的语义：那批会话都是用户直接发起的。
        """
        try:
            return int(self.seed_info().get("delegation_depth") or 0)
        except (TypeError, ValueError):
            return 0

    def seed_info(self) -> Dict[str, Any]:
        """血缘信息（fork/委派 元数据，派生自首事件 session/created）

        键清单见 `read_lineage()`（它由 `session_created_header()` 派生）——
        这里不再抄一遍，抄了就有了第二处会说"有哪几个字段"的地方。
        """
        try:
            first = next(self.iter_events(), None)
        except Exception:
            first = None
        return read_lineage(self._session_id, first)

    def turn_boundary(self, turn: int) -> Optional[int]:
        """第 N 轮**收尾时**的 seq —— 「从这里继续」要的边界由轮号翻译出来。

        为什么翻译住在这一层：分叉边界是事件流的属性（这一轮的 `turn/end` 在哪一条），
        而轮号才是作者看得见的东西。让调用方直接传 seq，等于要求前端知道事件流的内部编号，
        它只能靠猜 —— 猜错就是少复制一轮或多复制半轮，而这件事不会有任何一处报错。
        作者点的是"这句话之后"，所以接口按轮说话。

        Returns:
            那一轮 `turn/end` 的 seq；**那一轮还没收尾、或这一轮不存在** → None。
            （崩溃修复会给未闭合的轮补 `turn/end`，所以被砍断的那轮在这里是有边界的。）
        """
        current: Optional[int] = None
        boundary: Optional[int] = None
        for event in self.iter_events():
            etype = event.get("type")
            if etype == EventType.TURN_START:
                current = (event.get("data") or {}).get("turn")
            elif etype == EventType.TURN_END and current == turn:
                boundary = event.get("seq")
        return boundary

    def repair_interrupted_events(self) -> List[int]:
        """崩溃修复：为未闭合的 turn/step/工具调用合成 closers

        对齐 harness interruptedTurnClosers：
        - 只追加合成事件，不改写既有记录（append-only 原则）
        - 幂等：修复后尾部闭合（末事件 turn/end），再次调用无操作
        - 恢复码：TOOL_OUTCOME_UNKNOWN（进程中断，工具结果未知）

        ⚠️ 未配对的工具调用现在**可能有多条**：`tool/call` 记在派发时刻，
        而同轮多工具是 asyncio.gather 并发的，于是"三条 call 只回来两条"是正常形态。
        旧实现只记最后一个（`pending_tool: Optional[str]`），另两条会永远停在
        "执行中"。这里必须为**每一条**未配对调用合成 closer，
        并用 `synthesized=True` 与真实结果区分 —— 投影据此画 lost，
        而不是让 UI 去认 error 文案。

        Returns:
            追加的 closer seq 列表（空 = 无需要修复）
        """
        events = list(self.iter_events())
        if not events:
            return []
        if events[-1].get("type") == EventType.TURN_END:
            return []

        # 状态机：追踪 open turn / 未配对 tool call
        open_turn = False
        pending: List[Dict[str, Any]] = []  # 未配对 call（保持入流顺序）
        by_call_id: Dict[str, Dict[str, Any]] = {}
        for e in events:
            t = e.get("type")
            d = e.get("data", {}) or {}
            if t == EventType.TURN_START:
                open_turn = True
            elif t == EventType.TURN_END:
                open_turn = False
            elif t == EventType.TOOL_CALL:
                entry = {
                    "name": d.get("name"),
                    "call_id": d.get("call_id"),
                    "turn": d.get("turn"),
                    "step": d.get("step"),
                }
                pending.append(entry)
                if entry["call_id"]:
                    by_call_id[entry["call_id"]] = entry
            elif t == EventType.TOOL_RESULT:
                # 配对**只认 call_id**。以前这里有一条"没有 call_id 就按名字配最早
                # 那条"的旁路，那是为改造前的旧会话留的 —— 而旧会话已全部删除，
                # 生产路径上 `registry.execute` 又保证每条 call 必有 call_id
                # （缺省自己造一个）。留着这条旁路的代价不是"多几行"，是它可以把
                # **错的那条**call 判成已配对，于是这一格永远不再被修好。
                victim = by_call_id.get(d.get("call_id"))
                if victim is None:
                    continue
                by_call_id.pop(d["call_id"])
                pending.remove(victim)

        added: List[int] = []
        for p in pending:
            added.append(self.record_tool_result(
                tool_name=p["name"],
                success=False,
                error="TOOL_OUTCOME_UNKNOWN（进程中断，工具结果未知）",
                call_id=p["call_id"],
                turn=p["turn"],
                step=p["step"],
                synthesized=True,
            ))
        if open_turn:
            added.append(self.record_turn_end(
                status="interrupted",
                final_output="（进程中断，本轮未正常完成）",
            ))
        return added

    # ── 读取 ──

    def iter_events(self) -> Iterator[Dict[str, Any]]:
        """顺序读取全部事件"""
        if not self._path.exists():
            return
        with open(self._path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    yield json.loads(line)
                except json.JSONDecodeError:
                    continue

    def read_all(self) -> List[Dict[str, Any]]:
        return list(self.iter_events())

    def tail_events(self, max_bytes: int = 2_000_000) -> List[Dict[str, Any]]:
        """从文件**尾部**读不超过 max_bytes 的完整事件，按升序返回。

        给"本轮做过什么"这类只看尾部的读侧用。为什么不复用 `iter_events()` 全量扫：
        会话事件流是 append-only 的单个文件，实测最大一条有 **12 MB**，而"这一轮读没读过
        写作规则"要在**每一次** `write_file`/`edit_file` 上问一遍（实测 87 轮里 edit_file
        就跑了 89 次）—— 全量扫的代价随会话长度单调涨，最后会成为写入路径上的主要开销。

        窗口里找不到行首（第一段被切断）就丢掉那一段；找不到轮次边界时**调用方自己退成
        "不知道"**（见 `services/craft/loading.py::turn_started`），不拿整段会话的读取史
        冒充本轮 —— 宁可少提醒一次，也不说一件没发生过的事。
        """
        try:
            size = self._path.stat().st_size
        except OSError:
            return []
        if not size:
            return []
        start = max(0, size - max_bytes)
        try:
            with open(self._path, "rb") as f:
                f.seek(start)
                raw = f.read()
        except OSError as e:
            logger.warning(f"事件流尾部读取失败: {e}")
            return []
        if start:
            nl = raw.find(b"\n")
            raw = raw[nl + 1:] if nl != -1 else b""
        out: List[Dict[str, Any]] = []
        for line in raw.split(b"\n"):
            line = line.strip()
            if not line:
                continue
            try:
                out.append(json.loads(line.decode("utf-8")))
            except (json.JSONDecodeError, UnicodeDecodeError):
                continue
        return out

    # ── 派生视图 ──
    # 这里曾有 `events_of_type` / `conversation_history` / `token_stats` / `tool_calls`
    # 四个视图，读者分别是零个与"只有自己的测试"：
    # - `conversation_history` 那份 role/content 收窄，`runtime` 已经从下面这两个视图
    #   现做（两份实现 = 两份可能不一致的收窄规则）；收窄规则现已收进 `_chat_events`，
    #   runtime 那边那份私有过滤随之删掉；
    # - token 记账的唯一上线形态是投影里的 `turn.metadata`（每轮一份、与答案同格），
    #   会话级累加那份没有任何地方展示；
    # - 工具调用的配对与展示全在 `transcript.fold_*` 那一份投影里。
    # 留着它们的代价不是几行代码，是"第五个读事件流的地方"看着像合法的。

    def conversation(self) -> List[Dict[str, Any]]:
        """派生完整对话历史（含 timestamp 与全部结构化字段）—— **展示侧的那一份**。

        对齐旧 chat history 文件的 messages 结构，供前端展示。

        ⚠️ 它**不剔除**被作废的轮次，这是有意的：被撤回的那一轮对作者仍然是发生过的
        事实（他要能想起自己退掉了什么）。要剔的是模型的上下文，走
        `context_messages()` —— "谁该看见"是**读者**的属性，不是事实的属性。
        """
        return [msg for msg, _seq in self._chat_events()]

    def last_user_message(self) -> Optional[Dict[str, Any]]:
        """最近那一条作者消息（含 metadata），没有则 None。

        存在的理由只有一个读者：§E5 的落地授权凭据**必须**读"本轮作者那句话带的
        metadata"，而事件流由传输层写、模型没有任何写事件流的工具 —— 所以这份记录
        它造不出来。授权记录住进 `user/message` 而不是新开一种事件或另一张表（R1：
        不造第二份事实），这个读入口就是那条路的必经之门。

        取"最后一条"而不是"当前轮那一条"：`user/message` 落在 `turn/start` **之前**
        （见 `turn_spans` 的说明），正在跑的这一轮还没有 `(lo, hi]` 区间可查，
        按区间取反而会把作者这句话留在界外。会话级串行锁（N20）保证同一会话
        一次只有一轮在写，所以"最后一条"在这一个读者眼里就是"本轮那一条"。
        """
        for msg, _seq in reversed(self._chat_events()):
            if msg.get("role") == "user":
                return msg
        return None

    def context_messages(self) -> List[Dict[str, Any]]:
        """跨轮上下文：`conversation()` 减去被作废的那些轮次。

        为什么单独开一个名字而不是给 `conversation()` 加一个 `exclude_voided=False`
        形参：布尔形参会让"忘了传"变成一个**静默**的错，而这个名字本身就在提示读者
        "这是喂模型的，不是画给人看的"。本仓库对这一类的判据是同一条 ——
        见 `push_content` 不收 round 形参、`update_story_state` 直接删掉。

        这里同时收口了原本散在 `runtime` 里的一份私有过滤（只留 user/assistant、
        丢空正文）：那是第二份"什么算一条对话"的规则，与 `conversation()` 取的
        是同一件事，必然会长出差异。规则只留 `_chat_events` 这一处。

        Returns:
            与 `conversation()` 同结构的消息列表，按 seq 序，缺了作废轮次的那些。
        """
        voided = self.voided_turns()
        spans = [s for t, s in self.turn_spans().items() if t in voided] if voided else []
        # 没有 spans 就是什么都不剔，两种原因共用同一条路径（不写成分支 return，
        # 否则"要不要修剪正文"这件事就会在两处各长一遍）：
        #   · 这一会话从没作废过任何轮次；
        #   · 作废事件指向的都是没收尾的轮次 —— `record_turn_voided` 已经把住写入侧，
        #     走到这里只剩手改过的事件流那种脏数据。取向与写入侧一致：
        #     少剔可以补救，多剔是静默丢掉别人那一轮的对话。
        return [
            # 正文掐头去尾再交给模型：这是上下文侧的既有口径（runtime 一直这么做）。
            # 展示侧那份 `conversation()` 原样返回 —— 作者看到的该是他打出来的字，
            # 两边共用的只有"什么算一条对话"，不共用"要不要修剪"。
            {**msg, "content": str(msg.get("content") or "").strip()}
            for msg, seq in self._chat_events()
            if not any(lo < seq <= hi for lo, hi in spans)
        ]

    def _chat_events(self) -> List[Tuple[Dict[str, Any], int]]:
        """(消息, seq) 序列 —— "什么算一条对话"的唯一判据处。

        带上 seq 是因为轮次归属只有事件流的位置能表达（消息事件自己不带轮号，
        见 `turn_spans`），而展示侧不需要那个数，所以在 `conversation()` 里剥掉。
        空正文要剔掉：模型若保留一个没有内容的轮次占位，它无从知道那是空的。
        seq 缺失（脏数据）按 0 处理 ⇒ 落不进任何区间 ⇒ 一律保留，同"少剔"取向。
        """
        out: List[Tuple[Dict[str, Any], int]] = []
        for e in self.iter_events():
            etype = e.get("type")
            if etype not in (EventType.USER_MESSAGE, EventType.ASSISTANT_MESSAGE):
                continue
            msg = dict(e["data"])
            msg.setdefault("role", "assistant" if etype == EventType.ASSISTANT_MESSAGE else "user")
            msg.setdefault("timestamp", e.get("ts", ""))
            if not str(msg.get("content") or "").strip():
                continue
            seq = e.get("seq")
            out.append((msg, seq if isinstance(seq, int) else 0))
        return out

    def session_meta(self) -> Dict[str, Any]:
        """派生会话元数据（title / created_at / updated_at / message_count + 血缘）

        对齐旧 chat history 文件的会话级字段：
        - title：最后一条 session/title 事件
        - created_at / updated_at：首条 / 末条事件时间
        - message_count：对话消息数

        血缘（`parent_session` / `delegation_depth` / `forked` / `delegated` …）整份并进来了：
        会话清单要据此决定"这条要不要给用户看"，而它手上有 `events[0]`。当初清单端
        自己去调 `seed_info()` 会多得一次文件读，各写一遍字段覆盖则会漏字段 ——
        所以清单只从 meta 里取值，读字段的活儿留在这里。
        """
        meta: Dict[str, Any] = {
            "session_id": self._session_id,
            "title": "",
            "created_at": "",
            "updated_at": "",
            "message_count": 0,
        }
        events = list(self.iter_events())
        if not events:
            return meta
        meta["created_at"] = events[0].get("ts", "")
        meta["updated_at"] = events[-1].get("ts", "")
        meta["message_count"] = sum(
            1 for e in events
            if e.get("type") in (EventType.USER_MESSAGE, EventType.ASSISTANT_MESSAGE)
        )
        for e in events:
            if e.get("type") == EventType.SESSION_TITLE:
                meta["title"] = e["data"].get("title", "")
        lineage = read_lineage(self._session_id, events[0])
        lineage.pop("session_id")
        meta.update(lineage)
        return meta

    def trajectory(self) -> Dict[str, Any]:
        """派生 Agent 轨迹（对齐旧 TrajectoryRecorder 落盘结构）

        从事件流重建，供 analyze_trajectory 等调试分析直接消费——
        不再维护独立的轨迹文件。

        ⚠️ 工具步骤这一半**不在这里配对**，直接取 `transcript.fold_session()` 的投影。
        这里曾自己写过一份"认领最近一条在前的 call"，而 `tool/call` 现在记在**派发时刻**、
        同轮多工具又是 `asyncio.gather` 并发 —— 那份私有配对必然错配（P4），而它错的字段
        没有读者，于是永远不会有报修。同一个事实只允许一份配对。

        LLM 请求/响应那一半投影不消费（`llm/request` 是分析用事件），配对只能留在这里：
        一条 response 认领它**之前最近一条尚未被认领的** request。原先写的是"最早那条"
        （`next(r for s, r in sorted(...) if s < seq)`），于是第 2、3 次调用配的是第 1 次的
        消息链 —— 那个句式在 §2.4 里被记为全仓已知陷阱。
        """
        events = list(self.iter_events())
        meta = self.session_meta()

        # task / model / success / final_result：从轮次与 LLM 事件推导
        task = ""
        model = ""
        success = None
        final_result = ""
        for e in events:
            etype = e.get("type")
            if etype == EventType.TURN_START:
                task = task or e["data"].get("user_input", "")
                model = model or e["data"].get("model", "")
            elif etype == EventType.TURN_END:
                final_result = e["data"].get("final_output", "")
                status = e["data"].get("status", "")
                if status == "completed":
                    success = True
                elif status == "failed":
                    success = False

        # llm_interactions：llm/request + llm/response 配对（顺序认领，见上面 docstring）
        llm_interactions: List[Dict[str, Any]] = []
        pending_req: Dict[str, Any] = {}
        for e in events:
            etype = e.get("type")
            if etype == EventType.LLM_REQUEST:
                pending_req = e["data"]
                continue
            if etype != EventType.LLM_RESPONSE:
                continue
            req, pending_req = pending_req, {}
            d = e["data"]
            llm_interactions.append({
                "round": None,
                "timestamp": e.get("ts", ""),
                "input_messages": req.get("messages", []),
                "tools_available": req.get("tools_available", []),
                "response": {
                    "content": d.get("content", ""),
                    "finish_reason": d.get("finish_reason"),
                    "usage": d.get("usage", {}),
                    "tool_calls": d.get("tool_calls"),
                },
            })

        # agent_steps：直接取投影的 done 车道（配对规则只有一份，见上面 docstring）
        from app.langgraph_agent.transcript import ToolNode, fold_session

        agent_steps: List[Dict[str, Any]] = []
        for tp in fold_session(self).turns:
            for node in tp.nodes:
                if not isinstance(node, ToolNode):
                    continue
                agent_steps.append({
                    "step_number": len(agent_steps) + 1,
                    "round": node.step,
                    "timestamp": node.started_ts,
                    "state": "calling_tool",
                    "tool_calls": [{"name": node.name, "arguments": node.args}],
                    "tool_results": [{
                        "name": node.name,
                        # running / lost 的成败是**未知**，不是 False：把卡死的调用记成
                        # "失败"等于替作者下结论（与投影画 lost 不画 failed 同一个理由）。
                        "success": {"ok": True, "error": False}.get(node.state),
                        "result": node.result or "",
                        "duration_ms": node.duration_ms,
                        "error": node.error,
                    }],
                    "error": node.error,
                })

        return {
            "session_id": self._session_id,
            "task": task,
            "model": model,
            "start_time": meta.get("created_at", ""),
            "end_time": meta.get("updated_at", ""),
            "success": success,
            "final_result": final_result,
            # 数的是**派发**的调用（含没回来的）：旧实现按 result 事件数，
            # 于是"崩在第 3 个工具上"的那一次看起来只调了 2 个。
            "tool_call_count": len(agent_steps),
            "llm_interactions": llm_interactions,
            "agent_steps": agent_steps,
        }


# ═══════════════════════════════════════════════════════════
# contextvar 注册（任务隔离，多会话并发安全）
# ═══════════════════════════════════════════════════════════

_current_event_log: "contextvars.ContextVar[Optional[SessionEventLog]]" = contextvars.ContextVar(
    "session_event_log", default=None
)


def set_current_event_log(event_log: Optional[SessionEventLog]) -> None:
    """注册当前会话的事件流（agent 生命周期内有效，任务隔离）"""
    _current_event_log.set(event_log)


def get_current_event_log() -> Optional[SessionEventLog]:
    """获取当前会话的事件流"""
    return _current_event_log.get()


def note_nonchapter_write(
    project_path: Path, target: Path, tool: str, operation: str = "",
    baseline: str = "",
) -> Optional[int]:
    """记一笔「AI 改了非章节的记账文件」。不在任何轮次之内（没有当前事件流）就什么都不做。

    埋点有三条不许越过的线，收在这里而不是让每个调用方自己记得：
    · **不许把主链弄炸** —— 写失败只 debug。一次埋点失败的代价不该是一章稿子没写进去；
    · **不许伪造归属** —— 只写当前运行的那一条流。绝不为了"总得有个 session_id"
      去新开一条会话流，也不在端点里现读轮次（`current_attribution()` 的明令同理）；
    · **不许存派生标签** —— 落的是相对路径这个原始事实，"这是人设还是索引"由统计侧现算。
      `baseline` 不是标签而是坐标（改前那一份落在哪个文件里），所以它可以进事件。
    """
    try:
        log = get_current_event_log()
        if log is None:
            return None
        root = Path(project_path).resolve()
        relative = Path(target).resolve().relative_to(root).as_posix()
        return log.record_nonchapter_write(
            path=relative, tool=tool, operation=operation, baseline=baseline
        )
    except Exception as e:
        logger.debug(f"非章节写入埋点失败（不影响这次写入）: {e}")
        return None


#: 委派指针：一次工具调用如果派生了一个子会话，父侧那一格就带上指向它的坐标。
#: 只有指针，没有子的 counts / 账 / 结局 —— 那些事实已经活在子自己的投影里，
#: 抄一份到父侧就是第二个事实源（而且子继续跑的时候父侧那份会先变成假话）。
DELEGATION_POINTER_FIELDS = ("child_session_id", "delegation_depth")


def delegation_pointer(data: Any) -> Optional[Dict[str, Any]]:
    """从 `subagent/spawn` 事件的 data 里取出委派指针；不成形就返回 None。

    判据只看 `child_session_id` 这一个硬前提：缺它就不算一次委派。
    不去猜"这个工具是不是子运行类工具"——那份清单会长成第二份真相。
    """
    if not isinstance(data, dict):
        return None
    child = data.get("child_session_id")
    if not isinstance(child, str) or not child.strip():
        return None
    out: Dict[str, Any] = {"child_session_id": child.strip()}
    if data.get("delegation_depth") is not None:
        out["delegation_depth"] = data["delegation_depth"]
    return out


def has_live_writer(session_id: str) -> bool:
    """本进程里是否**有人正在写**这条会话。

    判据取自取消树：一次运行活着的期间持有它的取消令牌
    （父在 `ws_agent` 的请求生命周期内，子在 `run_subagent_once` 的 `finally` 里清）。
    不用"文件最后修改时间够不够新"那种猜法 —— 一次模型调用可以安静几十秒，
    而那正是它还在跑的时候。
    """
    if not session_id:
        return False
    try:
        from app.langgraph_agent.cancellation_manager import get_cancellation_manager
        return session_id in get_cancellation_manager().get_active_sessions()
    except Exception as e:
        logger.warning(f"活跃运行查询失败（按「没有活写入方」处理）: {e}")
        return False


def is_valid_session_id(session_id: Any) -> bool:
    """这个字符串能不能当会话文件名用。

    为什么判据住在**这里**：`session_id` 直接拼成 `events/{session_id}.jsonl`，
    而这条路径由好几个入口拿到（`/chat`、`/history`、`/transcript`、fork、
    子运行）。校验住在某个端点里，就等于"哪些入口会记得调用它"是个问题 ——
    此前 `/chat` 就没调用，而它的 `session_id` 是**客户端随便给的**。
    谁把 id 变成路径，谁就必须把关：判据与路径在同一模块，漏不掉。

    允许 `.` `_` `-` 与字母数字、且必须以字母数字或下划线**开头**，长度 ≤128。
    带 `/`、`\\`、绝对路径、纯点号的都被挡掉 —— 挡掉之后拼出来的名字
    不可能越出 events 目录。
    """
    return isinstance(session_id, str) and bool(_SESSION_ID_RE.match(session_id))


def new_session_id(user_id: str = "") -> str:
    """发号。全仓**唯一**给会话起 id 的地方。

    以前这里有两个产地：前端 `session-${Date.now()}`（毫秒时间戳）与后端
    `session_{uid}_{timestamp()}`。前端那个是真隐患 —— 两个窗口在同一毫秒
    各开一条会话就会撞进同一个文件，两条对话的过程交错成一谈（这正是 N20
    那条"挂错粒度的可变状态"的又一副样子）。而它还有个立刻看得见的坏处：
    前端凭空造完号就去 `GET /transcript`，而后端此刻还没有这个文件 ⇒ 404。

    用 µs 时间戳而不是 uuid：可读（按时间排序、翻目录时看得出先后），
    而"同一进程内两个窗口同毫秒"的冲突在 µs 粒度上不再可能。
    ⚠️ 后半句在 2026-11-16 之前是**推断**，第七次真跑（Windows runner）把它证伪了：
    `assert 200 == 2000` —— 那台机器的 `datetime.now()` 只有系统 tick（≈15.6 ms）的粒度，
    `%f` 是格式不是分辨率，2000 次发号只落在 200 个不同的串上。
    ⇒ 现在走 `clock.unique_stamp`（进程内单调）。这一格不是为了让测试变绿：
    撞号 = 两个窗口的对话写进**同一个** `{session_id}.jsonl`，两条过程交错成一谈而作者看不见。
    """
    owner = re.sub(r"\W", "", str(user_id or ""))[:16]
    stamp = unique_stamp("%Y%m%d%H%M%S%f")
    return f"session_{owner}_{stamp}" if owner else f"session_{stamp}"


def session_events_dir(project_path: Path, create: bool = False) -> Path:
    """会话事件流**所在的那个目录**（`{project}/.novelai/agent/events`）。

    目录形状的唯一产地：`session_event_log_path` 与"要扫一眼有哪些会话"的读侧都走这里。
    这个路径在本仓已被拼过好几遍（`project_context` / `ws_agent_sessions` / `event_log` /
    统计层各一份），`services/analytics/decisions.py` 的注释登记过这个病 —— 再加一处
    手写拼接就是给"目录口径改了、前五处里必有一处漏"再添一个候选。
    `create=False` 是默认：只想问在哪儿的人不该顺手把目录建出来。
    """
    from app.services.summary.storage_config import StorageConfig

    events_dir = StorageConfig.get_project_storage_dir(project_path, create=create) / "agent" / "events"
    if create:
        events_dir.mkdir(parents=True, exist_ok=True)
    return events_dir


def session_event_log_path(project_path: Path, session_id: str, create: bool = False) -> Path:
    """一条会话事件流的落点。**这条形状只有一个产地**（下面两个读口都走它）。

    `create=False` 是默认：想读一条流的人不该顺手把目录建出来 ——
    一次读取在作品里留下新东西，下次就说不清是谁写的（`test_project_structure` 钉过的旧病）。
    """
    if not is_valid_session_id(session_id):
        # 不抛 HTTPException：这个模块不认识 HTTP。调用方（端点）负责翻译成 400
        raise ValueError(f"非法的 session_id：{session_id!r}")
    return session_events_dir(project_path, create=create) / f"{session_id}.jsonl"


def session_event_files_modified_after(project_path: Path, after: datetime) -> List[Path]:
    """**可能**写过 `after` 之后事件的会话文件（按文件 mtime 整条筛，不看内容）。

    为什么按 mtime 筛是安全而不是猜：一条会话流是 append-only、只会往后长，
    所以文件的最后写入时刻就是它最后一条事件的时刻 —— 它早于窗口起点，这个文件里
    就**不可能**有窗口内的事件，整条不必打开。

    这条上界存在的理由（不是优化，是这一栏能不能常驻的前提）：为了"最近动过哪几份地基
    文件"这一屏提示去无差别扫全部会话文件，会让"展开一次面板"变成一次全项目遍历，
    而且慢的部分恰恰是没人要看的旧会话（历史越多越慢，而这一栏只报最近几天）。
    剩下的成本只与**窗口内被写过的会话数**有关，与这本书攒过多少条历史无关。

    目录不存在 / 读不动 → 空清单（"没有这一栏"不是错误，见 `read_session_events` 同一条纪律）。
    """
    events_dir = session_events_dir(project_path, create=False)
    if not events_dir.is_dir():
        return []
    boundary = after.timestamp()
    try:
        fresh = [p for p in events_dir.glob("*.jsonl") if p.stat().st_mtime >= boundary]
    except OSError as e:
        logger.debug(f"事件流目录扫不动（这一栏就当没有）: {e}")
        return []
    return sorted(fresh)


def read_session_events(project_path: Path, session_id: str) -> List[Dict[str, Any]]:
    """只读一个会话的事件流：**不修复、不建目录、不实例化写口、坏行跳过**。

    与 `open_session_event_log` 的分工是**读者有没有权改事实源**：那个是运行中的写口，
    附带崩溃修复（往事实源补写合成的 `turn/end` 与工具 `lost` 结果）；这个给"看一眼
    这一轮改了什么"用（作者资产改动卡）。判据与统计层同一条：**一次读取绝不能改动任何
    一条历史**，否则"作者看了改动卡"这件事本身会改变作者看的东西。

    为什么这里不 `SessionEventLog(...)`：那个类的 `__init__` 会
    `events_file.parent.mkdir(...)` —— 一次"读"在作品里建出 `agent/events/`，
    下一次就说不清是谁写的（这条不是推论，是 `test_a_missing_stream_reads_empty` 实测抓的）。
    与 `services/analytics/decisions.py::_read_jsonl` 是同族两份只读解析（解析规则一致），
    没有收成一份是因为那边有条封条明令它保持**本地**解析
    （`test_the_analytics_layer_never_writes`：统计层的读必须局部可证只读）。

    文件不存在 → 空列表（这条会话还没落过事件，不是错误）。
    """
    path = session_event_log_path(project_path, session_id)
    if not path.is_file():
        return []
    events: List[Dict[str, Any]] = []
    try:
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    parsed = json.loads(line)
                except json.JSONDecodeError:
                    continue        # 半行（崩溃留下的尾巴）跳过，不许让一次读整张卡失败
                if isinstance(parsed, dict):
                    events.append(parsed)
    except OSError as e:
        logger.debug(f"事件流读不出（这一格只说没读到）: {path.name}, {e}")
    return events


def open_session_event_log(project_path: Path, session_id: str) -> SessionEventLog:
    """按项目 + 会话打开（或创建）事件流

    路径：{project_path}/.novelai/agent/events/{session_id}.jsonl
    打开时自动执行崩溃修复（对齐 harness Session.fromRestore）：
    检测未闭合的 turn/step/工具调用并合成 closers，保证回放合法。

    ⚠️ **有人正在写时绝不修复**。修复的判据是"末事件不是 `turn/end`"，
    而一个**还活着的轮次**的末事件天然不是 —— 给它补一条 closer 等于往事实源里
    写一件没发生过的结论（`turn/end(interrupted)` + 每个在跑的工具一条 `lost` 结果），
    而这条流之后还要被同一个运行继续往下写，那些合成事件撤不回来。
    读一条活会话是正常需求（作者展开看子运行的实时过程、页面在跑着的时候刷新），
    所以这里必须区分"崩溃留下的孤儿流"与"还在写的那一份"。

    ⚠️ 它是**写口**：会建目录、可能补写合成事件。只想读一条流的人走
    `read_session_events`（同一个落点产地，不同的权利）。
    """
    path = session_event_log_path(project_path, session_id, create=True)
    log = SessionEventLog(path, session_id)
    if has_live_writer(session_id):
        return log
    try:
        repaired = log.repair_interrupted_events()
        if repaired:
            logger.warning(f"🩹 会话 {session_id} 事件流修复未闭合轮次: {repaired}")
    except Exception as e:
        logger.warning(f"事件流崩溃修复失败: {e}")
    return log


def open_delegated_child_log(
    project_path: Path, parent_log: SessionEventLog, child_session_id: str
) -> SessionEventLog:
    """开一个**委派**出来的子会话（one-shot：全新上下文，不复制父历史）。

    与 `fork()` 的区别就是"带不带种子"：分叉带走"父已经做完的轮次"，服务于
    "从中间继续"；委派什么也不带，子从任务描述起笔，服务于"并行产出多个角色"。
    两者共用的只有血缘判据 `child_delegation_depth` —— 一处闸，两个入口。

    不复制父历史不是省 IO，是这次委派的语义：子带自己的 persona，父的消息链前缀
    对它既不必要也不该复用（`harness-alignment.md` 理由 4 讲的就是这件事）。

    Raises:
        ValueError: 缺参数 / 成环或超深 / 子会话已有事件（不静默续写别人的流）
    """
    if not project_path or not str(child_session_id or "").strip():
        raise ValueError(
            "委派需要 project_path 与子会话 ID：缺一样就写不出一条可恢复的血缘，"
            "也不能让子落到临时目录里假装跑成功了"
        )
    depth = child_delegation_depth(
        parent_log.delegation_depth, parent_log.session_id, child_session_id)

    child = open_session_event_log(project_path, child_session_id)
    if next(child.iter_events(), None) is not None:
        raise ValueError(f"子会话已有事件，拒绝重复开: {child_session_id}")
    child.record_session_created(
        parent_session=parent_log.session_id,
        boundary_seq=None,
        seed_length=0,
        delegation_depth=depth,
    )
    return child
