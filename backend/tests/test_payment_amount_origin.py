"""钱的产地（v4.2）：成交金额只能由服务端按档位算，且那份价格在全仓只有一个产地。

起因是一条**涉钱且静默**的真通路（实测读码，不是推演）：

```
unified_payment.create_payment   : amount = payment_data.amount
                                   if amount == 0: 才查档位价        ← 客户端说了算
PaymentPage.tsx（改前）           : amount = searchParams.get("amount")
                                   || planPrices[plan]?.[cycle] || "0"  ← 金额来自 URL
PricingPage.tsx（改前）           : 自己硬编码一份 49/39、199/159
unified_payment.get_subscription_plans（改前）: 又一份 {"monthly": 39.99, ...} 兜底
settings.PLAN_PRICES              : 39.99 / 399.99 / 99.99 / 999.99
```
⇒ 四个产地，最后说话的是**客户端**：`/payment?plan=pro&cycle=yearly&amount=0.01`
就能按 1 分钱买年费专业版。而订单、支付回调、账目全都"正常"——没有任何一处会红。
按上线三问：这是**静默错误**，而且上线即成立。

这一格把通路拆了：请求体里**没有** `amount` 这个字段（不是"传了不信"，是根本没有这条路），
金额只能由 `_get_plan_amount` 从 `plan_prices()` 这一处取，取不到正数就**拒单而不是收 0 元**，
对外报价走 `GET /payment/plans`（只有数字，没有编造的功能清单）。

测的是这几种"纪律会不会静默失效"的形状：
① 有人把 `amount` 作为"可选字段"加回请求体（那条通路一回来，前面全部白做）；
② 有人把兜底值加回 `.get(key, 0)`（配置漂了就静默生成 0 元订单）；
③ 有人在第二个地方再写一份价格数字（多产地正是这次的病根）；
④ 官网又"先写一个数占位"，或从 URL 里取金额。
"""

import ast
import importlib.util
import os
import re
import subprocess
from functools import lru_cache
from pathlib import Path
from typing import Dict, List

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.core.settings import PLAN_PRICES
from app.api.endpoints import payments
from app.schemas import payment as payment_schemas
from app.services import unified_payment
from app.services.unified_payment import UnifiedPaymentService

BACKEND_APP = Path(unified_payment.__file__).resolve().parent.parent  # backend/app
#: 官网源码树的根。2026-12-14 起本仓不再跟踪 `frontend-web/`（`/frontend-web/` 已忽略）；
#: 官网住在自己的仓里，`NOVELAI_WEB_ROOT` 指过去就照旧对着它判。
FRONTEND_WEB = Path(os.environ.get("NOVELAI_WEB_ROOT") or (BACKEND_APP.parents[1] / "frontend-web")) / "src"


def _web_src_or_skip() -> Path:
    """官网源码不由本仓提供 ⇒「页面有没有自己的价」这条判不了（skip 带原因，不是通过）。

    判"提不提供"不只看目录在不在：摘出索引后盘上还留着几枚残留文件，半棵树只会报假红。
    """
    ok = FRONTEND_WEB.is_dir()
    if ok and not os.environ.get("NOVELAI_WEB_ROOT"):
        tracked = subprocess.run(
            ["git", "ls-files", "--", "frontend-web/src"],
            cwd=BACKEND_APP.parents[1], capture_output=True, text=True,
            encoding="utf-8", errors="replace",
        )
        ok = tracked.returncode == 0 and bool(tracked.stdout.strip())
    if not ok:
        pytest.skip(
            f"官网源码不由本仓提供（2026-12-14 起 `/frontend-web/` 已忽略，现在找的是 {FRONTEND_WEB}）"
            " ⇒ 这条判据对着官网那棵树，在这里判不了，**不是通过**；"
            "要跑它：`NOVELAI_WEB_ROOT=<官网 checkout> pytest …`"
        )
    return FRONTEND_WEB

#: 被盯住的档位数字。**只在** `core/settings.py` 的默认值里合法存在。
WATCHED_PRICES = (39.99, 399.99, 99.99, 999.99)

PRICE_ORIGIN_FILE = "core/settings.py"


