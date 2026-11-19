"""错误到人话的那条通道：端点写的 `detail` 到浏览器收到的那一句，端到端量一次。

触发它的是刀 3 摸底时的一次实测（`/tmp/probe_error_shape.py`，TestClient 打注册了
本处理器的真路由）：

· 全仓 HTTP 异常都过 `app/core/exceptions.py::http_exception_handler`，它把响应整成
  `{success, code, message, data}` —— 响应里**没有 `detail` 这个键**。
  而 `api/endpoints/project.py::_backup_refusal` 写的 detail 是一个**字典**
  （`{reason, chapter_id, message}`）。旧实现做的是 `str(exc.detail)`，
  于是作者屏幕上出现的是 `{'reason': 'version_backup_failed', 'chapter_id': ..., 'message': '…'}`
  这样一个 Python 字面量 —— `_backup_refusal_text` 特意分开的两种被拒
  （"腾出空间再来一次" vs "先把已有历史整体备份、别再按 ⌘S"）在最后一公里一并作废。
· 同一时刻前端 `lib/saveRejection.ts` 读的是 `response.data.detail`，那个键永远不存在，
  所以它**每次**都落进调用方的兜底句，而后端那句为作者写的话一次也没到过眼前。
  它的测试当时正拿一个"假装有 detail"的形状自证为绿 —— 这是本仓点名的那个病：
  **测试造的输入不是盘上/线上真实送达的那一份**。

既有测试为什么没抓到：`tests/test_chapter_backup_gate.py` 直接调端点函数、断
`exc.detail["reason"]` —— 那是**被处理器转换之前的中间对象**。
`tests/test_entitlement_gate.py::denied_text` 才是对的姿势（断真正送达客户端的那一份），
但它覆盖的是字符串 detail 那一族，字典那一族没人走。

钉四件事：
· 字典 detail → 上屏的只有 `message`，代码名进 `data`；
· 真生产者（`_backup_refusal`）的两档被拒，经通道之后仍然**是两句不同的话**；
· 读不懂 / 空白 / 列表这些形状 → 宁可默认句子，也不许把 repr 当人话；
· 跨语言对账：前端读的键 == 处理器写的键，且产品跑的 app 确实注册了这个处理器。
"""

import re
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

FRONTEND = Path(__file__).resolve().parents[2] / "frontend-electron" / "src"

from app.core.exceptions import http_exception_handler, setup_exception_handlers  # noqa: E402


def _app_raising(detail: object, status: int = 409) -> TestClient:
    """一个真 HTTP 服务：路由抛出带指定 detail 的 HTTPException，异常处理用**产品那一套**。"""
    app = FastAPI()
    setup_exception_handlers(app)

    @app.get("/probe")
    def _probe():
        raise HTTPException(status_code=status, detail=detail)

    return TestClient(app)


def _body(detail: object, status: int = 409) -> dict:
    return _app_raising(detail, status).get("/probe").json()


# ═══════════════════════ 字典 detail：只许上屏那句人话 ═══════════════════════


def test_structured_detail_shows_its_message_not_a_repr():
    """`{reason, chapter_id, message}` 那种 detail：作者读到 message，代码名进 data。"""
    sentence = "上一版没能存进版本历史，磁盘上的正文一个字没动。"
    body = _body({"reason": "version_backup_failed", "chapter_id": "chapter_00001",
                  "message": sentence})

    assert sorted(body) == ["code", "data", "message", "success"], body
    assert body["code"] == 409
    assert body["message"] == sentence, "被换成 repr 或默认句子，分开说的两种被拒就废了"
    assert body["data"] == {"reason": "version_backup_failed", "chapter_id": "chapter_00001"}, \
        "代码名要给客户端分支用，但不能混进那句人话"


