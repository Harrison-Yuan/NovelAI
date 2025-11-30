"""
统一抽象索引中枢（Unified Abstract Index Hub）

核心理念：
- 章节内容 → LLM 按照 NST Schema 提取关键信息 → 统一索引数据库
- 所有功能模块都基于这套索引数据运转
- 一次分析，多处使用，保持数据一致性

架构设计：
1. 数据采集层：LLM 按照 NST Schema 进行关键数据抽象
2. 抽象层：NST 结构化数据（LLM 提取的结果）
3. 存储层：Faiss + SQLite
4. 服务层：各功能模块访问接口

重要理解：
- NST 是 Schema/规范，告诉 LLM 应该提取哪些信息
- LLM 是执行者，按照 NST Schema 进行关键数据抽象和解读
- NST 本身不做任何解析或代码处理
"""

from typing import Dict, Any, List, Optional, Callable
from datetime import datetime
import json
import sqlite3

from app.core.logging_config import get_logger
from app.nst import NSTCompiler, NSTStructure, adapt_nst_to_index, FaissIndexAdapter
from app.services.search.faiss_local_search import get_faiss_search
from app.services.core.smart_index_updater import get_smart_index_updater

logger = get_logger(__name__)


class UnifiedAbstractIndex:
    """
    统一抽象索引中枢（统一使用 NST 系统）
    
    核心功能：
    1. 使用 LLM 按照 NST Schema 提取章节关键信息
    2. 统一索引数据存储
    3. 为各功能模块提供数据访问接口
    
    **重要理解**：
    - NST 是 Schema/规范，告诉 LLM 应该提取哪些信息（不是解析工具）
    - LLM 是执行者，按照 NST Schema 进行关键数据抽象和解读
    - ✅ 统一使用 NST Schema 指导 LLM，不再兼容旧系统（ChapterAnalyzer）
    - ✅ 所有索引都通过 LLM + NST Schema 进行，保证数据质量和一致性
    - ✅ 自动创建默认 LLM provider（DeepSeek），无需手动配置
    
    数据结构（基于 NST）：
    {
        'chapter_id': 'xxx',
        'work_id': 'xxx',
        'user_id': 123,
        'title': '章节标题',
        'word_count': 3000,
        'updated_at': '2025-11-28T16:30:00',
        
        # 分析数据（来自 NST）
        'analysis': {
            # 基础字段（兼容格式）
            'summary': '章节摘要',
            'characters': ['罗峰', '罗华'],
            'locations': ['地球', '虚拟宇宙'],
            'events': ['修炼', '突破'],
            'keywords': ['武者', '精神念师'],
            'dialogue_count': 50,
            'scene_count': 3,
            'content_type': 'action',
            
            # NST 完整数据
            'nst': {
                'narrative_layer': {
                    'plot_point': '核心情节点',
                    'conflict': '主要冲突',
                    'turning_point': '转折点',
                    'progression': '情节推进方向'
                },
                'story_layer': {
                    'scene': '主要场景',
                    'characters': ['出场人物'],
                    'location': '地点',
                    'time': '时间',
                    'atmosphere': '氛围'
                },
                'text_layer': {
                    'mood': '语气',
                    'pace': '节奏',
                    'style': '叙事风格',
                    'pov': '视角'
                },
                'key_elements': {
                    'characters': [...],
                    'locations': [...],
                    'events': [...],
                    'emotions': [...],
                    'objects': [...],
                    'foreshadowing': [...],
                    'themes': [...]
                }
            },
            
            # 元信息
            'nst_version': '1.0',
            'nst_source': 'llm',
            'nst_confidence': 0.9
        },
        
        # 知识图谱
        'entities': [...],
        'relations': [...],
        'kg_events': [...]
    }
    """
    
    def __init__(self, llm_provider: Optional[Callable] = None):
        """
        初始化统一抽象索引中枢
        
        Args:
            llm_provider: LLM 提供者函数（可选），签名为：
                async def llm_provider(prompt: str, system_prompt: str) -> str
                如果不提供，将在需要时从上下文获取
        """
        self.llm_provider = llm_provider
        self.compiler = NSTCompiler(llm_provider) if llm_provider else None
        self.faiss_search = None
        self.smart_updater = get_smart_index_updater()  # 智能更新器
    
    async def initialize(self):
        """初始化服务"""
        self.faiss_search = await get_faiss_search()
        logger.info("✅ 统一抽象索引中枢已初始化（使用 NST）")
    
    async def index_chapter(
        self,
        chapter_id: str,
        work_id: str,
        user_id: int,
        title: str,
        content: str,
        word_count: int,
        force_reindex: bool = False,
        context: Optional[Dict[str, Any]] = None,
        llm_provider: Optional[Callable] = None
    ) -> Dict[str, Any]:
        """
        索引章节（核心入口，使用 NST + LLM）
        
        Args:
            chapter_id: 章节ID
            work_id: 作品ID
            user_id: 用户ID
            title: 章节标题
            content: 章节内容
            word_count: 字数
            force_reindex: 是否强制重新索引
            context: 上下文信息（作品信息、前情提要等）
            llm_provider: LLM 提供者函数（可选），如果不提供则使用初始化时的
        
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
            
            # 3. 使用 LLM 按照 NST Schema 提取章节关键信息
            nst = await self._extract_nst_from_chapter(
                title=title,
                content=content,
                context=context,
                llm_provider=llm_provider
            )
            
            # 4. 将 NST 转换为索引格式
            abstract_data = adapt_nst_to_index(nst)
            
            # 5. 构建完整的元数据（使用 FaissIndexAdapter）
            metadata = FaissIndexAdapter.build_metadata(
                nst=nst,
                chapter_id=chapter_id,
                work_id=work_id,
                user_id=user_id,
                title=title,
                word_count=word_count
            )
            
            # 6. 存储到 Faiss 索引
            success = await self.faiss_search.add_or_update_content(
                chapter_id=chapter_id,
                work_id=work_id,
                user_id=user_id,
                content=content,
                metadata=metadata
            )
            
            if success:
                logger.info(
                    f"✅ 章节 {chapter_id} 索引完成 "
                    f"(方法: {nst.source}, 置信度: {nst.confidence:.2f})"
                )
                return {
                    'success': True,
                    'chapter_id': chapter_id,
                    'nst': nst,
                    'abstract_data': abstract_data,
                    'confidence': nst.confidence,
                    'reindexed': True
                }
            else:
                logger.error(f"❌ 章节 {chapter_id} 索引失败")
                return {'success': False}
            
        except Exception as e:
            logger.error(f"索引章节失败: {e}", exc_info=True)
            return {'success': False, 'error': str(e)}
    
    def _get_chapter_content(self, chapter_id: str, user_id: int) -> Optional[str]:
        """从 Faiss SQLite 数据库获取章节内容"""
        try:
            # 使用 Faiss 搜索服务的数据库路径
            if not self.faiss_search:
                return None
            
            # 从 Faiss 搜索服务获取数据库路径
            faiss_db_path = str(self.faiss_search.db_path)
            
            conn = sqlite3.connect(faiss_db_path)
            cursor = conn.cursor()
            
            cursor.execute("""
                SELECT content
                FROM vector_entries
                WHERE chapter_id = ? AND user_id = ?
            """, (chapter_id, user_id))
            
            row = cursor.fetchone()
            conn.close()
            
            return row[0] if row else None
            
        except Exception as e:
            logger.error(f"获取章节内容失败: {e}")
            return None
    
    async def _extract_nst_from_chapter(
        self,
        title: str,
        content: str,
        context: Optional[Dict[str, Any]] = None,
        llm_provider: Optional[Callable] = None
    ) -> NSTStructure:
        """
        使用 LLM 按照 NST Schema 提取章节关键信息
        
        **重要**：
        - NST 是 Schema/规范，告诉 LLM 应该提取哪些信息
        - LLM 是执行者，按照 NST Schema 进行关键数据抽象和解读
        - NST 本身不做任何解析或代码处理
        
        Args:
            title: 章节标题
            content: 章节内容
            context: 上下文信息（作品信息、前情提要等）
            llm_provider: LLM 提供者函数（可选）
        
        Returns:
            NSTStructure 对象（LLM 按照 NST Schema 提取的结果）
        
        Raises:
            ValueError: 如果未配置 LLM provider
        """
        # 确定使用的 LLM provider
        provider = llm_provider or self.llm_provider
        
        if not provider:
            raise ValueError(
                "需要 LLM 按照 NST Schema 进行关键数据抽象。请提供 llm_provider 参数或在初始化时设置。"
            )
        
        # 如果 compiler 未初始化或 provider 不同，重新创建
        if not self.compiler or provider != self.llm_provider:
            self.compiler = NSTCompiler(provider)
            self.llm_provider = provider
        
        # 使用 LLM 按照 NST Schema 提取关键信息
        # NSTCompiler 会将 NST Schema 作为系统提示词，指导 LLM 提取结构化数据
        nst = await self.compiler.compile(
            content=content,
            title=title,
            context=context
        )
        
        return nst
    
    # ==================== 数据访问接口 ====================
    
    def get_chapter_abstract(
        self,
        chapter_id: str,
        user_id: int
    ) -> Optional[Dict[str, Any]]:
        """
        获取章节抽象数据（从 Faiss 数据库）
        
        返回的数据是 LLM 按照 NST Schema 提取的关键信息
        
        用途：Agent 工具、搜索服务等
        """
        try:
            if not self.faiss_search:
                return None
            
            faiss_db_path = str(self.faiss_search.db_path)
            conn = sqlite3.connect(faiss_db_path)
            cursor = conn.cursor()
            
            cursor.execute("""
                SELECT metadata
                FROM vector_entries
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
        获取作品中所有角色（从 Faiss 数据库）
        
        用途：角色关系自动识别
        """
        try:
            if not self.faiss_search:
                return []
            
            faiss_db_path = str(self.faiss_search.db_path)
            conn = sqlite3.connect(faiss_db_path)
            cursor = conn.cursor()
            
            cursor.execute("""
                SELECT metadata
                FROM vector_entries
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
        获取角色出现的所有章节（从 Faiss 数据库）
        
        用途：角色分析、关系网构建
        """
        try:
            if not self.faiss_search:
                return []
            
            faiss_db_path = str(self.faiss_search.db_path)
            conn = sqlite3.connect(faiss_db_path)
            cursor = conn.cursor()
            
            cursor.execute("""
                SELECT chapter_id, metadata
                FROM vector_entries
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
        获取作品统计数据（从 Faiss 数据库）
        
        用途：Agent 工具、数据分析
        """
        try:
            if not self.faiss_search:
                return {}
            
            faiss_db_path = str(self.faiss_search.db_path)
            conn = sqlite3.connect(faiss_db_path)
            cursor = conn.cursor()
            
            cursor.execute("""
                SELECT metadata
                FROM vector_entries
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
        按关键词搜索章节（从 Faiss 数据库）
        
        用途：精确查找特定元素
        """
        try:
            if not self.faiss_search:
                return []
            
            faiss_db_path = str(self.faiss_search.db_path)
            conn = sqlite3.connect(faiss_db_path)
            cursor = conn.cursor()
            
            cursor.execute("""
                SELECT chapter_id, metadata
                FROM vector_entries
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


async def get_unified_abstract_index(llm_provider: Optional[Callable] = None) -> UnifiedAbstractIndex:
    """
    获取统一抽象索引中枢单例
    
    Args:
        llm_provider: LLM 提供者函数（可选），签名为：
            async def llm_provider(prompt: str, system_prompt: str) -> str
            如果不提供，需要在调用 index_chapter 时提供
    """
    global _unified_index
    if _unified_index is None:
        _unified_index = UnifiedAbstractIndex(llm_provider=llm_provider)
        await _unified_index.initialize()
    elif llm_provider and not _unified_index.llm_provider:
        # 如果提供了新的 llm_provider 且当前没有，更新它
        _unified_index.llm_provider = llm_provider
        _unified_index.compiler = NSTCompiler(llm_provider)
    return _unified_index
