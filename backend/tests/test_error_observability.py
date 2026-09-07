"""500 到底发生了什么 —— 这条日志必须能回答。

触发它的是盘上的一条真实记录（app_2026-09-07.log:8384）：

    ERROR | app.api.endpoints.ws_agent:chat_with_agent:387 | Chat endpoint error:
    ERROR | app.core.exceptions:http_exception_handler:160 | HTTP 500错误 [POST /api/ws-agent/chat]: 服务器内部错误

一行空消息、一行"服务器内部错误"，栈没有、身份也没有。事后只能靠猜。
探针实测出两个原因（都不是猜测）：

1. **loguru 不认 stdlib 的 `exc_info=True`** —— 它被塞进 `record["extra"]`，
   traceback 静默丢失。全仓 67 处 / 24 文件因此从来没有真正打出过栈。
   （`opt(exception=True)` 和 `logger.exception()` 才有栈，实测对比过。）
2. **`str()` 为空的异常会让 detail 空掉** —— `HTTPException(500, detail="")`
   被 `http_exception_handler` 的 `and exc.detail` 判假，换成默认消息。
   `starlette.requests.ClientDisconnect` 正是这种异常（`args == ()`）。
   客户端在请求体送达前挂断，就被记成了一次服务器故障。

三处修法：`get_logger` 一处收口翻译 exc_info；空消息异常以类型名留痕；
断连改记 499 / INFO。本文件把这三样钉住 —— 尤其是第一条，
它是"下一次 500 能不能查出来"的分水岭。
"""
import pytest
from fastapi import HTTPException
from loguru import logger
from starlette.requests import ClientDisconnect

from app.core.exceptions import http_exception_handler
from app.core.logging_config import get_logger


@pytest.fixture
def captured():
    """临时挂一个收集型 sink，跑完摘掉。

    收的是**渲染后的整行**（loguru 会把 traceback 追加在格式化结果之后），
    而不是 record 里的某个字段 —— 要钉住的是"日志文件里到底看得见栈吗"。
    """
    rows = []

    def _sink(message):
        rows.append((message.record["level"].name, str(message)))

    sink_id = logger.add(_sink, format="{message}", level="DEBUG", backtrace=True, diagnose=False)
    try:
        yield rows
    finally:
        logger.remove(sink_id)


def _boom_exc():
    try:
        raise RuntimeError("bind-chain-marker")
    except RuntimeError as e:
        return e


def _raise_and_log(**kwargs):
    """在 except 里打一条日志 —— exc_info=True 的语义只有在这里才成立。"""
    log = get_logger("app.test.probe")

    def boom():
        raise ValueError("kaboom-marker")

    try:
        boom()
    except Exception as e:  # noqa: BLE001
        log.error(f"探测: {e}", **kwargs)


class _StubURL:
    def __init__(self, path):
        self.path = path


class _StubRequest:
    """只实现端点真正用到的那一面：await request.json()。"""

    def __init__(self, error, path="/api/ws-agent/chat"):
        self._error = error
        self.method = "POST"
        self.url = _StubURL(path)

    async def json(self):
        raise self._error


async def _chat_with(request):
    """直接调端点函数：parse 之前不会碰到 user/db，桩传 None 即可。"""
    from app.api.endpoints.ws_agent import chat_with_agent

    return await chat_with_agent(request, current_user=None, db=None)


# ==================== A. exc_info 必须真的产出堆栈 ====================


def test_exc_info_true_renders_a_traceback(captured):
    _raise_and_log(exc_info=True)

    rendered = "\n".join(text for _level, text in captured)
    assert "Traceback (most recent call last)" in rendered, (
        "exc_info=True 又静默了 —— 生产里 67 处 error(..., exc_info=True) 会全部查不到栈"
    )
    assert "kaboom-marker" in rendered
    assert "_raise_and_log" in rendered, "栈里要有抛出的那一帧，不然定位不到调用点"