@lru_cache(maxsize=1)
def _gate():
    """按路径加载门禁脚本（它不是包，`import` 不进来；先例见 `tests/test_release_gate.py`）。"""
    script = Path(__file__).resolve().parents[2] / "scripts" / "release_gate.py"
    spec = importlib.util.spec_from_file_location("release_gate", script)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _service() -> UnifiedPaymentService:
    """`_get_plan_amount` 不碰数据库（它只读定价表），所以这里给一个 None 会话。"""
    return UnifiedPaymentService(None)  # type: ignore[arg-type]


def _amount_for(plan: str, cycle: str) -> float:
    return _service()._get_plan_amount(
        payment_schemas.SubscriptionPlan(plan),
        payment_schemas.BillingCycle(cycle),
    )


def _code_lines(text: str) -> List[str]:
    """去掉整行注释之后的代码行（判据管的是会被执行的东西）。

    整行注释的约定**只有一个定义**：门禁那份。这里原先自带一张前缀表——同一个约定住在两处，
    改一处漏一处，而漏掉的那一处照样在判，判出的是各自想象中的规则。
    """
    return [ln for ln in text.splitlines() if not _gate().is_comment_line(ln)]


def _code_lines_text(text: str) -> str:
    return "\n".join(_code_lines(text))


# ═══════════════════════════════════════════════════════════
# A · 请求体里没有"客户端报价"这条通路
# ═══════════════════════════════════════════════════════════


def test_the_payment_request_body_has_no_amount_field() -> None:
    """钉**字段集合的内容**（第五条守卫：只验"没有 amount"是不够的——
    改名成 `client_amount`、`pay_amount` 照样把定价权交回客户端）。"""
    assert set(payment_schemas.PaymentCreate.model_fields) == {
        "payment_method",
        "return_url",
        "billing_cycle",
        "plan",
    }, "下单请求体里出现了新字段：确认它不是又一个'由客户端决定收多少钱'的通路"


def test_a_client_supplied_amount_does_not_reach_the_charge(monkeypatch) -> None:
    """阳性对照（这条判据就是为这一种形状写的）：payload 里塞 `amount: 0.01` 也收档位价。

    pydantic 默认忽略多余键 ⇒ 这个值连服务层的门都进不来。
    这里同时钉住"1 分钱买专业版"这个具体打法今天不成立。
    """
    monkeypatch.setattr(unified_payment, "plan_prices", lambda: {"pro": {"yearly": 399.99}})
    body = payment_schemas.PaymentCreate.model_validate(
        {
            "payment_method": "alipay",
            "return_url": "https://example.test/cb",
            "billing_cycle": "yearly",
            "plan": "pro",
            "amount": 0.01,
        }
    )
    assert not hasattr(body, "amount")
    charged = _service()._get_plan_amount(body.plan, body.billing_cycle)
    assert charged == 399.99, "URL/payload 里的 0.01 影响了成交金额 ⇒ 客户端定价回来了"


# ═══════════════════════════════════════════════════════════
# B · 算钱只有一处，且取不到价就拒单
# ═══════════════════════════════════════════════════════════


@pytest.mark.parametrize(
    "plan,cycle",
    [("pro", "monthly"), ("pro", "yearly"), ("enterprise", "monthly"), ("enterprise", "yearly")],
)
def test_the_charge_equals_the_single_price_table(plan: str, cycle: str) -> None:
    """四个可支付组合逐个走一遍真函数（"测试走过的链"——不走过等于没有那条链）。"""
    assert _amount_for(plan, cycle) == PLAN_PRICES[plan][cycle]


def test_free_plan_refuses_rather_than_creating_a_zero_order() -> None:
    """免费版不该进支付链路。原先 `_get_plan_amount` 对 FREE **返回 0**，
    而 0 在调用方那边正好是"没传金额时才查档位价"的那个哨兵值——
    两个 0 撞在一起，`?plan=free&amount=0` 会安静地生成一张 0 元订单。
    """
    with pytest.raises(HTTPException) as exc:
        _amount_for("free", "monthly")
    assert exc.value.status_code == 400
    assert "免费版" in str(exc.value.detail)


