"""作者给**已落盘的条目**定夺：打采纳标记 / 处置一条待采纳的改法。

为什么要有这一条路由：刀 2 把"agent 建条目先落 pending、作者打标才允许它自己再读到"
设成规矩之后，**打标这个动作本身在系统里没有一个入口**。没有它，agent 提的每一条建议
都会永久停在作者看不见的状态（面板能看见，但它点不到"采纳"），而常驻段会一直说
"另有 N 条还没打标的建议" —— 那是一条只有后端能兑现的承诺。

v1.28 起了第二扇门（`/entry/proposal`）：作者定形「ai 可以改设定，前提是作者采纳了才真正
可以生效即 agent 后续读取。作者不采纳就是无效设定」。上一刀把整份覆盖那两扇门关上之后，
这句话只兑现了一半 —— agent 能**新增**待批条目，却没有任何地方能放下"作者已有那一格的
待采纳改法"。这一扇门配套 `ProposedEdit` 那一格：提的时候条目一个字没变，作者点采纳才替换。
**两扇门翻的是两件不同的东西**（打标翻"这条算不算作者已定"，改法翻"这一格换成哪一版"），
所以是两条路由、两套回执，不是一条路由加一个开关。

三条边界：

· **只有作者能走这两扇门。** agent 侧的同类动作被两道堵着：`fill.SYSTEM_FIELDS` 不认
  `adoption` 也不认 `proposed_edit`（`edit_world_bible` 传什么都算没传），三个通用写盘点过
  `assets.adoption_flip_reason`（`write_file` / `edit_file` / `json_edit` 想翻也一样翻不动）。
  而改法的**出口**再过一次同一份白名单（`fill.apply_proposal`）：`json_edit` 那扇门仍开着，
  它写进来的东西若被照单全收，等于作者替 agent 点了一次自批。
  这里反过来：调用方是持 token 的作者，他要往哪个方向改都合法，包括把已采纳的退回待批。
· **改的是状态与归属，写盘通路只有一条。** 两个动作都走 `manager.save_module` ——
  读不懂 → 409、陈旧副本 → 409、基线按真 origin（`user_save`）落。这里不另立一套写盘，
  也不绕过它们。
· **一次一条。** 面板上"采纳这条"就是一个点一下的动作；批量是前端那一刀的事，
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
    PROPOSED_EDIT_FIELD,
    PROTAGONIST_ROLE,
    author_marks_role,
    find_adoption_entry,
    find_adoption_slot,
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


class ProposalRequest(BaseModel):
    """作者对某一条**待采纳的改法**定夺（v1.28）。"""

    module: str = Field(..., description="哪一格：outline / characters / conflicts / foreshadowing / worldbuilding")
    entry_id: str = Field(..., description="哪一条（条目 id）")
    accept: bool = Field(
        ..., description="true=套用这条改法并清空那一格；false=丢弃它（原文本来就没被改过）"
    )


def _project_path() -> Path:
    path = project_context.get_project_path()
    if not path:
        raise HTTPException(status_code=400, detail="未打开项目")
    return Path(path)


def _asset_module_or_400(module: str) -> str:
    if module not in ASSET_MODULES:
        raise HTTPException(
            status_code=400,
            detail=f"未知的资产格：{module}（可用：{'、'.join(ASSET_MODULES)}）",
        )
    return module


@router.post("/entry/adoption")
async def set_entry_adoption(
    body: AdoptionRequest,
    current_user: TokenUser = Depends(get_current_user),
):
    """作者对某一条定夺：采纳它，或者退回"还没打标"。"""
    _asset_module_or_400(body.module)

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


@router.post("/entry/proposal")
async def resolve_entry_proposal(
    body: ProposalRequest,
    current_user: TokenUser = Depends(get_current_user),
):
    """作者对某一条**待采纳的改法**定夺：套用，或者丢掉。

    与上面那条打标的区别（也是这一格存在的全部理由）：打标翻的是"这一条算不算作者已定"，
    而这里翻的是"这一格的内容换成谁提的那一版"。**没点之前条目一个字都没变**，
    所以丢掉它不需要还原任何东西 —— 这就是「作者不采纳就是无效设定」落到数据上的形状。

    三道判据一条都不在这儿重写：白名单与重建校验在 `fill.apply_proposal`
    （身份字段、系统登记的字段、模型不认的键都套不进去），落盘走 `save_module`
    （读不懂 409 / 陈旧副本 409 / 按真 origin `user_save` 落基线）。
    """
    from app.services.world_bible.fill import EntryEditError, apply_proposal

    _asset_module_or_400(body.module)

    wb = WorldBibleManager.get_instance(_project_path())
    model = getattr(wb, body.module)
    found = find_adoption_slot(model, body.entry_id)
    if found is None:
        raise HTTPException(
            status_code=404,
            detail=f"{ASSET_LABELS[body.module]}里没有 id 为「{body.entry_id}」的条目",
        )
    replace, entry = found
    proposal = getattr(entry, PROPOSED_EDIT_FIELD, None)
    if proposal is None or not proposal.patch:
        # 没说"已丢弃"也没说"已采纳"：这一条上根本没有等着的改法。
        # 让前端把这句话原样显示，别让它显示一个不存在的成功。
        raise HTTPException(
            status_code=409,
            detail=f"{ASSET_LABELS[body.module]}「{body.entry_id}」现在没有待采纳的改法"
                   "（可能已经被你处理过，或是另一轮重新提过一遍）",
        )

    try:
        replaced, applied, dropped = apply_proposal(type(entry), entry, accept=body.accept)
    except EntryEditError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    replace(replaced)

    # 作者点「采纳」套进来的这一条带着 `role=主角` ⇒ 这是**作者**在换主角（不是 agent：
    # agent 那一侧的同一个动作会被 `protagonist_overload` 拒绝）。走与角色面板同一个函数，
    # 把旧的那个降成「主要」，否则这条写口就是"两个主角"的第三个产地。
    if body.module == "characters" and body.accept:
        if getattr(replaced, "role", "") == PROTAGONIST_ROLE:
            author_marks_role(model.characters, replaced, PROTAGONIST_ROLE)

    wb.save_module(body.module)

    label = ASSET_LABELS[body.module]
    if body.accept:
        message = f"已采纳这一改法：{label}「{body.entry_id}」的 {'、'.join(applied)} 换成你点的版本"
        if dropped:
            message += f"（{'、'.join(dropped)} 不属于能由改法套用的格子，没动）"
    else:
        message = f"已丢弃这一改法：{label}「{body.entry_id}」仍是你自己那一版，一个字没变"

    logger.info(
        f"作者定夺改法: {body.module}/{body.entry_id} accept={body.accept} "
        f"套用={applied} 丢弃={dropped} 提出方 session={proposal.session_id} turn={proposal.turn_seq}"
    )
    return ApiResponse(
        success=True, message=message,
        data={"module": body.module, "entry_id": body.entry_id,
              "accepted": body.accept, "applied": applied, "dropped": dropped,
              PROPOSED_EDIT_FIELD: None},
    )
