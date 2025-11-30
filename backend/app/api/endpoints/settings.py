"""
设定管理 API 端点
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import List
from app.api.deps import get_db, get_current_user, TokenUser
from app.models import User, Setting, SettingCategory
from app.schemas.base import ApiResponse
from app.schemas.setting import (
    SettingCategoryCreate,
    SettingCategoryUpdate,
    SettingCategoryResponse,
    SettingCreate,
    SettingUpdate,
    SettingResponse,
    SettingListResponse
)

router = APIRouter()

# ===================== 设定分类 API =====================

@router.get("/setting-categories", response_model=ApiResponse)
async def get_setting_categories(
    work_id: str = Query(..., description="作品ID"),
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """获取设定分类列表（如果为空则自动创建默认分类）"""
    categories = db.query(SettingCategory).filter(
        SettingCategory.work_id == work_id,
        SettingCategory.user_id == current_user.id
    ).order_by(SettingCategory.order).all()
    
    # 如果没有分类，自动创建默认分类
    if not categories:
        default_categories = [
            SettingCategory(
                name="世界观设定",
                work_id=work_id,
                order=1,
                user_id=current_user.id
            ),
            SettingCategory(
                name="系统设定",
                work_id=work_id,
                order=2,
                user_id=current_user.id
            )
        ]
        db.add_all(default_categories)
        db.commit()
        for cat in default_categories:
            db.refresh(cat)
        categories = default_categories
    
    return ApiResponse(
        success=True,
        message="获取设定分类列表成功",
        data=[SettingCategoryResponse.model_validate(cat) for cat in categories]
    )

@router.post("/setting-categories", response_model=ApiResponse)
async def create_setting_category(
    category: SettingCategoryCreate,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """创建设定分类"""
    db_category = SettingCategory(
        name=category.name,
        work_id=category.work_id,
        order=category.order,
        user_id=current_user.id
    )
    db.add(db_category)
    db.commit()
    db.refresh(db_category)
    return ApiResponse(
        success=True,
        message="创建设定分类成功",
        data=SettingCategoryResponse.model_validate(db_category)
    )

@router.put("/setting-categories/{category_id}", response_model=ApiResponse)
async def update_setting_category(
    category_id: str,
    category: SettingCategoryUpdate,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """更新设定分类"""
    db_category = db.query(SettingCategory).filter(
        SettingCategory.id == category_id,
        SettingCategory.user_id == current_user.id
    ).first()
    
    if not db_category:
        raise HTTPException(status_code=404, detail="分类不存在")
    
    db_category.name = category.name
    db.commit()
    db.refresh(db_category)
    return ApiResponse(
        success=True,
        message="更新设定分类成功",
        data=SettingCategoryResponse.model_validate(db_category)
    )

@router.delete("/setting-categories/{category_id}", response_model=ApiResponse)
async def delete_setting_category(
    category_id: str,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """删除设定分类"""
    db_category = db.query(SettingCategory).filter(
        SettingCategory.id == category_id,
        SettingCategory.user_id == current_user.id
    ).first()
    
    if not db_category:
        raise HTTPException(status_code=404, detail="分类不存在")
    
    db.delete(db_category)
    db.commit()
    return ApiResponse(
        success=True,
        message="删除设定分类成功",
        data=None
    )

# ===================== 设定 API =====================

@router.get("/settings/list", response_model=ApiResponse)
async def get_settings(
    work_id: str = Query(..., description="作品ID"),
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """获取设定列表"""
    settings = db.query(Setting).filter(
        Setting.work_id == work_id,
        Setting.user_id == current_user.id
    ).all()
    
    return ApiResponse(
        success=True,
        message="获取设定列表成功",
        data={
            "items": [SettingResponse.model_validate(s) for s in settings],
            "total": len(settings)
        }
    )

@router.get("/settings/{setting_id}", response_model=ApiResponse)
async def get_setting(
    setting_id: str,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """获取设定详情"""
    setting = db.query(Setting).filter(
        Setting.id == setting_id,
        Setting.user_id == current_user.id
    ).first()
    
    if not setting:
        raise HTTPException(status_code=404, detail="设定不存在")
    
    return ApiResponse(
        success=True,
        message="获取设定详情成功",
        data=SettingResponse.model_validate(setting)
    )

@router.post("/settings", response_model=ApiResponse)
async def create_setting(
    setting: SettingCreate,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """创建设定"""
    db_setting = Setting(
        name=setting.name,
        work_id=setting.work_id,
        category_id=setting.category_id,
        content=setting.content,
        user_id=current_user.id
    )
    db.add(db_setting)
    db.commit()
    db.refresh(db_setting)
    return ApiResponse(
        success=True,
        message="创建设定成功",
        data=SettingResponse.model_validate(db_setting)
    )

@router.patch("/settings/{setting_id}", response_model=ApiResponse)
async def update_setting_field(
    setting_id: str,
    update_data: dict,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """更新设定字段"""
    setting = db.query(Setting).filter(
        Setting.id == setting_id,
        Setting.user_id == current_user.id
    ).first()
    
    if not setting:
        raise HTTPException(status_code=404, detail="设定不存在")
    
    # 更新允许的字段
    for field, value in update_data.items():
        if field in ['name', 'content']:
            setattr(setting, field, value)
    
    db.commit()
    db.refresh(setting)
    return ApiResponse(
        success=True,
        message="更新设定成功",
        data=SettingResponse.model_validate(setting)
    )

@router.delete("/settings/{setting_id}", response_model=ApiResponse)
async def delete_setting(
    setting_id: str,
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """删除设定"""
    setting = db.query(Setting).filter(
        Setting.id == setting_id,
        Setting.user_id == current_user.id
    ).first()
    
    if not setting:
        raise HTTPException(status_code=404, detail="设定不存在")
    
    db.delete(setting)
    db.commit()
    return ApiResponse(
        success=True,
        message="删除设定成功",
        data=None
    )
