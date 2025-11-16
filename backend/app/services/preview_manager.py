"""
预览管理器
管理 Agent 操作的预览、确认和撤销
"""

from typing import Dict, Any, Optional
from datetime import datetime, timedelta
import uuid
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class PreviewData:
    """预览数据"""
    def __init__(
        self,
        preview_id: str,
        operation_type: str,
        work_id: str,
        user_id: int,
        preview_data: Dict[str, Any],
        tool_name: str,
        tool_args: Dict[str, Any],
        created_at: datetime
    ):
        self.preview_id = preview_id
        self.operation_type = operation_type
        self.work_id = work_id
        self.user_id = user_id
        self.preview_data = preview_data
        self.tool_name = tool_name
        self.tool_args = tool_args
        self.created_at = created_at
        self.confirmed = False
        self.rejected = False


class PreviewManager:
    """预览管理器（单例）"""
    
    _instance = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        
        self._previews: Dict[str, PreviewData] = {}
        self._initialized = True
        logger.info("PreviewManager initialized")
    
    def create_preview(
        self,
        operation_type: str,
        work_id: str,
        user_id: int,
        preview_data: Dict[str, Any],
        tool_name: str,
        tool_args: Dict[str, Any]
    ) -> str:
        """
        创建预览
        
        Returns:
            preview_id: 预览ID
        """
        preview_id = f"preview_{uuid.uuid4().hex[:16]}"
        
        preview = PreviewData(
            preview_id=preview_id,
            operation_type=operation_type,
            work_id=work_id,
            user_id=user_id,
            preview_data=preview_data,
            tool_name=tool_name,
            tool_args=tool_args,
            created_at=datetime.now()
        )
        
        self._previews[preview_id] = preview
        
        logger.info(f"Preview created: {preview_id}, type={operation_type}, user={user_id}")
        
        # 清理过期预览（超过1小时）
        self._cleanup_expired_previews()
        
        return preview_id
    
    def get_preview(self, preview_id: str) -> Optional[PreviewData]:
        """获取预览"""
        return self._previews.get(preview_id)
    
    def confirm_preview(self, preview_id: str) -> Optional[PreviewData]:
        """
        确认预览
        
        Returns:
            PreviewData: 预览数据，用于执行实际操作
        """
        preview = self._previews.get(preview_id)
        
        if not preview:
            logger.warning(f"Preview not found: {preview_id}")
            return None
        
        if preview.confirmed:
            logger.warning(f"Preview already confirmed: {preview_id}")
            return None
        
        if preview.rejected:
            logger.warning(f"Preview was rejected: {preview_id}")
            return None
        
        preview.confirmed = True
        logger.info(f"Preview confirmed: {preview_id}")
        
        return preview
    
    def reject_preview(self, preview_id: str) -> bool:
        """
        拒绝预览
        
        Returns:
            bool: 是否成功拒绝
        """
        preview = self._previews.get(preview_id)
        
        if not preview:
            logger.warning(f"Preview not found: {preview_id}")
            return False
        
        if preview.confirmed:
            logger.warning(f"Preview already confirmed: {preview_id}")
            return False
        
        preview.rejected = True
        logger.info(f"Preview rejected: {preview_id}")
        
        # 从缓存中删除
        del self._previews[preview_id]
        
        return True
    
    def delete_preview(self, preview_id: str) -> bool:
        """删除预览"""
        if preview_id in self._previews:
            del self._previews[preview_id]
            logger.info(f"Preview deleted: {preview_id}")
            return True
        return False
    
    def _cleanup_expired_previews(self):
        """清理过期预览（超过1小时）"""
        now = datetime.now()
        expired_ids = []
        
        for preview_id, preview in self._previews.items():
            if now - preview.created_at > timedelta(hours=1):
                expired_ids.append(preview_id)
        
        for preview_id in expired_ids:
            del self._previews[preview_id]
            logger.info(f"Expired preview cleaned up: {preview_id}")
    
    def get_user_previews(self, user_id: int) -> list[PreviewData]:
        """获取用户的所有预览"""
        return [
            preview for preview in self._previews.values()
            if preview.user_id == user_id
        ]
    
    def clear_user_previews(self, user_id: int):
        """清除用户的所有预览"""
        preview_ids = [
            preview_id for preview_id, preview in self._previews.items()
            if preview.user_id == user_id
        ]
        
        for preview_id in preview_ids:
            del self._previews[preview_id]
        
        logger.info(f"Cleared {len(preview_ids)} previews for user {user_id}")


# 全局预览管理器实例
preview_manager = PreviewManager()
