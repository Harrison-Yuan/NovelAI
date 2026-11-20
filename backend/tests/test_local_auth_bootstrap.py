"""本地鉴权的那一行用户，以及安全中间件"异常就把请求再跑一遍"的账。

起因（2026-09-03 01:22:49 的真日志）：
    UNIQUE constraint failed: users.email
    [SQL: INSERT INTO users (email, password, name, ...) VALUES ('local@local.dev', ...)]
    → POST /api/project/open 500 Internal Server Error
用户看到的是"作品打不开"。抛异常的位置是鉴权依赖 `get_optional_current_user`：
本地模式下它"先查后插"地播种镜像用户，而查与插之间还夹着一次 ~100ms 的 argon2 哈希 ——
开机那一瞬前端会同时打好几个鉴权请求，撞在 users.email 的 UNIQUE 索引上只是时间问题。
撞上去本该是好消息（别人已经建好了我要的那一行），不该是 500。

同一条日志还暴露了第二件事：这个异常先被 SecurityMiddleware.dispatch 记下，
紧接着又被全局处理器记了一遍 —— 因为它的 except 分支写了 `return await call_next(request)`，
把整个请求（含全部写入）执行了两遍。
"""

import asyncio

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api import deps
from app.api.deps import LOCAL_USER_EMAIL, ensure_local_user
from app.middlewares.security_middleware import SecurityMiddleware
from app.models import Base, User


@pytest.fixture
def db():
    """一个只含 users 表的独立内存库（不碰 SessionLocal 指向的那份）"""
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine, tables=[User.__table__])
    session = sessionmaker(bind=engine)()
    yield session
    session.close()


def count_users(session) -> int:
    return session.execute(select(func.count()).select_from(User.__table__)).scalar_one()


class _BlindOwner:
    """前 N 次"读"返回空，模拟并发窗口里读到旧快照的那一方"""

    def __init__(self, misses: int):
        self.left = misses

    def consume(self) -> bool:
        if self.left > 0:
            self.left -= 1
            return True
        return False


class _BlindQuery:
    def __init__(self, real_query, owner: _BlindOwner):
        self._real = real_query
        self._owner = owner

    def filter(self, *args, **kwargs):
        return _BlindQuery(self._real.filter(*args, **kwargs), self._owner)

    def first(self):
        if self._owner.consume():
            return None
        return self._real.first()


class _BlindSession:
    """query() 前 N 次查不到东西，其余操作全部转发给真 session（add/commit/rollback…）"""

    def __init__(self, real, misses: int):
        self._real = real
        self._owner = _BlindOwner(misses)

    def query(self, *args, **kwargs):
        return _BlindQuery(self._real.query(*args, **kwargs), self._owner)

    def __getattr__(self, name):
        return getattr(self._real, name)


# ==================== 1. 播种本身是幂等的 ====================


def test_ensure_local_user_creates_then_reuses(db):
    first = ensure_local_user(db)

    assert first.id is not None and first.email == LOCAL_USER_EMAIL
    assert count_users(db) == 1

    again = ensure_local_user(db)
    assert again.id == first.id
    assert count_users(db) == 1  # 第二次调用一个字节都不该写


# ==================== 2. 撞上 UNIQUE 不再变 500 ====================


def test_conflict_with_concurrent_creator_reuses_the_row(db):
    """并发对手先建好了那一行，而我方第一次查询看不见它 → 必须复用，而不是抛 IntegrityError。"""
    real_row = ensure_local_user(db)
    db.expunge_all()

    got = ensure_local_user(_BlindSession(db, misses=1))

    assert got.id == real_row.id
    assert count_users(db) == 1


def test_conflict_without_a_readable_row_fails_loudly(db):
    """冲突却又读不到任何一行 = 库本身不对。这种情况要炸得明白，不能静默造一个假用户。"""
    ensure_local_user(db)
    db.expunge_all()

    with pytest.raises(RuntimeError) as exc:
        ensure_local_user(_BlindSession(db, misses=2))

    assert LOCAL_USER_EMAIL in str(exc.value)


def test_verify_token_in_local_mode_ignores_the_token(db, monkeypatch):
    """本地模式：token 存在即映射到镜像用户。它现在只是 ensure_local_user 的一层皮。"""
    monkeypatch.setattr(deps, "ENV", "development")

    user = deps._verify_token("whatever", db)

    assert user.email == LOCAL_USER_EMAIL
    assert count_users(db) == 1


def test_missing_token_in_local_mode_maps_to_the_local_user(db, monkeypatch):
    """本地未登录也得能写稿：没有 Authorization 头不是 401，而是本地镜像用户。

    2026-11-18 的真事：本地没登录时 `POST /api/outline/entry` 答
    401「无效的身份验证凭据」，画布上那一次拖动就这么丢了。
    """
    monkeypatch.setattr(deps, "ENV", "development")

    user = deps.get_current_user(_FakeRequest(), db)

    assert user.email == LOCAL_USER_EMAIL
    assert count_users(db) == 1


