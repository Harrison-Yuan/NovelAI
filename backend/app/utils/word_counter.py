"""
字数统计工具
与前端统一的字数统计逻辑
"""
import re
from bs4 import BeautifulSoup


def extract_text_from_html(html: str) -> str:
    """
    从 HTML 内容中提取纯文本
    
    Args:
        html: HTML 内容
        
    Returns:
        纯文本内容
    """
    if not html:
        return ''
    
    # 使用 BeautifulSoup 去除 HTML 标签
    soup = BeautifulSoup(html, 'html.parser')
    text = soup.get_text()
    
    return text.strip()


def count_words(content: str) -> int:
    """
    计算字数（中文字符 + 英文单词）
    与前端 countWords 函数保持一致
    
    Args:
        content: 文本内容（可以是 HTML 或纯文本）
        
    Returns:
        字数统计
    """
    # 提取纯文本
    text = extract_text_from_html(content)
    
    if not text:
        return 0
    
    # 统计中文字符（包括中文标点）
    chinese_chars = re.findall(r'[\u4e00-\u9fff]', text)
    
    # 统计英文单词
    english_words = re.findall(r'[a-zA-Z]+', text)
    
    return len(chinese_chars) + len(english_words)


def is_empty_content(content: str) -> bool:
    """
    检查内容是否为空（只有空 HTML 标签）
    
    Args:
        content: 文本内容
        
    Returns:
        是否为空
    """
    if not content:
        return True
    
    text = extract_text_from_html(content)
    return len(text) == 0