def test_the_two_refusals_stay_two_different_sentences_over_the_wire():
    """真生产者 `_backup_refusal` 的两档被拒，过了通道之后**仍然是两句不同的话**。

    这一条是整个修复的理由：那两档的下一步动作相反（一档"腾出空间再存一次"，
    一档"同一个号还会再撞，别再按 ⌘S，先把作品整体备份"）。共用一句 = 把作者支去做错的事。
    """
    from app.novel_services.data.chapter_version_manager import VersionSnapshotCollision
    from app.api.endpoints.project import _backup_refusal
    from app.services.chapter.chapter_store import VersionBackupFailed

    disk_full = _backup_refusal(VersionBackupFailed(
        "chapter_00001", OSError(28, "No space left on device")))
    # 真链上撞号也是这样进来的：`ChapterStore._backup` 把 `VersionSnapshotCollision`
    # 包成 `VersionBackupFailed`（判据看的是 `e.cause` 的类型，不是字符串）
    collision = _backup_refusal(VersionBackupFailed(
        "chapter_00001", VersionSnapshotCollision("chapter_00001", 3, "v003_1200.md")))

    got_disk_full = _body(disk_full.detail)
    got_collision = _body(collision.detail)

    for body in (got_disk_full, got_collision):
        assert body["code"] == 409
        assert body["message"], "空 message 等于界面上没有这句话"
        assert "version_backup_failed" not in body["message"], "代码名不该上屏"
    assert got_disk_full["message"] != got_collision["message"], (
        f"两档被拒在通道尽头并成了一格：{got_disk_full['message']}"
    )
    assert got_collision["data"]["reason"] == "version_backup_failed"


# ═══════════════════════ 读不懂的形状宁可说默认句 ═══════════════════════


def test_unparsable_detail_never_shows_a_repr():
    """"我们不知道该怎么说"与"没有内容可说"不同：前者退回默认句子，绝不 repr 上屏。"""
    for detail in ({"reason": "only_code_name"}, [], {"message": "   "}, "", "   "):
        body = _body(detail)
        message = body["message"]
        assert message and message.strip(), f"界面上出现一条空消息（detail={detail!r}）"
        assert not message.startswith(("{", "[", "'")), f"把字面量当人话送上屏：{message!r}"

    # 字典里没有 message 时，reason 仍然要留给客户端（它不因此变成人话）
    assert _body({"reason": "gone"})["data"] == {"reason": "gone"}


def test_string_detail_still_passes_through_untouched():
    """绝大多数端点写的是字符串 detail（我们自己那句中文）—— 一个字节都不许多、都不许改。"""
    assert _body("未打开项目")["message"] == "未打开项目"


# ═══════════════════════ 跨语言与接线对账 ═══════════════════════


def test_the_frontend_reads_the_key_this_handler_writes():
    """前端那句人话的取法必须对准本处理器**实际写出的键**。

    这一条就是被那次实测打脸之后加的：`saveRejectionText` 读 `response.data.detail`，
    而处理器从来没有输出过 `detail`。字段只改一边、或者两边各自记一套形状，
    表现是"后端明明给了一句人话，界面却永远显示兜底句"——两侧看起来都正常。
    """
    emitted = set(_body("x"))
    assert emitted == {"success", "code", "message", "data"}, emitted

    ts = (FRONTEND / "lib" / "saveRejection.ts").read_text(encoding="utf-8")
    code = re.sub(r"/\*[\s\S]*?\*/", "", ts)
    code = re.sub(r"^\s*//.*$", "", code, flags=re.M)

    read_keys = set(re.findall(r"data\??\.(\w+)", code))
    assert read_keys <= emitted, (
        f"前端在读这些键：{sorted(read_keys)}，而处理器输出的只有 {sorted(emitted)}"
    )
    assert "message" in read_keys, "前端没读那个真正装人话的键"
    assert "detail" not in read_keys, (
        "`detail` 是端点内部的中间对象，出了 http_exception_handler 就不存在了 —— "
        "认它等于认一个盘上不存在的形状"
    )


def test_the_product_app_registers_this_handler():
    """上面那个 `_app_raising` 用的是 `setup_exception_handlers` —— 产品跑的 app 也得是同一套。

    否则这条通道只是测试里的一条平行小路（本仓判据：没有真实下家的链等于没有那条链）。
    """
    from app.main import app

    handler = app.exception_handlers.get(HTTPException) \
        or app.exception_handlers.get(type(HTTPException(404)))
    assert handler is http_exception_handler, (
        f"app 注册的 HTTP 异常处理器不是这里测的那个：{handler}"
    )
