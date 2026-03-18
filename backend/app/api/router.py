from fastapi import APIRouter

from app.api.endpoints import (
    users, works, characters, character_relationships,
    novel_import, auto_detection,
    filesystem, materials, payments, storage, deepseek, conflict_systems, ws_agent, works_simple, search, name_generator, settings, conflicts, auth_proxy, graph_relationships, graph_maintenance, global_index, global_index_sse, project, task,
    casdoor_oauth,  # 🔐 Casdoor OAuth2 登录
    artifacts,  # 🔥 Artifact 审批 API
    agent_results,  # 📄 Agent 结果文件链接
    # 世界圣经 API（新）
    characters_new, conflicts_new, foreshadowing, worldbuilding, outline,
)


# 创建API路由器
api_router = APIRouter()

# ✨ 注册 WebSocket Agent 路由（LangGraph 实时交互）
api_router.include_router(ws_agent.router, prefix="/ws-agent", tags=["ws-agent"])

# 注册认证代理路由（必须在 users 路由之前，避免冲突）
api_router.include_router(auth_proxy.router, prefix="/users", tags=["auth-proxy"])

# 注册各个模块的路由
api_router.include_router(users.router, prefix="/users", tags=["users"])
api_router.include_router(works_simple.router, prefix="/works-simple", tags=["works-simple"])
api_router.include_router(works.router, prefix="/works", tags=["works"])

api_router.include_router(materials.router, prefix="/materials", tags=["materials"])
# 旧大纲 API 已迁移至 World Bible，移除以下路由：
# - outlines.router
# - outline_import.router
# - outline.router
# 旧角色 API 迁移至 /characters-legacy（新 API 在世界圣经部分注册）
api_router.include_router(characters.router, prefix="/characters-legacy", tags=["characters-legacy"])
api_router.include_router(conflict_systems.router, prefix="/conflict-systems", tags=["conflict-systems"])
api_router.include_router(payments.router, prefix="/payment", tags=["payment"]) 
api_router.include_router(storage.router, prefix="/storage", tags=["storage"])
api_router.include_router(deepseek.router, prefix="/deepseek", tags=["deepseek"])
api_router.include_router(search.router, prefix="/search", tags=["search"])
api_router.include_router(name_generator.router, prefix="/name-generator", tags=["name-generator"])
api_router.include_router(settings.router, tags=["settings"])
api_router.include_router(character_relationships.router, tags=["character-relationships"])
api_router.include_router(auto_detection.router, tags=["auto-detection"])
api_router.include_router(conflicts.router, prefix="/works", tags=["conflicts"])
api_router.include_router(novel_import.router, prefix="/import", tags=["novel-import"])
api_router.include_router(filesystem.router, prefix="/filesystem", tags=["filesystem"])
# knowledge_graph.router 已废弃，移至 _deprecated_backup_20260109/
api_router.include_router(graph_relationships.router, tags=["graph-relationships"])
api_router.include_router(graph_maintenance.router, tags=["graph-maintenance"])
api_router.include_router(global_index.router)
api_router.include_router(global_index_sse.router)  # ✅ SSE 进度推送
# agent_query.router 已弃用，使用新的Ln动态层级
api_router.include_router(project.router, prefix="/project", tags=["project"])
api_router.include_router(task.router, tags=["tasks"])  # ✅ 任务管理
api_router.include_router(artifacts.router, tags=["artifacts"])  # 🔥 Artifact 审批
api_router.include_router(casdoor_oauth.router, prefix="/oauth", tags=["oauth"])  # 🔐 Casdoor OAuth2
api_router.include_router(agent_results.router, tags=["agent-results"])  # 📄 Agent 结果文件链接

# ==================== 世界圣经 API（新）====================
# 这些路由使用文件系统存储，不依赖数据库
# 前端 world-bible.api.ts 调用这些路由
api_router.include_router(characters_new.router, prefix="/characters", tags=["world-bible-characters"])
api_router.include_router(conflicts_new.router, prefix="/conflicts", tags=["world-bible-conflicts"])
api_router.include_router(foreshadowing.router, prefix="/foreshadowing", tags=["world-bible-foreshadowing"])
api_router.include_router(worldbuilding.router, prefix="/worldbuilding", tags=["world-bible-worldbuilding"])
api_router.include_router(outline.router, prefix="/outline", tags=["world-bible-outline"])