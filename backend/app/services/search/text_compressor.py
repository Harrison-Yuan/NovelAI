"""
文本智能压缩服务

确保文本在token限制内，同时保留关键信息
"""

from typing import List, Tuple
import re
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class TextCompressor:
    """
    文本智能压缩器
    
    策略：
    1. 优先保留对话
    2. 优先保留关键事件
    3. 压缩描写段落
    4. 移除重复内容
    """
    
    def __init__(self, max_tokens: int = 8000):
        """
        初始化压缩器
        
        Args:
            max_tokens: 最大token数（默认8000，留192 tokens余量）
        """
        self.max_tokens = max_tokens
        
        # 中文平均：1字符 ≈ 1.5 tokens
        # 英文平均：1字符 ≈ 0.25 tokens
        # 混合文本：1字符 ≈ 1 token（保守估计）
        self.char_to_token_ratio = 1.0
        
        # 关键事件标记词
        self.key_event_markers = [
            '突然', '忽然', '猛然', '瞬间', '刹那',
            '发现', '意识到', '明白', '理解',
            '决定', '选择', '放弃', '坚持',
            '惊讶', '震惊', '愤怒', '悲伤',
            '重要', '关键', '核心'
        ]
        
        # 对话标记
        self.dialogue_markers = ['"', '"', '"', '「', '」', '『', '』']
    
    def estimate_tokens(self, text: str) -> int:
        """
        估算文本的token数
        
        使用保守估计：1字符 ≈ 1 token
        """
        return int(len(text) * self.char_to_token_ratio)
    
    def is_dialogue(self, text: str) -> bool:
        """判断是否为对话"""
        return any(marker in text for marker in self.dialogue_markers)
    
    def is_key_event(self, text: str) -> bool:
        """判断是否为关键事件"""
        return any(marker in text for marker in self.key_event_markers)
    
    def compress_to_token_limit(
        self, 
        text: str,
        preserve_structure: bool = True
    ) -> Tuple[str, int, int]:
        """
        压缩文本到token限制内
        
        Args:
            text: 原始文本
            preserve_structure: 是否保留结构（段落分隔）
            
        Returns:
            (压缩后文本, 原始token数估算, 压缩后token数估算)
        """
        original_tokens = self.estimate_tokens(text)
        
        # 如果已经在限制内，直接返回
        if original_tokens <= self.max_tokens:
            logger.info(f"文本已在限制内: {original_tokens} tokens")
            return text, original_tokens, original_tokens
        
        logger.info(f"文本超过限制: {original_tokens} tokens > {self.max_tokens} tokens，开始压缩")
        
        # 分段处理
        if preserve_structure:
            compressed = self._compress_with_structure(text)
        else:
            compressed = self._compress_simple(text)
        
        compressed_tokens = self.estimate_tokens(compressed)
        
        # 如果还是超过限制，强制截断
        if compressed_tokens > self.max_tokens:
            logger.warning(f"压缩后仍超限: {compressed_tokens} tokens，强制截断")
            compressed = self._force_truncate(compressed)
            compressed_tokens = self.estimate_tokens(compressed)
        
        logger.info(f"压缩完成: {original_tokens} → {compressed_tokens} tokens ({compressed_tokens/original_tokens*100:.1f}%)")
        
        return compressed, original_tokens, compressed_tokens
    
    def _compress_with_structure(self, text: str) -> str:
        """
        保留结构的压缩
        
        策略：
        1. 完全保留对话
        2. 完全保留关键事件
        3. 压缩描写段落（保留前半部分）
        4. 移除纯空白段落
        """
        paragraphs = text.split('\n\n')
        
        compressed_parts = []
        current_tokens = 0
        target_tokens = self.max_tokens
        
        # 第一遍：收集对话和关键事件
        priority_parts = []
        normal_parts = []
        
        for para in paragraphs:
            para = para.strip()
            if not para:
                continue
            
            para_tokens = self.estimate_tokens(para)
            
            # 对话：完全保留
            if self.is_dialogue(para):
                priority_parts.append(('dialogue', para, para_tokens))
            # 关键事件：完全保留
            elif self.is_key_event(para):
                priority_parts.append(('key_event', para, para_tokens))
            # 普通段落
            else:
                normal_parts.append(('normal', para, para_tokens))
        
        # 第二遍：按优先级添加
        # 1. 添加所有对话和关键事件
        for part_type, para, para_tokens in priority_parts:
            if current_tokens + para_tokens <= target_tokens:
                compressed_parts.append(para)
                current_tokens += para_tokens
            else:
                # 如果单个段落就超限，压缩它
                compressed_para = self._compress_paragraph(para, target_tokens - current_tokens)
                if compressed_para:
                    compressed_parts.append(compressed_para)
                    current_tokens += self.estimate_tokens(compressed_para)
                break
        
        # 2. 添加普通段落（压缩）
        for part_type, para, para_tokens in normal_parts:
            if current_tokens >= target_tokens:
                break
            
            # 压缩普通段落（保留前半部分）
            if para_tokens > 200:  # 如果段落较长，压缩
                compressed_para = para[:len(para)//2]
                para_tokens = self.estimate_tokens(compressed_para)
                para = compressed_para
            
            if current_tokens + para_tokens <= target_tokens:
                compressed_parts.append(para)
                current_tokens += para_tokens
            else:
                # 最后一个段落，尽可能多地保留
                remaining_tokens = target_tokens - current_tokens
                compressed_para = self._compress_paragraph(para, remaining_tokens)
                if compressed_para:
                    compressed_parts.append(compressed_para)
                break
        
        return '\n\n'.join(compressed_parts)
    
    def _compress_simple(self, text: str) -> str:
        """
        简单压缩（不保留结构）
        
        直接截断到目标长度
        """
        target_chars = int(self.max_tokens / self.char_to_token_ratio)
        return text[:target_chars]
    
    def _compress_paragraph(self, paragraph: str, target_tokens: int) -> str:
        """
        压缩单个段落到目标token数
        
        策略：
        1. 保留前N个句子
        2. 如果是对话，尽量保留完整
        """
        if target_tokens <= 0:
            return ""
        
        target_chars = int(target_tokens / self.char_to_token_ratio)
        
        # 如果是对话，尝试保留完整句子
        if self.is_dialogue(paragraph):
            sentences = re.split(r'[。！？]', paragraph)
            compressed = ""
            for sentence in sentences:
                if self.estimate_tokens(compressed + sentence) <= target_tokens:
                    compressed += sentence
                else:
                    break
            return compressed if compressed else paragraph[:target_chars]
        
        # 普通段落，直接截断
        return paragraph[:target_chars]
    
    def _force_truncate(self, text: str) -> str:
        """
        强制截断到token限制
        
        最后的保险措施
        """
        target_chars = int(self.max_tokens / self.char_to_token_ratio)
        return text[:target_chars]
    
    def compress_for_embedding(
        self,
        text: str,
        content_type: str = "general"
    ) -> str:
        """
        为embedding压缩文本
        
        Args:
            text: 原始文本
            content_type: 内容类型（chapter/character/relationship/abstract）
            
        Returns:
            压缩后的文本
        """
        # 根据内容类型选择压缩策略
        if content_type == "chapter":
            # 章节：保留结构
            compressed, _, _ = self.compress_to_token_limit(text, preserve_structure=True)
        elif content_type == "character":
            # 角色：保留关键信息
            compressed, _, _ = self.compress_to_token_limit(text, preserve_structure=True)
        elif content_type == "relationship":
            # 关系：通常较短，简单压缩
            compressed, _, _ = self.compress_to_token_limit(text, preserve_structure=False)
        elif content_type == "abstract":
            # 抽象：已经是压缩后的，简单截断
            compressed, _, _ = self.compress_to_token_limit(text, preserve_structure=False)
        else:
            # 默认：保留结构
            compressed, _, _ = self.compress_to_token_limit(text, preserve_structure=True)
        
        return compressed


# 全局单例
_text_compressor: TextCompressor = None


def get_text_compressor(max_tokens: int = 8000) -> TextCompressor:
    """获取文本压缩器单例"""
    global _text_compressor
    if _text_compressor is None:
        _text_compressor = TextCompressor(max_tokens=max_tokens)
    return _text_compressor
