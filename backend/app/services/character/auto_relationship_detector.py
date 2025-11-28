"""
角色关系自动识别服务（基于索引数据）

功能：
1. 从章节索引数据中提取角色信息
2. 分析角色共现模式识别关系
3. 动态更新角色关系网

设计理念：
- 复用现有的章节分析结果（analysis.characters）
- 基于角色共现频率和上下文推断关系
- 无需重复调用 LLM，节省成本
"""

import re
import json
from typing import List, Dict, Any, Optional, Tuple, Set
from sqlalchemy.orm import Session
from datetime import datetime
from collections import defaultdict, Counter

from app.models import Chapter, Character, CharacterRelationship
from app.services.deepseek_service import DeepSeekService
from app.core.logging_config import get_logger
from app.utils.hash_id import generate_unique_hash_id

logger = get_logger(__name__)


class AutoRelationshipDetector:
    """
    角色关系自动识别器（基于索引数据）
    
    核心功能：
    1. 从索引数据中提取角色
    2. 分析角色共现模式
    3. 自动创建/更新角色和关系
    
    优势：
    - 复用现有索引数据，无需重复分析
    - 基于统计模式，更可靠
    - 节省 LLM 调用成本
    """
    
    def __init__(self, llm_service: Optional[DeepSeekService] = None):
        self.llm_service = llm_service  # 可选，用于关系类型推断
    
    async def analyze_work_relationships(
        self,
        work_id: str,
        user_id: int,
        db: Session,
        confidence_threshold: float = 0.6
    ) -> Dict[str, Any]:
        """
        分析整个作品的角色和关系（基于索引数据）
        
        Args:
            work_id: 作品ID
            user_id: 用户ID
            db: 数据库会话
            confidence_threshold: 置信度阈值
        
        Returns:
            {
                'detected_characters': [...],
                'detected_relationships': [...],
                'created_characters': [...],
                'created_relationships': [...]
            }
        """
        try:
            # 1. 从索引数据中提取角色信息
            character_stats = await self._extract_characters_from_index(
                work_id,
                user_id
            )
            
            if not character_stats:
                logger.info(f"作品 {work_id} 没有索引数据")
                return {}
            
            # 2. 分析角色共现模式
            relationships = await self._analyze_character_cooccurrence(
                work_id,
                user_id,
                character_stats
            )
            
            # 3. 处理识别到的角色
            created_characters = await self._process_detected_characters(
                character_stats,
                work_id,
                user_id,
                db,
                confidence_threshold
            )
            
            # 4. 处理识别到的关系
            created_relationships = await self._process_detected_relationships(
                relationships,
                work_id,
                user_id,
                db,
                confidence_threshold
            )
            
            # 5. 返回结果
            result = {
                'detected_characters': list(character_stats.keys()),
                'detected_relationships': relationships,
                'created_characters': created_characters,
                'created_relationships': created_relationships
            }
            
            logger.info(
                f"作品 {work_id} 自动识别完成: "
                f"角色={len(created_characters)}, 关系={len(created_relationships)}"
            )
            
            return result
            
        except Exception as e:
            logger.error(f"自动识别失败: {e}")
            return {}
    
    async def _extract_characters_from_index(
        self,
        work_id: str,
        user_id: int
    ) -> Dict[str, Dict[str, Any]]:
        """
        从 Faiss 索引数据中提取角色信息
        
        Returns:
            {
                '罗峰': {
                    'appearances': 15,  # 出现次数
                    'chapters': ['ch1', 'ch2', ...],  # 出现的章节
                    'confidence': 0.95  # 基于出现频率的置信度
                },
                ...
            }
        """
        # 限制内容长度（避免 token 超限）
        max_length = 3000
        if len(content) > max_length:
            content = content[:max_length] + "..."
        
        prompt = f"""
分析以下小说章节，识别其中的角色和角色关系。

章节标题：{title}

章节内容：
{content}

请以 JSON 格式返回：
{{
  "characters": [
    {{
      "name": "角色名称",
      "description": "简短描述（20字内）",
      "confidence": 0.0-1.0  // 识别置信度
    }}
  ],
  "relationships": [
    {{
      "source": "角色A名称",
      "target": "角色B名称",
      "type": "family/friend/enemy/mentor/lover/other",
      "label": "关系标签（如：兄弟、师徒）",
      "description": "关系描述（30字内）",
      "confidence": 0.0-1.0  // 识别置信度
    }}
  ]
}}

注意：
1. 只识别明确出现的角色
2. 只识别明确的关系
3. 置信度要客观评估
4. 如果没有识别到，返回空数组
"""
        
        try:
            response = await self.llm_service.call_deepseek_api(
                user_input=prompt,
                system_prompt="你是专业的小说分析助手，擅长识别角色和关系。返回标准JSON格式。",
                max_tokens=1500,
                temperature=0.3
            )
            
            response_text = response[0] if isinstance(response, tuple) else response
            
            # 提取 JSON（可能包含在 markdown 代码块中）
            json_match = re.search(r'```json\s*(.*?)\s*```', response_text, re.DOTALL)
            if json_match:
                response_text = json_match.group(1)
            
            analysis = json.loads(response_text)
            
            logger.info(
                f"识别到 {len(analysis.get('characters', []))} 个角色, "
                f"{len(analysis.get('relationships', []))} 个关系"
            )
            
            return analysis
            
        except Exception as e:
            logger.error(f"LLM 识别失败: {e}")
            return None
    
    async def _process_detected_characters(
        self,
        detected_characters: List[Dict[str, Any]],
        work_id: str,
        user_id: int,
        db: Session,
        confidence_threshold: float
    ) -> List[Character]:
        """
        处理识别到的角色（自动创建或更新）
        """
        created = []
        
        for char_data in detected_characters:
            name = char_data.get('name', '').strip()
            confidence = char_data.get('confidence', 0.0)
            
            if not name or confidence < confidence_threshold:
                continue
            
            # 检查角色是否已存在
            existing = db.query(Character).filter(
                Character.work_id == work_id,
                Character.user_id == user_id,
                Character.name == name
            ).first()
            
            if existing:
                # 更新描述（如果AI识别的更详细）
                if char_data.get('description') and not existing.description:
                    existing.description = char_data['description']
                    existing.updated_at = datetime.utcnow()
                    logger.info(f"更新角色: {name}")
            else:
                # 创建新角色
                new_character = Character(
                    work_id=work_id,
                    user_id=user_id,
                    name=name,
                    description=char_data.get('description', ''),
                    is_auto_detected=True,
                    confidence_score=confidence
                )
                db.add(new_character)
                created.append(new_character)
                logger.info(f"自动创建角色: {name} (置信度: {confidence:.2f})")
        
        if created:
            db.commit()
        
        return created
    
    async def _process_detected_relationships(
        self,
        detected_relationships: List[Dict[str, Any]],
        work_id: str,
        user_id: int,
        db: Session,
        confidence_threshold: float
    ) -> List[CharacterRelationship]:
        """
        处理识别到的关系（自动创建或更新）
        """
        created = []
        
        for rel_data in detected_relationships:
            source_name = rel_data.get('source', '').strip()
            target_name = rel_data.get('target', '').strip()
            confidence = rel_data.get('confidence', 0.0)
            
            if not source_name or not target_name or confidence < confidence_threshold:
                continue
            
            # 查找角色
            source_char = db.query(Character).filter(
                Character.work_id == work_id,
                Character.user_id == user_id,
                Character.name == source_name
            ).first()
            
            target_char = db.query(Character).filter(
                Character.work_id == work_id,
                Character.user_id == user_id,
                Character.name == target_name
            ).first()
            
            if not source_char or not target_char:
                logger.warning(f"角色不存在，跳过关系: {source_name} -> {target_name}")
                continue
            
            # 检查关系是否已存在
            existing = db.query(CharacterRelationship).filter(
                CharacterRelationship.work_id == work_id,
                CharacterRelationship.source_character_id == source_char.id,
                CharacterRelationship.target_character_id == target_char.id
            ).first()
            
            if existing:
                # 更新关系（如果AI识别的更详细）
                if rel_data.get('description') and not existing.description:
                    existing.description = rel_data['description']
                    existing.updated_at = datetime.utcnow()
                    logger.info(f"更新关系: {source_name} -> {target_name}")
            else:
                # 创建新关系
                new_relationship = CharacterRelationship(
                    work_id=work_id,
                    user_id=user_id,
                    source_character_id=source_char.id,
                    target_character_id=target_char.id,
                    relationship_type=rel_data.get('type', 'other'),
                    relationship_label=rel_data.get('label', ''),
                    description=rel_data.get('description', ''),
                    is_auto_detected=True,
                    confidence_score=confidence
                )
                db.add(new_relationship)
                created.append(new_relationship)
                logger.info(
                    f"自动创建关系: {source_name} -> {target_name} "
                    f"({rel_data.get('label')}, 置信度: {confidence:.2f})"
                )
        
        if created:
            db.commit()
        
        return created


# 全局单例
_auto_detector: Optional[AutoRelationshipDetector] = None


def get_auto_relationship_detector(
    llm_service: Optional[DeepSeekService] = None
) -> AutoRelationshipDetector:
    """获取自动识别器单例"""
    global _auto_detector
    if _auto_detector is None:
        _auto_detector = AutoRelationshipDetector(llm_service)
    return _auto_detector
