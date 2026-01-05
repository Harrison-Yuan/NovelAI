"""
L2 Markdown 转换器

将 Python 合并的 L1 数据转换为 Markdown 格式
"""
import json
from pathlib import Path
from typing import Dict, List
from app.services.summary.storage_config import StorageConfig


class L2MarkdownConverter:
    """L2 Markdown 转换器"""
    
    @staticmethod
    def convert_raw_data_to_markdown(
        raw_data: Dict,
        arc_id: str,
        start_chapter: int,
        end_chapter: int
    ) -> str:
        """
        将原始合并数据转换为 Markdown 格式
        
        Args:
            raw_data: Python 合并的原始数据
            arc_id: 剧情弧 ID
            start_chapter: 起始章节
            end_chapter: 结束章节
            
        Returns:
            Markdown 格式的文本
        """
        lines = []
        
        # 标题
        lines.append(f"# 剧情弧数据：{arc_id}（第 {start_chapter}-{end_chapter} 章）\n\n")
        
        # 1. 章节摘要
        summaries = raw_data.get("summaries", [])
        if summaries:
            lines.append("## 章节摘要\n\n")
            for i, summary in enumerate(summaries, start_chapter):
                lines.append(f"**第 {i} 章**：{summary}\n\n")
        
        # 2. 核心事件
        events = raw_data.get("events", [])
        if events:
            lines.append(f"## 核心事件（共 {len(events)} 个）\n\n")
            for i, event in enumerate(events, 1):
                summary = event.get("summary", "")
                etype = event.get("type", "")
                importance = event.get("importance", 0)
                participants = ", ".join(event.get("participants", []))
                lines.append(f"{i}. **{summary}** ({etype}, 重要性: {importance})\n")
                if participants:
                    lines.append(f"   - 参与者: {participants}\n")
            lines.append("\n")
        
        # 3. 冲突
        conflicts = raw_data.get("conflicts", [])
        if conflicts:
            lines.append(f"## 冲突（共 {len(conflicts)} 个）\n\n")
            for i, conflict in enumerate(conflicts, 1):
                desc = conflict.get("desc", conflict.get("description", ""))
                ctype = conflict.get("type", "")
                participants = ", ".join(conflict.get("participants", []))
                status = conflict.get("status", "")
                lines.append(f"{i}. **{desc}** ({ctype}, {status})\n")
                if participants:
                    lines.append(f"   - 涉及: {participants}\n")
            lines.append("\n")
        
        # 4. 概念设定
        concepts = raw_data.get("concepts", [])
        if concepts:
            lines.append(f"## 概念设定（共 {len(concepts)} 个）\n\n")
            for i, concept in enumerate(concepts, 1):
                name = concept.get("name", "")
                category = concept.get("category", "")
                description = concept.get("description", "")
                importance = concept.get("importance", 0)
                lines.append(f"{i}. **{name}** ({category}, 重要性: {importance})\n")
                if description:
                    lines.append(f"   - {description}\n")
            lines.append("\n")
        
        # 5. 核心人物
        persons = raw_data.get("persons", [])
        if persons:
            lines.append(f"## 核心人物（共 {len(persons)} 个）\n\n")
            for i, person in enumerate(persons, 1):
                name = person.get("name", "")
                ptype = person.get("type", "")
                role = person.get("role", "")
                importance = person.get("importance", 0)
                lines.append(f"{i}. **{name}** ({ptype}, 重要性: {importance})\n")
                if role:
                    lines.append(f"   - 角色: {role}\n")
            lines.append("\n")
        
        # 6. 人物关系（只取前 30 个）
        relationships = raw_data.get("relationships", [])
        if relationships:
            display_rels = relationships[:30]
            lines.append(f"## 人物关系（显示前 {len(display_rels)} 个，共 {len(relationships)} 个）\n\n")
            for i, rel in enumerate(display_rels, 1):
                source = rel.get("source", "")
                target = rel.get("target", "")
                rel_type = rel.get("relation_type", "")
                lines.append(f"{i}. {source} → {target} ({rel_type})\n")
            lines.append("\n")
        
        # 7. 状态变化
        state_changes = raw_data.get("state_changes", [])
        if state_changes:
            lines.append(f"## 状态变化（共 {len(state_changes)} 个）\n\n")
            for i, change in enumerate(state_changes, 1):
                entity = change.get("entity", "")
                attr = change.get("attr", "")
                old = change.get("old", "")
                new = change.get("new", "")
                reason = change.get("reason", "")
                lines.append(f"{i}. **{entity}** 的 {attr}: {old} → {new}\n")
                if reason:
                    lines.append(f"   - 原因: {reason}\n")
            lines.append("\n")
        
        # 8. 伏笔
        open_loops = raw_data.get("open_loops", [])
        if open_loops:
            lines.append(f"## 伏笔（共 {len(open_loops)} 个）\n\n")
            for i, loop in enumerate(open_loops, 1):
                desc = loop.get("desc", "")
                status = loop.get("status", "")
                lines.append(f"{i}. {desc} ({status})\n")
            lines.append("\n")
        
        return "".join(lines)
    
    @staticmethod
    def save_raw_data(
        raw_data: Dict,
        arc_id: str,
        project_path: Path
    ):
        """
        保存原始合并数据（JSON 格式）
        
        Args:
            raw_data: 原始数据
            arc_id: 剧情弧 ID
            project_path: 项目路径
        """
        raw_dir = StorageConfig.get_l2_raw_data_dir(project_path)
        filepath = raw_dir / f"{arc_id}_raw.json"
        
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(raw_data, f, ensure_ascii=False, indent=2)
    
    @staticmethod
    def save_markdown(
        markdown_text: str,
        arc_id: str,
        project_path: Path
    ):
        """
        保存 Markdown 数据
        
        Args:
            markdown_text: Markdown 文本
            arc_id: 剧情弧 ID
            project_path: 项目路径
        """
        md_dir = StorageConfig.get_l2_markdown_dir(project_path)
        filepath = md_dir / f"{arc_id}.md"
        
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(markdown_text)
    
    @staticmethod
    def load_markdown(
        arc_id: str,
        project_path: Path
    ) -> str:
        """
        加载 Markdown 数据
        
        Args:
            arc_id: 剧情弧 ID
            project_path: 项目路径
            
        Returns:
            Markdown 文本
        """
        md_dir = StorageConfig.get_l2_markdown_dir(project_path)
        filepath = md_dir / f"{arc_id}.md"
        
        if not filepath.exists():
            raise FileNotFoundError(f"Markdown 文件不存在: {filepath}")
        
        with open(filepath, 'r', encoding='utf-8') as f:
            return f.read()
