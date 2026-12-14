"""幂等（L1-4，v4.3）：一次付款意图只能有一张订单。

登记的原文是"`unified_payment.py:74` 用 `order_id.like(f\"%{key}%\")`，而订单号是
`AINovel_{key}_{timestamp}` ⇒ 命中的是『任意一次同 key 的历史订单』，且 key 被拼进订单号本身。
这不是幂等，是模糊去重"。**本轮读码时它比原文更糟**，两处都在"静默"那一侧：

```
端点（改前）  : if not idempotency_key: idempotency_key = uuid.uuid4().hex[:16]
服务层（改前）: order_id LIKE '%key%' 命中 → return {..., "payment_url": ""}
官网（改前）  : if (paymentData.payment_url) 跳转 else "无法获取支付链接，请稍后再试"
              catch (err) { err instanceof Error ? err.message : "支付过程中出现错误" }
```
⇒ ① **今天所有真实流量都没带键**（`api/payment.ts` 从来没设过这个 header），而服务端"贴心地"
   伪造一个 ⇒ 每次都是新订单 ⇒ 双击/网络重试就是**两张可支付的 PENDING 订单**，重复扣款在账面上是静默的；
   ② 真带了键，命中后返回空链接，界面提示的是"稍后再试"——**订单其实已经存在**，指引方向正好相反；
   ③ 后端就算说人话，前端那个 `err instanceof Error` 也会把它换成"支付过程中出现错误"
      （fetchClient 只读 `message`，而 FastAPI 的正文是 `detail`）。

修法与 L1-2 同一条律：**拆通路，不是加校验**——键必填且服务端不代生成、查找按等值、
订单号由 (user, key) 确定性导出（时间戳正是"一个 key 对多张订单"的成因），
命中就说"已存在 + 状态"（409），并发撞唯一约束也归到同一个 409 而不是 500。
"""

import ast
import asyncio
import os
import re
import subprocess
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict, List

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import models
from app.api.deps import get_current_user_id
from app.api.endpoints import payments
from app.db.session import get_db
from app.schemas import payment as payment_schemas
from app.services import unified_payment
from app.services.unified_payment import IDEMPOTENCY_KEY_RE, UnifiedPaymentService

ROOT = Path(__file__).resolve().parents[2]
FRONTEND_WEB = Path(os.environ.get("NOVELAI_WEB_ROOT") or (ROOT / "frontend-web")) / "src"

USER = 42
KEY = "abcd1234"

_COMMENT_PREFIXES = ("//", "*", "/*", "*/", "{/*", "<!--")


