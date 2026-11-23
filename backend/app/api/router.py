from fastapi import APIRouter

from app.api.endpoints import (
    payments, ws_agent, ws_agent_sessions,
    auth,  # 🔐 自建标准 JWT 认证（登录/刷新/登出）
    wechat_login,  # 💬 微信扫码登录
    inference,  # 🔀 推理网关：OpenAI 兼容的转发（gateway 角色白名单里唯一认领的一条）
    model_catalog,  # 📋 桌面端问"平台现在能服务哪些模型"（3b；**不**在网关白名单里——它是问的一方）
    model_config,  # 🔑 用户自带 key 的读写与验真（b2；全仓**唯一**收到凭据的请求体，见审计脱敏）
    name_generator, settings, global_index, global_index_sse, project, jobs,
    # 世界圣经 API（基于文件系统，不依赖数据库）
    characters_new, conflicts_new, foreshadowing, worldbuilding, outline, outline_import,
    bible_candidates,  # 📚 L1 → 圣经候选（采纳/忽略）
    bible_adoption,  # ✅ 作者给已落盘的条目打标（采纳/退回）—— agent 可见性的唯一交付通道
    community,  # 📢 圈子（创作者社区：交流/反馈/建议）
    license_status,  # 🪪 本机档位与落回 FREE 的原因（判定点的元信息端点，见文件 docstring）
)
from app.core.gateway import INFERENCE_PREFIX


# 创建API路由器
api_router = APIRouter()

# ✨ 注册 WebSocket Agent 路由（LangGraph 实时交互）
api_router.include_router(ws_agent.router, prefix="/ws-agent", tags=["ws-agent"])
# 📂 会话管理 / 分叉（2026 重构拆分，保持 /ws-agent 前缀与前端路径不变）
api_router.include_router(ws_agent_sessions.router, prefix="/ws-agent", tags=["ws-agent"])

# 🔐 自建认证（登录/注册/刷新/登出）——替代 Casdoor / auth-service
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])

# 💬 微信扫码登录（标准 OAuth 流程：qrcode/callback/status）
api_router.include_router(wechat_login.router, prefix="/auth/wechat", tags=["auth-wechat"])

api_router.include_router(payments.router, prefix="/payment", tags=["payment"]) 
api_router.include_router(name_generator.router, prefix="/name-generator", tags=["name-generator"])
# 📋 桌面侧模型清单（`GET /api/models`）。它**不在网关白名单里**：网关是答的一方，
# 桌面端是问的一方，两条挂在一起就成了"网关自己也有一份本机清单"——那正是 3b 要断掉的方向。
api_router.include_router(model_catalog.router, tags=["model-catalog"])
# 🔑 模型配置的读写口（`/api/model-config`）。同样**不进网关白名单**：它管的是这台机器上的
# 用户 key，网关那侧没有"本机配置"这个概念。挂在一起会让网关进程也开出一个能写本机凭据的口。
api_router.include_router(model_config.router, tags=["model-config"])
api_router.include_router(settings.router, tags=["settings"])
# 手填角色关系已并入世界圣经的角色条目（characters_new 的 /characters/relationships/*）
# 关系图谱的读端点 `/works/{id}/graph-relationships` 已删除：可视化界面撤掉之后，
# 关系与势力只经 agent 的 `read_relationships` 工具读（数据层仍是 services/graph/projection.py）。
api_router.include_router(global_index.router)
api_router.include_router(global_index_sse.router)  # ✅ SSE 进度推送
# agent_query.router 已弃用，使用新的Ln动态层级
api_router.include_router(project.router, prefix="/project", tags=["project"])
api_router.include_router(jobs.router, tags=["jobs"])  # 📋 Jobs 任务队列
# 📄 Agent 结果文件链接（/api/agent/results/*）整条链已删除：
# 唯一写入方 `ResultMaterializer.materialize()` 全仓零调用，两张只读端点因此
# 永远返回 404 / 空列表（GET 本身还会顺手把空目录建出来），前端也从没调过。
# 这与已封杀的"整章 faiss 索引永远是空的"是同一个病灶，见
# tests/test_module_imports.py 的零读者封条。

