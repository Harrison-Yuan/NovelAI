"""
NST 适配器

将 NST 结构适配到项目的各种数据格式
"""

from typing import Dict, Any, List
from .schema import NSTStructure


class ProjectIndexAdapter:
    """项目索引适配器 - 将 NST 转换为项目索引格式"""
    
    @staticmethod
    def to_chapter_analyzer_format(nst: NSTStructure) -> Dict[str, Any]:
        """
        转换为 ChapterAnalyzer 格式
        
        用于替代 app/services/search/chapter_analyzer.py 的输出
        
        Returns:
            {
                'summary': str,
                'characters': List[str],
                'locations': List[str],
                'events': List[str],
                'keywords': List[str],
                'dialogue_count': int,
                'scene_count': int,
                'content_type': str
            }
        """
        
        # 确定 content_type
        style = nst.text_layer.style.value
        content_type_map = {
            "对话为主": "dialogue",
            "描写为主": "description",
            "动作为主": "action",
            "内心独白为主": "introspection",
            "混合": "mixed"
        }
        content_type = content_type_map.get(style, "mixed")
        
        return {
            'summary': nst.summary,
            'characters': nst.key_elements.characters,
            'locations': nst.key_elements.locations,
            'events': nst.key_elements.events,
            'keywords': nst.keywords,
            'dialogue_count': nst.text_layer.dialogue_count,
            'scene_count': nst.text_layer.scene_count,
            'content_type': content_type
        }
    
    @staticmethod
    def to_unified_index_format(nst: NSTStructure) -> Dict[str, Any]:
        """
        转换为统一索引格式
        
        用于 app/services/core/unified_abstract_index.py 的 metadata['analysis']
        
        Returns:
            完整的分析数据，兼容旧格式 + NST 增强
        """
        
        # 基础格式（兼容旧系统）
        basic_format = ProjectIndexAdapter.to_chapter_analyzer_format(nst)
        
        # 增强格式（NST 完整数据）
        return {
            # 兼容旧格式
            **basic_format,
            
            # NST 增强数据
            'nst': {
                'narrative_layer': {
                    'plot_point': nst.narrative_layer.plot_point,
                    'conflict': nst.narrative_layer.conflict,
                    'turning_point': nst.narrative_layer.turning_point,
                    'progression': nst.narrative_layer.progression,
                    'stakes': nst.narrative_layer.stakes
                },
                'story_layer': {
                    'scene': nst.story_layer.scene,
                    'characters': nst.story_layer.characters,
                    'location': nst.story_layer.location,
                    'time': nst.story_layer.time,
                    'atmosphere': nst.story_layer.atmosphere,
                    'props': nst.story_layer.props
                },
                'text_layer': {
                    'mood': nst.text_layer.mood.value,
                    'pace': nst.text_layer.pace.value,
                    'style': nst.text_layer.style.value,
                    'pov': nst.text_layer.pov.value,
                    'techniques': nst.text_layer.techniques,
                    'dialogue_count': nst.text_layer.dialogue_count,
                    'scene_count': nst.text_layer.scene_count
                },
                'key_elements': {
                    'characters': nst.key_elements.characters,
                    'locations': nst.key_elements.locations,
                    'events': nst.key_elements.events,
                    'emotions': nst.key_elements.emotions,
                    'objects': nst.key_elements.objects,
                    'foreshadowing': nst.key_elements.foreshadowing,
                    'themes': nst.key_elements.themes
                }
            },
            
            # 元信息
            'nst_version': nst.version,
            'nst_source': nst.source,
            'nst_confidence': nst.confidence
        }
    
    @staticmethod
    def to_search_metadata(nst: NSTStructure) -> Dict[str, Any]:
        """
        转换为搜索元数据格式
        
        用于 Faiss 索引的 metadata 字段
        """
        
        return {
            # 基础信息
            'summary': nst.summary,
            'keywords': nst.keywords,
            
            # 可搜索字段
            'characters': nst.key_elements.characters,
            'locations': nst.key_elements.locations,
            'events': nst.key_elements.events,
            'emotions': nst.key_elements.emotions,
            'objects': nst.key_elements.objects,
            'themes': nst.key_elements.themes,
            
            # 情节信息
            'plot_point': nst.narrative_layer.plot_point,
            'conflict': nst.narrative_layer.conflict,
            
            # 场景信息
            'scene': nst.story_layer.scene,
            'location': nst.story_layer.location,
            'time': nst.story_layer.time,
            'atmosphere': nst.story_layer.atmosphere,
            
            # 风格信息
            'mood': nst.text_layer.mood.value,
            'style': nst.text_layer.style.value,
            'content_type': ProjectIndexAdapter._get_content_type(nst)
        }
    
    @staticmethod
    def to_agent_tool_format(nst: NSTStructure) -> Dict[str, Any]:
        """
        转换为 Agent 工具格式
        
        用于 query_resource_tool 返回的数据
        """
        
        return {
            'summary': nst.summary,
            'characters': [
                {'name': char, 'role': 'unknown'}  # 可以后续增强
                for char in nst.key_elements.characters
            ],
            'locations': nst.key_elements.locations,
            'key_events': nst.key_elements.events,
            'emotions': nst.key_elements.emotions,
            'themes': nst.key_elements.themes,
            'plot_point': nst.narrative_layer.plot_point,
            'conflict': nst.narrative_layer.conflict,
            'scene': nst.story_layer.scene,
            'atmosphere': nst.story_layer.atmosphere
        }
    
    @staticmethod
    def _get_content_type(nst: NSTStructure) -> str:
        """获取内容类型"""
        style = nst.text_layer.style.value
        content_type_map = {
            "对话为主": "dialogue",
            "描写为主": "description",
            "动作为主": "action",
            "内心独白为主": "introspection",
            "混合": "mixed"
        }
        return content_type_map.get(style, "mixed")


