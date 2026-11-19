"""
矛盾 API 端点（重构版 - 使用世界圣经）

不再使用数据库，直接使用世界圣经存储

面板那一侧今天开的是这几扇门（v1.33 补的新建与编辑）：
· **建**：名字（必填、非空）+ 类型 + 描述 + 强度 1-10；状态固定 `planning`（"刚建出来的
  矛盾还没开始发生"是事实，不是让作者猜一格）。
· **改**：`name` / `type` / `description` / `status` / `intensity` **这五格**，
  `participants` 与 `timeline` 没有写入口（作者定形「先只开后端已有的五格」）。
· **删**：见 `delete_conflict` 那段注释 —— 回滚不住在这里，住产地 `WorldBible.save_module`。
· **手改即表态**：作者亲手改过的条目如果是 `pending`（agent 读不到），这次改动就把它
  翻成 `approved`。判据本体在 `models.adopt_on_author_edit`，这里只是它第一个调用方。
"""

from typing import List, Optional
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, status, Query
from pydantic import BaseModel, Field
from datetime import datetime
import uuid

from app.api.deps import get_current_user, TokenUser
from app.core.entitlements import require_feature
from app.schemas.base import ApiResponse
from app.services.world_bible import WorldBibleManager
from app.services.world_bible.fill import normalize_name
from app.services.world_bible.models import (
    Conflict,
    ConflictStatus,
    ConflictType,
    DataSource,
    adopt_on_author_edit,
    entry_to_api,
)
from app.core.logging_config import get_logger

logger = get_logger(__name__)

router = APIRouter()


# ==================== Request Models ====================


class ConflictCreateRequest(BaseModel):
    """创建矛盾请求 —— 面板上「新建矛盾」那张表单送出去的**四格**，一格不多。

    ⚠️ `type` 用模型那个枚举收，不用 `str`：作者面是一条 `<select>`，六个值以外送什么都
    不属于这一格。放行 `str` 的话，脏值会先落进 `Conflict.type`（`AssetModel` 没开
    `validate_assignment`，`setattr` 不重校验），再原样写进盘 —— 于是下一次读盘时
    `ConflictType(value)` 当场读不懂这一条矛盾。边界上就该边界上。
    """

    name: str
    type: ConflictType
    description: str
    intensity: int = Field(default=5, ge=1, le=10)


class ConflictUpdateRequest(BaseModel):
    """更新矛盾请求 —— 面板开着的**五格**（作者 2026-11-12 定形「先只开后端已有的五格」）。

    `participants` / `timeline` 刻意不在这一族：它们各自是一串带结构的记录
    （参与方三元组 / 时间线事件），要开得连着"谁都能改还是只有作者能改"一起定，
    不是补两个字段那么简单。前端传了会被 pydantic 当成陌生键丢掉 —— 这一句由
    `tests/test_conflict_edit.py` 钉着，不靠"反正没人传"。
    """

    name: Optional[str] = None
    type: Optional[ConflictType] = None
    description: Optional[str] = None
    status: Optional[ConflictStatus] = None
    intensity: Optional[int] = Field(default=None, ge=1, le=10)


# ==================== 同名与名字（create 与 update 共用一个家） ====================


def _author_name(raw: Optional[str]) -> str:
    """作者填的名字：去首尾空白，空的就当场拒。

    为什么不是"原样收下"：界面上留得下一条只有一串空格的名字，盘上就躺着一条
    没有名字的矛盾 —— 而候选区那句「已收录」与 L1 候选的合并都按名字现算，
    那条空名字以后谁也认不回来。
    """
    name = (raw or "").strip()
    if not name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="矛盾名字不能是空的",
        )
    return name


def _duplicate_conflict(
    conflicts: List[Conflict], name: str, exclude_id: Optional[str] = None
) -> Optional[Conflict]:
    """同名判据 —— **建与改引的是同一个家**，各判一遍迟早分家。

    为什么归一化（引 `fill.normalize_name`，剪掉全部空白 + 大小写折叠）而不是逐字比：
    同名是 L1 候选的**合并键**，也是候选区那句「已收录」的现算依据。别的通路落进盘上的名字
    没人管过格式（`核证 权之争`、`对抗NPC控制`），逐字比会放过它们的第二条 ⇒
    作者看见两条条目、一个「已收录」，而哪一条会被合并掉没有任何地方说得出。
    判据本体不许在这里重算一遍，只许引它。

    `exclude_id`：改名字时**自己**不算撞车（作者只改了描述、名字一个字没动，
    逐字判同名会当场拒掉这次保存 —— 那是把"查重"做成"查不出别的东西"）。
    """
    key = normalize_name(name)
    return next(
        (c for c in conflicts if c.id != exclude_id and normalize_name(c.name) == key),
        None,
    )


