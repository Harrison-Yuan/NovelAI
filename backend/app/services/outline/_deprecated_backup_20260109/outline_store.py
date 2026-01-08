"""
大纲存储管理

负责大纲的持久化存储到项目目录
存储位置：.novelai/outline/outline.json
"""

import json
from pathlib import Path
from typing import Optional
from datetime import datetime

from app.core.logging_config import get_logger
from app.services.project.project_context import project_context
from app.services.outline.outline_schema import (
    NovelOutline, 
    OutlineMeta,
    create_empty_outline
)

logger = get_logger(__name__)


class OutlineStore:
    """大纲存储管理"""
    
    def __init__(self, project_path: Optional[Path] = None):
        self.project_path = Path(project_path) if project_path else project_context.get_project_path()
        if not self.project_path:
            raise ValueError("没有打开的项目")
        
        self.storage_dir = self.project_path / ".novelai" / "outline"
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self.outline_file = self.storage_dir / "outline.json"
    
    def exists(self) -> bool:
        """检查大纲是否存在"""
        return self.outline_file.exists()
    
    def load(self) -> Optional[NovelOutline]:
        """加载大纲"""
        if not self.exists():
            return None
        
        try:
            with open(self.outline_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
            outline = NovelOutline.model_validate(data)
            logger.info(f"📖 加载大纲: {outline.meta.title} (章节: {outline.meta.latest_chapter_processed})")
            return outline
        except Exception as e:
            logger.error(f"❌ 加载大纲失败: {e}")
            return None
    
    def save(self, outline: NovelOutline) -> bool:
        """保存大纲"""
        try:
            # 更新时间戳
            outline.meta.updated_at = datetime.now().isoformat()
            
            with open(self.outline_file, 'w', encoding='utf-8') as f:
                json.dump(outline.model_dump(), f, ensure_ascii=False, indent=2)
            
            logger.info(f"💾 保存大纲: {outline.meta.title}")
            return True
        except Exception as e:
            logger.error(f"❌ 保存大纲失败: {e}")
            return False
    
    def get_or_create(self, project_id: str, title: str = "") -> NovelOutline:
        """获取或创建大纲"""
        outline = self.load()
        if outline:
            return outline
        
        # 创建新大纲
        outline = create_empty_outline(project_id, title)
        self.save(outline)
        logger.info(f"✨ 创建新大纲: {title}")
        return outline
    
    def update_meta(self, latest_chapter: int = None, title: str = None):
        """更新元数据"""
        outline = self.load()
        if not outline:
            return
        
        if latest_chapter is not None:
            outline.meta.latest_chapter_processed = latest_chapter
        if title is not None:
            outline.meta.title = title
        
        self.save(outline)
    
    def backup(self) -> Optional[Path]:
        """备份大纲"""
        if not self.exists():
            return None
        
        backup_name = f"outline_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        backup_path = self.storage_dir / backup_name
        
        try:
            import shutil
            shutil.copy(self.outline_file, backup_path)
            logger.info(f"📦 大纲备份: {backup_path}")
            return backup_path
        except Exception as e:
            logger.error(f"❌ 备份失败: {e}")
            return None
    
    def delete(self) -> bool:
        """删除大纲"""
        if not self.exists():
            return True
        
        try:
            self.outline_file.unlink()
            logger.info("🗑️ 删除大纲")
            return True
        except Exception as e:
            logger.error(f"❌ 删除失败: {e}")
            return False
