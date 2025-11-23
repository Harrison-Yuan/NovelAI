"""
字数统计工具
与前端统一的字数统计逻辑
"""
import re


def extract_text_from_markdown(markdown: str) -> str:
    """
    从 Markdown 内容中提取纯文本
    
    Args:
        markdown: Markdown 内容
        
    Returns:
        纯文本内容
    """
    if not markdown:
        return ''
    
    # Markdown 已经是纯文本格式，只需要移除一些格式标记
    text = markdown
    
    # 移除代码块
    text = re.sub(r'```[\s\S]*?```', '', text)
    text = re.sub(r'`[^`]+`', '', text)
    
    # 移除链接（保留文本）
    text = re.sub(r'\[([^\]]+)\]\([^\)]+\)', r'\1', text)
    
    # 移除图片
    text = re.sub(r'!\[([^\]]*)\]\([^\)]+\)', '', text)
    
    # 移除标题标记
    text = re.sub(r'^#+\s+', '', text, flags=re.MULTILINE)
    
    # 移除加粗、斜体标记
    text = re.sub(r'\*\*([^\*]+)\*\*', r'\1', text)
    text = re.sub(r'\*([^\*]+)\*', r'\1', text)
    text = re.sub(r'__([^_]+)__', r'\1', text)
    text = re.sub(r'_([^_]+)_', r'\1', text)
    
    return text.strip()


def count_words(content: str) -> int:
    """
    计算字数（中文字符 + 英文单词）
    与前端 countWords 函数保持一致
    
    Args:
        content: Markdown 文本内容
        
    Returns:
        字数统计
    """
    # 提取纯文本
    text = extract_text_from_markdown(content)
    
    if not text:
        return 0
    
    # 统计中文字符
    chinese_chars = re.findall(r'[\u4e00-\u9fff]', text)
    
    # 统计英文单词
    english_words = re.findall(r'[a-zA-Z]+', text)
    
    return len(chinese_chars) + len(english_words)


def is_empty_content(content: str) -> bool:
    """
    检查内容是否为空
    
    Args:
        content: 文本内容
        
    Returns:
        是否为空
    """
    if not content:
        return True
    
    text = extract_text_from_markdown(content)
    return len(text) == 0
