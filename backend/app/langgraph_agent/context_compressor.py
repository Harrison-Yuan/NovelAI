"""
对话上下文压缩器
将旧对话压缩为摘要，减少 token 消耗
"""

from typing import List, Dict
from app.llm.factory import get_llm_provider
from app.llm.base import Message
from app.langgraph_agent.token_budget import context_compressor_max_tokens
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
        messages: List[Dict[str, str]],
        existing_summary: str = ""
    ) -> str:
        """增量压缩：合并旧摘要 + 新消息
        
        Args:
            messages: 新消息列表 [{"role": "user", "content": "..."}, ...]
            existing_summary: 已有的摘要（用于增量合并）
            
        Returns:
            合并压缩后的摘要文本
        """
        if not messages and not existing_summary:
            return ""
        
        # 构建新对话文本
        new_conversation = self._build_conversation_text(messages) if messages else ""
        
        # 记录输入大小
        input_tokens = self._estimate_tokens(new_conversation) + self._estimate_tokens(existing_summary)
        logger.info(f"📊 压缩输入: {len(messages)} 条新消息, 已有摘要 {len(existing_summary)} 字符, ~{input_tokens} tokens")
        
        # 增量压缩
        summary = await self._generate_incremental_summary(existing_summary, new_conversation)
        
        # 记录压缩效果
        summary_tokens = self._estimate_tokens(summary)
        compression_rate = 1 - (summary_tokens / input_tokens) if input_tokens > 0 else 0
        
        logger.info(
            f"🗜️  压缩完成: {input_tokens} → {summary_tokens} tokens "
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
    
    async def _generate_incremental_summary(
        self, 
        existing_summary: str, 
        new_conversation: str
    ) -> str:
        """增量压缩：合并旧摘要和新对话
        
        关键策略：
        1. 去重：相同/相似问题合并
        2. 更新：新信息覆盖旧信息
        3. 精简：保持总长度可控
        """
        prompt = f"""你是对话压缩专家。执行**增量压缩**：将已有摘要与新对话合并为一个精简摘要。

## 🔥 核心原则

### 1. 去重合并（最重要！）
- 相同/相似问题只保留一条
- 例：用户多次查询角色信息 → 「用户查询了多个角色信息」
- 例：用户创建了3个章节 → 「用户创建了第X、Y、Z章」

### 2. 信息更新
- 新信息覆盖旧信息
- 例：先创建章节，后修改 → 只保留最终状态

### 3. 分类压缩
- 查询类：「用户查询了X、Y、Z的信息」（合并多次查询）
- 操作类：「用户创建/修改/删除了N个章节」（合并多次操作）
- 创作类：保留核心剧情走向
- 讨论类：保留最终决策

### 4. 长度控制
- 目标：200-400字
- 超过时优先删除：
  1. 重复信息
  2. 查询类细节
  3. 早期无关对话

## 已有摘要
{existing_summary if existing_summary else "（无）"}

## 新对话
{new_conversation if new_conversation else "（无）"}

## 输出要求
1. 输出**单个合并摘要**，不是两段独立摘要
2. 按时间/主题分组，每组一行
3. 格式：「主题：具体内容」
4. **严格控制在 200-400 字**

示例输出：
「角色查询：用户查询了李明、王刚、张三的信息」
「章节创建：用户创建了第5、6、7章」
「剧情讨论：决定主角前往北方，增加反派伏笔」
「内容续写：续写了第5章战斗场景，主角获胜」"""
        
        messages = [
            Message(role="system", content="你是增量压缩专家，擅长去重、合并、精简。输出必须 200-400 字。"),
            Message(role="user", content=prompt)
        ]
        
        logger.info(f"🤖 开始调用 LLM 生成增量摘要...")
        
        # 限制输出 token 数
        response = await self.llm.chat(messages, temperature=0.2, max_tokens=context_compressor_max_tokens())
        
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
