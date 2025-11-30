"""
本地模板服务

从本地 JSON 文件加载大纲模板
"""

import json
import os
from pathlib import Path
from typing import List, Dict, Optional
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class LocalTemplateService:
    """本地模板服务"""
    
    def __init__(self):
        self.templates: List[Dict] = []
        self._load_templates()
    
    def _load_templates(self):
        """从本地 JSON 文件加载模板"""
        try:
            # 模板文件路径
            template_file = Path(__file__).parent.parent / "data" / "outline_templates.json"
            
            if not template_file.exists():
                logger.warning(f"模板文件不存在: {template_file}")
                return
            
            # 读取 JSON
            with open(template_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
                self.templates = data.get('templates', [])
            
            logger.info(f"✅ 加载本地模板: {len(self.templates)} 个")
            
        except Exception as e:
            logger.error(f"加载本地模板失败: {e}")
    
    def get_all_templates(self, category: Optional[str] = None) -> List[Dict]:
        """
        获取所有模板
        
        Args:
            category: 可选的分类过滤
        
        Returns:
            模板列表
        """
        if category:
            return [t for t in self.templates if t.get('category') == category]
        return self.templates
    
    def get_template_by_id(self, template_id: str) -> Optional[Dict]:
        """
        根据 ID 获取模板
        
        Args:
            template_id: 模板 ID
        
        Returns:
            模板数据或 None
        """
        for template in self.templates:
            if template.get('id') == template_id:
                return template
        return None
    
    def get_categories(self) -> List[str]:
        """
        获取所有分类
        
        Returns:
            分类列表
        """
        categories = set()
        for template in self.templates:
            if 'category' in template:
                categories.add(template['category'])
        return sorted(list(categories))


# 全局单例
_local_template_service: Optional[LocalTemplateService] = None


def get_local_template_service() -> LocalTemplateService:
    """获取本地模板服务单例"""
    global _local_template_service
    if _local_template_service is None:
        _local_template_service = LocalTemplateService()
    return _local_template_service
