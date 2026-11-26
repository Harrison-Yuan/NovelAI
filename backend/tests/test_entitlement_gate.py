"""L1-1 权益判定点的挂点封条：`FEATURE_PLAN` 的每一项能力，都要有一条"关档位即不可用"的链走过。

为什么这套测试要在**收费日之前**写（`app/core/entitlements.py` 的 docstring 是同一条理由的另一半）：
今天的生产语义是 `FEATURE_PLAN` 全 FREE，判定点拦不到任何人。"放开收费 = 改那一行登记"
这句话要成立，前提是那一行下面有一条真闸——而"有闸"唯一的证法是：
把档位翻成 PRO、拿免费身份去打同一个入口，必须拿到 403。
没有这层证据，`FEATURE_PLAN` 就只是第 v4.7 撤掉的那批对外谎的又一版：
表里登记了能力，代码里没有任何东西按它办事。

三条形状纪律：

① **一项能力两个测试，且两头是同一条边**：(a) FREE 放行、(b) 关档位即 403 必须打
   **同一个挂点**。若 (a) 打端点、(b) 打函数内的 `check_feature`，测出来的是两条不存在的通路：
   端点上的闸被人删掉、函数里那个还活着，两套测试照样全绿。
② **未知能力名不许静默放行**（`feature_allowed` 的 KeyError 那条）：拼错一个字的判定点
   比没有判定点更坏——它看起来在工作。
③ **探针表与登记表双向对账**：`FEATURE_PLAN` 里多一项而这里没探针 ⇒ 红（登记了没做闸）；
   这里多一项而登记表里没有 ⇒ 也红（探针在替一条不存在的闸背书）。

落点选择（哪些能力是 HTTP 端点、哪些是进程内判定）记在下面两张表旁边。
WebSocket 今天不存在：`ws_agent.py` 的 AI 写作助手入口是 `POST /chat`（SSE）与
`GET /chat/history`，两处都挂了 FastAPI 依赖，所以这里走 HTTP 那一张表。

夹具隔离：作品目录一律 `tmp_path`，`project_context` 用 monkeypatch 指过去
（与 `test_style_baseline.py` 的 `steady_book`、`test_chapter_endpoints.py` 的 `project` 同法）。
本仓的测试绝不许写真实的 `~/.novelai`：`conftest.py` 已把 `USER_DATA_DIR` 整个挪进临时目录。
"""

import asyncio
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Callable, Dict

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.api.deps import get_current_user
from app.core import entitlements
from app.main import create_app
from app.schemas.payment import SubscriptionPlan
from app.services.project.project_context import project_context
from app.services.project.project_manager import ProjectManager
from app.services.style import style_snapshot
from app.tools.atomic.relationship_tools import _read_relationships_fn
from app.tools.knowledge.structure_analysis_tool import analyze_structure

WORK_ID = "gate0001"

#: 登记表里的每一项都必须在这里有一条探针，反过来也一样（对账见文件末尾那条结构测试）。
GATED_FEATURES = sorted(entitlements.FEATURE_PLAN)


# ═══════════════════════════════════════════════════════════
# 夹具
# ═══════════════════════════════════════════════════════════


@pytest.fixture
def work(tmp_path, monkeypatch) -> Path:
    """一部真作品（盘上有 project.json），并把它设成"当前打开的作品"。

    角色/伏笔/冲突/世界观/大纲这些面板读的是**世界圣经文件**，图谱与版本读的是
    L1 与版本目录，案头的会话列表扫的是 `agent/events/`——它们只要求"有一个作品目录"。
    这里 patch 的是 `_current_project_path` 那一格状态本身，不是 `get_project_path` 这个方法：
    `project_context` 内部（`list_chat_sessions` 等）读的就是这个字段，
    只换方法会让一部分入口看见的作品与另一部分不是同一部（那测的就不是同一条边）。
    这里也不走 HTTP 建作品：建作品本身就是「本地作品存储」那条链，
    夹具借它建作品，等于让一半测试的前置依赖另一条链的结论。
    """
    root = tmp_path / "projects" / WORK_ID
    assert ProjectManager.create_project(str(root), WORK_ID, "闸门测试书", "")
    monkeypatch.setattr(project_context, "_current_project_path", root)
    return root


