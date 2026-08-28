"""Skill 能力包配置端点（E3：配置化装载，2026 重构从 ws_agent.py 拆分）"""
from fastapi import APIRouter, Request, Depends, HTTPException
from typing import Any, Dict

from app.api.deps import get_current_user, TokenUser
from app.core.logging_config import get_logger

logger = get_logger(__name__)

router = APIRouter()


@router.get("/skills")
async def list_skills(
    current_user: TokenUser = Depends(get_current_user)
):
    """
    列出全部能力包与启用状态

    Response:
    {
        "skills": [
            {"name": "core", "description": "...", "default_enabled": true, "enabled": true, "tool_count": 14}
        ]
    }
    """
    try:
        from app.tools.skills import get_skill_manager
        return {"skills": get_skill_manager().list_skills()}
    except Exception as e:
        logger.error(f"List skills error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/skills")
async def update_skills(
    request: Request,
    current_user: TokenUser = Depends(get_current_user)
):
    """
    更新能力包启用状态（持久化到项目 .novelai/agent/skills.json）

    Request Body:
    {
        "enabled": {"web": false, "knowledge": true}
    }
    """
    try:
        body = await request.json()
        enabled_map = body.get("enabled", {})
        if not isinstance(enabled_map, dict):
            raise HTTPException(status_code=400, detail="enabled 必须为对象")

        from app.tools.skills import get_skill_manager
        skill_mgr = get_skill_manager()
        updated = {}
        for name, enabled in enabled_map.items():
            if not isinstance(enabled, bool):
                raise HTTPException(status_code=400, detail=f"能力包 {name} 的启用状态必须为布尔值")
            if not skill_mgr.set_skill_enabled(name, enabled):
                raise HTTPException(status_code=400, detail=f"能力包不存在: {name}")
            updated[name] = enabled

        return {"updated": updated, "skills": skill_mgr.list_skills()}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Update skills error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))
