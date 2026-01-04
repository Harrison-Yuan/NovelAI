"""
L1 Concepts聚合器

从所有L1索引中收集concepts并去重
"""

import json
from pathlib import Path
from typing import List, Dict, Any, Optional
from collections import defaultdict

from app.core.logging_config import get_logger
from app.services.project.project_context import project_context
from app.services.summary.storage_config import StorageConfig

logger = get_logger(__name__)


class ConceptAggregator:
    """L1 Concepts聚合器"""
    
    def __init__(self, project_path: Optional[Path] = None):
        """
        初始化聚合器
        
        Args:
            project_path: 项目路径
        """
        if project_path:
            self.project_path = Path(project_path)
        else:
            self.project_path = project_context.get_project_path()
        
        if not self.project_path:
            raise ValueError("没有打开的项目")
        
        self.l1_index_dir = StorageConfig.get_l1_index_dir(self.project_path)
    
    def collect_all_concepts(self) -> List[Dict[str, Any]]:
        """
        从所有L1索引收集concepts
        
        Returns:
            所有concepts列表，每个包含source_chapters数组
        """
        all_concepts = []
        
        if not self.l1_index_dir.exists():
            logger.warning(f"⚠️ L1索引目录不存在: {self.l1_index_dir}")
            return []
        
        for l1_file in sorted(self.l1_index_dir.glob("*.json")):
            try:
                with open(l1_file, 'r', encoding='utf-8') as f:
                    l1_data = json.load(f)
                
                # 提取章节号
                chapter_id = l1_data.get('unit_id', l1_file.stem)
                chapter_num = self._extract_chapter_num(chapter_id)
                
                # 获取concepts (在tree_data下)
                tree_data = l1_data.get('tree_data', {})
                concepts = tree_data.get('concepts', [])
                
                for concept in concepts:
                    concept_with_source = {
                        **concept,
                        'source_chapters': [chapter_num]  # 使用数组
                    }
                    all_concepts.append(concept_with_source)
                
            except Exception as e:
                logger.warning(f"⚠️ 读取L1文件失败: {l1_file} - {e}")
        
        logger.info(f"📚 收集到 {len(all_concepts)} 个原始concepts")
        return all_concepts
    
    def deduplicate(self, concepts: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        按name去重，合并source_chapters，保留最高importance
        
        Args:
            concepts: 原始concepts列表
            
        Returns:
            去重后的concepts列表
        """
        merged = defaultdict(lambda: {
            'name': '',
            'category': '',
            'description': '',
            'importance': 0,
            'source_chapters': []
        })
        
        for concept in concepts:
            name = concept.get('name', '').strip()
            if not name:
                continue
            
            existing = merged[name]
            
            # 首次或更新
            if not existing['name']:
                existing['name'] = name
                existing['category'] = concept.get('category', '其他')
                existing['description'] = concept.get('description', '')
                existing['importance'] = concept.get('importance', 5)
            elif concept.get('importance', 5) > existing['importance']:
                # 更新为更高importance版本
                existing['description'] = concept.get('description', existing['description'])
                existing['importance'] = concept.get('importance', 5)
            
            # 合并source_chapters
            source_chapter = concept.get('source_chapter')
            if source_chapter and source_chapter not in existing['source_chapters']:
                existing['source_chapters'].append(source_chapter)
        
        # 排序source_chapters
        for data in merged.values():
            data['source_chapters'].sort()
        
        result = list(merged.values())
        logger.info(f"🔄 去重后剩余 {len(result)} 个concepts")
        return result
    
    def generate_markdown_for_llm(self, concepts: List[Dict[str, Any]]) -> str:
        """
        生成MD格式供LLM整合
        
        Args:
            concepts: 去重后的concepts列表
            
        Returns:
            MD格式字符串
        """
        # 按category分组
        by_category = defaultdict(list)
        for concept in concepts:
            category = concept.get('category', '其他')
            by_category[category].append(concept)
        
        lines = ["# 待整合的Concepts\n"]
        
        for category in sorted(by_category.keys()):
            lines.append(f"\n## {category}\n")
            
            for concept in sorted(by_category[category], key=lambda x: -x.get('importance', 5)):
                name = concept['name']
                desc = concept.get('description', '')
                importance = concept.get('importance', 5)
                chapters = concept.get('source_chapters', [])
                chapters_str = ','.join(map(str, chapters[:5]))  # 最多显示5个章节
                if len(chapters) > 5:
                    chapters_str += f"...共{len(chapters)}章"
                
                lines.append(f"- {name}: {desc} (重要性{importance}, 章节{chapters_str})")
        
        return '\n'.join(lines)
    
    def _extract_chapter_num(self, chapter_id: str) -> int:
        """从chapter_id提取章节号"""
        import re
        match = re.search(r'chapter_(\d+)', chapter_id)
        if match:
            return int(match.group(1))
        return 0
    
    def run(self) -> str:
        """
        执行完整聚合流程
        
        Returns:
            生成的MD字符串（供LLM整合）
        """
        logger.info("🚀 开始聚合L1 concepts...")
        
        # 1. 收集
        raw_concepts = self.collect_all_concepts()
        
        # 2. 去重
        deduped = self.deduplicate(raw_concepts)
        
        # 3. 生成MD
        markdown = self.generate_markdown_for_llm(deduped)
        
        logger.info(f"✅ 聚合完成，生成 {len(markdown)} 字符的MD")
        return markdown
