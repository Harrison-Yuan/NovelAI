"""
Ln递归聚合构建器

按10:1策略递归聚合，直到只剩1个单元（顶层）
输出JSON结构与L1一致
"""

import json
import math
from typing import Dict, List, Optional
from datetime import datetime
from pathlib import Path

from app.core.logging_config import get_logger
from app.services.deepseek_service import DeepSeekService
from app.db.session import SessionLocal
from app.services.summary.info_compressor import InfoCompressor

logger = get_logger(__name__)


# 统一Ln结构的Prompt模板
LN_EXTRACTION_PROMPT = '''你是专业的小说分析专家。请根据以下{source_layer}数据，提取并聚合成一个{target_layer}单元。

# 输入数据
{compressed_md}

# 输出要求
请以JSON格式输出，结构如下（严格遵守）：

```json
{{
  "summary": {{
    "plot_flow": "这{unit_count}个{source_layer}的整体剧情脉络描述",
    "core_conflict": "核心冲突",
    "turning_point": "关键转折点",
    "themes": ["主题1", "主题2"]
  }},
  "events": [
    {{
      "summary": "重要事件描述",
      "type": "事件类型",
      "importance": 8,
      "participants": ["人物1", "人物2"]
    }}
  ],
  "entities": [
    {{
      "name": "人物/组织/物品名",
      "type": "Person/Organization/Location/Item",
      "description": "实体描述（身份、作用、特点等）",
      "importance": 7
    }}
  ],
  "conflicts": [
    {{
      "description": "冲突描述",
      "type": "内心/外部/社会",
      "status": "进行中/已解决",
      "participants": ["人物1"]
    }}
  ],
  "open_loops": [
    {{
      "desc": "伏笔描述",
      "status": "Active/Resolved"
    }}
  ],
  "relationships": [
    {{
      "source": "人物A",
      "target": "人物B",
      "relation_type": "关系类型"
    }}
  ],
  "concepts": [
    {{
      "name": "概念名称",
      "category": "修炼体系/世界观/其他",
      "description": "概念说明"
    }}
  ],
  "state_changes": [
    {{
      "entity": "实体名",
      "attr": "属性",
      "old": "旧值",
      "new": "新值"
    }}
  ]
}}
```

注意：
1. 从{source_layer}数据中筛选最重要的内容（站在{target_layer}层级角度判断）
2. events最多保留10个最重要的
3. entities去重合并，保留核心角色
4. 伏笔只保留跨章节/弧的重要伏笔

请直接输出JSON，不要有额外说明。
'''