def _same_name_reject(existing: Conflict, renaming: bool = False) -> HTTPException:
    """撞见同名时那句原话 —— 建与改引的是同一个家，只有"改"那一路多指一句路。

    为什么不共用同一句：作者改名字撞上同名时，"已存在"三个字没有回答他下一个问题
    （**那一条是不是我刚想改的这一条？**）。改名这一路必须告诉他怎么处理。
    """
    detail = f"矛盾名称「{existing.name}」已存在"
    if renaming:
        detail += "：换成别的名字，或者去把那一条删掉/合并"
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)


# ==================== API Endpoints ====================

@router.get("")
async def get_conflicts(
    project_path: str = Query(..., description="项目路径"),
    status_filter: Optional[str] = Query(None, description="过滤状态: planning/ongoing/escalating/resolved"),
    current_user: TokenUser = Depends(get_current_user),
    _: None = Depends(require_feature("伏笔与冲突追踪")),
):
    """获取矛盾列表"""
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))
        
        conflicts = wb.conflicts.conflicts
        
        # 过滤状态
        if status_filter:
            conflicts = [c for c in conflicts if c.status.value == status_filter]
        
        return ApiResponse(
            success=True,
            data={
                "conflicts": [entry_to_api(c) for c in conflicts],
                "total": len(conflicts)
            }
        )
    except Exception as e:
        logger.error(f"获取矛盾列表失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@router.get("/{conflict_id}")
async def get_conflict(
    conflict_id: str,
    project_path: str = Query(..., description="项目路径"),
    current_user: TokenUser = Depends(get_current_user),
    _: None = Depends(require_feature("伏笔与冲突追踪")),
):
    """获取矛盾详情"""
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))
        
        conflict = next(
            (c for c in wb.conflicts.conflicts if c.id == conflict_id),
            None
        )
        
        if not conflict:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="矛盾不存在"
            )
        
        return ApiResponse(
            success=True,
            data=entry_to_api(conflict)
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取矛盾详情失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@router.post("")
async def create_conflict(
    project_path: str = Query(..., description="项目路径"),
    conflict_data: ConflictCreateRequest = ...,
    current_user: TokenUser = Depends(get_current_user),
    _: None = Depends(require_feature("伏笔与冲突追踪")),
):
    """创建矛盾"""
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))
        holder = wb.conflicts

        name = _author_name(conflict_data.name)

        # 检查同名（判据与改名那一路同一个家，见 `_duplicate_conflict`）
        existing = _duplicate_conflict(holder.conflicts, name)
        if existing:
            raise _same_name_reject(existing)

        # 创建矛盾
        new_conflict = Conflict(
            id=f"conflict_{uuid.uuid4().hex[:8]}",
            name=name,
            type=conflict_data.type,
            description=conflict_data.description,
            status=ConflictStatus.PLANNING,
            intensity=conflict_data.intensity,
            participants=[],
            timeline=[],
            source=DataSource.USER,
            created_at=datetime.now(),
            updated_at=datetime.now()
        )

        # 添加到列表
        holder.conflicts.append(new_conflict)
        
        # 保存
        wb.save_module("conflicts")
        
        logger.info(f"创建矛盾成功: {name}")
        
        return ApiResponse(
            success=True,
            message="创建矛盾成功",
            data=entry_to_api(new_conflict)
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"创建矛盾失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@router.put("/{conflict_id}")
async def update_conflict(
    conflict_id: str,
    project_path: str = Query(..., description="项目路径"),
    conflict_data: ConflictUpdateRequest = ...,
    current_user: TokenUser = Depends(get_current_user),
    _: None = Depends(require_feature("伏笔与冲突追踪")),
):
    """更新矛盾（面板开着的五格：name / type / description / status / intensity）"""
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))
        # `conflicts` 是 property ⇒ 握一次引用，下面的查找、同名判断与改动都落在同一份列表上
        holder = wb.conflicts

        # 查找矛盾
        conflict = next(
            (c for c in holder.conflicts if c.id == conflict_id),
            None
        )

        if not conflict:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="矛盾不存在"
            )

        # 改名字要查同名，**但自己不算撞车**（作者只改了描述、名字一个字没动，
        # 逐字判同名会当场拒掉这次保存）。判据与新建那一路同一个家。
        new_name = (
            _author_name(conflict_data.name) if conflict_data.name is not None else None
        )
        if new_name is not None:
            existing = _duplicate_conflict(holder.conflicts, new_name, exclude_id=conflict.id)
            if existing:
                raise _same_name_reject(existing, renaming=True)

        wanted = {
            "name": new_name,
            "type": conflict_data.type,
            "description": conflict_data.description,
            "status": conflict_data.status,
            "intensity": conflict_data.intensity,
        }
        # 只把**真的变了**的格子写进去。这一句看着像省几行代码，其实它管着两件会错的事：
        # · 「手改即表态」必须改的是**字**。作者点一下输入框又走开（详情里那几格是失焦即存，
        #   空保存是会发生的）若算表态，我们替他翻了一次采纳态 —— v1.28 禁的
        #   "凭空造出来的一次作者动作"换了个方向而已。
        # · 一个字没变的 PUT 若照样落盘，会多一份基线、多一个 `user_save` 版本，
        #   而盘上的内容与改前完全一样 —— 改动卡上就多出一条没发生的改动。
        dirty = {
            key: value
            for key, value in wanted.items()
            if value is not None and getattr(conflict, key) != value
        }
        if not dirty:
            return ApiResponse(
                success=True,
                message="没有需要保存的改动",
                data=entry_to_api(conflict),
            )

        for key, value in dirty.items():
            setattr(conflict, key, value)
        conflict.updated_at = datetime.now()

        # 手改即表态（判据本体 `models.adopt_on_author_edit`）：这一条如果正躺在
        # `pending`（agent 读不到），作者刚亲手写的这些字就是他的表态。
        flipped = adopt_on_author_edit(conflict)

        # 保存
        wb.save_module("conflicts")

        logger.info(
            f"更新矛盾成功: {conflict.name} 改动={sorted(dirty)}"
            + (" 手改即表态：pending → approved" if flipped else "")
        )
        message = "更新矛盾成功"
        if flipped:
            # 不说这一句，作者改完看见列表上还挂着「待批」，而盘上已经是已采纳 ——
            # 界面与盘各说一套，正是这一族测试反复钉的那种第二份事实。
            message = "更新矛盾成功：这一条你亲手改过，已按你的改动采纳，agent 读得到它"
        return ApiResponse(
            success=True,
            message=message,
            data=entry_to_api(conflict)
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新矛盾失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


@router.delete("/{conflict_id}")
async def delete_conflict(
    conflict_id: str,
    project_path: str = Query(..., description="项目路径"),
    current_user: TokenUser = Depends(get_current_user),
    _: None = Depends(require_feature("伏笔与冲突追踪")),
):
    """删除矛盾"""
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))

        # `conflicts` 是 property（盘上那份一变就整份重读）⇒ 两次访问**可能不是同一个对象**。
        # 取一次引用握在手里，上面那次查找与下面的摘除才落在同一份列表上。
        holder = wb.conflicts

        # 查找矛盾
        conflict = next(
            (c for c in holder.conflicts if c.id == conflict_id),
            None
        )
        
        if not conflict:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="矛盾不存在"
            )
        
        # 删除矛盾 —— 「写盘没成要退回依据那一版」这一条**不在这里实现**。
        # 它住在产地 `WorldBible.save_module`（类注释第三条规矩）：29 个调用点各包一层
        # try 就是 29 份"记得恢复"的纪律，而改字段那一类连原值都没留下来，根本恢复不了。
        # 判据：`tests/test_asset_baseline.py` 的 G 组（三种形状 + 两道闸门各验一次），
        # 这一族在这里只留一条真链证据：`tests/test_conflict_delete.py`。
        holder.conflicts.remove(conflict)
        wb.save_module("conflicts")
        
        logger.info(f"删除矛盾成功: {conflict.name}")
        
        return ApiResponse(
            success=True,
            message="删除矛盾成功"
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除矛盾失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )
