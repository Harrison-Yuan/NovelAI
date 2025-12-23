"""
章节智能拆分服务
从Git历史提取的核心拆分逻辑，适配本地文件系统
"""

import re
from typing import Dict, List, Any
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class ChapterSplitter:
    """章节智能拆分器"""
    
    def __init__(
        self,
        target_chapter_length: int = 3000,
        min_chapter_length: int = 1000
    ):
        """
        初始化拆分器
        
        Args:
            target_chapter_length: 目标章节长度
            min_chapter_length: 最小章节长度
        """
        self.target_chapter_length = target_chapter_length
        self.min_chapter_length = min_chapter_length
    
    async def split_content(self, content: str) -> List[Dict[str, Any]]:
        """
        智能拆分内容为章节
        
        Args:
            content: 文本内容
            
        Returns:
            章节列表，每个章节包含 title 和 content
        """
        logger.info(f"📖 开始智能章节拆分...")
        logger.info(f"   文本总长度: {len(content)} 字")
        logger.info(f"   目标章节长度: {self.target_chapter_length} 字")
        logger.info(f"   最小章节长度: {self.min_chapter_length} 字")
        
        # 1. 分析内容结构
        structure = await self._analyze_content_structure(content)
        
        if structure["has_chapters"] and len(structure["matches"]["chapters"]) >= 2:
            # 有足够的章节标记，按章节拆分
            logger.info(f"✅ 检测到 {len(structure['matches']['chapters'])} 个章节标记")
            chapters = await self._split_by_chapters(content, structure)
        else:
            # 无章节标记，按长度拆分
            chapter_count = len(structure["matches"]["chapters"]) if structure["has_chapters"] else 0
            logger.warning(f"⚠️  仅检测到 {chapter_count} 个章节标记，使用长度拆分")
            chapters = await self._split_by_length(content)
        
        # 2. 验证和修复章节
        chapters = await self._validate_and_fix_chapters(chapters)
        
        logger.info(f"✅ 拆分完成：共 {len(chapters)} 个章节")
        return chapters
    
    async def _analyze_content_structure(self, content: str) -> Dict[str, Any]:
        """分析内容结构，识别章节标记"""
        
        # 章节模式（从Git历史提取）
        chapter_patterns = [
            # 标准格式
            r'^[ \t]*第[一二三四五六七八九十\d]+章[\s：:]*([^\n]*)',
            r'^[ \t]*第[一二三四五六七八九十\d]+节[\s：:]*([^\n]*)',
            r'^[ \t]*Chapter\s+[IVX\d]+[\s：:]*([^\n]*)',
            
            # 数字格式
            r'^\s*第\d+章[\s：:]*([^\n]*)',
            r'^\s*\d+章[\s：:]*([^\n]*)',
            r'^\s*\d+[\s]*\.([^\n]*)',
        ]
        
        matches = {"chapters": []}
        
        for pattern in chapter_patterns:
            for match in re.finditer(pattern, content, re.MULTILINE | re.IGNORECASE):
                raw_title = match.group(0).strip()
                title = ' '.join(raw_title.split())
                
                matches["chapters"].append({
                    "start": match.start(),
                    "end": match.end(),
                    "title": title
                })
        
        # 按位置排序并去重
        matches["chapters"].sort(key=lambda x: x["start"])
        
        # 去重：如果两个标记位置很近（<100字符），只保留第一个
        unique_chapters = []
        for i, chapter in enumerate(matches["chapters"]):
            if i == 0 or chapter["start"] - unique_chapters[-1]["start"] > 100:
                unique_chapters.append(chapter)
        
        matches["chapters"] = unique_chapters
        
        logger.info(f"📊 章节识别结果: 找到 {len(matches['chapters'])} 个章节标记")
        
        return {
            "has_chapters": len(matches["chapters"]) >= 2,
            "matches": matches
        }
    
    async def _split_by_chapters(
        self, 
        content: str, 
        structure: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """按章节标记拆分"""
        
        chapter_marks = structure["matches"]["chapters"]
        chapters = []
        
        for i, mark in enumerate(chapter_marks):
            # 确定章节内容范围
            start_pos = mark["end"]  # 标题后面开始
            
            if i < len(chapter_marks) - 1:
                # 不是最后一章，到下一章标题前
                end_pos = chapter_marks[i + 1]["start"]
            else:
                # 最后一章，到文件末尾
                end_pos = len(content)
            
            # 提取内容
            chapter_content = content[start_pos:end_pos].strip()
            
            # 跳过太短的章节
            if len(chapter_content) < self.min_chapter_length:
                logger.warning(f"   跳过过短章节: {mark['title']} ({len(chapter_content)}字)")
                continue
            
            chapters.append({
                "title": mark["title"],
                "content": chapter_content,
                "length": len(chapter_content)
            })
        
        return chapters
    
    async def _split_by_length(self, content: str) -> List[Dict[str, Any]]:
        """按长度拆分（无章节标记时使用）"""
        
        chapters = []
        current_pos = 0
        chapter_num = 1
        
        while current_pos < len(content):
            # 确定章节结束位置
            end_pos = min(current_pos + self.target_chapter_length, len(content))
            
            # 如果不是最后一章，尝试在段落边界切分
            if end_pos < len(content):
                # 在目标位置附近寻找段落边界（双换行）
                search_start = max(end_pos - 500, current_pos)
                search_end = min(end_pos + 500, len(content))
                search_text = content[search_start:search_end]
                
                paragraph_pos = search_text.find('\n\n')
                if paragraph_pos != -1:
                    end_pos = search_start + paragraph_pos
            
            # 提取内容
            chapter_content = content[current_pos:end_pos].strip()
            
            if len(chapter_content) >= self.min_chapter_length:
                chapters.append({
                    "title": f"第{chapter_num}章",
                    "content": chapter_content,
                    "length": len(chapter_content)
                })
                chapter_num += 1
            
            current_pos = end_pos
        
        return chapters
    
    async def _validate_and_fix_chapters(
        self, 
        chapters: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """验证和修复章节"""
        
        fixed_chapters = []
        
        for i, chapter in enumerate(chapters):
            # 检查长度
            if chapter["length"] < self.min_chapter_length:
                logger.warning(f"   章节 {i+1} 过短 ({chapter['length']}字)，尝试合并")
                
                # 尝试与前一章合并
                if fixed_chapters:
                    fixed_chapters[-1]["content"] += "\n\n" + chapter["content"]
                    fixed_chapters[-1]["length"] += chapter["length"]
                    logger.info(f"   已合并到前一章")
                    continue
            
            # 检查是否过长
            if chapter["length"] > self.target_chapter_length * 3:
                logger.warning(f"   章节 {i+1} 过长 ({chapter['length']}字)，尝试拆分")
                
                # 简单拆分：按段落边界
                sub_chapters = await self._split_long_chapter(chapter)
                fixed_chapters.extend(sub_chapters)
            else:
                fixed_chapters.append(chapter)
        
        return fixed_chapters
    
    async def _split_long_chapter(
        self, 
        chapter: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """拆分过长的章节"""
        
        content = chapter["content"]
        sub_chapters = []
        current_pos = 0
        sub_num = 1
        
        while current_pos < len(content):
            end_pos = min(current_pos + self.target_chapter_length, len(content))
            
            # 在段落边界切分
            if end_pos < len(content):
                search_start = max(end_pos - 500, current_pos)
                search_end = min(end_pos + 500, len(content))
                search_text = content[search_start:search_end]
                
                paragraph_pos = search_text.find('\n\n')
                if paragraph_pos != -1:
                    end_pos = search_start + paragraph_pos
            
            sub_content = content[current_pos:end_pos].strip()
            
            if sub_content:
                sub_chapters.append({
                    "title": f"{chapter['title']}(续{sub_num})" if sub_num > 1 else chapter['title'],
                    "content": sub_content,
                    "length": len(sub_content)
                })
                sub_num += 1
            
            current_pos = end_pos
        
        return sub_chapters