class FaissIndexAdapter:
    """Faiss 索引适配器"""
    
    @staticmethod
    def build_metadata(
        nst: NSTStructure,
        chapter_id: str,
        work_id: str,
        user_id: int,
        title: str,
        word_count: int
    ) -> Dict[str, Any]:
        """
        构建 Faiss 索引的完整 metadata
        
        用于 faiss_search.add_or_update_content() 的 metadata 参数
        """
        
        from datetime import datetime
        
        # 使用统一索引格式
        analysis = ProjectIndexAdapter.to_unified_index_format(nst)
        
        return {
            # 基础信息
            'chapter_id': chapter_id,
            'work_id': work_id,
            'user_id': user_id,
            'title': title,
            'word_count': word_count,
            'updated_at': datetime.now().isoformat(),
            
            # 分析数据（包含 NST）
            'analysis': analysis,
            
            # 知识图谱（新增）
            'entities': [e.dict() for e in nst.entities] if nst.entities else [],
            'relations': [r.dict() for r in nst.relations] if nst.relations else [],
            'kg_events': [ev.dict() for ev in nst.events] if nst.events else [],
            
            # 快速访问字段（用于过滤和排序）
            'characters': nst.key_elements.characters,
            'locations': nst.key_elements.locations,
            'events': nst.key_elements.events,
            'keywords': nst.keywords,
            'mood': nst.text_layer.mood.value,
            'content_type': ProjectIndexAdapter._get_content_type(nst)
        }


# 便捷函数
def adapt_nst_to_index(nst: NSTStructure) -> Dict[str, Any]:
    """
    将 NST 适配为索引格式（便捷函数）
    
    Args:
        nst: NST 结构
    
    Returns:
        索引格式数据
    """
    return ProjectIndexAdapter.to_unified_index_format(nst)


def adapt_nst_to_search(nst: NSTStructure) -> Dict[str, Any]:
    """
    将 NST 适配为搜索格式（便捷函数）
    
    Args:
        nst: NST 结构
    
    Returns:
        搜索格式数据
    """
    return ProjectIndexAdapter.to_search_metadata(nst)