@pytest.fixture
def client(monkeypatch, work) -> TestClient:
    """桌面角色 + 跑过 startup 的 TestClient。

    必须进 `with`：`setup_db()` 建表（`/api/project/list` 要查绑定表，
    `get_optional_current_user` 要播种本地镜像用户）。
    鉴权是覆盖掉的：权益判定与鉴权是两条独立的闸，混在一起就分不清 403 是哪一道给的
    （覆盖写法与 `test_model_key_leak.py:94` 同一条）。
    """
    monkeypatch.setattr("app.main.ROLE", "desktop")
    app = create_app()
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=1)
    with TestClient(app) as gate_client:
        yield gate_client


# ═══════════════════════════════════════════════════════════
# 探针：每项能力**一个**挂点（(a) 与 (b) 共用它）
# ═══════════════════════════════════════════════════════════

#: HTTP 挂点。每项能力都同时挂了该能力域的读与写端点，探针挑**读**的那一条：
#: 它不写盘，(a)(b) 两次调用打的才真是同一条边而不会互相改状态。
HTTP_PROBES: Dict[str, Callable[[TestClient, Path], Any]] = {
    # 作品库的读面（写面 /open、/create、/import-txt 挂的是同一个能力名）
    "本地作品存储": lambda c, w: c.get("/api/project/list"),
    "角色与设定管理": lambda c, w: c.get("/api/characters/list"),
    "伏笔与冲突追踪": lambda c, w: c.get("/api/foreshadowing", params={"project_path": str(w)}),
    "世界观与力量体系": lambda c, w: c.get(
        "/api/worldbuilding/power-systems", params={"project_path": str(w)}
    ),
    "章节版本历史与回退": lambda c, w: c.get(
        "/api/project/chapter/versions", params={"chapter_id": "chapter_00001"}
    ),
    "快速起名": lambda c, w: c.post(
        "/api/name-generator/random-surname",
        json={"location": "中国", "surname_type": "single"},
    ),
    "大纲管理与模板导入": lambda c, w: c.get("/api/outline/templates"),
    # 案头的读面（写面 POST /api/ws-agent/chat 挂的是同一个能力名）
    "AI 写作助手": lambda c, w: c.get("/api/ws-agent/chat/history", params={"limit": 1}),
}

#: 进程内挂点：这几项能力没有独立 HTTP 入口——两项是 agent 工具（产出进对话），
#: 一项是注入给模型、并在使用它的那一帧摊给作者看的投影。探针直接调那个入口函数。
CALL_PROBES: Dict[str, Callable[[Path], Any]] = {
    "结构与节奏分析": lambda w: asyncio.run(analyze_structure()),
    "文风基线测量": lambda w: style_snapshot(w),
    # 关系/势力：图谱界面删掉之后只剩 agent 的只读工具，没有 HTTP 面可打。
    "人物关系与势力管理": lambda w: asyncio.run(_read_relationships_fn(subject="不存在的人")),
}


def denied_text(response) -> str:
    """被拦时对外那句话。

    全仓的 HTTP 异常都过 `app/core/exceptions.py::http_exception_handler`，
    它把 `HTTPException.detail` 换名成 `message` 字段递出去（`_denied` 写的那一句
    一个字不丢）。测试按**真正送达客户端的那一份**断，不去断一个已经被处理器
    转换过的中间对象。
    """
    body = response.json()
    assert body["code"] == response.status_code, f"错误响应体与状态码不符：{body}"
    return str(body["message"])


# ═══════════════════════════════════════════════════════════
# (a) 现状放行：FREE 档位打得开
# ═══════════════════════════════════════════════════════════


@pytest.mark.parametrize("feature", sorted(HTTP_PROBES))
def test_free_plan_serves_the_endpoint(
    feature: str, client: TestClient, work: Path
) -> None:
    """FREE 档位下这条入口必须**通**（200）。

    断 200 而不是断"非 403"：非 403 会被 404 骗过去——路径漂了、端点删了，
    这条照样绿，而它下面那句"这条闸真拦得住"就成了空话。
    """
    response = HTTP_PROBES[feature](client, work)

    assert response.status_code == 200, (
        f"FREE 档位下 {feature} 的入口没通：{response.status_code} {response.text[:200]}"
    )