@pytest.mark.parametrize(
    "table",
    [
        {},                                 # 档位整个没配
        {"pro": {}},                        # 周期没配
        {"pro": {"monthly": 0}},            # 配成 0
        {"pro": {"monthly": -1}},           # 配成负数
        {"pro": {"monthly": "39.99"}},      # 配成字符串（`.get(..., 0)` 那种写法会把它原样当金额用）
    ],
)
def test_a_missing_or_bad_price_refuses_instead_of_charging_zero(
    monkeypatch, table: Dict
) -> None:
    """兜底值是这个洞的另一半：`.get(k, {}).get(c, 0)` 让"配置漂了"变成"静默收 0 元"。

    宁可在下单当场拒绝并把档位说出来，也不要一张看起来正常的 0 元订单。
    """
    monkeypatch.setattr(unified_payment, "plan_prices", lambda: table)
    with pytest.raises(HTTPException) as exc:
        _amount_for("pro", "monthly")
    assert exc.value.status_code == 400
    assert "pro/monthly" in str(exc.value.detail)


def test_the_service_reads_the_amount_from_exactly_one_place() -> None:
    """AST 封条：`create_payment` 里 `amount` 只被赋一次，且来源只能是 `_get_plan_amount`。

    为什么不能只靠上面那些单元测试：这次的病就在**赋值那一行**
    （`amount = payment_data.amount`），而它读起来完全合理。
    把"金额的来源"钉成结构，比钉"某个数值"更能挡住下一个人顺手改回去。
    """
    src = Path(unified_payment.__file__).resolve().read_text(encoding="utf-8")
    tree = ast.parse(src)
    fn = next(
        n for n in ast.walk(tree)
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == "create_payment"
    )
    assigned = [
        node for node in ast.walk(fn)
        if isinstance(node, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "amount" for t in node.targets)
    ]
    assert len(assigned) == 1, f"amount 被赋了 {len(assigned)} 次（只许来自定价函数）"
    assert isinstance(assigned[0].value, ast.Call), "amount 不是算出来的，是直接来的某个值"
    assert "_get_plan_amount" in ast.dump(assigned[0].value)
    # 按 **AST** 查"客户端金额流回服务层"，不按文本搜：本文件的注释里原样记着旧写法那一句，
    # 文本搜会把自己的历史记述判成违规（与官网下载链接那条同一课）。
    leaked = [
        node for node in ast.walk(fn)
        if isinstance(node, ast.Attribute)
        and node.attr == "amount"
        and isinstance(node.value, ast.Name)
        and node.value.id == "payment_data"
    ]
    assert not leaked, "payment_data.amount 又出现在服务层 ⇒ 客户端定价回来了"


# ═══════════════════════════════════════════════════════════
# C · 对外报价端点（官网显示的价格与收的钱必须是同一份）
# ═══════════════════════════════════════════════════════════


def _plans_client() -> TestClient:
    app = FastAPI()
    app.include_router(payments.router, prefix="/payment")
    return TestClient(app)


def test_the_plans_endpoint_is_public_and_carries_the_same_numbers() -> None:
    """无 token 也要能拿到价（官网定价页在登录之前），且数字与 `PLAN_PRICES` 逐字段相等。

    这条同时验"端点真的挂上了 router"——只写函数不挂路由，等于没有那条通路（本仓反复踩过）。
    """
    resp = _plans_client().get("/payment/plans")
    assert resp.status_code == 200, resp.text
    assert resp.json()["prices"] == PLAN_PRICES


def test_the_plans_endpoint_offers_no_feature_list() -> None:
    """报价端点**只出数字**。原先那份 `get_subscription_plans` 把价格与 features 绑在一起，
    而 features 里写着"批量导出""多用户协作"这种零实现的东西 ⇒ 一个没人读的编造产地。
    卖点该卖什么，等产品定完再加（上线清单 L1-1），不由报价端点代劳。
    """
    assert set(payment_schemas.PlanPricesResponse.model_fields) == {"prices"}


