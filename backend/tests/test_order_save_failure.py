"""保存订单失败要**有名字**：从「一句话兜住三族病」改成「一类一句人话 + 一个可检索号」。

这一格的产地是旧账 N63 的收尾那句话：「那句 `except Exception` 把真异常兜成普通话的消音器还在」。
2026-12-04 之前，`unified_payment.py` 里那个 `except Exception` 一律抛
`detail="保存订单失败"`，于是：

```
ValueError: month must be in 1..12   （日期地雷）
IntegrityError                        （撞唯一约束：这单已经开通过）
OperationalError                      （库忙/锁/磁盘）
```

在作者眼里是**同一句话**，在工程眼里是**同一个桶**——而三族的正确反应完全不同：
第一族该把号报给开发，第二族不该重复支付，第三族只需要等一会儿重试。

形态照着 huiyi 的 `MacCaptureFailure.DeviceStuck` 借的：**已知失败各有名字，UI 只念人话**；
说不出名字的那一类仍然 500，但带一个派生出来的**错误号**，日志里印同一个号。

⚠️ 射程：本文件判的是「命名」与「接线」两件事，不判「哪一族的触发概率」。
后者要真流量，不是单测能给的。
"""

import ast
from pathlib import Path

import pytest
from fastapi import status
from sqlalchemy.exc import IntegrityError, OperationalError

from app.services.unified_payment import (
    OrderSaveFailure,
    describe_order_save_failure,
    order_save_failure_ref,
)

ROOT = Path(__file__).resolve().parents[1]
SERVICE = ROOT / "app" / "services" / "unified_payment.py"

ORDER = "AINovel_abcd1234"


def _integrity() -> IntegrityError:
    """真的 SQLAlchemy 异常实例（不 mock 类型名——那样判据只会验到 `isinstance` 自己）。"""
    return IntegrityError("INSERT INTO subscriptions ...", {}, Exception("UNIQUE constraint failed"))


def _operational() -> OperationalError:
    return OperationalError("SELECT 1", {}, Exception("database is locked"))


# ── 四族各有名字，且没有一族叫"保存订单失败" ──────────────────────
@pytest.mark.parametrize(("exc", "want_reason", "want_status"), [
    (_integrity(), OrderSaveFailure.ALREADY_SUBSCRIBED, status.HTTP_409_CONFLICT),
    (_operational(), OrderSaveFailure.DATABASE_BUSY, status.HTTP_503_SERVICE_UNAVAILABLE),
    (ValueError("month must be in 1..12"), OrderSaveFailure.BAD_SUBSCRIPTION,
     status.HTTP_500_INTERNAL_SERVER_ERROR),
    (RuntimeError("something nobody foresaw"), OrderSaveFailure.UNEXPECTED,
     status.HTTP_500_INTERNAL_SERVER_ERROR),
])
def test_each_family_is_named_and_gets_its_own_status(exc, want_reason, want_status) -> None:
    reason, code, detail = describe_order_save_failure(ORDER, exc)
    assert reason is want_reason, f"{type(exc).__name__} 被归成了 {reason}"
    assert code == want_status, f"{reason.value} 的状态码是 {code}，期望 {want_status}"
    assert "保存订单失败" not in detail, "那句没有信息量的话又回来了"


def test_the_two_never_paid_families_say_so_out_loud() -> None:
    """500 / 503 必须回答「我是不是被扣款了」——而且这句话是有凭据的。

    抛出点在支付链接交给作者**之前**，所以没人付得出去。作者在那个时刻最急的正是这件事
    （比"为什么失败"更急）；少这一句，人就会去银行流水里找答案。
    """
    for exc in (ValueError("boom"), RuntimeError("boom"), _operational()):
        _, _, detail = describe_order_save_failure(ORDER, exc)
        assert "没有扣款" in detail, f"{type(exc).__name__} 的那句话没回答钱的去向：{detail!r}"


def test_the_conflict_family_must_not_claim_the_money_is_safe() -> None:
    """409 是唯一**证明不了**"没扣款"的一族：订阅行存在，反而说明上一单可能已经付过。

    在那里写"没有扣款"是一句没有凭据的安慰（AGENTS.md 第六条）。所以它既不许说这四个字，
    又必须给一个能做得到的下一步（查状态 / 别重复付款）——两半都要判，缺一半都会让它
    要么说假话，要么只说"出错了"。
    """
    _, _, detail = describe_order_save_failure(ORDER, _integrity())
    assert "没有扣款" not in detail, f"409 断言了它证明不了的事：{detail!r}"
    assert "付款" in detail and "状态" in detail, f"409 没给下一步：{detail!r}"


