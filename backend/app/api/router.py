from fastapi import APIRouter

from app.api.endpoints import (
    character_relationships,
    payments, ws_agent, ws_agent_sessions,
    auth,  # 🔐 自建标准 JWT 认证（登录/刷新/登出）
    wechat_login,  # 💬 微信扫码登录
    agent_results,  # 📄 Agent 结果文件链接
    name_generator, settings, graph_relationships, global_index, global_index_sse, project, jobs,
    # 世界圣经 API（基于文件系统，不依赖数据库）
    characters_new, conflicts_new, foreshadowing, worldbuilding, outline, outline_import,
    bible_candidates,  # 📚 L1 → 圣经候选（采纳/忽略）
    community,  # 📢 圈子（创作者社区：交流/反馈/建议）
)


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
api_router.include_router(settings.router, tags=["settings"])
api_router.include_router(character_relationships.router, tags=["character-relationships"])
# knowledge_graph.router 已废弃，移至 _deprecated_backup_20260109/
api_router.include_router(graph_relationships.router, tags=["graph-relationships"])
api_router.include_router(global_index.router)
api_router.include_router(global_index_sse.router)  # ✅ SSE 进度推送
# agent_query.router 已弃用，使用新的Ln动态层级
api_router.include_router(project.router, prefix="/project", tags=["project"])
api_router.include_router(jobs.router, tags=["jobs"])  # 📋 Jobs 任务队列
api_router.include_router(agent_results.router, tags=["agent-results"])  # 📄 Agent 结果文件链接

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

# 📢 圈子（创作者社区）
api_router.include_router(community.router, prefix="/community", tags=["community"])