def test_get_subscription_plans_is_not_coming_back() -> None:
    """那条零读者、自带第二份价格、还写着不存在卖点的方法，删掉就不许改名回来。"""
    assert not hasattr(UnifiedPaymentService, "get_subscription_plans")
    tree = ast.parse(Path(unified_payment.__file__).resolve().read_text(encoding="utf-8"))
    names = {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
    assert "get_subscription_plans" not in names


# ═══════════════════════════════════════════════════════════
# D · 那份价格只有一个产地（跨前后端）
# ═══════════════════════════════════════════════════════════


def test_the_price_numbers_exist_in_exactly_one_backend_file() -> None:
    """扫 `backend/app` 全部 .py 的**数字字面量**（AST，不看注释）：
    39.99/399.99/99.99/999.99 只许出现在 `core/settings.py` 的默认值里。

    为什么按"文件"而不是按"次数"：这次的事故就是同一份数字在三个地方各写一遍，
    每处看起来都"只是兜底"，而它们谁也不代表真相。
    """
    hits: Dict[str, int] = {}
    for py in sorted(BACKEND_APP.rglob("*.py")):
        rel = py.relative_to(BACKEND_APP).as_posix()
        try:
            tree = ast.parse(py.read_text(encoding="utf-8"))
        except SyntaxError:  # pragma: no cover - 语法错的包根本进不了门禁
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, float):
                if node.value in WATCHED_PRICES:
                    hits[rel] = hits.get(rel, 0) + 1
    assert set(hits) == {PRICE_ORIGIN_FILE}, f"价格数字出现了第二个产地：{hits}"


def test_plan_prices_invents_no_number_of_its_own() -> None:
    """`plan_prices()` 的函数体里不许有任何数字字面量——它只能**转发**那份配置。

    这条与上一条是两头：上一条管"别在别处抄一份"，这一条管"别在取数的那一步偷偷兜底"。
    """
    tree = ast.parse(Path(unified_payment.__file__).resolve().read_text(encoding="utf-8"))
    fn = next(
        n for n in ast.walk(tree)
        if isinstance(n, ast.FunctionDef) and n.name == "plan_prices"
    )
    numbers = [
        node.value for node in ast.walk(fn)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float))
    ]
    assert not numbers, f"取价的那一步里出现了字面量 {numbers}：兜底值就是第二个产地"


def test_the_website_has_no_price_of_its_own() -> None:
    """前端（跨树封条，与 `release_gate` 读前端源码同一先例），三条都对着同一种形状——
    "页面自己拿一个数当价"：

    · 全局不许再有 `planPrices` 这种价目表常量；
    · 全局不许有 `monthly:/yearly:` 后面跟数字的字面量档位；
    · 三个和钱有关的文件里，取到价之后**不许用 `?? 数字` / `|| 数字` 兜底**
      （这次的事故有一半就是 `|| "0"`：拿不到真价时先塞一个看起来像价的数）。

    注释里的历史记述不算（判据管的是会被执行的东西）——与官网下载链接那条同一约定。
    """
    money_files = (
        "pages/PaymentPage.tsx",
        "pages/PricingPage.tsx",
        "components/ui/pricing-card.tsx",
    )
    web_src = _web_src_or_skip()
    offenders: List[str] = []
    for ts in sorted(list(web_src.rglob("*.ts")) + list(web_src.rglob("*.tsx"))):
        rel = ts.relative_to(web_src).as_posix()
        for line in _code_lines(ts.read_text(encoding="utf-8", errors="ignore")):
            if "planPrices" in line:
                offenders.append(f"{rel}: planPrices")
            if re.search(r"\b(?:monthly|yearly)\s*[:=]\s*[\"']?\d", line):
                offenders.append(f"{rel}: 档位价目表字面量 {line.strip()}")
            if rel in money_files and re.search(r"(?:\?\?|\|\|)\s*[\"']?\d", line):
                offenders.append(f"{rel}: 用字面量兜底取不到的价 {line.strip()}")
    assert not offenders, f"前端自己写了一份价格：{offenders}"


def test_the_money_pages_read_the_single_price_origin() -> None:
    """付款页与定价页都必须**真的调用** `getPlanPrices()` 取价（留着 import 不调用不算读了）。"""
    web_src = _web_src_or_skip()
    for rel in ("pages/PaymentPage.tsx", "pages/PricingPage.tsx"):
        text = (web_src / rel).read_text(encoding="utf-8")
        code = _code_lines_text(text)
        assert "getPlanPrices()" in code, (
            f"{rel} 不再调用服务端定价 ⇒ 它要么自带了一份，要么在显示猜的数"
        )
    page = (web_src / "pages/PaymentPage.tsx").read_text(encoding="utf-8")
    assert 'searchParams.get("amount")' not in _code_lines_text(page), "URL 里的金额又成了成交价"