def test_the_conflict_and_busy_copies_do_not_leak_an_error_number_nobody_can_use() -> None:
    """409 / 503 是**作者自己能处理**的两类（刷新、重试），所以它们不塞错误号。

    塞了会让人以为需要找人；而真正需要找人处理的是那两类 500 —— 号只给那里。
    """
    _, _, conflict = describe_order_save_failure(ORDER, _integrity())
    _, _, busy = describe_order_save_failure(ORDER, _operational())
    assert "错误号" not in conflict and "错误号" not in busy


# ── 那个号：作者念得出，日志 grep 得到，同一个 bug 给同一个号 ──────────
def test_the_error_number_is_short_enough_to_be_read_aloud() -> None:
    ref = order_save_failure_ref(ORDER, RuntimeError("boom"))
    assert len(ref) == 8 and all(c in "0123456789abcdef" for c in ref), ref


def test_the_same_bug_gives_the_same_number_on_a_retry() -> None:
    """同一个人重试同一单、撞上同一个异常类型 ⇒ 同一个号。

    这条决定了"这个号又出现了"能不能成立：如果每次都随机，作者复述前 8 位也拼不回同一发，
    工程就算拿到号也只能去翻一段时间窗，而不是直接定位到那一行。
    """
    first = order_save_failure_ref(ORDER, RuntimeError("boom"))
    again = order_save_failure_ref(ORDER, RuntimeError("another message, same type"))
    assert first == again, "同一个 (订单号, 异常类型) 应该是同一个号"


def test_a_different_bug_gets_a_different_number() -> None:
    assert order_save_failure_ref(ORDER, RuntimeError("x")) != order_save_failure_ref(ORDER, KeyError("x"))
    assert order_save_failure_ref(ORDER, RuntimeError("x")) != order_save_failure_ref("AINovel_other1", RuntimeError("x"))


def test_the_number_in_the_copy_is_the_number_printed_in_the_log() -> None:
    """作者看到的号与日志里能 grep 的号**必须是同一个**，否则这句话就是安慰剂。

    这里判的是"同一个纯函数被两处共用"：`describe_order_save_failure` 拼进文案的那个 ref
    就是 `order_save_failure_ref` 的返回值 —— 号只有一个产地，作者念的与日志里的是同一个。
    """
    exc = RuntimeError("boom")
    _, _, detail = describe_order_save_failure(ORDER, exc)
    assert order_save_failure_ref(ORDER, exc) in detail


# ── 接线与封条：命名真接在那条 except 上，且旧话不许回来 ────────────
def _handler_calls(source: str, name: str) -> bool:
    """这段源码里有没有哪个 `except` 块调了 `name`。"""
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.ExceptHandler) and any(
            isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == name
            for n in ast.walk(node)
        ):
            return True
    return False


def test_the_transaction_boundary_really_uses_the_naming_function() -> None:
    """AST 判"接线"而不是文本判：那个 `except Exception` 块里必须真调命名函数。

    只测纯函数会漏掉最坏的一种交付：函数写好了、测试全绿、而端点还在念旧话
    （本仓点过名两次的那族病：有产地、没下家）。
    """
    source = SERVICE.read_text(encoding="utf-8")
    # 正对照：这把尺子必须量得出"接了"与"没接"，否则它与"永远通过"同形。
    assert _handler_calls("try:\n    pass\nexcept Exception as e:\n    name(e)\n", "name")
    assert not _handler_calls("try:\n    pass\nexcept Exception as e:\n    other(e)\n", "name")
    assert _handler_calls(source, "describe_order_save_failure"), (
        "保存订单那一段没有调用 describe_order_save_failure ⇒ 命名没有下家")


def _literal_detail_offenders(source: str) -> list:
    """源码里 `detail="保存订单失败"` 这种**关键字实参**的行号。"""
    found = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call):
            continue
        for kw in node.keywords:
            if kw.arg == "detail" and isinstance(kw.value, ast.Constant) \
                    and kw.value.value == "保存订单失败":
                found.append(node.lineno)
    return found


def test_the_old_one_size_fits_all_sentence_is_gone() -> None:
    """`detail="保存订单失败"` 这个字面量不许再作为**抛出的文案**出现。

    它曾经盖住三族不同的病。允许它继续出现在注释与台账引文里（那是证据），
    所以判的是 AST 里的关键字实参，不是文本命中。
    """
    source = SERVICE.read_text(encoding="utf-8")
    # 正对照：换回旧写法必须被量出来。
    assert _literal_detail_offenders('raise HTTPException(detail="保存订单失败")') == [1]
    assert _literal_detail_offenders(source) == [], (
        f"旧那句又作为文案回来了：{_literal_detail_offenders(source)}")
