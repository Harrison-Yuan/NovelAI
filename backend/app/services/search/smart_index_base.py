"""
智能索引基类
支持动态字段检测和可扩展的索引策略
"""

import hashlib
import json
from typing import Dict, List, Optional, Any, Set, Type
from dataclasses import dataclass
from datetime import datetime
from sqlalchemy.orm import Session
from sqlalchemy.inspection import inspect

from app.core.logging_config import get_logger

logger = get_logger(__name__)


@dataclass
class IndexConfig:
    """索引配置"""
    # 需要索引的字段列表（为空则索引所有文本字段）
    indexed_fields: Optional[List[str]] = None
    
    # 排除的字段列表
    excluded_fields: Set[str] = None
    
    # 字段权重（用于搜索排序）
    field_weights: Dict[str, float] = None
    
    # 字段格式化函数
    field_formatters: Dict[str, callable] = None
    
    def __post_init__(self):
        if self.excluded_fields is None:
            self.excluded_fields = {
                'id', 'user_id', 'created_at', 'updated_at', 
                'password', 'token', 'secret', 'key'
            }
        if self.field_weights is None:
            self.field_weights = {}
        if self.field_formatters is None:
            self.field_formatters = {}


class SmartIndexExtractor:
    """智能索引内容提取器"""
    
    def __init__(self, config: IndexConfig = None):
        self.config = config or IndexConfig()
    
    def extract_from_model(self, model_instance: Any, model_class: Type = None) -> str:
        """
        从 SQLAlchemy 模型实例中提取可索引内容
        
        Args:
            model_instance: 模型实例
            model_class: 模型类（可选，用于获取列信息）
        
        Returns:
            组合的文本内容
        """
        if model_class is None:
            model_class = type(model_instance)
        
        # 获取模型的所有列
        mapper = inspect(model_class)
        columns = {col.key: col for col in mapper.columns}
        
        # 提取文本字段
        text_parts = []
        
        # 如果指定了索引字段，只处理这些字段
        if self.config.indexed_fields:
            fields_to_index = self.config.indexed_fields
        else:
            # 否则索引所有文本类型字段
            fields_to_index = [
                col_name for col_name, col in columns.items()
                if self._is_text_column(col) and col_name not in self.config.excluded_fields
            ]
        
        # 提取每个字段的内容
        for field_name in fields_to_index:
            value = getattr(model_instance, field_name, None)
            if value:
                # 应用字段格式化器
                formatter = self.config.field_formatters.get(field_name)
                if formatter:
                    formatted = formatter(value)
                else:
                    formatted = self._default_format(field_name, value)
                
                if formatted:
                    text_parts.append(formatted)
        
        return "\n".join(text_parts)
    
    def extract_from_dict(self, data: Dict[str, Any], prefix: str = "") -> str:
        """
        从字典中提取可索引内容
        
        Args:
            data: 数据字典
            prefix: 字段名前缀
        
        Returns:
            组合的文本内容
        """
        text_parts = []
        
        for key, value in data.items():
            # 跳过排除的字段
            if key in self.config.excluded_fields:
                continue
            
            # 如果指定了索引字段，检查是否在列表中
            if self.config.indexed_fields and key not in self.config.indexed_fields:
                continue
            
            # 处理不同类型的值
            if value is None:
                continue
            elif isinstance(value, dict):
                # 递归处理嵌套字典
                nested = self.extract_from_dict(value, prefix=f"{key}.")
                if nested:
                    text_parts.append(nested)
            elif isinstance(value, (list, tuple)):
                # 处理列表
                for item in value:
                    if isinstance(item, dict):
                        nested = self.extract_from_dict(item, prefix=f"{key}.")
                        if nested:
                            text_parts.append(nested)
                    elif isinstance(item, str):
                        text_parts.append(f"{self._format_field_name(key)}：{item}")
            elif isinstance(value, str):
                # 字符串直接添加
                formatter = self.config.field_formatters.get(key)
                if formatter:
                    formatted = formatter(value)
                else:
                    formatted = f"{self._format_field_name(key)}：{value}"
                if formatted:
                    text_parts.append(formatted)
            elif isinstance(value, (int, float, bool)):
                # 数值类型转换为字符串
                text_parts.append(f"{self._format_field_name(key)}：{value}")
        
        return "\n".join(text_parts)
    
    def _is_text_column(self, column) -> bool:
        """判断列是否为文本类型"""
        column_type = str(column.type).lower()
        return any(t in column_type for t in ['text', 'string', 'varchar', 'char'])
    
    def _default_format(self, field_name: str, value: Any) -> str:
        """默认的字段格式化"""
        if not value:
            return ""
        
        # 格式化字段名
        formatted_name = self._format_field_name(field_name)
        
        # 处理不同类型的值
        if isinstance(value, str):
            return f"{formatted_name}：{value}"
        elif isinstance(value, dict):
            return self.extract_from_dict(value)
        elif isinstance(value, (list, tuple)):
            items = [str(item) for item in value if item]
            if items:
                return f"{formatted_name}：{', '.join(items)}"
        else:
            return f"{formatted_name}：{value}"
        
        return ""
    
    def _format_field_name(self, field_name: str) -> str:
        """格式化字段名为中文"""
        field_name_map = {
            'name': '名称',
            'title': '标题',
            'content': '内容',
            'description': '描述',
            'background': '背景',
            'personality': '性格',
            'appearance': '外貌',
            'relationship': '关系',
            'status': '状态',
            'other': '其他',
            'summary': '摘要',
            'outline': '大纲',
            'notes': '备注',
            'tags': '标签',
            'category': '分类',
        }
        return field_name_map.get(field_name, field_name)
    
    def compute_content_hash(self, content: str) -> str:
        """计算内容哈希"""
        return hashlib.sha256(content.encode()).hexdigest()
    
    def detect_changes(
        self, 
        old_instance: Any, 
        new_instance: Any,
        model_class: Type = None
    ) -> Dict[str, Any]:
        """
        检测模型实例的字段变更
        
        Returns:
            {
                'changed_fields': ['field1', 'field2'],
                'old_values': {'field1': 'old', 'field2': 'old'},
                'new_values': {'field1': 'new', 'field2': 'new'},
                'needs_reindex': True/False
            }
        """
        if model_class is None:
            model_class = type(new_instance)
        
        mapper = inspect(model_class)
        columns = {col.key: col for col in mapper.columns}
        
        changed_fields = []
        old_values = {}
        new_values = {}
        
        # 确定需要检查的字段
        if self.config.indexed_fields:
            fields_to_check = self.config.indexed_fields
        else:
            fields_to_check = [
                col_name for col_name, col in columns.items()
                if self._is_text_column(col) and col_name not in self.config.excluded_fields
            ]
        
        # 检查每个字段
        for field_name in fields_to_check:
            old_value = getattr(old_instance, field_name, None) if old_instance else None
            new_value = getattr(new_instance, field_name, None)
            
            if old_value != new_value:
                changed_fields.append(field_name)
                old_values[field_name] = old_value
                new_values[field_name] = new_value
        
        # 判断是否需要重新索引
        needs_reindex = len(changed_fields) > 0
        
        return {
            'changed_fields': changed_fields,
            'old_values': old_values,
            'new_values': new_values,
            'needs_reindex': needs_reindex
        }