class LnRecursiveBuilder:
    """Ln递归聚合构建器"""
    
    def __init__(self, project_path: Path, work_id: str = ""):
        self.project_path = project_path
        self.work_id = work_id
        self.llm_service = None
        self.batch_size = 10  # 10:1聚合
        self.total_chapters = 0  # 总章节数（用于格式化）
    
    async def initialize(self):
        """初始化LLM服务"""
        db = SessionLocal()
        self.llm_service = DeepSeekService(db)
        logger.info("✅ LnRecursiveBuilder初始化完成")
    
    async def build_all_layers(
        self,
        l1_list: List[Dict],
        progress_callback: callable = None
    ) -> Dict:
        """
        从L1构建所有层级直到顶层
        
        Args:
            l1_list: L1单元列表
            progress_callback: 进度回调
            
        Returns:
            顶层单元数据
        """
        if not self.llm_service:
            await self.initialize()
        
        # 🔥 计算总章节数（用于命名格式化）
        if l1_list:
            last_meta = l1_list[-1].get("metadata", {})
            self.total_chapters = last_meta.get("last_chapter", last_meta.get("chapter_num", len(l1_list)))
        
        # 计算需要的层级数
        total_layers = self._calculate_layers(len(l1_list))
        logger.info(f"📊 总计需要构建 {total_layers-1} 层聚合（L2~L{total_layers}）")
        logger.info(f"   L1数量: {len(l1_list)} → 最终: 1个L{total_layers}")
        logger.info(f"   总章节数: {self.total_chapters}")
        
        current_layer = l1_list
        current_layer_num = 1
        
        all_layers = {"L1": l1_list}
        
        while len(current_layer) > 1:
            next_layer_num = current_layer_num + 1
            source_layer = f"L{current_layer_num}"
            target_layer = f"L{next_layer_num}"
            
            logger.info(f"\n{'='*50}")
            logger.info(f"🔄 构建 {target_layer} 层: {len(current_layer)}个{source_layer} → ~{math.ceil(len(current_layer)/self.batch_size)}个{target_layer}")
            
            next_layer = await self._build_layer(
                current_layer,
                source_layer,
                target_layer,
                progress_callback
            )
            
            all_layers[target_layer] = next_layer
            current_layer = next_layer
            current_layer_num = next_layer_num
        
        # 返回顶层
        top_layer = f"L{current_layer_num}"
        top_unit = current_layer[0] if current_layer else {}
        
        logger.info(f"\n{'='*50}")
        logger.info(f"✅ 聚合完成! 顶层: {top_layer}")
        
        # 🔥 保存所有层级结果到 ln_index 目录
        self._save_all_layers(all_layers)

        # 🔥 写入 LnVectorIndex（替换旧 WB 向量化）
        try:
            from app.services.summary.ln_vector_index import LnVectorIndex
            ln_vec = LnVectorIndex(self.project_path)
            for layer_name, units in all_layers.items():
                if layer_name == "L1":
                    continue  # L1 在 unified_index_extractor 中已单独索引
                for unit in units:
                    await ln_vec.index_ln_unit(unit, layer_name)
            logger.info("✅ LnVectorIndex Ln 层写入完成")
        except Exception as e:
            logger.warning(f"⚠️ LnVectorIndex Ln 写入失败（不影响主流程）: {e}")

        # 🔥 混合策略：L2 阶段写入高质量关系边到 KuzuDB（保留）
        await self._sync_relationships_to_kuzu(all_layers)

        
        return {
            "top_layer": top_layer,
            "top_unit": top_unit,
            "all_layers": all_layers
        }
    
    def _save_all_layers(self, all_layers: Dict[str, List[Dict]]) -> None:
        """保存所有层级结果到 ln_index 目录"""
        try:
            from app.services.summary.storage_config import StorageConfig
            
            ln_index_dir = StorageConfig.get_ln_index_dir(self.project_path)
            
            for layer_name, units in all_layers.items():
                if layer_name == "L1":
                    continue  # L1 已经单独存储
                
                # 创建层级子目录
                layer_dir = ln_index_dir / layer_name
                layer_dir.mkdir(parents=True, exist_ok=True)
                
                # 保存每个单元
                for unit in units:
                    unit_id = unit.get("unit_id", f"{layer_name}_unknown")
                    unit_file = layer_dir / f"{unit_id}.json"
                    with open(unit_file, "w", encoding="utf-8") as f:
                        json.dump(unit, f, ensure_ascii=False, indent=2)
                
                logger.info(f"  💾 已保存 {layer_name}: {len(units)} 个单元 → {layer_dir}")
            
            # 保存层级汇总信息
            summary_file = ln_index_dir / "layers_summary.json"
            summary_data = {
                "layers": list(all_layers.keys()),
                "counts": {k: len(v) for k, v in all_layers.items()},
                "top_layer": max(all_layers.keys(), key=lambda x: int(x[1:]) if x[1:].isdigit() else 0),
                "generated_at": datetime.now().isoformat()
            }
            with open(summary_file, "w", encoding="utf-8") as f:
                json.dump(summary_data, f, ensure_ascii=False, indent=2)
            logger.info(f"  💾 已保存层级汇总 → {summary_file}")
            
        except Exception as e:
            logger.warning(f"⚠️ 保存 Ln 结果失败（不影响主流程）: {e}")
    

    async def _sync_relationships_to_kuzu(self, all_layers: Dict[str, List[Dict]]) -> None:
        """
        从 L2 聚合结果写入高质量关系边到 KuzuDB

        L2 的 relationships 经过 LLM 聚合，比 L1 共现推断更准确
        """
        try:
            from app.services.knowledge_graph.kuzu_client import get_kuzu_client

            kuzu_client = await get_kuzu_client(self.project_path)

            l2_units = all_layers.get("L2", [])
            relationship_count = 0

            for unit in l2_units:
                # 从 graph_data.relationships 获取聚合后的关系
                graph_data = unit.get("graph_data", {})
                relationships = graph_data.get("relationships", [])

                for rel in relationships:
                    source = rel.get("source", "")
                    target = rel.get("target", "")
                    rel_type = rel.get("relation_type", "互动")

                    if source and target:
                        try:
                            # 先确保节点存在
                            await kuzu_client.merge_person(name=source, gender="未知", description="")
                            await kuzu_client.merge_person(name=target, gender="未知", description="")

                            # 写入关系边
                            await kuzu_client.add_person_relationship(
                                source_name=source,
                                target_name=target,
                                relation_type=rel_type,
                                strength=5  # 默认强度
                            )
                            relationship_count += 1
                        except Exception as e:
                            logger.warning(f"写入关系失败: {source}->{target}, {e}")

            logger.info(f"  ✅ L2 关系边写入 KuzuDB: {relationship_count} 条")

        except Exception as e:
            logger.warning(f"⚠️ L2 关系边写入 KuzuDB 失败（不影响主流程）: {e}")
    

    async def _build_layer(
        self,
        source_units: List[Dict],
        source_layer: str,
        target_layer: str,
        progress_callback: callable = None
    ) -> List[Dict]:
        """构建单层聚合（使用新命名规则：缓存预热 + 并发提取）"""
        import asyncio
        
        # 分批
        batches = self._split_into_batches(source_units)
        target_units = []
        
        if not batches:
            return target_units
        
        # 🔥 缓存预热：先提取第一批
        first_batch = batches[0]
        first_chapter, last_chapter = self._get_chapter_range(first_batch)
        first_unit_id = self._generate_unit_id(target_layer, first_chapter, last_chapter)
        
        logger.info(f"  🔥 缓存预热: {first_unit_id} ({len(first_batch)}个{source_layer})")
        
        try:
            first_unit = await self._extract_single_unit(
                first_batch,
                source_layer,
                target_layer,
                first_unit_id
            )
            target_units.append(first_unit)
            
            if progress_callback:
                progress_callback(f"完成{first_unit_id}", 1, len(batches))
            
            logger.info(f"  ✅ 缓存预热成功，开始并发提取剩余 {len(batches) - 1} 批")
            
        except Exception as e:
            logger.error(f"❌ 缓存预热失败: {first_unit_id}, {e}")
            target_units.append(self._create_empty_unit(first_unit_id, target_layer))
        
        # 🔥 并发提取剩余批次
        if len(batches) > 1:
            remaining_batches = batches[1:]
            
            async def extract_batch(batch_idx: int, batch: List[Dict]) -> Dict:
                # 🔥 使用新命名规则
                first_ch, last_ch = self._get_chapter_range(batch)
                unit_id = self._generate_unit_id(target_layer, first_ch, last_ch)
                
                logger.info(f"  📖 处理 {unit_id}: {len(batch)}个{source_layer}")
                
                try:
                    result = await self._extract_single_unit(
                        batch,
                        source_layer,
                        target_layer,
                        unit_id
                    )
                    if progress_callback:
                        progress_callback(f"完成{unit_id}", batch_idx + 2, len(batches))
                    return result
                except Exception as e:
                    logger.error(f"❌ {unit_id}提取失败: {e}")
                    return self._create_empty_unit(unit_id, target_layer)
            
            # 并发执行
            tasks = [extract_batch(i, batch) for i, batch in enumerate(remaining_batches)]
            results = await asyncio.gather(*tasks, return_exceptions=True)
            
            for result in results:
                if isinstance(result, Exception):
                    logger.error(f"❌ 并发提取异常: {result}")
                    target_units.append(self._create_empty_unit(f"{target_layer}_error", target_layer))
                else:
                    target_units.append(result)
        
        return target_units
    
    async def _extract_single_unit(
        self,
        source_units: List[Dict],
        source_layer: str,
        target_layer: str,
        unit_id: str
    ) -> Dict:
        """提取单个目标单元"""
        
        # 1. 压缩为MD
        compressed_md = InfoCompressor.compress_ln_list_to_md(
            ln_list=source_units,
            source_layer=source_layer,
            target_layer=target_layer,
            target_unit_id=unit_id
        )
        
        # 1.1 保存中间过程的 MD 数据到作品目录
        self._save_intermediate_md(
            md_content=compressed_md,
            source_layer=source_layer,
            target_layer=target_layer,
            unit_id=unit_id
        )
        
        # 2. 构建prompt
        prompt = LN_EXTRACTION_PROMPT.format(
            source_layer=source_layer,
            target_layer=target_layer,
            unit_count=len(source_units),
            compressed_md=compressed_md
        )
        
        # 3. 调用LLM
        response = await self.llm_service.call_deepseek_async(
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3
        )
        
        # 4. 解析JSON
        extracted_data = self._parse_json_response(response)
        
        # 5. 构建统一结构
        return self._build_unified_structure(
            extracted_data,
            unit_id,
            target_layer,
            source_units
        )
    
    def _build_unified_structure(
        self,
        extracted_data: Dict,
        unit_id: str,
        layer: str,
        source_units: List[Dict]
    ) -> Dict:
        """构建统一的Ln结构（与L1一致）"""
        
        # 🔥 增强：确保 first_chapter 和 last_chapter 正确
        first_chapter, last_chapter = self._get_chapter_range(source_units)
        
        # 如果还是 0，尝试从 unit_id 解析（备用方案）
        if first_chapter == 0 or last_chapter == 0:
            parsed_first = self._parse_chapter_from_unit_id(unit_id, "first")
            parsed_last = self._parse_chapter_from_unit_id(unit_id, "last")
            if parsed_first > 0:
                first_chapter = parsed_first
            if parsed_last > 0:
                last_chapter = parsed_last
        
        return {
            "unit_id": unit_id,
            "layer": layer,
            
            # 元数据
            "metadata": {
                "source_count": len(source_units),
                "first_chapter": first_chapter,
                "last_chapter": last_chapter,
                "extracted_at": datetime.now().isoformat()
            },
            
            # tree_data（与L1结构一致）
            "tree_data": {
                "summary": extracted_data.get("summary", {}),
                "events": extracted_data.get("events", []),
                "conflicts": extracted_data.get("conflicts", []),
                "open_loops": extracted_data.get("open_loops", []),
                "concepts": extracted_data.get("concepts", []),
                "state_changes": extracted_data.get("state_changes", [])
            },
            
            # graph_data（与L1结构一致）
            "graph_data": {
                "entities": extracted_data.get("entities", []),
                "relationships": extracted_data.get("relationships", [])
            }
        }
    
    def _create_empty_unit(self, unit_id: str, layer: str) -> Dict:
        """创建空单元（失败时使用）"""
        return {
            "unit_id": unit_id,
            "layer": layer,
            "metadata": {"extracted_at": datetime.now().isoformat(), "error": True},
            "tree_data": {"summary": {}, "events": [], "conflicts": [], "open_loops": [], "concepts": [], "state_changes": []},
            "graph_data": {"entities": [], "relationships": []}
        }
    
    def _split_into_batches(self, units: List[Dict]) -> List[List[Dict]]:
        """分批（10:1）"""
        batches = []
        for i in range(0, len(units), self.batch_size):
            batches.append(units[i:i+self.batch_size])
        return batches
    
    def _calculate_layers(self, l1_count: int) -> int:
        """计算需要的层级数"""
        if l1_count <= 1:
            return 1
        return 1 + math.ceil(math.log(l1_count, self.batch_size))
    
    def _get_chapter_range(self, source_units: List[Dict]) -> tuple:
        """
        获取源单元覆盖的章节范围（增强版）
        
        优先级：
        1. metadata.first_chapter / last_chapter
        2. 从 unit_id 解析（如 L2_001-010）
        3. metadata.chapter_num（L1 单元）
        4. 返回 (0, 0)
        
        Returns:
            (first_chapter, last_chapter)
        """
        if not source_units:
            return (0, 0)
        
        # 尝试从第一个单元获取起始章节
        first_meta = source_units[0].get("metadata", {})
        first_chapter = first_meta.get("first_chapter", 0)
        
        # 如果没有，尝试从 unit_id 解析
        if first_chapter == 0:
            first_unit_id = source_units[0].get("unit_id", "")
            first_chapter = self._parse_chapter_from_unit_id(first_unit_id, position="first")
        
        # 如果还是没有，尝试 chapter_num（L1 单元）
        if first_chapter == 0:
            first_chapter = first_meta.get("chapter_num", 0)
        
        # 尝试从最后一个单元获取结束章节
        last_meta = source_units[-1].get("metadata", {})
        last_chapter = last_meta.get("last_chapter", 0)
        
        # 如果没有，尝试从 unit_id 解析
        if last_chapter == 0:
            last_unit_id = source_units[-1].get("unit_id", "")
            last_chapter = self._parse_chapter_from_unit_id(last_unit_id, position="last")
        
        # 如果还是没有，尝试 chapter_num（L1 单元）
        if last_chapter == 0:
            last_chapter = last_meta.get("chapter_num", 0)
        
        return (first_chapter, last_chapter)
    
    def _parse_chapter_from_unit_id(self, unit_id: str, position: str = "first") -> int:
        """
        从 unit_id 解析章节号
        
        Args:
            unit_id: 单元 ID（如 "L2_001-010" 或 "chapter_0001"）
            position: "first" 或 "last"
        
        Returns:
            章节号，解析失败返回 0
        """
        import re
        
        # 尝试匹配 Ln 格式：L2_001-010
        match = re.match(r'L\d+_(\d+)-(\d+)', unit_id)
        if match:
            if position == "first":
                return int(match.group(1))
            else:
                return int(match.group(2))
        
        # 尝试匹配 L1 格式：chapter_0001
        match = re.match(r'chapter_0*(\d+)', unit_id)
        if match:
            return int(match.group(1))
        
        return 0
    
    def _format_chapter_num(self, num: int) -> str:
        """格式化章节编号（自动判断位数）"""
        if self.total_chapters >= 1000:
            return f"{num:04d}"
        else:
            return f"{num:03d}"
    
    def _generate_unit_id(
        self, 
        layer: str, 
        first_chapter: int, 
        last_chapter: int
    ) -> str:
        """
        生成单元 ID（新命名规则）
        
        Args:
            layer: 层级（如 "L2"）
            first_chapter: 起始章节号
            last_chapter: 结束章节号
        
        Returns:
            单元 ID（如 "L2_001-010"）
        """
        first_str = self._format_chapter_num(first_chapter)
        last_str = self._format_chapter_num(last_chapter)
        return f"{layer}_{first_str}-{last_str}"
    
    def _parse_json_response(self, response: str) -> Dict:
        """解析LLM JSON响应"""
        try:
            # 提取JSON块
            if "```json" in response:
                start = response.find("```json") + 7
                end = response.find("```", start)
                response = response[start:end].strip()
            elif "```" in response:
                start = response.find("```") + 3
                end = response.find("```", start)
                response = response[start:end].strip()
            
            return json.loads(response)
        except json.JSONDecodeError as e:
            logger.error(f"JSON解析失败: {e}")
            return {}
    
    def _save_intermediate_md(
        self,
        md_content: str,
        source_layer: str,
        target_layer: str,
        unit_id: str
    ) -> None:
        """
        保存 Ln 聚合中间过程的 MD 数据到作品目录
        
        Args:
            md_content: 压缩后的 MD 文本
            source_layer: 源层级（如 "L1"）
            target_layer: 目标层级（如 "L2"）
            unit_id: 目标单元 ID
        """
        try:
            from app.services.summary.storage_config import StorageConfig
            
            # 获取中间过程 MD 存储目录
            intermediate_dir = StorageConfig.get_ln_intermediate_dir(self.project_path)
            
            # 创建层级子目录（如 L1_to_L2）
            layer_dir = intermediate_dir / f"{source_layer}_to_{target_layer}"
            layer_dir.mkdir(parents=True, exist_ok=True)
            
            # 保存 MD 文件
            md_file = layer_dir / f"{unit_id}.md"
            md_file.write_text(md_content, encoding="utf-8")
            
            logger.debug(f"📝 已保存中间过程 MD: {md_file}")
            
        except Exception as e:
            # 保存失败不影响主流程
            logger.warning(f"⚠️ 保存中间 MD 失败（不影响主流程）: {e}")

