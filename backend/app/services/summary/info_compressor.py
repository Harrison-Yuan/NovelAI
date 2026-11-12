"""
通用信息压缩器

将Ln层级JSON数据压缩为MD格式给LLM
适用于任意层级的聚合：L1→L2, L2→L3, ...
"""

from typing import Dict, List

from app.core.logging_config import get_logger
from app.services.chapter.chapter_identity import format_id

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
            # 元数据里的章节引用：L1 是单个 chapter_no；Ln 是 first/last 区间。
            # 两者都是不可变编号，不是"第几章"的显示位置——显示位置由章节索引现算。
            # 现算不了（这一层拿不到索引）就**按身份原样念**：`chapter_00013`。
            # 以前这里存裸数字、下游四行各自套上"第…章"的外衣，等于把身份号包装成序数 ——
            # 删过章的书里那是一个这本里不存在的章号（判据：tests/test_chapter_numbering.py）。
            metadata = unit.get("metadata", {})
            first_ch = metadata.get("first_chapter")
            last_ch = metadata.get("last_chapter")
            if first_ch is not None and last_ch is not None:
                chapter_num = (format_id(first_ch) if first_ch == last_ch
                               else f"{format_id(first_ch)}~{format_id(last_ch)}")
            elif metadata.get("chapter_no") is not None:
                chapter_num = format_id(metadata.get("chapter_no"))
            else:
                chapter_num = InfoCompressor._get_unit_id(unit)
            chapter_title = metadata.get("chapter_title", "")

            tree_data = unit.get("tree_data", {})
            graph_data = unit.get("graph_data", {})
            nodes = graph_data.get("nodes", []) if isinstance(graph_data, dict) else []
            edges = graph_data.get("edges", []) if isinstance(graph_data, dict) else []

            # 摘要（L1 用 detailed_summary，Ln 用 summary.plot_flow）
            summary = tree_data.get("summary", {})
            plot_flow = ""
            if isinstance(summary, dict):
                plot_flow = summary.get("plot_flow", "")
            else:
                plot_flow = str(summary)
            if not plot_flow:
                plot_flow = tree_data.get("detailed_summary", "")
            if plot_flow:
                all_summaries.append({
                    "chapter": chapter_num,
                    "title": chapter_title,
                    "summary": plot_flow
                })

            # 事件（graph_data.nodes 中 label=Event）
            for node in nodes:
                if node.get("label") != "Event":
                    continue
                props = node.get("properties", {})
                e = {
                    "summary": props.get("summary", ""),
                    "importance": props.get("importance", 0),
                    "participants": props.get("persons", []),
                    "source_chapter": chapter_num,
                }
                if e["summary"]:
                    all_events.append(e)

            # 实体（graph_data.nodes 中 label 非 Event/State）
            for node in nodes:
                label = node.get("label", "")
                if label in ("Event", "State"):
                    continue
                props = node.get("properties", {})
                name = props.get("name") or node.get("id", "")
                if name:
                    all_entities.append({
                        "name": name,
                        "type": label,
                        "role": str(props.get("description", ""))[:50],
                    })

            # 冲突 / 伏笔 / 概念（tree_data，两级均有）
            for c in tree_data.get("conflicts", []):
                c["source_chapter"] = chapter_num
            all_conflicts.extend(tree_data.get("conflicts", []))
            for loop in tree_data.get("open_loops", []):
                loop["source_chapter"] = chapter_num
            all_open_loops.extend(tree_data.get("open_loops", []))
            all_concepts.extend(tree_data.get("concepts", []))

            # 状态变化（Ln 在 tree_data.state_changes；L1 在 graph_data.nodes State 节点）
            seen_sc = set()
            for sc in tree_data.get("state_changes", []):
                key = (sc.get("entity", ""), sc.get("attr", ""), chapter_num)
                if key in seen_sc:
                    continue
                seen_sc.add(key)
                sc["source_chapter"] = chapter_num
                all_state_changes.append(sc)
            for node in nodes:
                if node.get("label") != "State":
                    continue
                props = node.get("properties", {})
                entity = props.get("entity", "")
                attr = props.get("attribute", "")
                key = (entity, attr, chapter_num)
                if key in seen_sc:
                    continue
                seen_sc.add(key)
                all_state_changes.append({
                    "entity": entity,
                    "attr": attr,
                    "old": props.get("old_value", ""),
                    "new": props.get("value", ""),
                    "source_chapter": chapter_num,
                })

            # 关系（graph_data.edges 中 properties.type=relationship）
            for edge in edges:
                ep = edge.get("properties", {})
                if ep.get("type") != "relationship":
                    continue
                all_relationships.append({
                    "source": edge.get("from", ""),
                    "target": edge.get("to", ""),
                    "relation_type": ep.get("relation_type", edge.get("label", "")),
                })
        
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
        """获取单元ID：L1 用规范章节标识，Ln 用 unit_id，两者都是不可变键"""
        if "unit_id" in unit:
            return unit["unit_id"]
        return unit.get("metadata", {}).get("chapter_id", "unknown")
    
    @staticmethod
    def _format_summaries(summaries: List[Dict]) -> str:
        """格式化摘要。

        ⚠️ 这里念的是 `chapter_000NN` 这种**身份号原样**，不是"第N章"：`chapter` 这一格
        装的是 `metadata.first_chapter/last_chapter/chapter_no`（见上面的取值处），
        那是单调发放、永不复用的身份号。而"第N章"在作者那里是顺序表位置 ——
        删过章的书里两套号必然错开（实测《第九条》：身份号 12/13/14 = 作者的第 1/2/3 章），
        念成"第13章"就报出一个这本里不存在的章号。
        这一层是纯格式化（拿不到章节索引），所以按"拿不到就不念序数"办：
        身份号原样交给模型，它照样能拿去定位；序数必须由 `chapter_index.ordinal_of` 换算才有资格说。
        """
        if not summaries:
            return ""
        lines = [f"\n## 章节摘要 ({len(summaries)}个)\n"]
        for s in summaries:
            lines.append(f"- **{s['chapter']} {s.get('title', '')}**: {s['summary']}")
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
            lines.append(f"{i}. [{importance}分] {summary} ({source})")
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
            lines.append(f"- [{ctype}] {desc} ({status}, {source})")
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
            lines.append(f"- {desc} ({status}, {source})")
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