class _FakeProvider:
    """假支付渠道：真 SDK 要凭据和网络，这条链要验的是**我们这一侧**的语义。"""

    def __init__(self) -> None:
        self.calls: List[Dict[str, Any]] = []

    async def create_payment(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(
            success=True, payment_url="https://pay.example.test/checkout", error_message=None
        )


@pytest.fixture()
def session():
    """真 sqlite 会话（内存库）。

    只建 payments + subscriptions 两张表：`user_id` 的 FK 指向没建的 users，
    而 SQLite 默认不强制外键 ⇒ 这里要的不是参照完整性，是**唯一约束真的在**
    （幂等的并发兜底靠它，见 test_a_concurrent_duplicate…）。

    ⚠️ `check_same_thread=False` + `StaticPool` 不是可有可无的样板：TestClient 会在**另一个线程**
    里跑端点，而内存库默认绑死在创建它的线程上 ⇒ 第一次 HTTP 测试直接 500，
    看上去像被测代码坏了（验证工具第八条：先怀疑测量工具）。`StaticPool` 还保证
    所有连接看到的是**同一个**内存库，否则每个连接各建各的表、断言查的是空表。
    """
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    models.Base.metadata.create_all(
        engine, tables=[models.Payment.__table__, models.Subscription.__table__]
    )
    maker = sessionmaker(bind=engine)
    db = maker()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture()
def provider(monkeypatch: pytest.MonkeyPatch) -> _FakeProvider:
    fake = _FakeProvider()
    monkeypatch.setattr(unified_payment.PaymentFactory, "get_provider", lambda name: fake)
    return fake


def _body(plan: str = "pro", cycle: str = "monthly") -> payment_schemas.PaymentCreate:
    return payment_schemas.PaymentCreate(
        payment_method=payment_schemas.PaymentMethod.ALIPAY,
        return_url="https://site.test/payment/callback",
        billing_cycle=payment_schemas.BillingCycle(cycle),
        plan=payment_schemas.SubscriptionPlan(plan),
    )


def _create(db, key: str = KEY) -> Dict[str, Any]:
    """同步调用（本仓的既有形状：`asyncio.run`，不依赖 pytest-asyncio 的 auto 模式）。"""
    return asyncio.run(
        UnifiedPaymentService(db).create_payment(USER, _body(), idempotency_key=key)
    )


def _rows(db) -> List[models.Payment]:
    db.rollback()  # 清掉被拒请求留下的事务
    return db.query(models.Payment).all()


# ═══════════════════════════════════════════════════════════
# A · 键必填：服务端不代替客户端决定"这两次请求是不是同一件事"
# ═══════════════════════════════════════════════════════════


@pytest.mark.parametrize("bad", [None, "", "short", "has space", "x" * 33, "bad/key"])
def test_a_bad_or_missing_key_is_refused_and_leaves_nothing_behind(
    session, provider, bad
) -> None:
    """阳性对照 + **落盘校验**：不能只证明"抛了异常"，要证明库里一行都没多。

    被拒的下单如果留下 PENDING 订单或待激活订阅，那"拒绝"本身就是新的脏数据来源。
    """
    with pytest.raises(HTTPException) as exc:
        _create(session, key=bad)
    assert exc.value.status_code == 400
    assert "X-Idempotency-Key" in str(exc.value.detail)
    assert _rows(session) == []
    assert session.query(models.Subscription).all() == []
    assert provider.calls == [], "被拒的请求不该已经打到支付渠道"


def test_the_key_shape_is_named_not_loosened() -> None:
    """键的**形状**要钉内容：把正则放宽成 `.*` 等于回到"任意字符串编进支付单号"。"""
    assert IDEMPOTENCY_KEY_RE.pattern == "[A-Za-z0-9_-]{8,32}"


def test_the_endpoint_does_not_fabricate_a_key() -> None:
    """这条直接对着改前那行 `idempotency_key = uuid.uuid4().hex[:16]`。

    伪造的键**下次不会再出现** ⇒ 幂等检查永远 miss ⇒ 代码里像有防重复，实际上一次都没有防住；
    而它比"没有幂等检查"更坏，因为读代码的人会以为已经有了（本仓反复踩的"存在即信任"）。
    """
    src = Path(payments.__file__).resolve().read_text(encoding="utf-8")
    tree = ast.parse(src)
    endpoint = next(
        n for n in ast.walk(tree)
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == "create_payment"
    )
    assigned = [
        node for node in ast.walk(endpoint)
        if isinstance(node, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "idempotency_key" for t in node.targets)
    ]
    assert not assigned, f"端点又自己给幂等键赋值了：{[ast.unparse(a) for a in assigned]}"


# ═══════════════════════════════════════════════════════════
# B · 同键一单、异键异单，且查找是等值不是模糊
# ═══════════════════════════════════════════════════════════


def test_the_same_key_creates_exactly_one_order(session, provider) -> None:
    """真链走一遍：同 key 第二次必须撞回来，而且库里**只有一张**订单、一条订阅。

    这条是"重复扣款"的正面防线：改前它压根走不到（没人带键，而服务端伪造的键每次都不同）。
    """
    first = _create(session)
    assert first["order_id"] == f"AINovel_{USER}_{KEY}"

    with pytest.raises(HTTPException) as exc:
        _create(session)
    assert exc.value.status_code == 409
    rows = _rows(session)
    assert len(rows) == 1, f"同键下了 {len(rows)} 张订单"
    assert session.query(models.Subscription).count() == 1
    assert len(provider.calls) == 1, "重复请求不该再向支付渠道要一次链接"


def test_a_different_key_is_a_different_payment_intent(session, provider) -> None:
    """反向对照：换键就该是新订单。

    少了这一条，"幂等"会被做成"一个人只能下一单"——那也是静默错误，只是方向相反。
    """
    _create(session, key="keyone01")
    second = _create(session, key="keytwo02")
    assert second["order_id"] == f"AINovel_{USER}_keytwo02"
    assert len(_rows(session)) == 2


def test_a_substring_key_is_not_mistaken_for_the_same_order(session, provider) -> None:
    """阳性对照，专打 `LIKE '%key%'` 那种模糊去重：一个是另一个子串的两个键必须是**两件事**。

    改前：先下 `BBBBBBBB1`，再下 `BBBBBBBB` ⇒ `order_id LIKE '%BBBBBBBB%'` 命中前一张单号，
    于是第二次请求拿到的是"已存在 + 空支付链接"——用户换了个套餐重下也被当成重复。
    等值查找之后这条不可能发生。
    """
    _create(session, key="BBBBBBBB1")
    second = _create(session, key="BBBBBBBB")
    assert second["order_id"] == f"AINovel_{USER}_BBBBBBBB"
    assert len(_rows(session)) == 2


def test_the_lookup_is_exact_not_a_substring_match() -> None:
    """AST 封条：服务层里不许再出现 `.like(`（模糊匹配是这一格的病名）。"""
    src = Path(unified_payment.__file__).resolve().read_text(encoding="utf-8")
    tree = ast.parse(src)
    fn = next(
        n for n in ast.walk(tree)
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == "create_payment"
    )
    likes = [
        node for node in ast.walk(fn)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "like"
    ]
    assert not likes, "幂等查找又变成子串匹配了"


def test_the_order_id_is_deterministic_from_user_and_key(session, provider) -> None:
    """订单号里**不许有请求时刻**——它是"一个键对多张订单"的成因。"""
    svc = UnifiedPaymentService(session)
    assert svc._order_id_for(USER, KEY) == f"AINovel_{USER}_{KEY}"
    assert svc._order_id_for(USER, KEY) == svc._order_id_for(USER, KEY)


def test_the_unique_constraint_is_still_there() -> None:
    """幂等的并发兜底是 `payments.order_id` 上的唯一约束，这条判据钉它还在。

    为什么要单独钉：查得到"已存在"与插不进去"已存在"是两件事，
    两个同时到达的请求只有唯一约束能分开——哪天有人把它去掉，上面的并发测试会静默通过。
    """
    col = models.Payment.__table__.c["order_id"]
    assert col.unique is True and col.nullable is False


class _BlindSession:
    """让"先查有没有"永远回答没有：模拟两个同 key 的请求同时过了那道查询。"""

    def __init__(self, real) -> None:
        self._real = real

    def query(self, *args, **kwargs):
        # 真的构造一次再丢掉结果：查询形状要是坏了，这里就该当场炸，而不是被「装看不见」盖住。
        self._real.query(*args, **kwargs)

        class _Blind:
            def filter(self, *_a, **_k):
                return self

            def first(self):
                return None

        return _Blind()

    def __getattr__(self, name):
        return getattr(self._real, name)


def test_a_concurrent_duplicate_says_conflict_not_internal_error(
    session, provider
) -> None:
    """撞唯一约束要归到同一个 409，而不是落到端点那个 `except Exception` ⇒ 500"创建支付失败"。

    两个说法给用户的下一步完全不同：一个说"这单已经在，去查状态"，一个说"稍后再试"——
    而"稍后再试"会让人再点一次，正好撞上同一张单。这就是"错误也说人话"要钉的东西。
    """
    _create(session)
    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            UnifiedPaymentService(_BlindSession(session)).create_payment(
                USER, _body(), idempotency_key=KEY
            )
        )
    assert exc.value.status_code == 409
    assert "另一条请求" in str(exc.value.detail)
    assert len(_rows(session)) == 1


