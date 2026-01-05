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
        """生成摘要 - 基于对话类型的智能压缩"""
        prompt = f"""你是对话压缩专家。将以下对话压缩为**极简摘要**，供 AI 快速回忆上下文。

## 🔥 核心原则：每轮对话只保留一句话

不同类型压缩规则：

### 1. 查询类对话 → 极简（10-20字）
原文：用户问"王衡是谁"，AI回复2000字介绍
压缩：「用户查询了角色王衡的信息，已获取」

### 2. 操作类对话 → 简洁（20-40字）
原文：用户要求创建第5章，AI创建了
压缩：「用户创建了第5章《标题》，成功」

### 3. 创作类对话 → 保留核心（40-80字）
原文：用户要求续写章节，AI写了2000字
压缩：「续写了第3章，主角战胜敌人后返回城市，发现新线索」

### 4. 决策/讨论类 → 保留关键点（60-100字）
原文：讨论剧情走向
压缩：「讨论了后续剧情：用户决定让主角去北方，AI建议增加反派伏笔，达成共识」

## ❌ 不要保留的内容
- 具体数据（实体属性、章节内容原文）
- 工具执行细节
- 客套话和确认语

## ✅ 必须保留的内容
- 用户的核心意图
- 操作结果（成功/失败）
- 重要决策和共识

## 对话内容
{conversation_text}

## 输出格式
直接输出压缩后的摘要，每轮对话一行，格式：「用户做了什么，结果如何」

示例输出：
「用户查询了角色李明的信息，已获取其背景和关系」
「用户创建了第6章《决战》，成功」
「用户要求续写第5章战斗场景，已生成800字」
「讨论了反派角色设定，决定增加复杂动机」"""
        
        messages = [
            Message(role="system", content="你是极简对话压缩专家，每轮对话只输出一句话摘要。"),
            Message(role="user", content=prompt)
        ]
        
        logger.info(f"🤖 开始调用 LLM 生成极简摘要...")
        
        # 限制输出 token 数，强制极简
        response = await self.llm.chat(messages, temperature=0.2, max_tokens=500)
        
        logger.info(f"✅ LLM 响应完成")
        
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