def test_exc_info_exception_instance_is_used(captured):
    log = get_logger("app.test.probe")
    try:
        raise KeyError("explicit-instance-marker")
    except KeyError as e:
        log.error("带实例的写法", exc_info=e)

    rendered = "\n".join(text for _level, text in captured)
    assert "explicit-instance-marker" in rendered
    assert "Traceback (most recent call last)" in rendered


def test_plain_error_stays_traceback_free(captured):
    """没有 exc_info 就不许附带栈 —— 否则这条修法只是把日志变成噪音。"""
    get_logger("app.test.probe").error("普通的一行")

    assert len(captured) == 1
    assert "Traceback" not in captured[0][1]


def test_proxy_survives_bind_chain(captured):
    """bind() 之后必须还是代理，否则链式调用又退回静默。"""
    get_logger("app.test.probe").bind(session_id="s1").warning("绑过还是要带栈", exc_info=_boom_exc())

    rendered = "\n".join(text for _level, text in captured)
    assert "Traceback (most recent call last)" in rendered
    assert "bind-chain-marker" in rendered


def test_level_and_logger_interface_still_work(captured):
    """代理不能改变返回值与常规调用：info/debug/level 名照旧。"""
    log = get_logger("app.test.probe")
    log.info("一条 info")
    assert captured[-1][0] == "INFO" and "一条 info" in captured[-1][1]
    log.debug("一条 debug")
    assert captured[-1][0] == "DEBUG"
    assert log.level("INFO") == logger.level("INFO")


# ==================== C. 客户端挂断不是服务器故障 ====================


@pytest.mark.asyncio
async def test_client_disconnect_is_not_reported_as_server_error(captured):
    """真实形状：热重载杀掉在途请求 → 请求体截断 → ClientDisconnect（str() 是空的）。"""
    with pytest.raises(HTTPException) as excinfo:
        await _chat_with(_StubRequest(ClientDisconnect()))

    assert excinfo.value.status_code == 499
    logged = "\n".join(text for _level, text in captured)
    assert "Chat endpoint error" not in logged, "客户端挂断不该走那条 ERROR"
    assert not [lvl for lvl, _t in captured if lvl == "ERROR"], "全程不能有 ERROR —— 服务器没坏"


@pytest.mark.asyncio
async def test_client_disconnect_really_has_an_empty_message():
    """钉住修法的前提：这个异常 str() 为空，所以兜底分支必然交出空 detail。"""
    assert str(ClientDisconnect()) == ""
    assert ClientDisconnect().args == ()
    assert isinstance(ClientDisconnect(), Exception)


# ==================== B. 空消息异常必须以类型名留痕 ====================


@pytest.mark.asyncio
async def test_silent_exception_keeps_its_identity_in_the_detail(captured):
    class WeirdError(Exception):
        pass

    with pytest.raises(HTTPException) as excinfo:
        await _chat_with(_StubRequest(WeirdError()))

    assert str(excinfo.value.detail) == "WeirdError", (
        "detail 空着会被 http_exception_handler 换成'服务器内部错误'，异常身份全丢"
    )
    assert excinfo.value.status_code == 500


@pytest.mark.asyncio
async def test_exception_with_a_message_still_passes_it_through(captured):
    with pytest.raises(HTTPException) as excinfo:
        await _chat_with(_StubRequest(ValueError("有消息的时候不要改成类型名")))

    assert "有消息的时候不要改成类型名" in str(excinfo.value.detail)


# ==================== 处理器的分级 ====================


@pytest.mark.asyncio
async def test_499_is_logged_as_info_not_warning(captured):
    await http_exception_handler(_StubRequest(None), HTTPException(status_code=499, detail="Client Closed Request"))

    assert captured[-1][0] == "INFO", "每次切页都记一条 WARNING，等于把正常事件标成故障"
    assert "/api/ws-agent/chat" in captured[-1][1], "至少留下是哪条路径"


@pytest.mark.asyncio
async def test_500_is_still_logged_as_error(captured):
    await http_exception_handler(_StubRequest(None), HTTPException(status_code=500, detail="真的坏了"))

    assert captured[-1][0] == "ERROR"