def test_missing_token_outside_local_mode_is_still_rejected(db, monkeypatch):
    """非本地形态不跟着放宽：没有 token 仍然 401。"""
    monkeypatch.setattr(deps, "ENV", "production")

    with pytest.raises(HTTPException) as exc:
        deps.get_current_user(_FakeRequest(), db)

    assert exc.value.status_code == 401
    assert count_users(db) == 0


def test_local_mode_maps_no_token_and_a_stale_token_to_the_same_user(db, monkeypatch):
    """本地形态的两条入口必须落在**同一个**用户上：没 token 与带旧 token 不许一处认一处不认。

    `get_current_user` 的注释写着"这与 `_verify_token` 是同一档信任"，而这句话今天是靠两个
    分支各写一遍维持的——两处各写一遍迟早会漂（本仓在 `bearer_from_authorization` 那里记的就是
    这条律）。漂开的那个症状不是崩，是**登录过的客户端反而 401、没登录的照样能写稿**：
    桌面端一登录就带上旧 token，那一次拖动又丢了，而这次连"未登录"这个提示都没有。

    变异读数（两次，都是本机实跑）：
    · 撤掉 `_verify_token` 里 `if ENV == "development": return ensure_local_user(db)` 那两行
      ⇒ **2 failed**：本条与 `test_verify_token_in_local_mode_ignores_the_token` 同时红；
    · 只让**带 token 的那一条**收紧（本地形态下对某一个 token 单独 401）
      ⇒ **恰本条红**，上面三条照绿 —— 这一发才是它存在的理由：两条入口各测一半的测试已经有了，
      把它们**对上**的只有这一条。
    """
    monkeypatch.setattr(deps, "ENV", "development")

    anonymous = deps.get_current_user(_FakeRequest(), db)
    stale = _FakeRequest()
    stale.headers = {"Authorization": "Bearer stale-or-expired"}
    with_token = deps.get_current_user(stale, db)

    assert with_token.id == anonymous.id
    assert count_users(db) == 1, "两条入口各自播种了一次镜像用户"


# ==================== 3. 安全中间件不得把请求跑两遍 ====================


class _FakeRequest:
    def __init__(self, query_params=None, path="/api/project/open", client="127.0.0.1"):
        self.query_params = query_params or {}
        self.url = type("Url", (), {"path": path})()
        self.headers = {}
        self.client = type("Client", (), {"host": client})() if client else None


def test_business_exception_is_not_retried_by_the_middleware():
    calls = []

    async def call_next(_req):
        calls.append(1)
        raise RuntimeError("业务炸了")

    with pytest.raises(RuntimeError):
        asyncio.run(SecurityMiddleware(app=None).dispatch(_FakeRequest(), call_next))

    assert len(calls) == 1, "请求被中间件重复执行 —— 每一次重复都是一次额外的写入"


def test_check_failure_still_serves_the_request_once():
    """检查自身出错（这里用没有 client 的 scope 触发 AttributeError）→ 放行且只跑一次。"""
    calls = []

    async def call_next(_req):
        calls.append(1)
        return "OK"

    mw = SecurityMiddleware(app=None)
    resp = asyncio.run(
        mw.dispatch(_FakeRequest(client=None, query_params={"page": "abc"}), call_next)
    )

    assert resp == "OK" and calls == [1]


def test_suspicious_param_short_circuits_without_calling_the_app():
    async def call_next(_req):
        raise AssertionError("被拦下的请求不该继续往下走")

    resp = asyncio.run(
        SecurityMiddleware(app=None).dispatch(_FakeRequest(query_params={"page": "1 OR 1=1"}), call_next)
    )

    assert resp.status_code == 400


def test_clean_request_passes_through_once():
    calls = []

    async def call_next(_req):
        calls.append(1)
        return "OK"

    resp = asyncio.run(
        SecurityMiddleware(app=None).dispatch(_FakeRequest(query_params={"project_path": "/tmp/x"}), call_next)
    )

    assert resp == "OK" and calls == [1]


def test_dispatch_source_calls_next_exactly_once():
    """结构约束：dispatch 里只允许一次 call_next（防止那个 except 分支被改回来）。

    用 ast 数真正的调用，不是字符串出现次数 —— 那段解释性 docstring 里也提到了旧代码。
    """
    import ast
    import inspect
    import textwrap

    tree = ast.parse(textwrap.dedent(inspect.getsource(SecurityMiddleware.dispatch)))
    calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "call_next"
    ]

    assert len(calls) == 1, f"dispatch 里 call_next 被调用了 {len(calls)} 次"
