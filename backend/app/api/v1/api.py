from fastapi import APIRouter

from app.api.v1.endpoints import users, works, materials, outlines, characters, worldbuilding

# 创建API路由器
api_router = APIRouter()

# 注册各个模块的路由
api_router.include_router(users.router, prefix="/users", tags=["users"])
api_router.include_router(works.router, prefix="/works", tags=["works"])
api_router.include_router(materials.router, prefix="/materials", tags=["materials"])
api_router.include_router(outlines.router, prefix="/outlines", tags=["outlines"])
api_router.include_router(characters.router, prefix="/characters", tags=["characters"])
api_router.include_router(worldbuilding.router, prefix="/worldbuilding", tags=["worldbuilding"]) 