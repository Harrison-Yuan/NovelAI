"""
资源所有权验证中间件
用于确保用户只能访问自己的资源
"""
from fastapi import Depends, HTTPException, status, Request
from typing import Optional, Type, Union, List, Callable, Dict, Any
from sqlalchemy.orm import Session
from app.db.session import get_db
from app.api.deps import get_current_user
from app.models import User, Base

class ResourceNotFoundException(HTTPException):
    """资源未找到异常"""
    def __init__(self, detail: str = "Resource not found"):
        super().__init__(status_code=status.HTTP_404_NOT_FOUND, detail=detail)

class ResourceOwnershipValidator:
    """资源所有权验证器"""
    
    def __init__(
        self, 
        model_class: Type[Base], 
        resource_id_field: str = "id",
        user_id_field: str = "user_id"
    ):
        """
        初始化资源所有权验证器
        
        Args:
            model_class: 要验证的模型类
            resource_id_field: 资源ID字段名称，默认为"id"
            user_id_field: 用户ID字段名称，默认为"user_id"
        """
        self.model_class = model_class
        self.resource_id_field = resource_id_field
        self.user_id_field = user_id_field
        
    def __call__(
        self, 
        character_id: str = None,  # 角色ID参数
        outline_id: str = None,    # 大纲ID参数（6位字符串）
        material_id: int = None,   # 素材ID参数
        work_id: str = None,       # 作品ID参数
        conflict_id: str = None,   # 矛盾ID参数
        plot_id: str = None,       # 情节ID参数
        current_user: User = Depends(get_current_user),
        db: Session = Depends(get_db)
    ) -> str:
        """
        验证当前用户是否拥有指定资源
        
        Args:
            character_id: 角色ID
            outline_id: 大纲ID
            material_id: 素材ID
            work_id: 作品ID
            conflict_id: 矛盾ID
            plot_id: 情节ID
            db: 数据库会话
            current_user: 当前用户
            
        Returns:
            资源对象
            
        Raises:
            ResourceNotFoundException: 如果资源不存在
            HTTPException: 如果用户无权访问该资源
        """
        # 根据模型类型确定使用哪个ID参数
        resource_id = None
        if self.model_class.__name__ == 'Character' and character_id:
            resource_id = character_id
        elif self.model_class.__name__ == 'Outline' and outline_id:
            resource_id = outline_id
        elif self.model_class.__name__ == 'Material' and material_id:
            resource_id = material_id
        elif self.model_class.__name__ == 'Work' and work_id:
            resource_id = work_id
        elif self.model_class.__name__ == 'Conflict' and conflict_id:
            resource_id = conflict_id
        elif self.model_class.__name__ == 'Plot' and plot_id:
            resource_id = plot_id
        
        if resource_id is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Missing required ID parameter for {self.model_class.__name__}"
            )
        
        # 使用临时会话进行权限验证
        from app.db.session import SessionLocal
        temp_db = SessionLocal()
        try:
            # 管理员可以访问所有资源
            if current_user.is_admin:
                resource = temp_db.query(self.model_class).filter(
                    getattr(self.model_class, self.resource_id_field) == resource_id
                ).first()
                if not resource:
                    raise ResourceNotFoundException(f"{self.model_class.__name__} with ID {resource_id} not found")
                return resource_id
                
            # 普通用户只能访问自己的资源
            resource = temp_db.query(self.model_class).filter(
                getattr(self.model_class, self.resource_id_field) == resource_id,
                getattr(self.model_class, self.user_id_field) == current_user.id
            ).first()
            
            if not resource:
                # 检查资源是否存在但不属于当前用户
                resource_exists = temp_db.query(self.model_class).filter(
                    getattr(self.model_class, self.resource_id_field) == resource_id
                ).first() is not None
                
                if resource_exists:
                    # 资源存在但不属于当前用户
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail=f"No permission to access this {self.model_class.__name__}"
                    )
                else:
                    # 资源不存在
                    raise ResourceNotFoundException(f"{self.model_class.__name__} with ID {resource_id} not found")
                    
            return resource_id
        finally:
            temp_db.close()

def validate_resource_ownership(model_class: Type[Base], resource_id_field: str = "id", user_id_field: str = "user_id"):
    """
    创建资源所有权验证器的工厂函数
    
    Args:
        model_class: 要验证的模型类
        resource_id_field: 资源ID字段名称，默认为"id"
        user_id_field: 用户ID字段名称，默认为"user_id"
        
    Returns:
        资源所有权验证器
    """
    return ResourceOwnershipValidator(model_class, resource_id_field, user_id_field)