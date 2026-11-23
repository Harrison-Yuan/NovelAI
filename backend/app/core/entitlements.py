"""权益判定点（L1-1 · 决策⑥第 2 步）：这个账号今天能不能用这项能力，只有这里能回答。

决策⑥把收费点定成"卖可核验性"，档位解锁的是**功能开关，不是额度**（字数/token 配额整条移出射程）。
所以"能不能用"必须有一个单点——它的反面就是 v4.7 撤掉的那批对外谎：
文案按档位列卖点、后端没有任何东西按档位办事，`get_active_subscription` 零调用方躺了半年。

**今天的生产语义：`FEATURE_PLAN` 全 free，谁都拦不到。**
这不是判定点没做，而是它唯一不伤人的形状——付费通路（第 4 步）与离线许可（第 3 步）都还不存在，
今天把任何一项现有能力翻成 pro，等于从免费作者手里夺走已在用的东西（那是功能回归，不是收费）。
机制与开关就位之后，**放开收费 = 改这一行登记**，而那一项的"关档位即不可用"测试（
`backend/tests/test_entitlement_gate.py`）已经提前证明这条闸真拦得住。

对账关系（`backend/tests/test_release_gate.py` R 组，三方同名字）：
· 官网 `PricingPage.tsx::IMPLEMENTED_CAPABILITIES`（对外那句能力话）
· `test_release_gate.py::PRICING_CAPABILITIES`（能力 → 代码产地）
· 本文件的 `FEATURE_PLAN`（能力 → 最低档位）与端点上的 `require_feature(...)` 挂点
能力名**只有中文一个版本**：起一个英文代号就是第二份真相，它会与官网文案漂开——
官网说什么，这里就登记什么（表里多一项少一项、名字打一个全角符号，判据都会红）。

⚠️ 射程（如实写，不装覆盖）：
· `current_plan()` 今天恒 `FREE`——第 3 步（Ed25519 离线许可）换成"读许可证、验签、绑设备"，
  判定点这一侧不改，改的只有 provider 实现。
· agent 工具链（结构与节奏分析）走 `check_feature(...)` 的进程内判定，HTTP 依赖另有一条薄壳——
  两者读的是同一份 `FEATURE_PLAN`，不许有第三处判定形状。
"""

from __future__ import annotations

from typing import Dict

from fastapi import HTTPException

from app.schemas.payment import SubscriptionPlan

#: 档位高低次序：比较"这个档位够不够"只认这一条序（枚举名字面量是 `SubscriptionPlan` 的产地）。
_PLAN_ORDER = {
    SubscriptionPlan.FREE: 0,
    SubscriptionPlan.PRO: 1,
    SubscriptionPlan.ENTERPRISE: 2,
}

#: 能力 → 使用该能力的最低档位。键就是官网对外说的那句能力名（对账尺子见模块 docstring）。
#: ⚠️ 今天全部是 `FREE`：翻某一行成 `PRO` 之前，先读
#: `docs/launch-checklist.md` 的 v4.7 段与决策⑥——那一行是**开始收费**，不是开始开发。
FEATURE_PLAN: Dict[str, SubscriptionPlan] = {
    "本地作品存储": SubscriptionPlan.FREE,
    "角色与设定管理": SubscriptionPlan.FREE,
    "伏笔与冲突追踪": SubscriptionPlan.FREE,
    "世界观与力量体系": SubscriptionPlan.FREE,
    "章节版本历史与回退": SubscriptionPlan.FREE,
    # 「人物关系图谱」界面与它的两个读端点已删（2026-11），但这件事仍在：读端是 agent 的
    # `read_relationships` 工具。它没有独立 HTTP 端点，挂点是那个工具函数体第一行的
    # `check_feature("人物关系与势力管理")`——与「结构与节奏分析」同一种进程内判定，
    # 不是一条无人执行的承诺。
    "人物关系与势力管理": SubscriptionPlan.FREE,
    "快速起名": SubscriptionPlan.FREE,
    "结构与节奏分析": SubscriptionPlan.FREE,
    "文风基线测量": SubscriptionPlan.FREE,
    "大纲管理与模板导入": SubscriptionPlan.FREE,
    "AI 写作助手": SubscriptionPlan.FREE,
}


def current_plan() -> SubscriptionPlan:
    """当前账号的档位 = 许可证验证的结果（第 3 步已落地：`app.core.license`）。

    形状纪律（判据 R4 + S2 各钉一头）：
    · **零参数**——档位不许来自调用方（客户端递一个 "pro" 就是 `/payment?amount=0.01` 的同族病）；
    · 读的是**本机许可证文件 + Ed25519 验签**，不是请求头、不是环境变量（"能给自己发 pro 的
      东西等于没有收费点"——HS256 对称钥匙就是这形状，见决策⑥连带后果②）；
    · **任何验不过都落回 FREE**（附原因，经 `GET /api/license` 说给界面）——判定点不许升级成
      "没许可证就什么都别想用"的自锁，那等于拿作者的手稿当抵押。
    """
    from app.core.license import plan_from_license  # 延迟 import：许可验证读盘，别拖住模块加载

    return plan_from_license()[0]


def feature_allowed(feature: str, plan: SubscriptionPlan) -> bool:
    """纯判定：plan 够不够用上 feature。**未知能力名直接 KeyError**——
    拼错的能力名若被当成"不限制"放过，判定点就静默退化成装饰品（宁可红在开发机上）。
    """
    required = FEATURE_PLAN[feature]
    return _PLAN_ORDER[plan] >= _PLAN_ORDER[required]


def check_feature(feature: str) -> None:
    """进程内挂点（agent 工具与 service 路径用）。不允许用这个的返回值再自己拼 4xx 形状——
    对外那句话只在下面 `_denied` 生成一次。
    """
    if not feature_allowed(feature, current_plan()):
        raise _denied(feature)


def require_feature(feature: str):
    """HTTP 挂点：FastAPI 依赖工厂，用法 `_: None = Depends(require_feature("角色与设定管理"))`。

    依赖而不是函数体第一行：挂没挂上是一个**静态可数**的形状——判据 R 组按调用点数对账
    （每项能力至少一个挂点，"登记了但没挂"等于没做这条闸）。
    """
    FEATURE_PLAN[feature]  # 先查名字：拼错在启动/收集期炸，而不是第一次被拒时

    def _guard() -> None:
        check_feature(feature)

    return _guard


def _denied(feature: str) -> HTTPException:
    """被拦时对外说的那一句（唯一产地）。

    ⚠️ 这句今天在生产里永远不会被念到（FEATURE_PLAN 全 free）——它是给第 3/4 步就位后写的，
    并且已经被"关档位即不可用"的测试走过。**文案不许提具体价格或'升级'通路**：
    那两样在收费日之前都不存在，一句带路假的"请升级"就是下一刀要撤的东西。
    """
    return HTTPException(
        status_code=403,
        detail=f"『{feature}』当前档位（{current_plan().value}）未解锁，免费版今天包含全部已实现能力。",
    )