# ═══════════════════════════════════════════════════════════
# C · HTTP 那一头：缺键当场 400（真路由、真请求）
# ═══════════════════════════════════════════════════════════


def _http_client(session, provider) -> TestClient:
    app = FastAPI()
    app.include_router(payments.router, prefix="/payment")
    app.dependency_overrides[get_current_user_id] = lambda: USER
    app.dependency_overrides[get_db] = lambda: session
    return TestClient(app)


def test_the_api_refuses_a_request_without_the_key(session, provider) -> None:
    client = _http_client(session, provider)
    resp = client.post("/payment/create", json={
        "payment_method": "alipay",
        "return_url": "https://site.test/payment/callback",
        "billing_cycle": "monthly",
        "plan": "pro",
    })
    assert resp.status_code == 400, resp.text
    assert "X-Idempotency-Key" in resp.json()["detail"]
    assert _rows(session) == []


def test_the_api_accepts_a_key_and_rejects_a_replay(session, provider) -> None:
    """带键 ⇒ 200 + 真链接；同键重放 ⇒ 409 且**没有空 payment_url 这种响应**。"""
    client = _http_client(session, provider)
    payload = {
        "payment_method": "alipay",
        "return_url": "https://site.test/payment/callback",
        "billing_cycle": "monthly",
        "plan": "pro",
    }
    headers = {"X-Idempotency-Key": KEY}
    first = client.post("/payment/create", json=payload, headers=headers)
    assert first.status_code == 200, first.text
    assert first.json()["payment_url"] == "https://pay.example.test/checkout"

    replay = client.post("/payment/create", json=payload, headers=headers)
    assert replay.status_code == 409
    assert replay.json()["detail"].startswith("这个付款意图已经下过单了")


