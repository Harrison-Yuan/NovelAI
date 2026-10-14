"""桌面端读"平台现在能服务哪些模型"（L0-2 3b）。

网关那侧的 `GET /api/inference/models`（3a）是**给桌面后端**看的，不是给前端看的：
前端只跟本机后端说话（`client.ts` 的 baseURL 是 localhost:18888），而"云端在哪"这件事
在后端只有 `AINOVEL_GATEWAY_URL` 一个产地——3c 摸底时读到的第 ⑥ 条正是它的反面
（那个地址只有前端知道，后端不认识任何云端地址）。

所以这里只做三件事：拿当次执行段的凭据去问网关（凭据的通路是 3c-1 建的那一条，
不在这里重新接一遍）、按"上次成功的时间"分级、把结果原样交给界面。
**判据不住在这里**（`services/model_inventory.py`），这个文件也不许兜底出任何一份清单。
"""

from typing import Any

from fastapi import APIRouter, Depends

from app.api.deps import get_current_user
from app.core import settings
from app.core.gateway import current_credential
from app.services import model_inventory

router = APIRouter()


@router.get("/models")
async def platform_models(current_user=Depends(get_current_user)) -> dict[str, Any]:
    """可用模型的**唯一**来源。拿不到就是拿不到，界面上那句话由 `availability` + `reason` 决定。"""
    return await model_inventory.read_inventory(
        gateway_url=settings.GATEWAY_URL,
        credential=current_credential(),
    )
