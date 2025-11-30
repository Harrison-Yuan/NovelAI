from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_current_user, TokenUser
from app.schemas.base import ApiResponse
from app.models import User, Material
from app.middlewares import validate_resource_ownership

router = APIRouter()

# 创建资源所有权验证器
validate_material_ownership = validate_resource_ownership(Material)

@router.post("/create", response_model=ApiResponse)
def create_material(
    material_data: dict,  # 这里应该定义具体的schema
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    创建新素材
    """
    try:
        # 创建素材，自动设置user_id
        material = Material(
            **material_data,
            user_id=current_user.id
        )
        db.add(material)
        db.commit()
        db.refresh(material)
        
        return ApiResponse(
            success=True,
            message="创建素材成功",
            data={"id": material.id}
        )
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"创建素材失败: {str(e)}"
        )

@router.get("/list", response_model=ApiResponse)
def get_materials(
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    获取素材列表 - 只返回当前用户的素材
    """
    try:
        # 查询当前用户的素材
        query = db.query(Material).filter(Material.user_id == current_user.id)
        
        # 计算总数
        total = query.count()
        
        # 分页查询
        materials = query.offset(skip).limit(limit).all()
        
        return ApiResponse(
            success=True,
            message="获取素材列表成功",
            data={
                "items": [{"id": m.id, "name": m.name} for m in materials],
                "total": total
            }
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取素材列表失败: {str(e)}"
        )

@router.get("/{material_id}", response_model=ApiResponse)
def get_material(
    material: Material = Depends(validate_material_ownership),
    db: Session = Depends(get_db)
):
    """
    获取素材详情 - 通过所有权验证器确保只能访问自己的素材
    """
    try:
        return ApiResponse(
            success=True,
            message="获取素材详情成功",
            data={"id": material.id, "name": material.name}
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"获取素材详情失败: {str(e)}"
        )

@router.put("/{material_id}", response_model=ApiResponse)
def update_material(
    material_data: dict,  # 这里应该定义具体的schema
    material: Material = Depends(validate_material_ownership),
    db: Session = Depends(get_db)
):
    """
    更新素材 - 通过所有权验证器确保只能更新自己的素材
    """
    try:
        # 更新素材信息
        for key, value in material_data.items():
            if hasattr(material, key):
                setattr(material, key, value)
        
        db.commit()
        db.refresh(material)
        
        return ApiResponse(
            success=True,
            message="更新素材成功",
            data={"id": material.id}
        )
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"更新素材失败: {str(e)}"
        )

@router.delete("/{material_id}", response_model=ApiResponse)
def delete_material(
    material: Material = Depends(validate_material_ownership),
    db: Session = Depends(get_db)
):
    """
    删除素材 - 通过所有权验证器确保只能删除自己的素材
    """
    try:
        db.delete(material)
        db.commit()
        
        return ApiResponse(
            success=True,
            message="删除素材成功",
            data=None
        )
    except Exception as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"删除素材失败: {str(e)}"
        ) 