"""
索引查询工具（Agent使用）
提供给Agent的查询接口
"""

from typing import Dict, List, Optional
from app.core.logging_config import get_logger
from app.services.summary.inverted_index_query import InvertedIndexQuery

logger = get_logger(__name__)


class IndexQueryTool:
    """索引查询工具（Agent专用）"""
    
    def __init__(self, work_id: str):
        self.work_id = work_id
        self.query_service = InvertedIndexQuery(work_id)
    
    def search_keyword(self, keyword: str) -> str:
        """
        关键词搜索
        
        Args:
            keyword: 关键词
            
        Returns:
            搜索结果（格式化文本）
        """
        try:
            chapters = self.query_service.search_by_keyword(keyword)
            
            if not chapters:
                return f"未找到包含关键词'{keyword}'的章节。"
            
            # 格式化结果
            result = f"关键词'{keyword}'出现在以下章节：\n"
            
            # 只显示前10章
            display_chapters = chapters[:10]
            result += f"章节：{', '.join(map(str, display_chapters))}"
            
            if len(chapters) > 10:
                result += f"...（共{len(chapters)}章）"
            
            return result
        
        except Exception as e:
            logger.error(f"❌ 关键词搜索失败: {e}")
            return f"搜索失败：{str(e)}"
    
    def search_entity(self, entity_name: str) -> str:
        """
        实体搜索
        
        Args:
            entity_name: 实体名称
            
        Returns:
            实体信息（格式化文本）
        """
        try:
            entity_info = self.query_service.search_by_entity(entity_name)
            
            if not entity_info:
                return f"未找到实体'{entity_name}'。"
            
            # 格式化结果
            result = f"【{entity_name}】\n"
            result += f"- 类型：{entity_info['type']}\n"
            result += f"- 角色：{entity_info['role']}\n"
            result += f"- 重要性：{entity_info['importance']}/10\n"
            result += f"- 首次出现：第{entity_info['first_appearance']}章\n"
            result += f"- 最后出现：第{entity_info['last_appearance']}章\n"
            result += f"- 出现章节：{len(entity_info['chapters'])}章\n"
            
            # 显示关键事件
            if entity_info['key_events']:
                result += f"\n关键事件：\n"
                for event in entity_info['key_events'][:3]:
                    result += f"  - 第{event['chapter']}章：{event['summary']}\n"
                
                if len(entity_info['key_events']) > 3:
                    result += f"  ...（共{len(entity_info['key_events'])}个关键事件）\n"
            
            return result
        
        except Exception as e:
            logger.error(f"❌ 实体搜索失败: {e}")
            return f"搜索失败：{str(e)}"
    
    def get_chapter_summary(self, chapter_num: int) -> str:
        """
        获取章节摘要
        
        Args:
            chapter_num: 章节号
            
        Returns:
            章节摘要（格式化文本）
        """
        try:
            summary = self.query_service.get_chapter_summary(chapter_num)
            
            if not summary:
                return f"未找到第{chapter_num}章的信息。"
            
            # 格式化结果
            result = f"【第{summary['chapter_num']}章：{summary['title']}】\n\n"
            result += f"摘要：\n{summary['summary']}\n\n"
            result += f"关键词：{', '.join(summary['keywords'])}\n"
            result += f"事件数：{summary['event_count']}个"
            
            return result
        
        except Exception as e:
            logger.error(f"❌ 章节摘要获取失败: {e}")
            return f"获取失败：{str(e)}"
    
    def get_entity_timeline(self, entity_name: str) -> str:
        """
        获取实体时间线
        
        Args:
            entity_name: 实体名称
            
        Returns:
            时间线（格式化文本）
        """
        try:
            timeline = self.query_service.get_entity_timeline(entity_name)
            
            if not timeline:
                return f"未找到'{entity_name}'的时间线。"
            
            # 格式化结果
            result = f"【{entity_name}的时间线】\n\n"
            
            for i, event in enumerate(timeline[:10], 1):
                result += f"{i}. 第{event['chapter']}章：{event['summary']}\n"
            
            if len(timeline) > 10:
                result += f"\n...（共{len(timeline)}个关键事件）"
            
            return result
        
        except Exception as e:
            logger.error(f"❌ 时间线获取失败: {e}")
            return f"获取失败：{str(e)}"
    
    def search_relation(self, relation_type: str) -> str:
        """
        搜索关系
        
        Args:
            relation_type: 关系类型（如：师徒、战斗、对话）
            
        Returns:
            关系列表（格式化文本）
        """
        try:
            relations = self.query_service.search_by_relation(relation_type)
            
            if not relations:
                return f"未找到'{relation_type}'类型的关系。"
            
            # 格式化结果
            result = f"【{relation_type}关系】\n\n"
            
            for i, rel in enumerate(relations[:10], 1):
                chapters_str = ', '.join(map(str, rel['chapters'][:5]))
                if len(rel['chapters']) > 5:
                    chapters_str += f"...（共{len(rel['chapters'])}章）"
                
                result += f"{i}. {rel['source']} ← {relation_type} → {rel['target']}\n"
                result += f"   出现章节：{chapters_str}\n"
            
            if len(relations) > 10:
                result += f"\n...（共{len(relations)}个关系）"
            
            return result
        
        except Exception as e:
            logger.error(f"❌ 关系搜索失败: {e}")
            return f"搜索失败：{str(e)}"
    
    def get_statistics(self) -> str:
        """
        获取索引统计
        
        Returns:
            统计信息（格式化文本）
        """
        try:
            stats = self.query_service.get_statistics()
            
            if not stats:
                return "索引统计信息不可用。"
            
            result = "【索引统计】\n\n"
            result += f"- 总章节数：{stats['total_chapters']}\n"
            result += f"- 关键词数：{stats['total_keywords']}\n"
            result += f"- 实体数：{stats['total_entities']}\n"
            result += f"- 事件类型：{stats['total_event_types']}\n"
            result += f"- 关系类型：{stats['total_relation_types']}\n"
            
            # 缓存统计
            cache_stats = self.query_service.get_cache_stats()
            result += f"\n【缓存状态】\n"
            result += f"- 内存占用：{cache_stats['memory_mb']:.2f}MB / {cache_stats['max_memory_mb']:.2f}MB\n"
            result += f"- 使用率：{cache_stats['usage_percent']:.1f}%\n"
            
            return result
        
        except Exception as e:
            logger.error(f"❌ 统计信息获取失败: {e}")
            return f"获取失败：{str(e)}"


# 全局实例（按work_id缓存）
_query_tools = {}

def get_index_query_tool(work_id: str) -> IndexQueryTool:
    """获取索引查询工具（单例）"""
    if work_id not in _query_tools:
        _query_tools[work_id] = IndexQueryTool(work_id)
    return _query_tools[work_id]
