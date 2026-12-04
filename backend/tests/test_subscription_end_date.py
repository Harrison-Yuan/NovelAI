"""订阅到期日的日历口径（旧账 N63，2026-12-04 定形并引爆当天）。

被换掉的那两行长这样：

```
return now.replace(year=now.year + 1)      # 年费
return now.replace(month=now.month + 1)    # 默认按月
```

`datetime.replace` **不做进位、不做夹取，只做校验**：字段越界直接
`ValueError: month must be in 1..12`。所以这不是一枚"12 月的雷"，而是三族：
每个 12 月、每月月底溢出日（1/3/5/8/10 月的 31 号 → 次月没有 31 号）、
闰日的年费（2 月 29 日 → 次年没有 2 月 29 日）。抛点在支付下单端点里，
被一个 `except Exception` 兜成一句 `500: 保存订单失败`——真话在 traceback 里，
作者看到的是普通话。

⚠️ 判据刻意**不测"今天"**。只测今天正是这条雷能活到 2026-12-04 的原因：
它在一年里的绝大多数日子里是对的。所以这里跑的是**逐日扫**——把整年的每一天
都喂进去，外加几个必须由别的算法独立算出来的锚点。

定形记录（作者 2026-12-04）：「按月」= **自然月同日，那个月没有那一天就夹到月末**
（否掉了"固定 30 天"与"引入 dateutil"两条路）。
"""

import ast
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from app.schemas import payment as payment_schemas
from app.services.unified_payment import UnifiedPaymentService, add_calendar_months

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "backend" / "app"


def _last_day_of(year: int, month: int) -> int:
    """某月最后一天——**独立算法**：下月一号减一天。

    判据不许拿 `calendar.monthrange` 当尺子去验一个用 `calendar.monthrange` 算出来的数，
    那是把同一个决定抄两遍再自夸一致。这里只用 `timedelta`，与产地的算法不同族。
    """
    first_of_next = datetime(year + (1 if month == 12 else 0), 1 if month == 12 else month + 1, 1)
    return (first_of_next - timedelta(days=1)).day


def _end_date(moment: datetime, cycle: payment_schemas.BillingCycle) -> datetime:
    """把"现在"钉成给定时刻再算到期日。

    产地读的是 `datetime.now()`，而**只测今天正是这条雷活到今天的原因**，
    所以判据走 monkeypatch：让被测函数以为此刻是 1 月 31 日 / 2 月 29 日 / 12 月 31 日。
    """
    import app.services.unified_payment as module

    class _Frozen:
        @staticmethod
        def now():
            return moment

    original = module.datetime
    module.datetime = _Frozen  # type: ignore[assignment]
    try:
        return UnifiedPaymentService(db=None)._calculate_subscription_end_date(cycle)
    finally:
        module.datetime = original  # type: ignore[assignment]


# ── 逐日扫：这一族判据的全部意义在于"不只看今天" ──────────────────
@pytest.mark.parametrize("year", [2024, 2025, 2026, 2100])
def test_every_single_day_of_the_year_buys_a_next_month(year: int) -> None:
    """整年每一天各下一单月度订阅：不许抛，且每天都落在**下个月**。

    2100 那一发是故意的——它是"能被 4 整除就是闰年"那条错法的照妖镜（它不是闰年）。
    """
    first = datetime(year, 1, 1)
    for offset in range((datetime(year + 1, 1, 1) - first).days):
        day = first + timedelta(days=offset)
        end = add_calendar_months(day, 1)
        expected_year = day.year + (1 if day.month == 12 else 0)
        expected_month = 1 if day.month == 12 else day.month + 1
        assert (end.year, end.month) == (expected_year, expected_month), f"{day} → {end} 不在下个月"
        assert end.day == min(day.day, _last_day_of(expected_year, expected_month)), f"{day} → {end}"
        assert timedelta(0) < end - day <= timedelta(days=31), f"{day} → {end} 间隔离谱"


