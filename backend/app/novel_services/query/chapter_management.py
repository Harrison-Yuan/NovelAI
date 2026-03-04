"""章节管理服务 - 使用 ChapterRegistry"""

from pathlib import Path
from typing import Dict, List, Optional
from app.novel_services.data.chapter_reader import ChapterFileReader
from app.novel_services.data.chapter_writer import ChapterWriter
from app.novel_services import chapter_utils
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class ChapterManagementService:
    """章节管理服务
    
    职责：
    - 构建章节树
    - 管理章节（创建、更新、删除、移动）
    - 提取章节序号
    - 不直接进行IO操作
    """
    
    def __init__(self, project_path: Path):
        """初始化
        
        Args:
            project_path: 项目路径
        """
        self.project_path = project_path
        self.chapters_dir = project_path / "chapters"
        self.reader = ChapterFileReader()
        self.writer = ChapterWriter()
    
    def get_chapter_tree(self, work_id: str, work_name: str, volumes: List[Dict]) -> Dict:
        """获取章节树结构（使用章节映射表）
        
        Args:
            work_id: 作品ID
            work_name: 作品名称
            volumes: 卷列表（保留参数以兼容旧代码，但不使用）
            
        Returns:
            章节树数据
        """
        # 🔥 优先使用章节映射表
        try:
            from app.services.chapter import ChapterRegistry
            registry = ChapterRegistry(self.project_path)
            
            if registry.exists():
                # 从映射表获取所有章节
                all_chapters = registry.get_all_chapters(sort_by="order")
                
                if not all_chapters:
                    return self._build_empty_tree(work_id, work_name)
                
                # 为每个章节添加必要字段
                for ch in all_chapters:
                    ch["chapter_number"] = ch["order"]
                    # 映射表中已有这些字段，直接使用
                    # ch["title"], ch["has_content"], ch["word_count"]
                
                # 构建章节树
                tree = {
                    "work_id": work_id,
                    "work_title": work_name,
                    "total_volumes": 1,
                    "total_chapters": len(all_chapters),
                    "volumes": [{
                        "volume_id": None,
                        "title": "正文",
                        "order": 1,
                        "chapter_count": len(all_chapters),
                        "chapters": all_chapters
                    }]
                }
                
                logger.debug(f"✅ 从映射表获取章节树: {len(all_chapters)} 章")
                return tree
        
        except Exception as e:
            logger.warning(f"⚠️ 从映射表获取章节树失败，降级到文件系统: {e}")
        
        # 降级方案：使用原有逻辑
        return self._get_chapter_tree_from_filesystem(work_id, work_name, volumes)
    
    def create_chapter(
        self,
        title: str,
        content: str = "",
        work_id: str = "",
        work_name: str = ""
    ) -> Dict:
        """创建新章节
        
        Args:
            title: 章节标题
            content: 章节内容
            work_id: 作品ID
            work_name: 作品名称
            
        Returns:
            创建结果
        """
        # 🔥 使用 Registry 获取下一个序号
        next_order = self._get_next_order()
        logger.info(f"分配章节序号: {next_order}")
        
        # 生成章节ID
        chapter_id = self.writer.generate_chapter_id(title, next_order)
        
        # 创建章节文件
        success = self.writer.create_chapter(
            self.chapters_dir,
            chapter_id,
            title,
            content
        )
        
        if not success:
            raise Exception("创建章节文件失败")
        
        word_count = len(content.strip())
        
        return {
            "chapter_id": chapter_id,
            "title": title,
            "content": content,
            "order": next_order,
            "word_count": word_count,
            "work_id": work_id,
            "work_title": work_name
        }
    
    def update_chapter(
        self,
        chapter_id: str,
        content: str,
        mode: str = "replace"
    ) -> Dict:
        """更新章节内容
        
        Args:
            chapter_id: 章节ID
            content: 新内容
            mode: 更新模式（replace/append）
            
        Returns:
            更新结果
        """
        # 更新文件
        success = self.writer.update_chapter(
            self.chapters_dir,
            chapter_id,
            content,
            mode
        )
        
        if not success:
            raise Exception("更新章节文件失败")
        
        # 读取更新后的内容
        updated_content = self.reader.read_chapter(self.project_path, chapter_id)
        if not updated_content:
            raise Exception("读取更新后的章节失败")
        
        title = self.reader.extract_title(updated_content)
        word_count = len(updated_content.strip())
        
        # 🔥 使用 Registry 获取 order
        order = chapter_utils.get_order_by_id(self.project_path, chapter_id) or 0
        
        return {
            "chapter_id": chapter_id,
            "title": title,
            "word_count": word_count,
            "mode": mode,
            "order": order
        }
    
    def delete_chapter(self, chapter_id: str) -> Dict:
        """删除章节
        
        Args:
            chapter_id: 章节ID
            
        Returns:
            删除结果
        """
        # 先读取章节信息
        content = self.reader.read_chapter(self.project_path, chapter_id)
        if not content:
            raise FileNotFoundError(f"章节不存在: {chapter_id}")
        
        title = self.reader.extract_title(content)
        
        # 删除文件
        success = self.writer.delete_chapter(self.chapters_dir, chapter_id)
        
        if not success:
            raise Exception("删除章节文件失败")
        
        return {
            "chapter_id": chapter_id,
            "title": title
        }
    
    def move_chapter(self, chapter_id: str, new_order: int) -> Dict:
        """移动章节到新位置
        
        Args:
            chapter_id: 章节ID
            new_order: 新的序号
            
        Returns:
            移动结果
        """
        # 读取章节内容
        content = self.reader.read_chapter(self.project_path, chapter_id)
        if not content:
            raise FileNotFoundError(f"章节不存在: {chapter_id}")
        
        title = self.reader.extract_title(content)
        
        # 生成新的章节ID
        new_chapter_id = self.writer.generate_chapter_id(title, new_order)
        
        # 移动文件
        success = self.writer.move_chapter(
            self.chapters_dir,
            chapter_id,
            new_chapter_id
        )
        
        if not success:
            raise Exception("移动章节文件失败")
        
        return {
            "old_chapter_id": chapter_id,
            "new_chapter_id": new_chapter_id,
            "new_order": new_order,
            "title": title
        }
    
    def _get_next_order(self) -> int:
        """获取下一个可用的章节序号"""
        total = chapter_utils.get_total_chapters(self.project_path)
        return total + 1
    
    def _build_empty_tree(self, work_id: str, work_name: str) -> Dict:
        """构建空的章节树"""
        return {
            "work_id": work_id,
            "work_title": work_name,
            "total_volumes": 1,
            "total_chapters": 0,
            "volumes": [{
                "volume_id": None,
                "title": "正文",
                "order": 1,
                "chapter_count": 0,
                "chapters": []
            }]
        }
    
    def _get_chapter_tree_from_filesystem(self, work_id: str, work_name: str, volumes: List[Dict]) -> Dict:
        """从文件系统获取章节树（降级方案）"""
        # 读取所有章节（已包含 order 字段）
        all_chapters = self.reader.list_chapters(self.project_path, use_registry=False)
        
        if not all_chapters:
            return self._build_empty_tree(work_id, work_name)
        
        # 直接按 order 排序（从文件名提取）
        all_chapters.sort(key=lambda x: x["order"])
        
        # 为每个章节添加基本信息（不读取内容，提高性能）
        for ch in all_chapters:
            # 从 chapter_id 提取标题（如果有）
            # 格式: chapter_001_标题.md -> 标题
            parts = ch["chapter_id"].split("_", 2)
            if len(parts) >= 3:
                ch["title"] = parts[2]
            else:
                ch["title"] = f"第 {ch['order']} 章"
            
            # 添加其他字段
            ch["chapter_number"] = ch["order"]
            ch["has_content"] = ch["size"] > 0
            ch["word_count"] = ch["size"]  # 使用文件大小作为近似值
        
        # 构建简化的章节树（不依赖 volumes）
        tree = {
            "work_id": work_id,
            "work_title": work_name,
            "total_volumes": 1,
            "total_chapters": len(all_chapters),
            "volumes": [{
                "volume_id": None,
                "title": "正文",
                "order": 1,
                "chapter_count": len(all_chapters),
                "chapters": all_chapters
            }]
        }
        
        logger.debug(f"从文件系统获取章节树: {len(all_chapters)} 章")
        return tree
