"""
角色关系自动识别服务（基于索引数据 V2）

核心设计：
1. 从 Faiss 索引的 metadata.analysis.characters 中提取角色
2. 分析角色共现模式识别关系
3. 无需重复调用 LLM，节省成本

优势：
- 复用现有索引数据
- 基于统计模式，更可靠
- 实时更新，无延迟
"""

from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session
from datetime import datetime
from collections import defaultdict, Counter
import sqlite3

from app.models import Character, CharacterRelationship
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class AutoRelationshipDetectorV2:
    """
    角色关系自动识别器 V2（基于索引数据）
    """
    
    def __init__(self, unified_index=None):
        import os
        self.unified_index = unified_index  # 统一抽象索引中枢
        # 使用统一的 Faiss 数据库路径
        user_data_dir = os.getenv('USER_DATA_DIR', os.path.expanduser('~/.novelai'))
        self.faiss_db_path = os.path.join(user_data_dir, 'faiss_index.db')
    
    async def analyze_work_relationships(
        self,
        work_id: str,
        user_id: int,
        db: Session,
        min_cooccurrence: int = 3,  # 最小共现次数
        confidence_threshold: float = 0.6
    ) -> Dict[str, Any]:
        """
        分析整个作品的角色和关系
        
        Args:
            work_id: 作品ID
            user_id: 用户ID
            db: 数据库会话
            min_cooccurrence: 最小共现次数（低于此值不创建关系）
            confidence_threshold: 置信度阈值
        """
        try:
            # 1. 从 Faiss 索引数据库提取角色信息
            character_stats = self._extract_characters_from_faiss_db(
                work_id,
                user_id
            )
            
            if not character_stats:
                logger.info(f"作品 {work_id} 没有索引数据")
                return {}
            
            # 2. 分析角色共现模式
            relationships = self._analyze_character_cooccurrence(
                character_stats,
                min_cooccurrence
            )
            
            # 3. 处理识别到的角色
            created_characters = self._process_detected_characters(
                character_stats,
                work_id,
                user_id,
                db,
                confidence_threshold
            )
            
            # 4. 处理识别到的关系
            created_relationships = self._process_detected_relationships(
                relationships,
                work_id,
                user_id,
                db,
                confidence_threshold
            )
            
            result = {
                'detected_characters': list(character_stats.keys()),
                'detected_relationships': relationships,
                'created_characters': len(created_characters),
                'created_relationships': len(created_relationships)
            }
            
            logger.info(
                f"作品 {work_id} 自动识别完成: "
                f"角色={len(created_characters)}, 关系={len(created_relationships)}"
            )
            
            return result
            
        except Exception as e:
            logger.error(f"自动识别失败: {e}")
            return {}
    
    def _extract_characters_from_faiss_db(
        self,
        work_id: str,
        user_id: int
    ) -> Dict[str, Dict[str, Any]]:
        """
        从 Faiss SQLite 数据库中提取角色信息
        
        优先使用统一抽象索引中枢，回退到直接查询
        
        Returns:
            {
                '罗峰': {
                    'appearances': 15,
                    'chapters': ['ch1', 'ch2', ...],
                    'confidence': 0.95
                }
            }
        """
        # 优先使用统一抽象索引中枢
        if self.unified_index:
            try:
                characters = self.unified_index.get_work_characters(work_id, user_id)
                
                character_stats = {}
                for char_name in characters:
                    chapters = self.unified_index.get_character_chapters(
                        work_id, user_id, char_name
                    )
                    appearances = len(chapters)
                    
                    character_stats[char_name] = {
                        'appearances': appearances,
                        'chapters': [ch['chapter_id'] for ch in chapters],
                        'confidence': min(appearances / 10, 1.0)  # 简化计算
                    }
                
                logger.info(f"从统一抽象索引提取到 {len(character_stats)} 个角色")
                return character_stats
                
            except Exception as e:
                logger.warning(f"从统一索引提取失败，回退到直接查询: {e}")
        
        # 回退到直接查询 SQLite
        try:
            import json
            
            conn = sqlite3.connect(self.faiss_db_path)
            cursor = conn.cursor()
            
            # 查询该作品的所有章节索引
            cursor.execute("""
                SELECT chapter_id, metadata
                FROM vector_entries
                WHERE work_id = ? AND user_id = ?
            """, (work_id, user_id))
            
            character_stats = defaultdict(lambda: {
                'appearances': 0,
                'chapters': [],
                'confidence': 0.0
            })
            
            total_chapters = 0
            for row in cursor.fetchall():
                chapter_id, metadata_json = row
                total_chapters += 1
                
                if not metadata_json:
                    continue
                
                try:
                    metadata = json.loads(metadata_json)
                    analysis = metadata.get('analysis', {})
                    characters = analysis.get('characters', [])
                    
                    # 统计每个角色的出现
                    for char_name in characters:
                        if char_name and isinstance(char_name, str):
                            character_stats[char_name]['appearances'] += 1
                            character_stats[char_name]['chapters'].append(chapter_id)
                    
                except json.JSONDecodeError:
                    logger.warning(f"无法解析章节 {chapter_id} 的 metadata")
                    continue
            
            conn.close()
            
            # 计算置信度（基于出现频率）
            if total_chapters > 0:
                for char_name, stats in character_stats.items():
                    frequency = stats['appearances'] / total_chapters
                    # 置信度 = min(频率 * 2, 1.0)
                    stats['confidence'] = min(frequency * 2, 1.0)
            
            logger.info(f"从索引中提取到 {len(character_stats)} 个角色")
            return dict(character_stats)
            
        except Exception as e:
            logger.error(f"从索引提取角色失败: {e}")
            return {}
    
    def _analyze_character_cooccurrence(
        self,
        character_stats: Dict[str, Dict[str, Any]],
        min_cooccurrence: int
    ) -> List[Dict[str, Any]]:
        """
        分析角色共现模式，识别关系
        
        Returns:
            [
                {
                    'source': '罗峰',
                    'target': '罗华',
                    'cooccurrence': 10,  # 共现次数
                    'confidence': 0.85,
                    'type': 'other',  # 默认类型
                    'label': '关联角色'
                }
            ]
        """
        relationships = []
        
        # 构建章节到角色的映射
        chapter_to_characters = defaultdict(set)
        for char_name, stats in character_stats.items():
            for chapter_id in stats['chapters']:
                chapter_to_characters[chapter_id].add(char_name)
        
        # 统计角色共现
        cooccurrence_count = defaultdict(int)
        for chapter_id, characters in chapter_to_characters.items():
            char_list = list(characters)
            # 两两组合
            for i in range(len(char_list)):
                for j in range(i + 1, len(char_list)):
                    char_a, char_b = sorted([char_list[i], char_list[j]])
                    cooccurrence_count[(char_a, char_b)] += 1
        
        # 生成关系
        for (char_a, char_b), count in cooccurrence_count.items():
            if count >= min_cooccurrence:
                # 计算置信度（基于共现频率）
                max_appearances = max(
                    character_stats[char_a]['appearances'],
                    character_stats[char_b]['appearances']
                )
                confidence = min(count / max_appearances, 1.0)
                
                relationships.append({
                    'source': char_a,
                    'target': char_b,
                    'cooccurrence': count,
                    'confidence': confidence,
                    'type': 'other',  # 默认类型，可以后续用 LLM 推断
                    'label': '关联角色',
                    'description': f'在 {count} 个章节中共同出现'
                })
        
        logger.info(f"识别到 {len(relationships)} 个角色关系")
        return relationships
    
    def _process_detected_characters(
        self,
        character_stats: Dict[str, Dict[str, Any]],
        work_id: str,
        user_id: int,
        db: Session,
        confidence_threshold: float
    ) -> List[Character]:
        """
        处理识别到的角色（自动创建）
        """
        created = []
        
        for char_name, stats in character_stats.items():
            confidence = stats['confidence']
            
            if confidence < confidence_threshold:
                continue
            
            # 检查角色是否已存在
            existing = db.query(Character).filter(
                Character.work_id == work_id,
                Character.user_id == user_id,
                Character.name == char_name
            ).first()
            
            if not existing:
                # 创建新角色
                new_character = Character(
                    work_id=work_id,
                    user_id=user_id,
                    name=char_name,
                    description=f'出现在 {stats["appearances"]} 个章节中',
                    is_auto_detected=True,
                    confidence_score=confidence
                )
                db.add(new_character)
                created.append(new_character)
                logger.info(f"自动创建角色: {char_name} (置信度: {confidence:.2f})")
        
        if created:
            db.commit()
        
        return created
    
    def _process_detected_relationships(
        self,
        relationships: List[Dict[str, Any]],
        work_id: str,
        user_id: int,
        db: Session,
        confidence_threshold: float
    ) -> List[CharacterRelationship]:
        """
        处理识别到的关系（自动创建）
        """
        created = []
        
        for rel_data in relationships:
            confidence = rel_data['confidence']
            
            if confidence < confidence_threshold:
                continue
            
            # 查找角色
            source_char = db.query(Character).filter(
                Character.work_id == work_id,
                Character.user_id == user_id,
                Character.name == rel_data['source']
            ).first()
            
            target_char = db.query(Character).filter(
                Character.work_id == work_id,
                Character.user_id == user_id,
                Character.name == rel_data['target']
            ).first()
            
            if not source_char or not target_char:
                continue
            
            # 检查关系是否已存在
            existing = db.query(CharacterRelationship).filter(
                CharacterRelationship.work_id == work_id,
                CharacterRelationship.source_character_id == source_char.id,
                CharacterRelationship.target_character_id == target_char.id
            ).first()
            
            if not existing:
                # 创建新关系
                new_relationship = CharacterRelationship(
                    work_id=work_id,
                    user_id=user_id,
                    source_character_id=source_char.id,
                    target_character_id=target_char.id,
                    relationship_type=rel_data['type'],
                    relationship_label=rel_data['label'],
                    description=rel_data['description'],
                    is_auto_detected=True,
                    confidence_score=confidence
                )
                db.add(new_relationship)
                created.append(new_relationship)
                logger.info(
                    f"自动创建关系: {rel_data['source']} -> {rel_data['target']} "
                    f"(共现{rel_data['cooccurrence']}次, 置信度: {confidence:.2f})"
                )
        
        if created:
            db.commit()
        
        return created


# 全局单例
_auto_detector_v2: Optional[AutoRelationshipDetectorV2] = None


def get_auto_relationship_detector_v2() -> AutoRelationshipDetectorV2:
    """获取自动识别器单例 V2"""
    global _auto_detector_v2
    if _auto_detector_v2 is None:
        _auto_detector_v2 = AutoRelationshipDetectorV2()
    return _auto_detector_v2