# ==================== 世界圣经 API（新）====================
# 这些路由使用文件系统存储，不依赖数据库
# 前端 world-bible.api.ts 调用这些路由
api_router.include_router(characters_new.router, prefix="/characters", tags=["world-bible-characters"])
api_router.include_router(conflicts_new.router, prefix="/conflicts", tags=["world-bible-conflicts"])
api_router.include_router(foreshadowing.router, prefix="/foreshadowing", tags=["world-bible-foreshadowing"])
api_router.include_router(worldbuilding.router, prefix="/worldbuilding", tags=["world-bible-worldbuilding"])
api_router.include_router(outline.router, prefix="/outline", tags=["world-bible-outline"])
# 大纲模板导入（越风模板等外部来源），与 outline 共用 /outline 前缀
api_router.include_router(outline_import.router, prefix="/outline", tags=["world-bible-outline"])
# 📚 L1 → 圣经候选：候选列表 + 采纳 / 忽略（前端四个面板的候选区都走这里）
api_router.include_router(bible_candidates.router, prefix="/bible", tags=["world-bible-candidates"])
# ✅ 作者给**已落盘的条目**打标（采纳 / 退回）。与候选那条线分开：候选采纳是"把派生的东西
# 变成一条条目"，这里是"作者对一条已经在盘上的条目定夺它算不算他认的"。共用一个前缀，
# 因为两者都是"作者逐条定夺"这一族动作。
api_router.include_router(bible_adoption.router, prefix="/bible", tags=["world-bible-adoption"])

# 📢 圈子（创作者社区）
api_router.include_router(community.router, prefix="/community", tags=["community"])

# 🪪 本机许可状态（`GET /api/license`）——判定点的元信息，按档位拦它是循环定义，
# 所以它不挂 require_feature，也不进网关白名单（桌面本地事实，网关那侧没有"本机许可"）。
api_router.include_router(license_status.router, tags=["license"])


# ═══════════════════════════════════════════════════════════
# 网关角色（AINOVEL_ROLE=gateway）的路由面：**白名单，不是黑名单**
# ═══════════════════════════════════════════════════════════
# 本库的路由历来是"默认全挂"——加一个 endpoints 模块就往 api_router 上挂一条，
# 于是桌面进程实测挂着 116 条路径（L0-1）。网关进程不一样：它持有**平台的模型 key**，
# 多挂一条就是把自己的账户挂在别人的可触达面上。
#
# 所以这里是一条白名单：**新能力进网关必须显式认领**，而不是"顺手也挂上"。
# 认领表与实际挂载的路径集合由 tests/test_app_roles.py 逐条对拍——
# 表里有而实际没挂（写了没接线）、实际挂了而表里没有（绕过白名单进来），两边都算红。
#
# 计划中的认领（L0-2 第 3 格 / L0-3）：auth（签发与验签）· ledger（用量与配额读数）
#
# `INFERENCE_PREFIX` 不在这里写字面量：桌面端拼 base_url 用的是同一个串
# （`app/core/gateway.py`），两处各写一遍的错法是"桌面端调网关必 404"，
# 而那只在真连上网关那一刻才暴露。
GATEWAY_ROUTERS: list[tuple[APIRouter, str, str]] = [
    (inference.router, INFERENCE_PREFIX, "inference"),
]


def build_gateway_router(
    claimed: list[tuple[APIRouter, str, str]] | None = None,
) -> APIRouter:
    """把认领表展开成网关的路由面。

    `claimed` 缺省时读**当期**的 `GATEWAY_ROUTERS`（每次调用都读模块名，不绑默认值）——
    这样测试能拿一张合成表走同一条展开路径：认领表今天还是空的，
    空表只能证明"没多挂"，填了东西之后"少挂 / 前缀写歪"这两个方向也得能当场被照出来。
    """
    router = APIRouter()
    for _gw_router, _gw_prefix, _gw_tag in (GATEWAY_ROUTERS if claimed is None else claimed):
        if _gw_prefix:
            router.include_router(_gw_router, prefix=_gw_prefix, tags=[_gw_tag])
        else:
            router.include_router(_gw_router, tags=[_gw_tag])
    return router