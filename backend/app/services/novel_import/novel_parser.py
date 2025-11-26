"""
小说解析器
负责将TXT文件解析为结构化数据，不涉及数据库操作
"""
import re
from typing import Dict, Any, Callable, Optional, List, Tuple
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class NovelParser:
    """小说解析器"""
    
    @staticmethod
    async def _detect_and_convert_encoding(content: bytes) -> str:
        """
        检测文件编码并转换为UTF-8字符串
        
        支持的编码：
        - UTF-8 (with/without BOM)
        - GBK / GB2312 / GB18030 (简体中文)
        - Big5 (繁体中文)
        - UTF-16 (LE/BE)
        
        Args:
            content: 原始字节内容
            
        Returns:
            UTF-8编码的字符串
        """
        # 尝试的编码列表（按优先级排序）
        encodings = [
            'utf-8',           # UTF-8
            'utf-8-sig',       # UTF-8 with BOM
            'gbk',             # 简体中文 GBK
            'gb2312',          # 简体中文 GB2312
            'gb18030',         # 简体中文 GB18030（GBK扩展）
            'big5',            # 繁体中文 Big5
            'big5hkscs',       # 香港增补字符集
            'utf-16',          # UTF-16
            'utf-16-le',       # UTF-16 Little Endian
            'utf-16-be',       # UTF-16 Big Endian
        ]
        
        # 首先尝试使用 chardet 自动检测（如果可用）
        try:
            import chardet
            detected = chardet.detect(content)
            if detected and detected['encoding'] and detected['confidence'] > 0.7:
                detected_encoding = detected['encoding'].lower()
                logger.info(f"📝 检测到编码: {detected_encoding} (置信度: {detected['confidence']:.2%})")
                try:
                    text = content.decode(detected_encoding)
                    logger.info(f"✅ 使用检测到的编码 {detected_encoding} 成功解码")
                    return text
                except (UnicodeDecodeError, LookupError):
                    logger.warning(f"⚠️ 检测到的编码 {detected_encoding} 解码失败，尝试其他编码")
        except ImportError:
            logger.debug("chardet 未安装，使用内置编码检测")
        
        # 逐个尝试编码列表
        for encoding in encodings:
            try:
                text = content.decode(encoding)
                # 验证解码结果：检查是否包含中文字符
                if any('\u4e00' <= char <= '\u9fff' for char in text[:1000]):
                    logger.info(f"✅ 使用编码 {encoding} 成功解码（检测到中文字符）")
                    return text
                elif encoding in ['utf-8', 'utf-8-sig']:
                    # UTF-8 即使没有中文也可能是正确的
                    logger.info(f"✅ 使用编码 {encoding} 成功解码")
                    return text
            except (UnicodeDecodeError, LookupError):
                continue
        
        # 所有编码都失败，使用UTF-8并忽略错误
        logger.warning("⚠️ 无法确定正确编码，使用 UTF-8 并忽略错误字符")
        return content.decode('utf-8', errors='ignore')
    
    @staticmethod
    async def parse_txt_file(
        content: bytes,
        work_name: str,
        options: Dict[str, Any],
        update_progress: Optional[Callable] = None
    ) -> Dict[str, Any]:
        """
        解析TXT文件为结构化数据
        
        Args:
            content: 文件内容（bytes）
            work_name: 作品名称
            options: 解析选项
            update_progress: 进度回调函数
            
        Returns:
            解析结果字典:
            {
                "work_name": str,
                "volumes": [
                    {
                        "title": str,
                        "chapters": [
                            {"title": str, "content": str},
                            ...
                        ]
                    },
                    ...
                ],
                "total_chapters": int,
                "total_words": int
            }
        """
        if update_progress:
            await update_progress(0, "开始解析文件...")
        
        # 检测并转换文件编码为UTF-8
        if update_progress:
            await update_progress(10, "检测文件编码...")
        
        text_content = await NovelParser._detect_and_convert_encoding(content)
        
        if update_progress:
            await update_progress(15, "编码转换完成，准备分析文本...")
        
        if update_progress:
            await update_progress(20, "分析文本结构...")
        
        # 导入章节拆分逻辑（避免循环导入）
        from app.services.novel_import.novel_project_importer import NovelProjectImporter
        
        # 创建一个临时实例用于调用章节拆分方法
        # 注意：这里传入 None，因为章节拆分方法不需要 db
        class TempImporter(NovelProjectImporter):
            def __init__(self):
                # 跳过父类的 __init__，避免需要 db
                self.supported_formats = ['.txt', '.md', '.docx', '.json']
        
        importer = TempImporter()
        
        # 智能章节拆分
        split_result = await importer._smart_chapter_split(
            text_content,
            options
        )
        
        if update_progress:
            await update_progress(90, "整理解析结果...")
        
        # 计算统计信息
        total_chapters = sum(len(vol.get("chapters", [])) for vol in split_result.get("volumes", []))
        total_words = sum(
            len(chapter.get("content", ""))
            for vol in split_result.get("volumes", [])
            for chapter in vol.get("chapters", [])
        )
        
        result = {
            "work_name": work_name,
            "volumes": split_result.get("volumes", []),
            "total_chapters": total_chapters,
            "total_words": total_words,
            "options": options
        }
        
        if update_progress:
            await update_progress(100, f"解析完成：{total_chapters} 章，{total_words} 字")
        
        logger.info(f"✅ 解析完成: {work_name} - {total_chapters} 章, {total_words} 字")
        
        return result
