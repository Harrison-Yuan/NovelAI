"""
验证器注册表
管理和调度所有验证器
"""

from typing import Dict, Any
from sqlalchemy.orm import Session

from app.langgraph_agent.validators.base import (
    BaseValidator,
    GenericValidator,
    ValidationResult
)
from app.langgraph_agent.validators.chapter_validators import (
    CreateChapterValidator,
    GenerateContentValidator,
    ModifyChapterValidator
)
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class ValidatorRegistry:
    """验证器注册表"""
    
    def __init__(self):
        self._validators: Dict[str, BaseValidator] = {}
        self._generic_validator = GenericValidator()
        self._register_default_validators()
    
    def _register_default_validators(self):
        """注册默认验证器"""
        # 章节相关
        self.register("create_chapter", CreateChapterValidator())
        self.register("generate_chapter_content", GenerateContentValidator())
        self.register("modify_chapter", ModifyChapterValidator())
        
        logger.info(f"✅ 已注册 {len(self._validators)} 个工具验证器")
    
    def register(self, tool_name: str, validator: BaseValidator):
        """
        注册工具验证器
        
        Args:
            tool_name: 工具名称
            validator: 验证器实例
        """
        self._validators[tool_name] = validator
        logger.debug(f"注册验证器: {tool_name} -> {validator.__class__.__name__}")
    
    async def validate(
        self,
        tool_name: str,
        task: Dict[str, Any],
        result: Any,
        db: Session
    ) -> ValidationResult:
        """
        执行验证
        
        验证流程:
        1. 先执行通用验证
        2. 如果有工具特定验证器,执行特定验证
        3. 返回验证结果
        
        Args:
            tool_name: 工具名称
            task: 任务信息
            result: 工具执行结果
            db: 数据库会话
            
        Returns:
            验证结果
        """
        
        logger.debug(f"🔍 开始验证: {tool_name}")
        
        try:
            # 1. 通用验证
            generic_result = await self._generic_validator.validate(task, result, db)
            if not generic_result.success:
                logger.warning(f"⚠️  通用验证失败: {generic_result.reason}")
                return generic_result
            
            # 2. 工具特定验证
            if tool_name in self._validators:
                validator = self._validators[tool_name]
                specific_result = await validator.validate(task, result, db)
                
                if not specific_result.success:
                    logger.warning(f"⚠️  {tool_name}验证失败: {specific_result.reason}")
                    return specific_result
                
                logger.debug(f"✅ {tool_name}验证通过")
                return specific_result
            else:
                # 无特定验证器,通用验证通过即可
                logger.debug(f"ℹ️  {tool_name}无特定验证器,使用通用验证")
                return generic_result
                
        except Exception as e:
            logger.error(f"❌ 验证过程出错: {e}")
            return ValidationResult(
                success=False,
                reason=f"验证过程异常: {str(e)}",
                severity="error",
                suggestions=["检查验证器实现", "查看错误日志"]
            )
    
    def has_validator(self, tool_name: str) -> bool:
        """检查是否有特定工具的验证器"""
        return tool_name in self._validators
    
    def get_registered_tools(self) -> list:
        """获取已注册验证器的工具列表"""
        return list(self._validators.keys())


# 全局单例
validator_registry = ValidatorRegistry()
