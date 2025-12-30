"""
对话上下文压缩器
将旧对话压缩为摘要，减少 token 消耗
"""

from typing import List, Dict
from app.llm.factory import get_llm_provider
from app.llm.base import Message
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class ContextCompressor:
    """对话上下文压缩器"""
    
    def __init__(self, compression_ratio: float = 0.25):
        """
        Args:
            compression_ratio: 压缩比例（目标：压缩到原文的 25%）
        """
        self.compression_ratio = compression_ratio
        self.llm = get_llm_provider()
    
    async def compress_messages(
        self,
        messages: List[Dict[str, str]]
    ) -> str:
        """压缩消息列表为摘要
        
        Args:
            messages: 消息列表 [{"role": "user", "content": "..."}, ...]
            
        Returns:
            压缩后的摘要文本
        """
        if not messages:
            return ""
        
        # 构建对话文本
        conversation_text = self._build_conversation_text(messages)
        
        # 记录输入大小
        input_tokens = self._estimate_tokens(conversation_text)
        logger.info(f"📊 压缩输入: {len(messages)} 条消息, {len(conversation_text)} 字符, ~{input_tokens} tokens")
        
        # 生成摘要
        summary = await self._generate_summary(conversation_text)
        
        # 记录压缩效果
        original_tokens = self._estimate_tokens(conversation_text)
        summary_tokens = self._estimate_tokens(summary)
        compression_rate = 1 - (summary_tokens / original_tokens) if original_tokens > 0 else 0
        
        logger.info(
            f"🗜️  压缩完成: {original_tokens} → {summary_tokens} tokens "
            f"(压缩率: {compression_rate:.1%})"
        )
        
        return summary
    
    def _build_conversation_text(self, messages: List[Dict]) -> str:
        """构建对话文本"""
        lines = []
        for msg in messages:
            role = "用户" if msg.get("role") == "user" else "助手"
            content = msg.get("content", "")
            lines.append(f"{role}: {content}")
        return "\n\n".join(lines)
    
    async def _generate_summary(self, conversation_text: str) -> str:
        """生成摘要"""
        prompt = f"""你是一个对话摘要专家。请将以下对话压缩为简洁的摘要。

## 压缩要求
1. **保留关键信息**：用户的核心需求、AI 的主要回复、重要决策
2. **丢弃冗余**：重复内容、无关细节、客套话
3. **结构化输出**：使用清晰的标题和列表
4. **长度控制**：压缩到原文的 20-30%

## 对话内容
{conversation_text}

## 输出格式
### 核心需求
- 用户想要做什么

### 关键信息
- AI 提供了哪些重要信息

### 决策和结论
- 达成了什么共识或决定
"""
        
        messages = [
            Message(role="system", content="你是一个对话摘要助手。"),
            Message(role="user", content=prompt)
        ]
        
        
        messages = [
            Message(role="system", content="你是一个对话摘要助手。"),
            Message(role="user", content=prompt)
        ]
        
        logger.info(f"🤖 开始调用 LLM 生成摘要（输入 ~{self._estimate_tokens(prompt)} tokens）...")
        
        response = await self.llm.chat(messages, temperature=0.3, max_tokens=1000)
        
        logger.info(f"✅ LLM 响应完成")
        
        # LLM 返回的是 LLMResponse 对象，需要提取 content 字段
        summary = response.content
        
        logger.info(f"📝 摘要长度: {len(summary)} 字符")
        
        return summary
    
    def _estimate_tokens(self, text: str) -> int:
        """估算 token 数"""
        return len(text) // 2


# 全局单例
_compressor = None

def get_context_compressor() -> ContextCompressor:
    """获取压缩器单例"""
    global _compressor
    if _compressor is None:
        _compressor = ContextCompressor()
    return _compressor
