"""
通用信息压缩器

将Ln层级JSON数据压缩为MD格式给LLM
适用于任意层级的聚合：L1→L2, L2→L3, ...
"""

from typing import Dict, List
from pathlib import Path

from app.core.logging_config import get_logger

logger = get_logger(__name__)


class InfoCompressor:
    """通用信息压缩器"""
    
    @staticmethod
    def compress_ln_list_to_md(
        ln_list: List[Dict],
        source_layer: str,
        target_layer: str,
        target_unit_id: str
    ) -> str:
        """
        将多个Ln单元压缩为MD格式
        
        Args:
            ln_list: Ln单元列表
            source_layer: 源层级（如"L1"）
            target_layer: 目标层级（如"L2"）
            target_unit_id: 目标单元ID
            
        Returns:
            压缩后的MD文本
        """
        lines = []
        
        # 标题
        start_unit = ln_list[0] if ln_list else {}
        end_unit = ln_list[-1] if ln_list else {}
        start_id = InfoCompressor._get_unit_id(start_unit)
        end_id = InfoCompressor._get_unit_id(end_unit)
        
        lines.append(f"# {target_layer}聚合数据: {target_unit_id}")
        lines.append(f"来源: {len(ln_list)}个{source_layer}单元 ({start_id} ~ {end_id})\n")
        
        # 收集所有数据
        all_summaries = []
        all_events = []
        all_entities = []
        all_conflicts = []
        all_open_loops = []
        all_relationships = []
        all_concepts = []
        all_state_changes = []
        
        for unit in ln_list:
            # 获取元数据
            metadata = unit.get("metadata", {})
            
            # 🔥 支持两种格式：
            # L1: chapter_num (单章节，如 "1")
            # Ln: first_chapter + last_chapter (章节范围，如 "1-10")
            first_ch = metadata.get("first_chapter")
            last_ch = metadata.get("last_chapter")
            
            if first_ch is not None and last_ch is not None:
                # Ln 层：使用章节范围
                if first_ch == last_ch:
                    chapter_num = str(first_ch)
                else:
                    chapter_num = f"{first_ch}-{last_ch}"
            else:
                # L1 层：使用单个章节号
                chapter_num = str(metadata.get("chapter_num", "?"))
            
            chapter_title = metadata.get("chapter_title", "")
            
            # 摘要
            tree_data = unit.get("tree_data", {})
            summary = tree_data.get("summary", {})
            if isinstance(summary, dict):
                plot_flow = summary.get("plot_flow", "")
            else:
                plot_flow = str(summary)
            
            if plot_flow:
                all_summaries.append({
                    "chapter": chapter_num,
                    "title": chapter_title,
                    "summary": plot_flow
                })
            
            # 事件
            events = tree_data.get("events", [])
            for e in events:
                e["source_chapter"] = chapter_num
            all_events.extend(events)
            
            # 实体（从graph_data获取）
            graph_data = unit.get("graph_data", {})
            entities = graph_data.get("entities", [])
            if not entities:
                # 兼容：也检查tree_data
                entities = tree_data.get("entities", [])
            all_entities.extend(entities)
            
            # 冲突
            conflicts = tree_data.get("conflicts", [])
            for c in conflicts:
                c["source_chapter"] = chapter_num
            all_conflicts.extend(conflicts)
            
            # 伏笔
            open_loops = tree_data.get("open_loops", [])
            if not open_loops:
                open_loops = graph_data.get("open_loops", [])
            for loop in open_loops:
                loop["source_chapter"] = chapter_num
            all_open_loops.extend(open_loops)
            
            # 关系
            relationships = graph_data.get("relationships", [])
            if not relationships:
                relationships = tree_data.get("relationships", [])
            all_relationships.extend(relationships)
            
            # 概念
            concepts = tree_data.get("concepts", [])
            all_concepts.extend(concepts)
            
            # 状态变化
            state_changes = tree_data.get("state_changes", [])
            all_state_changes.extend(state_changes)
        
        # 输出各部分
        lines.append(InfoCompressor._format_summaries(all_summaries))
        lines.append(InfoCompressor._format_events(all_events))
        lines.append(InfoCompressor._format_entities(all_entities))
        lines.append(InfoCompressor._format_conflicts(all_conflicts))
        lines.append(InfoCompressor._format_open_loops(all_open_loops))
        lines.append(InfoCompressor._format_relationships(all_relationships))
        lines.append(InfoCompressor._format_concepts(all_concepts))
        lines.append(InfoCompressor._format_state_changes(all_state_changes))
        
        md_text = "\n".join(lines)
        logger.info(f"📦 压缩完成: {len(ln_list)}个{source_layer} → {len(md_text)}字符MD")
        
        return md_text
    
    @staticmethod
    def _get_unit_id(unit: Dict) -> str:
        """获取单元ID"""
        if "unit_id" in unit:
            return unit["unit_id"]
        metadata = unit.get("metadata", {})
        return metadata.get("chapter_id", metadata.get("chapter_num", "unknown"))
    
    @staticmethod
    def _format_summaries(summaries: List[Dict]) -> str:
        """格式化摘要"""
        if not summaries:
            return ""
        lines = [f"\n## 章节摘要 ({len(summaries)}个)\n"]
        for s in summaries:
            lines.append(f"- **第{s['chapter']}章 {s.get('title', '')}**: {s['summary']}")
        return "\n".join(lines)
    
    @staticmethod
    def _format_events(events: List[Dict]) -> str:
        """格式化事件（按重要性排序，显示前20个）"""
        if not events:
            return ""
        # 按重要性排序
        sorted_events = sorted(events, key=lambda x: x.get("importance", 0), reverse=True)
        top_events = sorted_events[:20]
        
        lines = [f"\n## 核心事件 (显示前{len(top_events)}个，共{len(events)}个)\n"]
        for i, e in enumerate(top_events, 1):
            summary = e.get("summary", e.get("description", ""))
            importance = e.get("importance", 0)
            participants = ", ".join(e.get("participants", []))
            source = e.get("source_chapter", "?")
            lines.append(f"{i}. [{importance}分] {summary} (第{source}章)")
            if participants:
                lines.append(f"   - 参与者: {participants}")
        return "\n".join(lines)
    
    @staticmethod
    def _format_entities(entities: List[Dict]) -> str:
        """格式化实体（去重）"""
        if not entities:
            return ""
        # 按名称去重
        seen = set()
        unique = []
        for e in entities:
            name = e.get("name", "")
            if name and name not in seen:
                seen.add(name)
                unique.append(e)
        
        lines = [f"\n## 实体 (去重后{len(unique)}个)\n"]
        for e in unique[:30]:  # 最多显示30个
            name = e.get("name", "")
            etype = e.get("type", "")
            role = e.get("role", "")
            lines.append(f"- **{name}** ({etype}) {role}")
        return "\n".join(lines)
    
    @staticmethod
    def _format_conflicts(conflicts: List[Dict]) -> str:
        """格式化冲突"""
        if not conflicts:
            return ""
        lines = [f"\n## 冲突 ({len(conflicts)}个)\n"]
        for c in conflicts[:15]:
            desc = c.get("description", c.get("desc", ""))
            ctype = c.get("type", "")
            status = c.get("status", "")
            source = c.get("source_chapter", "?")
            lines.append(f"- [{ctype}] {desc} ({status}, 第{source}章)")
        return "\n".join(lines)
    
    @staticmethod
    def _format_open_loops(loops: List[Dict]) -> str:
        """格式化伏笔"""
        if not loops:
            return ""
        lines = [f"\n## 伏笔 ({len(loops)}个)\n"]
        for loop in loops[:20]:
            desc = loop.get("desc", loop.get("description", ""))
            status = loop.get("status", "Active")
            source = loop.get("source_chapter", "?")
            lines.append(f"- {desc} ({status}, 第{source}章)")
        return "\n".join(lines)
    
    @staticmethod
    def _format_relationships(relationships: List[Dict]) -> str:
        """格式化关系（去重，最多20个）"""
        if not relationships:
            return ""
        # 按source-target-type去重
        seen = set()
        unique = []
        for r in relationships:
            key = (r.get("source", ""), r.get("target", ""), r.get("relation_type", ""))
            if key not in seen:
                seen.add(key)
                unique.append(r)
        
        lines = [f"\n## 关系 (去重后{len(unique)}个，显示前20个)\n"]
        for r in unique[:20]:
            source = r.get("source", "")
            target = r.get("target", "")
            rel_type = r.get("relation_type", r.get("type", ""))
            lines.append(f"- {source} → {target} ({rel_type})")
        return "\n".join(lines)
    
    @staticmethod
    def _format_concepts(concepts: List[Dict]) -> str:
        """格式化概念"""
        if not concepts:
            return ""
        # 去重
        seen = set()
        unique = []
        for c in concepts:
            name = c.get("name", "")
            if name and name not in seen:
                seen.add(name)
                unique.append(c)
        
        lines = [f"\n## 概念 (去重后{len(unique)}个)\n"]
        for c in unique[:20]:
            name = c.get("name", "")
            category = c.get("category", "")
            desc = c.get("description", "")
            lines.append(f"- **{name}** ({category}): {desc[:50]}...")
        return "\n".join(lines)
    
    @staticmethod
    def _format_state_changes(changes: List[Dict]) -> str:
        """格式化状态变化"""
        if not changes:
            return ""
        lines = [f"\n## 状态变化 ({len(changes)}个)\n"]
        for c in changes[:15]:
            entity = c.get("entity", "")
            attr = c.get("attr", "")
            old = c.get("old", "")
            new = c.get("new", "")
            lines.append(f"- {entity}.{attr}: {old} → {new}")
        return "\n".join(lines)
