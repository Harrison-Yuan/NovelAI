"""DeepSeek API 服务"""

from typing import List, Optional, Dict, Any
import httpx
from app.core.settings import DEEPSEEK_API_KEY, DEEPSEEK_API_BASE, DEEPSEEK_V4_FLASH_MODEL, DEEPSEEK_EMBEDDING_MODEL
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class DeepSeekService:
    """DeepSeek API 服务"""
    
    def __init__(self):
        self.api_key = DEEPSEEK_API_KEY
        self.api_base = DEEPSEEK_API_BASE
        self.chat_model = DEEPSEEK_V4_FLASH_MODEL
        self.embedding_model = DEEPSEEK_EMBEDDING_MODEL
        self.headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
    
    async def get_embedding(self, text: str) -> Optional[List[float]]:
        """获取文本向量
        
        使用 DeepSeek Embeddings API
        端点: POST /v1/embeddings
        """
        try:
            # 限制文本长度（避免超过 token 限制）
            if len(text) > 8000:
                text = text[:8000]
            
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    f"{self.api_base}/embeddings",
                    headers=self.headers,
                    json={
                        "model": self.embedding_model,
                        "input": text
                    }
                )
                response.raise_for_status()
                data = response.json()
                return data["data"][0]["embedding"]
                
        except Exception as e:
            logger.error(f"获取向量失败: {e}")
            # 返回 None 让调用方处理失败情况
            return None
    
    async def chat(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.7,
        max_tokens: int = 2000
    ) -> str:
        """聊天补全"""
        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                response = await client.post(
                    f"{self.api_base}/chat/completions",
                    headers=self.headers,
                    json={
                        "model": self.chat_model,
                        "messages": messages,
                        "temperature": temperature,
                        "max_tokens": max_tokens
                    }
                )
                response.raise_for_status()
                data = response.json()
                return data["choices"][0]["message"]["content"]
                
        except Exception as e:
            logger.error(f"聊天补全失败: {e}")
            return ""
    
    async def generate_summary(self, content: str, max_length: int = 200) -> str:
        """生成章节摘要"""
        try:
            # 只取前 3000 字生成摘要
            content_preview = content[:3000] if len(content) > 3000 else content
            
            messages = [
                {
                    "role": "system",
                    "content": "你是一个专业的小说内容分析助手。请为章节生成简洁的摘要。"
                },
                {
                    "role": "user",
                    "content": f"""请为以下章节生成 {max_length} 字以内的摘要，包括：
1. 主要情节
2. 关键角色
3. 重要事件

章节内容：
{content_preview}

请直接返回摘要，不要其他说明。"""
                }
            ]
            
            summary = await self.chat(messages, temperature=0.3, max_tokens=500)
            return summary.strip()
            
        except Exception as e:
            logger.error(f"生成摘要失败: {e}")
            return ""
    
    async def extract_entities(self, content: str) -> Dict[str, List[str]]:
        """提取实体（角色、地点、物品）"""
        try:
            content_preview = content[:2000] if len(content) > 2000 else content
            
            messages = [
                {
                    "role": "system",
                    "content": "你是一个专业的小说内容分析助手。请提取章节中的关键实体。"
                },
                {
                    "role": "user",
                    "content": f"""从以下内容中提取：
1. 角色名字（characters）
2. 地点（locations）
3. 物品（items）
4. 关键词（keywords）

返回 JSON 格式，例如：
{{
  "characters": ["李明", "王老"],
  "locations": ["青云山"],
  "items": ["玄铁剑"],
  "keywords": ["觉醒", "修炼"]
}}

内容：
{content_preview}

只返回 JSON，不要其他说明。"""
                }
            ]
            
            result = await self.chat(messages, temperature=0.1, max_tokens=500)
            
            # 解析 JSON
            import json
            try:
                entities = json.loads(result)
                return entities
            except json.JSONDecodeError:
                logger.warning("实体提取结果不是有效的 JSON")
                return {
                    "characters": [],
                    "locations": [],
                    "items": [],
                    "keywords": []
                }
                
        except Exception as e:
            logger.error(f"提取实体失败: {e}")
            return {
                "characters": [],
                "locations": [],
                "items": [],
                "keywords": []
            }
