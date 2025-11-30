from typing import Any, Callable, Dict, Optional, Type, TypeVar
from sqlalchemy.orm import Query
from sqlalchemy.ext.declarative import DeclarativeMeta
from sqlalchemy import inspect

# 直接从models导入Base
from app import models

T = TypeVar('T', bound=models.Base)

class UserScopedQuery(Query):
    """
    用户范围查询类，自动为查询添加用户ID条件
    """
    
    def get_user_id_column(self, model_class):
        """获取模型的user_id列"""
        mapper = inspect(model_class)
        if 'user_id' in mapper.c:
            return mapper.c.user_id
        return None
    
    def has_user_id_column(self, model_class):
        """检查模型是否有user_id列"""
        return self.get_user_id_column(model_class) is not None
    
    def filter_by_user(self, user_id: str):
        """根据用户ID过滤查询（用户ID为6位UUID字符串）"""
        user_scoped_models = []
        # 获取查询中的所有实体
        for entity in self._entities:
            if hasattr(entity, 'entity_zero'):
                model_class = entity.entity_zero.type
                if self.has_user_id_column(model_class):
                    user_scoped_models.append(model_class)
        
        # 如果有可过滤的模型，添加用户ID条件
        filtered_query = self
        for model in user_scoped_models:
            user_id_column = self.get_user_id_column(model)
            filtered_query = filtered_query.filter(user_id_column == user_id)
        
        return filtered_query

def get_user_scoped_session(Session, user_id: Optional[str] = None):
    """
    获取用户作用域会话
    
    Args:
        Session: SQLAlchemy会话类
        user_id: 用户ID（6位UUID字符串），如不提供则返回原始会话
        
    Returns:
        带有用户过滤的会话对象
    """
    if user_id is None:
        return Session()
    
    # 创建带有自定义查询类的会话
    session = Session(query_cls=UserScopedQuery)
    
    # 修补查询方法
    original_query = session.query
    
    def user_scoped_query(*args, **kwargs):
        query = original_query(*args, **kwargs)
        return query.filter_by_user(user_id)
    
    # 替换原始查询方法
    session.query = user_scoped_query
    return session

def get_model_factory(user_id: str):
    """
    创建一个模型工厂，自动设置user_id
    
    Args:
        user_id: 用户ID（6位UUID字符串）
        
    Returns:
        模型工厂函数
    """
    
    def model_factory(model_class: Type[T], **kwargs) -> T:
        """
        创建模型实例，自动设置user_id
        
        Args:
            model_class: 模型类
            **kwargs: 模型属性
            
        Returns:
            模型实例
        """
        instance = model_class(**kwargs)
        if hasattr(instance, 'user_id'):
            instance.user_id = user_id
        return instance
    
    return model_factory 