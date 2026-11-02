"""作者给**已落盘的条目**打标（采纳 / 退回）—— agent 可见性的唯一交付通道。

为什么要有这一条路由：刀 2 把"agent 建条目先落 pending、作者打标才允许它自己再读到"
设成规矩之后，**打标这个动作本身在系统里没有一个入口**。没有它，agent 提的每一条建议
都会永久停在作者看不见的状态（面板能看见，但它点不到"采纳"），而常驻段会一直说
"另有 N 条还没打标的建议" —— 那是一条只有后端能兑现的承诺。

三条边界：

· **只有作者能走这扇门。** agent 侧的同类动作被两道堵着：`fill.SYSTEM_FIELDS` 不认这个
  字段（`edit_world_bible` 传什么都算没传），三个通用写盘点过
  `assets.adoption_flip_reason`（`write_file` / `edit_file` / `json_edit` 想翻也一样翻不动）。
  这里反过来：调用方是持 token 的作者，他要往哪个方向改都合法，包括把已采纳的退回待批。
· **改的是状态，不是内容。** 落盘走 `manager.save_module` 这条既有通路 —— 读不懂 → 409、
  陈旧副本 → 409、基线按真 origin（`user_save`）落。这里不另立一套写盘，也不绕过它们。
· **一次一条。** 面板上"采纳这条"就是一个点一下的动作；批量打标是前端那一刀的事，
  要它得先有一条"这一格的待批清单"的判据，不在这里顺手加。

权益挂点与同族的 `POST /bible/candidates/adopt` 一致（只验 token，不 `require_feature`）：
这一条路由跨五格，替它编一个功能名等于凭空新增一道权益判断 —— 那要作者定，不是我定。
"""

from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.api.deps import TokenUser, get_current_user
from app.core.logging_config import get_logger
from app.schemas.base import ApiResponse
from app.services.project.project_context import project_context
from app.services.world_bible.assets import ASSET_LABELS, ASSET_MODULES
from app.services.world_bible.manager import WorldBibleManager
from app.services.world_bible.models import (
    ADOPTION_FIELD,
    AdoptionState,
    find_adoption_entry,
)

logger = get_logger(__name__)

router = APIRouter()


class AdoptionRequest(BaseModel):
    """给某一条作者资产打采纳标记。"""

    module: str = Field(..., description="哪一格：outline / characters / conflicts / foreshadowing / worldbuilding")
    entry_id: str = Field(..., description="条目 id（面板上那一条的来源字段）")
    adoption: Literal["approved", "pending"] = Field(
        ..., description="approved=采纳（agent 读得到）；pending=退回待打标（agent 读不到）"
    )


def _project_path() -> Path:
    path = project_context.get_project_path()
    if not path:
        raise HTTPException(status_code=400, detail="未打开项目")
    return Path(path)


@router.post("/entry/adoption")
async def set_entry_adoption(
    body: AdoptionRequest,
    current_user: TokenUser = Depends(get_current_user),
):
    """作者对某一条定夺：采纳它，或者退回"还没打标"。"""
    if body.module not in ASSET_MODULES:
        raise HTTPException(
            status_code=400,
            detail=f"未知的资产格：{body.module}（可用：{'、'.join(ASSET_MODULES)}）",
        )

    wb = WorldBibleManager.get_instance(_project_path())
    model = getattr(wb, body.module)
    entry = find_adoption_entry(model, body.entry_id)
    if entry is None:
        raise HTTPException(
            status_code=404,
            detail=f"{ASSET_LABELS[body.module]}里没有 id 为「{body.entry_id}」的条目",
        )

    before = getattr(entry, ADOPTION_FIELD, None)
    setattr(entry, ADOPTION_FIELD, AdoptionState(body.adoption))
    if hasattr(entry, "updated_at"):
        from datetime import datetime

        entry.updated_at = datetime.now()

    # 落盘走既有通路：这一格的"读不懂 / 陈旧副本 / 基线"三道判据都在 `save_module` 里，
    # 这里不该、也没有第二套写盘可以绕开它们。
    wb.save_module(body.module)

    logger.info(
        f"作者打标: {body.module}/{body.entry_id} "
        f"{before.value if before else '（没记过）'} → {body.adoption}"
    )
    return ApiResponse(
        success=True,
        message=(
            f"已采纳：{ASSET_LABELS[body.module]}「{body.entry_id}」进入 agent 可读范围"
            if body.adoption == "approved"
            else f"已退回：{ASSET_LABELS[body.module]}「{body.entry_id}」等作者打标，agent 读不到它"
        ),
        data={"module": body.module, "entry_id": body.entry_id, ADOPTION_FIELD: body.adoption},
    )
