"""
统一抽象索引中枢（Unified Abstract Index Hub）

核心理念：
- 章节内容 → 多维度抽象分析 → 统一索引数据库
- 所有功能模块都基于这套索引数据运转
- 一次分析，多处使用，保持数据一致性

架构设计：
1. 数据采集层：章节内容分析
2. 抽象层：多维度结构化数据
3. 存储层：Faiss + SQLite
4. 服务层：各功能模块访问接口
"""

from typing import Dict, Any, List, Optional
from datetime import datetime
import json
import sqlite3

from app.core.logging_config import get_logger
from app.services.search.chapter_analyzer import ChapterAnalyzer
from app.services.search.faiss_local_search import get_faiss_local_search
from app.services.core.smart_index_updater import get_smart_index_updater

logger = get_logger(__name__)


class UnifiedAbstractIndex:
    """
    统一抽象索引中枢
    
    核心功能：
    1. 章节内容多维度分析
    2. 统一索引数据存储
    3. 为各功能模块提供数据访问接口
    
    数据结构：
    {
        'chapter_id': 'xxx',
        'work_id': 'xxx',
        'user_id': 123,
        'title': '章节标题',
        'content': '章节内容',
        'word_count': 3000,
        'created_at': '2025-11-28T16:00:00',
        'updated_at': '2025-11-28T16:30:00',
        
        # 多维度抽象数据
        'abstract': {
            # 基础分析
            'summary': '章节摘要',
            'characters': ['罗峰', '罗华'],
            'locations': ['地球', '虚拟宇宙'],
            'events': ['修炼', '突破'],
            'keywords': ['武者', '精神念师'],
            'dialogue_count': 50,
            'scene_count': 3,
            'content_type': 'action',
            
            # 情节分析
            'plot': {
                'conflicts': ['内心挣扎', '外部威胁'],
                'turning_points': ['突破瓶颈'],
                'emotional_tone': 'tense',
                'pacing': 'fast'
            },
            
            # 角色分析
            'character_analysis': {
                '罗峰': {
                    'role': 'protagonist',
                    'actions': ['修炼', '战斗'],
                    'emotions': ['坚定', '紧张'],
                    'relationships': ['罗华:兄弟']
                }
            },
            
            # 世界观元素
            'worldbuilding': {
                'power_system': ['武者等级', '精神念力'],
                'locations': ['虚拟宇宙'],
                'items': ['黑神套装']
            },
            
            # 质量指标
            'quality': {
                'readability': 0.85,
                'coherence': 0.90,
                'engagement': 0.88,
                'issues': []
            }
        }
    }
    """
    
    def __init__(self):
        self.analyzer = ChapterAnalyzer()
        self.faiss_search = None
        self.smart_updater = get_smart_index_updater()  # 智能更新器
        self.db_path = "./data/faiss/metadata.db"
    
    async def initialize(self):
        """初始化服务"""
        self.faiss_search = await get_faiss_local_search()
        logger.info("✅ 统一抽象索引中枢已初始化")
    
    async def index_chapter(
        self,
        chapter_id: str,
        work_id: str,
        user_id: int,
        title: str,
        content: str,
        word_count: int,
        force_reindex: bool = False
    ) -> Dict[str, Any]:
        """
        索引章节（核心入口，智能更新）
        
        Args:
            chapter_id: 章节ID
            work_id: 作品ID
            user_id: 用户ID
            title: 章节标题
            content: 章节内容
            word_count: 字数
            force_reindex: 是否强制重新索引
        
        Returns:
            索引结果
        """
        try:
            # 1. 获取旧的索引数据
            old_abstract = self.get_chapter_abstract(chapter_id, user_id)
            old_content = None
            
            if old_abstract:
                # 从数据库获取旧内容
                old_content = self._get_chapter_content(chapter_id, user_id)
            
            # 2. 智能判断是否需要重新索引
            if not force_reindex and old_content:
                should_reindex, strategy, change_info = self.smart_updater.should_reindex(
                    old_content,
                    content,
                    old_abstract
                )
                
                if not should_reindex:
                    logger.info(
                        f"⏭️ 章节 {chapter_id} 跳过索引: {change_info['reason']}"
                    )
                    return {
                        'success': True,
                        'chapter_id': chapter_id,
                        'skipped': True,
                        'reason': change_info['reason'],
                        'change_info': change_info
                    }
                
                logger.info(
                    f"🔄 章节 {chapter_id} 索引策略: {strategy} - {change_info['reason']}"
                )
            
            # 3. 多维度分析章节
            abstract_data = await self._analyze_chapter_multidimensional(
                title,
                content,
                word_count
            )
            
            # 4. 构建完整的元数据
            metadata = {
                'chapter_id': chapter_id,
                'work_id': work_id,
                'user_id': user_id,
                'title': title,
                'word_count': word_count,
                'updated_at': datetime.now().isoformat(),
                'analysis': abstract_data  # 核心抽象数据
            }
            
            # 5. 存储到 Faiss 索引
            success = await self.faiss_search.add_or_update_content(
                chapter_id=chapter_id,
                work_id=work_id,
                user_id=user_id,
                content=content,
                metadata=metadata
            )
            
            if success:
                logger.info(f"✅ 章节 {chapter_id} 索引完成")
                return {
                    'success': True,
                    'chapter_id': chapter_id,
                    'abstract_data': abstract_data,
                    'reindexed': True
                }
            else:
                logger.error(f"❌ 章节 {chapter_id} 索引失败")
                return {'success': False}
            
        except Exception as e:
            logger.error(f"索引章节失败: {e}")
            return {'success': False, 'error': str(e)}
    
    def _get_chapter_content(self, chapter_id: str, user_id: int) -> Optional[str]:
        """从数据库获取章节内容"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute("""
                SELECT content
                FROM faiss_index
                WHERE chapter_id = ? AND user_id = ?
            """, (chapter_id, user_id))
            
            row = cursor.fetchone()
            conn.close()
            
            return row[0] if row else None
            
        except Exception as e:
            logger.error(f"获取章节内容失败: {e}")
            return None
    
    async def _analyze_chapter_multidimensional(
        self,
        title: str,
        content: str,
        word_count: int
    ) -> Dict[str, Any]:
        """
        多维度分析章节
        
        Returns:
            {
                'summary': '...',
                'characters': [...],
                'locations': [...],
                'events': [...],
                'keywords': [...],
                'dialogue_count': 50,
                'scene_count': 3,
                'content_type': 'action',
                # 未来可扩展更多维度
            }
        """
        # 基础分析（已有）
        basic_analysis = await self.analyzer.analyze_chapter(
            title,
            content,
            word_count
        )
        
        # TODO: 可扩展更多维度
        # - 情节分析（plot_analyzer）
        # - 角色深度分析（character_deep_analyzer）
        # - 世界观元素提取（worldbuilding_extractor）
        # - 质量评估（quality_checker）
        
        return basic_analysis
    
    # ==================== 数据访问接口 ====================
    
    def get_chapter_abstract(
        self,
        chapter_id: str,
        user_id: int
    ) -> Optional[Dict[str, Any]]:
        """
        获取章节抽象数据
        
        用途：Agent 工具、搜索服务等
        """
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute("""
                SELECT metadata
                FROM faiss_index
                WHERE chapter_id = ? AND user_id = ?
            """, (chapter_id, user_id))
            
            row = cursor.fetchone()
            conn.close()
            
            if row and row[0]:
                metadata = json.loads(row[0])
                return metadata.get('analysis', {})
            
            return None
            
        except Exception as e:
            logger.error(f"获取章节抽象失败: {e}")
            return None
    
    def get_work_characters(
        self,
        work_id: str,
        user_id: int
    ) -> List[str]:
        """
        获取作品中所有角色
        
        用途：角色关系自动识别
        """
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute("""
                SELECT metadata
                FROM faiss_index
                WHERE work_id = ? AND user_id = ?
            """, (work_id, user_id))
            
            all_characters = set()
            for row in cursor.fetchall():
                if row[0]:
                    metadata = json.loads(row[0])
                    characters = metadata.get('analysis', {}).get('characters', [])
                    all_characters.update(characters)
            
            conn.close()
            return list(all_characters)
            
        except Exception as e:
            logger.error(f"获取作品角色失败: {e}")
            return []
    
    def get_character_chapters(
        self,
        work_id: str,
        user_id: int,
        character_name: str
    ) -> List[Dict[str, Any]]:
        """
        获取角色出现的所有章节
        
        用途：角色分析、关系网构建
        """
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute("""
                SELECT chapter_id, metadata
                FROM faiss_index
                WHERE work_id = ? AND user_id = ?
            """, (work_id, user_id))
            
            chapters = []
            for row in cursor.fetchall():
                chapter_id, metadata_json = row
                if metadata_json:
                    metadata = json.loads(metadata_json)
                    characters = metadata.get('analysis', {}).get('characters', [])
                    if character_name in characters:
                        chapters.append({
                            'chapter_id': chapter_id,
                            'title': metadata.get('title', ''),
                            'analysis': metadata.get('analysis', {})
                        })
            
            conn.close()
            return chapters
            
        except Exception as e:
            logger.error(f"获取角色章节失败: {e}")
            return []
    
    def get_work_statistics(
        self,
        work_id: str,
        user_id: int
    ) -> Dict[str, Any]:
        """
        获取作品统计数据
        
        用途：Agent 工具、数据分析
        """
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute("""
                SELECT metadata
                FROM faiss_index
                WHERE work_id = ? AND user_id = ?
            """, (work_id, user_id))
            
            total_chapters = 0
            total_words = 0
            all_characters = set()
            all_locations = set()
            content_types = []
            
            for row in cursor.fetchall():
                if row[0]:
                    metadata = json.loads(row[0])
                    analysis = metadata.get('analysis', {})
                    
                    total_chapters += 1
                    total_words += metadata.get('word_count', 0)
                    all_characters.update(analysis.get('characters', []))
                    all_locations.update(analysis.get('locations', []))
                    content_types.append(analysis.get('content_type', 'unknown'))
            
            conn.close()
            
            return {
                'total_chapters': total_chapters,
                'total_words': total_words,
                'unique_characters': len(all_characters),
                'unique_locations': len(all_locations),
                'characters': list(all_characters),
                'locations': list(all_locations),
                'content_type_distribution': dict(
                    (ct, content_types.count(ct)) for ct in set(content_types)
                )
            }
            
        except Exception as e:
            logger.error(f"获取作品统计失败: {e}")
            return {}
    
    def search_by_keyword(
        self,
        work_id: str,
        user_id: int,
        keyword: str,
        field: str = 'characters'  # characters/locations/events/keywords
    ) -> List[Dict[str, Any]]:
        """
        按关键词搜索章节
        
        用途：精确查找特定元素
        """
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute("""
                SELECT chapter_id, metadata
                FROM faiss_index
                WHERE work_id = ? AND user_id = ?
            """, (work_id, user_id))
            
            results = []
            for row in cursor.fetchall():
                chapter_id, metadata_json = row
                if metadata_json:
                    metadata = json.loads(metadata_json)
                    analysis = metadata.get('analysis', {})
                    field_data = analysis.get(field, [])
                    
                    if keyword in field_data:
                        results.append({
                            'chapter_id': chapter_id,
                            'title': metadata.get('title', ''),
                            'matched_field': field,
                            'matched_value': keyword,
                            'analysis': analysis
                        })
            
            conn.close()
            return results
            
        except Exception as e:
            logger.error(f"关键词搜索失败: {e}")
            return []


# 全局单例
_unified_index: Optional[UnifiedAbstractIndex] = None


async def get_unified_abstract_index() -> UnifiedAbstractIndex:
    """获取统一抽象索引中枢单例"""
    global _unified_index
    if _unified_index is None:
        _unified_index = UnifiedAbstractIndex()
        await _unified_index.initialize()
    return _unified_index
