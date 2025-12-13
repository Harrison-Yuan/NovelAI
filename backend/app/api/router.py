from fastapi import APIRouter

from app.api.endpoints import (
    users, works, chapters, characters, character_relationships,
    worldbuilding, outline_extraction, novel_import, auto_detection,  # index_management 已删除
    filesystem, materials, outlines, payments, storage, deepseek, conflict_systems, ws_agent, works_simple, outline_import, search, name_generator, settings, conflicts, plots, knowledge_graph, auth_proxy, graph_relationships, graph_maintenance, model_management
)


# 创建API路由器
api_router = APIRouter()

# ✨ 注册 WebSocket Agent 路由（LangGraph 实时交互）
api_router.include_router(ws_agent.router, prefix="/ws-agent", tags=["ws-agent"])

# 注册认证代理路由（必须在 users 路由之前，避免冲突）
api_router.include_router(auth_proxy.router, prefix="/users", tags=["auth-proxy"])

# 注册各个模块的路由
api_router.include_router(users.router, prefix="/users", tags=["users"])
api_router.include_router(works_simple.router, prefix="/works-simple", tags=["works-simple"])  # 简化的作品接口（支持卷和章节）
api_router.include_router(works.router, prefix="/works", tags=["works"])
api_router.include_router(chapters.router, tags=["chapters"])  # 章节和卷管理
api_router.include_router(materials.router, prefix="/materials", tags=["materials"])
api_router.include_router(outlines.router, prefix="/outlines", tags=["outlines"])
api_router.include_router(outline_import.router, prefix="/outline", tags=["outline-import"])
api_router.include_router(characters.router, prefix="/characters", tags=["characters"])
api_router.include_router(worldbuilding.router, prefix="/worldbuilding", tags=["worldbuilding"])
api_router.include_router(conflict_systems.router, prefix="/conflict-systems", tags=["conflict-systems"])
api_router.include_router(payments.router, prefix="/payment", tags=["payment"]) 
api_router.include_router(storage.router, prefix="/storage", tags=["storage"])
api_router.include_router(deepseek.router, prefix="/deepseek", tags=["deepseek"])
api_router.include_router(search.router, prefix="/search", tags=["search"])
api_router.include_router(name_generator.router, prefix="/name-generator", tags=["name-generator"])
api_router.include_router(settings.router, tags=["settings"])
api_router.include_router(character_relationships.router, tags=["character-relationships"])
api_router.include_router(auto_detection.router, tags=["auto-detection"])  # 自动识别
api_router.include_router(conflicts.router, prefix="/works", tags=["conflicts"])
api_router.include_router(plots.router, prefix="/works", tags=["plots"])
api_router.include_router(novel_import.router, prefix="/import", tags=["novel-import"])
# api_router.include_router(index_management.router, prefix="/index-management", tags=["index-management"])  # 已删除：全局索引已移除
api_router.include_router(filesystem.router, prefix="/filesystem", tags=["filesystem"])
# api_router.include_router(nst.router, prefix="/nst", tags=["nst"])  # ❌ 已移除NST端点
api_router.include_router(knowledge_graph.router, prefix="/knowledge-graph", tags=["knowledge-graph"])  # 知识图谱
api_router.include_router(graph_relationships.router, tags=["graph-relationships"])  # KùzuDB 关系图谱
api_router.include_router(graph_maintenance.router, tags=["graph-maintenance"])  # 图数据维护
api_router.include_router(model_management.router, prefix="/model-management", tags=["model-management"]) # 模型管理