class IndexMetadata:
    """索引元数据管理"""
    
    @staticmethod
    def create_metadata(
        entity_id: str,
        entity_type: str,
        content: str,
        content_hash: str,
        indexed_fields: List[str],
        user_id: int,
        work_id: Optional[str] = None,
        extra: Dict[str, Any] = None
    ) -> Dict[str, Any]:
        """创建索引元数据"""
        return {
            'entity_id': entity_id,
            'entity_type': entity_type,
            'content': content,
            'content_hash': content_hash,
            'indexed_fields': indexed_fields,
            'user_id': user_id,
            'work_id': work_id,
            'extra': extra or {},
            'created_at': datetime.now().isoformat(),
            'updated_at': datetime.now().isoformat()
        }
    
    @staticmethod
    def update_metadata(
        metadata: Dict[str, Any],
        content: str = None,
        content_hash: str = None,
        indexed_fields: List[str] = None,
        extra: Dict[str, Any] = None
    ) -> Dict[str, Any]:
        """更新索引元数据"""
        if content is not None:
            metadata['content'] = content
        if content_hash is not None:
            metadata['content_hash'] = content_hash
        if indexed_fields is not None:
            metadata['indexed_fields'] = indexed_fields
        if extra is not None:
            metadata['extra'].update(extra)
        
        metadata['updated_at'] = datetime.now().isoformat()
        return metadata