@pytest.mark.parametrize("feature", sorted(CALL_PROBES))
def test_free_plan_serves_the_in_process_entry(feature: str, work: Path) -> None:
    """进程内挂点在 FREE 档位下不抛。抛任何异常都算这条红（包括 HTTPException）。"""
    CALL_PROBES[feature](work)


# ═══════════════════════════════════════════════════════════
# (b) 关档位即不可用：同一个挂点翻成 PRO 后必须 403
# ═══════════════════════════════════════════════════════════


@pytest.mark.parametrize("feature", sorted(HTTP_PROBES))
def test_lowered_plan_denies_the_endpoint(
    feature: str, client: TestClient, work: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """把这一项的最低档位翻成 PRO，而账号今天本来就是 FREE ⇒ 同一个入口必须 403。

    翻的是 `FEATURE_PLAN` 那一行（`monkeypatch.setitem`，测后自动恢复），
    翻的不是 `current_plan()`：把用户升成 PRO 再打入口证明不了任何事——
    这一格要证的恰恰是**没付费的那个身份打不开**。
    """
    monkeypatch.setitem(entitlements.FEATURE_PLAN, feature, SubscriptionPlan.PRO)
    assert entitlements.current_plan() is SubscriptionPlan.FREE, (
        "current_plan 不再是恒 FREE：第 3 步（离线许可）已就位，"
        "这条测试的前提（档位不足）要换成「没有许可证」那一族写法，别让它空转"
    )

    response = HTTP_PROBES[feature](client, work)

    assert response.status_code == 403, (
        f"{feature} 翻成 PRO 之后仍然放行（判定点没办事）：{response.status_code}"
    )
    message = denied_text(response)
    assert feature in message, f"403 了但没说清是哪项能力没解锁：{message}"


@pytest.mark.parametrize("feature", sorted(CALL_PROBES))
def test_lowered_plan_denies_the_in_process_entry(
    feature: str, work: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """进程内挂点同一条边：被降档之后 `check_feature` 抛 HTTPException(403)。"""
    monkeypatch.setitem(entitlements.FEATURE_PLAN, feature, SubscriptionPlan.PRO)
    assert entitlements.current_plan() is SubscriptionPlan.FREE

    with pytest.raises(HTTPException) as exc:
        CALL_PROBES[feature](work)

    assert exc.value.status_code == 403, (
        f"{feature} 被拦成了 {exc.value.status_code}：判定点对外只许说 403"
    )
    assert feature in str(exc.value.detail), f"被拦时没点名能力：{exc.value.detail}"


# ═══════════════════════════════════════════════════════════
# 判定点自己的两条
# ═══════════════════════════════════════════════════════════


def test_unknown_feature_name_is_a_keyerror_not_a_pass() -> None:
    """拼错的能力名必须炸，不许当成"不限制"放过（否则判定点静默退化成装饰品）。"""
    with pytest.raises(KeyError):
        entitlements.feature_allowed("角色与设定管理 ", SubscriptionPlan.ENTERPRISE)

    with pytest.raises(KeyError):
        entitlements.check_feature("结构与节奏分析　")

    # 注册期同理：挂点名字写错在 import/启动那一刻就炸，而不是等到第一次被拒时
    with pytest.raises(KeyError):
        entitlements.require_feature("快速起明")


def test_probe_tables_reconcile_the_registry() -> None:
    """两套探针合起来必须**正好**覆盖 `FEATURE_PLAN`，一个不多一个不少。

    单向"每项都能找到探针"会放过两类事：登记表多了能力（新能力登记了却没闸）、
    探针表多了能力（闸挂在一条已经不属于收费射程的链上）。
    """
    covered = set(HTTP_PROBES) | set(CALL_PROBES)
    assert covered == set(GATED_FEATURES), (
        f"探针表与 FEATURE_PLAN 不对账：只登记没挂闸 {sorted(set(GATED_FEATURES) - covered)} / "
        f"探针替不存在的闸背书 {sorted(covered - set(GATED_FEATURES))}"
    )
    assert not (set(HTTP_PROBES) & set(CALL_PROBES)), "同一项能力不许有两条判定形状"
