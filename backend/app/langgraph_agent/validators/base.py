"""
验证器基类
定义验证器接口和通用验证逻辑
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, Optional, List
from enum import Enum
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.logging_config import get_logger

logger = get_logger(__name__)


class ValidationLevel(str, Enum):
    """验证级别"""
    STRICT = "strict"      # 严格模式: 所有验证必须通过
    NORMAL = "normal"      # 正常模式: 错误停止,警告继续
    LENIENT = "lenient"    # 宽松模式: 仅记录,不停止


class ValidationResult(BaseModel):
    """验证结果"""
    success: bool = Field(..., description="验证是否通过")
    reason: Optional[str] = Field(None, description="失败原因")
    severity: str = Field("error", description="严重程度: error, warning, info")
    suggestions: List[str] = Field(default_factory=list, description="修正建议")
    data: Optional[Dict[str, Any]] = Field(None, description="验证数据")
    
    def is_critical(self) -> bool:
        """是否是严重错误"""
        return self.severity == "error"
    
    def is_warning(self) -> bool:
        """是否是警告"""
        return self.severity == "warning"
    
    def is_info(self) -> bool:
        """是否是信息"""
        return self.severity == "info"


class BaseValidator(ABC):
    """验证器基类"""
    
    @abstractmethod
    async def validate(
        self,
        task: Dict[str, Any],
        result: Any,
        db: Session
    ) -> ValidationResult:
        """
        验证任务执行结果
        
        Args:
            task: 任务信息
            result: 工具执行结果
            db: 数据库会话
            
        Returns:
            验证结果
        """
        pass


class GenericValidator(BaseValidator):
    """通用验证器 - 适用于所有工具的基础验证"""
    
    async def validate(
        self,
        task: Dict[str, Any],
        result: Any,
        db: Session
    ) -> ValidationResult:
        """
        执行通用验证
        
        验证项:
        1. 检查result不为None
        2. 检查result.success标志
        3. 检查result.error
        4. 检查result.data
        """
        
        # 1. 检查result不为None
        if result is None:
            return ValidationResult(
                success=False,
                reason="工具返回结果为None",
                severity="error",
                suggestions=["检查工具执行逻辑", "确保工具有返回值"]
            )
        
        # 2. 检查success标志
        if hasattr(result, 'success'):
            if not result.success:
                error_msg = getattr(result, 'error', '未知错误')
                return ValidationResult(
                    success=False,
                    reason=f"工具执行失败: {error_msg}",
                    severity="error",
                    suggestions=["检查工具参数", "查看错误日志"]
                )
        
        # 3. 检查error字段
        if hasattr(result, 'error') and result.error:
            return ValidationResult(
                success=False,
                reason=f"工具返回错误: {result.error}",
                severity="error"
            )
        
        # 4. 检查data字段(警告级别)
        if hasattr(result, 'data'):
            if result.data is None:
                return ValidationResult(
                    success=True,  # 不阻止执行
                    reason="返回数据为空",
                    severity="warning",
                    suggestions=["检查工具是否应该返回数据"]
                )
        
        # 所有检查通过
        return ValidationResult(
            success=True,
            severity="info"
        )
