"""章节管理服务 - 纯业务逻辑，无IO操作"""

from pathlib import Path
from typing import Dict, List, Optional
import re
from app.novel_tools.data.chapter_reader import ChapterFileReader
from app.novel_tools.data.chapter_writer import ChapterWriter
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
        """获取章节树结构
        
        Args:
            work_id: 作品ID
            work_name: 作品名称
            volumes: 卷列表
            
        Returns:
            章节树数据
        """
        # 读取所有章节
        all_chapters = self.reader.list_chapters(self.project_path)
        
        if not all_chapters:
            return {
                "work_id": work_id,
                "work_title": work_name,
                "total_volumes": 0,
                "total_chapters": 0,
                "volumes": []
            }
        
        # 为每个章节提取章节序号
        for ch in all_chapters:
            # 读取章节内容以获取标题
            content = self.reader.read_chapter(self.project_path, ch["chapter_id"])
            if content:
                title = self.reader.extract_title(content)
                ch["title"] = title
                ch["chapter_number"] = self.extract_chapter_number(title) or ch["order"]
                ch["has_content"] = bool(content.strip())
                ch["word_count"] = len(content.strip())
            else:
                ch["title"] = "未命名章节"
                ch["chapter_number"] = ch["order"]
                ch["has_content"] = False
                ch["word_count"] = 0
        
        # 按 chapter_number 排序
        all_chapters.sort(key=lambda x: x["chapter_number"])
        
        # 构建章节树
        tree = {
            "work_id": work_id,
            "work_title": work_name,
            "total_volumes": len(volumes) if volumes else 1,
            "volumes": []
        }
        
        # 如果有卷，按卷组织章节
        if volumes:
            for volume in volumes:
                volume_chapters = [ch for ch in all_chapters if ch.get("volume_id") == volume.get("id")]
                
                tree["volumes"].append({
                    "volume_id": volume.get("id"),
                    "title": volume.get("title", "未命名卷"),
                    "order": volume.get("order", volume.get("volume_order", 1)),
                    "chapter_count": len(volume_chapters),
                    "chapters": volume_chapters
                })
        else:
            # 没有卷，所有章节放在默认卷中
            tree["volumes"].append({
                "volume_id": None,
                "title": "正文",
                "order": 1,
                "chapter_count": len(all_chapters),
                "chapters": all_chapters
            })
        
        tree["total_chapters"] = len(all_chapters)
        
        return tree
    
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
        # 从标题提取章节序号
        ch_num = self.extract_chapter_number(title)
        
        if ch_num is not None:
            # 用户指定了章节序号
            next_order = ch_num
            logger.info(f"从标题提取到章节序号: {next_order}")
        else:
            # 扫描现有章节，找到最大序号 + 1
            existing_chapters = self.reader.list_chapters(self.project_path)
            max_order = 0
            
            for ch_info in existing_chapters:
                content = self.reader.read_chapter(self.project_path, ch_info["chapter_id"])
                if content:
                    ch_title = self.reader.extract_title(content)
                    num = self.extract_chapter_number(ch_title)
                    if num is not None and num > max_order:
                        max_order = num
            
            next_order = max_order + 1
            logger.info(f"自动分配章节序号: {next_order}")
        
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
        
        # 从文件名提取 order
        parts = chapter_id.split("_", 2)
        order = int(parts[1]) if len(parts) >= 2 else 0
        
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
    
    def extract_chapter_number(self, title: str) -> Optional[int]:
        """从章节标题提取序号
        
        支持格式：
        - 第X章
        - 第X话
        - Chapter X
        - X章
        - 序章、楔子等特殊章节返回 0
        
        Args:
            title: 章节标题
            
        Returns:
            章节序号，如果无法提取则返回 None
        """
        if not title:
            return None
        
        # 特殊章节
        special_chapters = ['序章', '楔子', '引子', '序言', '前言', 'prologue']
        for special in special_chapters:
            if special in title.lower():
                return 0
        
        # 正则匹配章节序号
        patterns = [
            r'第(\d+)章',
            r'第(\d+)话',
            r'Chapter\s*(\d+)',
            r'chapter\s*(\d+)',
            r'(\d+)章',
        ]
        
        for pattern in patterns:
            match = re.search(pattern, title, re.IGNORECASE)
            if match:
                return int(match.group(1))
        
        return None