def test_the_yearly_cycle_survives_every_day_of_a_leap_year() -> None:
    """闰年全年逐日下一发**年费**：不许有一天抛。

    旧代码的 `replace(year=now.year + 1)` 在 2 月 29 日那一发必炸，
    而那一发恰好四年才出现一次——只测今天的判据永远碰不到它。
    """
    day = datetime(2024, 1, 1)
    while day < datetime(2025, 1, 1):
        end = add_calendar_months(day, 12)
        assert end.year == 2025
        assert end.month == day.month
        assert end.day == min(day.day, _last_day_of(2025, day.month)), f"{day} → {end}"
        assert end > day, f"{day} → {end} 到期日不比下单日晚"
        day += timedelta(days=1)


# ── 锚点：三个具体日子，红话要能被人一眼读懂 ────────────────────
def test_december_buys_january_of_the_next_year() -> None:
    """12 月 4 日下单 → 次年 1 月 4 日（旧代码在这一发上抛 ValueError）。"""
    assert add_calendar_months(datetime(2026, 12, 4, 9, 30), 1) == datetime(2027, 1, 4, 9, 30)


def test_a_new_years_eve_purchase_expires_on_the_31st_not_the_1st() -> None:
    """跨年的月底日：12/31 → 1/31（1 月有 31 号，所以**不夹**）。

    这条防的是把"夹到月末"写成"一律月末"的那种过度修正。
    """
    assert add_calendar_months(datetime(2026, 12, 31), 1) == datetime(2027, 1, 31)


@pytest.mark.parametrize(("start", "want"), [
    ((2026, 1, 31), (2026, 2, 28)),   # 平年：夹到 2 月末
    ((2024, 1, 31), (2024, 2, 29)),   # 闰年：夹到 2 月 29，不是 28
    ((2024, 2, 29), (2024, 3, 29)),   # 3 月有 29 号 ⇒ 同日，不夹
    ((2100, 1, 31), (2100, 2, 28)),   # 百年不闰：2100 不是闰年
])
def test_month_end_purchases_clamp_to_the_last_day(start, want) -> None:
    """月底溢出日**夹到当月最后一天**——这就是定形的那句「自然月同日 + 夹到月末」。"""
    end = add_calendar_months(datetime(*start), 1)
    assert (end.year, end.month, end.day) == want, f"{start} +1 月 应为 {want}，读到 {end.timetuple()[:3]}"


def test_the_leap_day_annual_subscription_does_not_vanish() -> None:
    """闰日的年费：2024-02-29 +12 月 → 2025-02-28（夹），+24 月 → 2026-02-28。

    旧代码在这里抛 `ValueError`，作者看到的回执是 `500: 保存订单失败`。
    """
    assert add_calendar_months(datetime(2024, 2, 29), 12) == datetime(2025, 2, 28)
    assert add_calendar_months(datetime(2024, 2, 29), 24) == datetime(2026, 2, 28)


def test_the_clock_time_survives_the_addition() -> None:
    """时/分/秒/微秒原样带着走。

    旧代码用 `replace` 就保住了这一维；重写成日期算术时很容易顺手返回 `date` 或
    把时间清零——那会让每一期到期时刻凭空早几小时，而账面上没有任何一处会红。
    """
    end = add_calendar_months(datetime(2026, 12, 4, 23, 59, 58, 123456), 1)
    assert (end.hour, end.minute, end.second, end.microsecond) == (23, 59, 58, 123456)


# ── 服务层：定形的口径真接到了下单这条链上 ──────────────────────
@pytest.mark.parametrize(("cycle", "months"), [
    (payment_schemas.BillingCycle.MONTHLY, 1),
    (payment_schemas.BillingCycle.YEARLY, 12),
])
def test_the_service_end_date_follows_the_single_calendar_rule(cycle, months) -> None:
    """下单算出的到期日 == 同一天走 `add_calendar_months` 的结果（口径只有一个出处）。"""
    frozen = datetime(2026, 12, 4, 10, 0)
    assert _end_date(frozen, cycle) == add_calendar_months(frozen, months)


