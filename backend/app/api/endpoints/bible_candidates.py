"""
圣经候选 API

把 L1 提取出来的东西变成用户能审阅、能采纳的候选条目。
候选每次现算（不落盘），采纳才写进世界圣经，忽略只记进忽略名单。
"""

from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from app.api.deps import get_current_user, TokenUser
from app.core.logging_config import get_logger
from app.schemas.base import ApiResponse
from app.services.project.project_context import project_context
from app.services.world_bible.candidates import (
    KINDS,
    adopt_candidates,
    collect_candidates,
    ignore_candidates,
    restore_candidates,
)

logger = get_logger(__name__)

router = APIRouter()


# ==================== Request Models ====================

class AdoptRequest(BaseModel):
    """采纳候选"""
    kind: str
    keys: List[str]


class IgnoreRequest(BaseModel):
    """忽略 / 撤销忽略候选（key 里已带 kind，不必重复传）"""
    keys: List[str]


# ==================== 辅助 ====================

def _project_path() -> Path:
    path = project_context.get_project_path()
    if not path:
        raise HTTPException(status_code=400, detail="未打开项目")
    return Path(path)


def _check_kind(kind: str) -> str:
    if kind not in KINDS:
        raise HTTPException(status_code=400, detail=f"未知候选类型: {kind}")
    return kind


# ==================== 端点 ====================

@router.get("/candidates")
async def list_candidates(
    kind: Optional[str] = Query(None, description="只取某一类: " + "/".join(KINDS)),
    current_user: TokenUser = Depends(get_current_user),
):
    """获取圣经候选列表（从 L1 现算）"""
    path = _project_path()
    if kind is not None:
        _check_kind(kind)
    try:
        items = collect_candidates(path, kind=kind)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"获取圣经候选失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))

    return ApiResponse(
        success=True,
        data={"items": [c.dict() for c in items], "total": len(items)},
    )


@router.post("/candidates/adopt")
async def adopt(
    request: AdoptRequest,
    current_user: TokenUser = Depends(get_current_user),
):
    """采纳候选写入圣经（同名条目只补出处章节，不覆盖手填内容）"""
    path = _project_path()
    _check_kind(request.kind)
    try:
        result = adopt_candidates(path, request.kind, request.keys)
    except HTTPException:
        # 采纳走的是 `wb.save_module(...)`，那份资产陈旧时它抛 409。这一层若把它揉成 500，
        # 作者读到的是"服务器坏了"，而他该做的是刷新——而且这次采纳**根本没写进去**，
        # 界面却按 5xx 的惯例提示重试（重试只会再撞一次，或让人以为已经采纳成功）。
        raise
    except Exception as e:
        logger.error(f"采纳候选失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))

    logger.info(
        f"✅ 采纳候选 [{request.kind}]: 新建 {len(result.created)}，"
        f"合并 {len(result.merged)}，失效 {len(result.missing)}"
    )
    return ApiResponse(success=True, data=result.dict())


@router.post("/candidates/ignore")
async def ignore(
    request: IgnoreRequest,
    current_user: TokenUser = Depends(get_current_user),
):
    """忽略候选：不再出现在候选列表里"""
    path = _project_path()
    added = ignore_candidates(path, request.keys)
    return ApiResponse(success=True, data={"ignored": added})


@router.post("/candidates/restore")
async def restore(
    request: IgnoreRequest,
    current_user: TokenUser = Depends(get_current_user),
):
    """撤销忽略：候选重新出现"""
    path = _project_path()
    removed = restore_candidates(path, request.keys)
    return ApiResponse(success=True, data={"restored": removed})
