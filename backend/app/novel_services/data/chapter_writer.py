"""章节文件写入器 - 纯IO，无业务逻辑"""

from pathlib import Path
from typing import Optional
import re
import time
from datetime import datetime
from app.core.logging_config import get_logger

logger = get_logger(__name__)

# 🔥 延迟导入，避免循环依赖
def _get_registry(project_path: Path):
    """获取章节映射表实例（延迟导入）"""
    try:
        from app.services.chapter import ChapterRegistry
        return ChapterRegistry(project_path)
    except Exception as e:
        logger.debug(f"无法加载章节映射表: {e}")
        return None


class ChapterWriter:
    """章节文件写入器
    
    职责：
    - 创建章节文件
    - 更新章节文件
    - 删除章节文件
    - 移动/重命名章节文件
    - 不包含任何业务逻辑
    """
    
    @staticmethod
    def create_chapter(
        chapters_dir: Path,
        chapter_id: str,
        title: str,
        content: str = ""
    ) -> bool:
        """创建章节文件
        
        Args:
            chapters_dir: 章节目录
            chapter_id: 章节ID
            title: 章节标题
            content: 章节内容
            
        Returns:
            是否创建成功
        """
        try:
            chapters_dir.mkdir(parents=True, exist_ok=True)
            
            chapter_file = chapters_dir / f"{chapter_id}.md"
            
            # 如果文件已存在，添加时间戳
            if chapter_file.exists():
                timestamp = int(time.time())
                chapter_id_with_ts = f"{chapter_id}_{timestamp}"
                chapter_file = chapters_dir / f"{chapter_id_with_ts}.md"
                logger.warning(f"章节文件已存在，使用新ID: {chapter_id_with_ts}")
                chapter_id = chapter_id_with_ts
            
            # 写入文件
            with open(chapter_file, 'w', encoding='utf-8') as f:
                f.write(f"# {title}\n\n{content}")
            
            logger.info(f"创建章节文件: {chapter_file.name}")
            
            # 🔥 更新章节映射表
            try:
                project_path = chapters_dir.parent
                registry = _get_registry(project_path)
                if registry:
                    # 从chapter_id提取序号
                    import re
                    match = re.match(r'chapter_(\d+)', chapter_id)
                    if match:
                        order = int(match.group(1))
                        registry.add_chapter({
                            "order": order,
                            "chapter_id": chapter_id,
                            "title": title,
                            "file_path": f"chapters/{chapter_id}.md",
                            "word_count": len(content.strip()),
                            "has_content": bool(content.strip()),
                            "has_l1_index": False,
                            "created_at": datetime.now().isoformat(),
                            "updated_at": datetime.now().isoformat()
                        })
                        logger.debug(f"✅ 已更新映射表: order={order}")
            except Exception as e:
                logger.warning(f"⚠️ 更新映射表失败: {e}")
            
            return True
        
        except Exception as e:
            logger.error(f"创建章节文件失败: {e}")
            return False
    
    @staticmethod
    def update_chapter(
        chapters_dir: Path,
        chapter_id: str,
        content: str,
        mode: str = "replace",
        new_title: str = None
    ) -> bool:
        """更新章节文件
        
        Args:
            chapters_dir: 章节目录
            chapter_id: 章节ID
            content: 新内容
            mode: 更新模式（replace=替换，append=追加）
            new_title: 新标题（如果提供，同时更新文件头部标题）
            
        Returns:
            是否更新成功
        """
        try:
            chapter_file = chapters_dir / f"{chapter_id}.md"
            
            if not chapter_file.exists():
                logger.error(f"章节文件不存在: {chapter_id}")
                return False
            
            # 读取现有内容以获取标题
            with open(chapter_file, 'r', encoding='utf-8') as f:
                lines = f.read().split('\n')
            
            title = "未命名章节"
            if lines and lines[0].startswith('# '):
                title = lines[0][2:].strip()
            
            # 🔥 如果提供了新标题，使用新标题
            if new_title:
                title = new_title
            
            # 根据模式更新内容
            if mode == "append":
                existing_content = '\n'.join(lines[2:]) if len(lines) > 2 else ''
                new_content = existing_content + "\n\n" + content
            else:
                new_content = content
            
            # 写入文件
            with open(chapter_file, 'w', encoding='utf-8') as f:
                f.write(f"# {title}\n\n{new_content}")
            
            logger.info(f"更新章节文件: {chapter_file.name}, mode={mode}")
            
            # 🔥 更新章节映射表
            try:
                project_path = chapters_dir.parent
                registry = _get_registry(project_path)
                if registry:
                    # 从chapter_id提取序号
                    import re
                    match = re.match(r'chapter_(\d+)', chapter_id)
                    if match:
                        order = int(match.group(1))
                        registry.update_chapter(order, {
                            "title": title,
                            "word_count": len(new_content.strip()),
                            "has_content": bool(new_content.strip()),
                            "updated_at": datetime.now().isoformat()
                        })
                        logger.debug(f"✅ 已更新映射表: order={order}")
            except Exception as e:
                logger.warning(f"⚠️ 更新映射表失败: {e}")
            
            return True
        
        except Exception as e:
            logger.error(f"更新章节文件失败: {e}")
            return False
    
    @staticmethod
    def delete_chapter(chapters_dir: Path, chapter_id: str) -> bool:
        """删除章节文件
        
        Args:
            chapters_dir: 章节目录
            chapter_id: 章节ID
            
        Returns:
            是否删除成功
        """
        try:
            chapter_file = chapters_dir / f"{chapter_id}.md"
            
            if not chapter_file.exists():
                logger.error(f"章节文件不存在: {chapter_id}")
                return False
            
            chapter_file.unlink()
            logger.info(f"删除章节文件: {chapter_file.name}")
            
            # 🔥 更新章节映射表
            try:
                project_path = chapters_dir.parent
                registry = _get_registry(project_path)
                if registry:
                    # 从chapter_id提取序号
                    import re
                    match = re.match(r'chapter_(\d+)', chapter_id)
                    if match:
                        order = int(match.group(1))
                        registry.delete_chapter(order)
                        logger.debug(f"✅ 已从映射表删除: order={order}")
            except Exception as e:
                logger.warning(f"⚠️ 更新映射表失败: {e}")
            
            return True
        
        except Exception as e:
            logger.error(f"删除章节文件失败: {e}")
            return False
    
    @staticmethod
    def move_chapter(
        chapters_dir: Path,
        old_chapter_id: str,
        new_chapter_id: str
    ) -> bool:
        """移动/重命名章节文件
        
        Args:
            chapters_dir: 章节目录
            old_chapter_id: 旧章节ID
            new_chapter_id: 新章节ID
            
        Returns:
            是否移动成功
        """
        try:
            old_file = chapters_dir / f"{old_chapter_id}.md"
            new_file = chapters_dir / f"{new_chapter_id}.md"
            
            if not old_file.exists():
                logger.error(f"章节文件不存在: {old_chapter_id}")
                return False
            
            if new_file.exists():
                logger.error(f"目标文件已存在: {new_chapter_id}")
                return False
            
            old_file.rename(new_file)
            logger.info(f"移动章节文件: {old_chapter_id} -> {new_chapter_id}")
            return True
        
        except Exception as e:
            logger.error(f"移动章节文件失败: {e}")
            return False
    
    @staticmethod
    def generate_chapter_id(title: str, order: int) -> str:
        """生成章节ID
        
        Args:
            title: 章节标题
            order: 章节序号
            
        Returns:
            章节ID
        """
        # 清理标题中的特殊字符
        safe_title = re.sub(r'[<>:"/\\|?*]', '_', title)
        return f"chapter_{order:05d}_{safe_title}"