# ═══════════════════════════════════════════════════════════
# D · 前端这一头（跨树封条）
# ═══════════════════════════════════════════════════════════


def _frontend_code(rel: str) -> str:
    # 官网源码 2026-12-14 起不由本仓提供（`/frontend-web/` 已忽略）：这条判不了，不是通过。
    # 判"提不提供"不只看目录在不在——摘出索引后盘上还剩几枚残留文件，半棵树只会报假红。
    ok = FRONTEND_WEB.is_dir()
    if ok and not os.environ.get("NOVELAI_WEB_ROOT"):
        tracked = subprocess.run(
            ["git", "ls-files", "--", "frontend-web/src"],
            cwd=ROOT, capture_output=True, text=True,
            encoding="utf-8", errors="replace",
        )
        ok = tracked.returncode == 0 and bool(tracked.stdout.strip())
    if not ok:
        pytest.skip(
            f"官网源码不由本仓提供（2026-12-14 起 `/frontend-web/` 已忽略，现在找的是 {FRONTEND_WEB}）"
            " ⇒ 前端这一头判不了，**不是通过**；"
            "要跑它：`NOVELAI_WEB_ROOT=<官网 checkout> pytest …`"
        )
    text = (FRONTEND_WEB / rel).read_text(encoding="utf-8")
    return "\n".join(
        ln for ln in text.splitlines() if not ln.strip().startswith(_COMMENT_PREFIXES)
    )


def test_the_website_sends_an_idempotency_key() -> None:
    """官网必须带键——否则服务端这条判据永远走不到（"没人走的通路等于没有那条通路"）。

    这里钉的是**签名形状**：第二个参数必须是必填的 `idempotencyKey: string`。
    变成可选（`?:` 或给个默认值）就等于"调用方可以不传"，而今天所有调用方都不会传——
    那条通路一旦重新空出来，服务端的必填校验就是唯一还在挡着的东西。
    """
    api = _frontend_code("api/payment.ts")
    assert "X-Idempotency-Key" in api
    assert re.search(
        r"createPayment\s*=\s*async\s*\(\s*data: CreatePaymentRequest,\s*"
        r"idempotencyKey: string,\s*\)",
        api,
    ), "createPayment 的第二个参数（幂等键）不见了或变成可选：那等于可以不传"


def test_the_payment_page_reuses_one_key_per_intent() -> None:
    """键必须在**页面加载时**取一次、整页复用。

    写成点击时现生成 ⇒ 每次点击一个新键 ⇒ 幂等当场失效，而且接口调用完全合法、没有任何东西会红——
    这正是这次那条"服务端伪造键"的同族形状。
    """
    page = _frontend_code("pages/PaymentPage.tsx")
    assert "useState(createIdempotencyKey)" in page, "幂等键不再是每次页面加载取一次"
    handler = page.split("async function handlePayment", 1)[-1].split("const payMethods", 1)[0]
    assert "createIdempotencyKey()" not in handler, "键不能在一次点击里现生成"


def test_the_client_surfaces_what_the_backend_actually_said() -> None:
    """`fetchClient` 必须读 FastAPI 的 `detail`：否则后端每一句人话到界面上都变成套话。

    这条本来不在计划里——是写完 409 之后才撞出来的：后端把"这单已经在了"讲得再清楚，
    前端 `err instanceof Error ? err.message : …` 加一句只读 `message` 的取值，
    也会把它换成"支付过程中出现错误"。**说人话的链路要在每一头都通**。
    """
    client = _frontend_code("utils/fetchClient.ts")
    assert "responseData?.detail" in client, "HTTP 错误正文里的 detail 没被读出来"
    page = _frontend_code("pages/PaymentPage.tsx")
    assert "err instanceof Error" not in page, "错误对象不是 Error 实例时，后端那句话会被丢掉"
