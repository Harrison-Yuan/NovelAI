from fastapi import APIRouter

from app.api.endpoints import (
    users, works, characters, character_relationships,
    outline_extraction, novel_import, auto_detection,
    filesystem, materials, outlines, payments, storage, deepseek, conflict_systems, ws_agent, works_simple, outline_import, search, name_generator, settings, conflicts, plots, knowledge_graph, auth_proxy, graph_relationships, graph_maintenance, global_index, global_index_sse, project, task,
    outline,  # 🔥 大纲管理API
    casdoor_oauth  # 🔐 Casdoor OAuth2 登录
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
api_router.include_router(outlines.router, prefix="/outlines", tags=["outlines"])
api_router.include_router(outline_import.router, prefix="/outline", tags=["outline-import"])
api_router.include_router(characters.router, prefix="/characters", tags=["characters"])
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
api_router.include_router(plots.router, prefix="/works", tags=["plots"])
api_router.include_router(novel_import.router, prefix="/import", tags=["novel-import"])
api_router.include_router(filesystem.router, prefix="/filesystem", tags=["filesystem"])
api_router.include_router(knowledge_graph.router, prefix="/knowledge-graph", tags=["knowledge-graph"])
api_router.include_router(graph_relationships.router, tags=["graph-relationships"])
api_router.include_router(graph_maintenance.router, tags=["graph-maintenance"])
api_router.include_router(global_index.router)
api_router.include_router(global_index_sse.router)  # ✅ SSE 进度推送
# agent_query.router 已弃用，使用新的Ln动态层级
api_router.include_router(project.router, prefix="/project", tags=["project"])
api_router.include_router(task.router, tags=["tasks"])  # ✅ 任务管理
api_router.include_router(outline.router)  # 🔥 大纲管理
api_router.include_router(casdoor_oauth.router, prefix="/oauth", tags=["oauth"])  # 🔐 Casdoor OAuth2