def test_choosing_yearly_actually_uses_the_yearly_branch() -> None:
    """反例：把两条分支接错（都走 1 个月）时这一格必须红。

    只测"月度到期日对"的话，`if` 那一支写错也照样全绿——而错的那一半收的是年费的钱。
    """
    monthly = _end_date(datetime(2026, 5, 10), payment_schemas.BillingCycle.MONTHLY)
    yearly = _end_date(datetime(2026, 5, 10), payment_schemas.BillingCycle.YEARLY)
    assert monthly == datetime(2026, 6, 10)
    assert yearly == datetime(2027, 5, 10)
    assert yearly != monthly


@pytest.mark.parametrize("frozen", [
    datetime(2026, 12, 31, 23, 0),   # 旧代码：month+1 = 13 → ValueError
    datetime(2024, 2, 29, 12, 0),     # 旧代码：年费那一支 year+1 无 2/29 → ValueError
    datetime(2026, 1, 31, 8, 0),      # 旧代码：次月没有 31 号 → ValueError
])
def test_the_service_does_not_blow_up_on_the_days_it_used_to(frozen: datetime) -> None:
    """把"现在"钉在这三族日子上走服务层：两种周期都得给出一个**晚于下单时刻**的日期。

    这一格才是那条 500 的直接替身（症状：`test_payment_idempotency.py` 五条全红在
    `HTTPException: 500: 保存订单失败`）。它不读 `datetime.now()`，所以一月跑和十二月跑
    判的是同一件事——**这正是与"只测今天"的区别**。
    """
    for cycle in (payment_schemas.BillingCycle.MONTHLY, payment_schemas.BillingCycle.YEARLY):
        end = _end_date(frozen, cycle)
        assert end > frozen, f"{frozen} 的 {cycle.value} 到期日算成 {end}"
        assert (end - frozen) <= timedelta(days=366), f"{frozen} 的 {cycle.value} → {end} 离谱"


# ── 封条：这条算法不许在别处再产一次 ────────────────────────────
def test_nobody_adds_months_with_datetime_replace_anywhere_else() -> None:
    """全仓 `backend/app` 里不许出现**带算术的** `.replace(year=/month=`。

    旧账 N63 能活到今天，一半原因是"按月"这件事只有一处在算、于是没人对账过它。
    这一格把"只有一个出处"从注释升级成机器判据：任何第二处自己做月/年进位，当场红。

    ⚠️ 判的是 **AST**，不是文本。第一版这里写的是正则，然后它立刻红在了
    `add_calendar_months` 的 docstring 上——那两行是**被引用的旧代码**（正是这条判据要
    留下来的证据），不是产地。用文本扫就会逼作者把历史改写成判据看得顺眼的样子，
    那是本仓反复点名过的那族病。产地只可能是真在执行的那一行，所以解成语法树再判：
    函数调用 `.replace(...)`，且 `year=`/`month=` 的实参是加减法。
    """
    def offenders(source: str) -> list:
        try:
            tree = ast.parse(source)
        except SyntaxError:
            return []  # 解不成语法树的文件本来就已经把整个后端判红了，不在这里重复那一格
        found = []
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
                continue
            if node.func.attr != "replace":
                continue
            for kw in node.keywords:
                if kw.arg not in ("year", "month"):
                    continue
                value = kw.value
                if isinstance(value, ast.BinOp) and isinstance(value.op, (ast.Add, ast.Sub)):
                    found.append(node.lineno)
        return found

    # 正对照：这把尺子必须量得出**当年那一发**。没有这一句，"全仓零命中"与"判据根本
    # 不响"在盘上完全同形——那正是本仓点过名两次的那族病（有产地、没下家）。
    assert offenders("x = now.replace(month=now.month + 1)") == [1], "判据对旧代码不敏感"
    assert offenders("x = now.replace(year=now.year + 1)") == [1], "判据对年费那一支不敏感"
    # 而纯赋值（产地的写法）不许命中，否则判据把自己保护的实现判成违规。
    assert offenders("x = moment.replace(year=year, month=month, day=day)") == []

    hits = [
        f"{path.relative_to(ROOT)}:{line}"
        for path in APP.rglob("*.py")
        for line in offenders(path.read_text(encoding="utf-8"))
    ]
    assert hits == [], "第二处月/年加法的产地：\n   " + "\n   ".join(hits)
