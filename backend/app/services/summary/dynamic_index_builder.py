"""
动态分层索引构建器 V2

基于While循环架构，支持自适应层数规划
优化DeepSeek 128K上下文限制
"""

import asyncio
import math
import json
from typing import List, Dict, Optional
from datetime import datetime
from pathlib import Path

from app.services.summary.unified_index_extractor import UnifiedIndexExtractor
from app.services.deepseek_service import DeepSeekService
import logging

logger = logging.getLogger(__name__)


def calculate_grouping_factor_v2(
    current_nodes: int,
    layer: int,
    max_context: int = 128000
) -> int:
    """
    基于128K上下文的动态分组因子计算
    
    Args:
        current_nodes: 当前节点数
        layer: 当前层级（0=L1, 1=L2, ...）
        max_context: 最大上下文（128K tokens）
    
    Returns:
        分组因子
    """
    # 不同层级的平均节点大小（tokens）
    avg_sizes = {
        0: 2000,   # L1: 章节摘要 ~2K tokens
        1: 5000,   # L2: 剧情弧 ~5K tokens
        2: 10000,  # L3: 篇章 ~10K tokens
        3: 15000   # L4+: 更高层级 ~15K tokens
    }
    
    avg_size = avg_sizes.get(layer, 15000)
    
    # 理论最大分组（留20%余量用于prompt和输出）
    max_group = int((max_context * 0.8) / avg_size)
    
    # 如果剩余节点少于最大分组，可以一次性聚合
    if current_nodes <= max_group:
        return current_nodes
    
    # 计算理想分组（目标3-4层总深度）
    remaining_layers = max(2, 4 - layer)
    ideal_group = int(current_nodes ** (1 / remaining_layers))
    
    # 取理想值和最大值的较小者
    grouping = min(ideal_group, max_group)
    
    # 边界处理
    if grouping < 10:
        grouping = min(10, current_nodes)
    if grouping > 60:
        grouping = 60
    
    return grouping


class DynamicIndexBuilderV2:
    """动态分层索引构建器 - 128K优化版"""
    
    def __init__(self, work_id: str, chapters: List[Dict]):
        """
        初始化构建器
        
        Args:
            work_id: 作品ID
            chapters: 章节列表（需包含id, order, title, content）
        """
        self.work_id = work_id
        self.chapters = sorted(chapters, key=lambda x: x['order'])
        self.total_chapters = len(chapters)
        
        # DeepSeek 128K配置
        self.max_context = 128000
        self.max_concurrency = 20
        
        # 状态存储
        self.nodes = {}  # {layer: {node_id: node_data}}
        self.current_layer = 0
        
        # 服务
        self.l1_extractor = UnifiedIndexExtractor(work_id)
        # 使用extractor的LLM服务
        self.llm_service = None  # 将在initialize后使用extractor的服务
    
    async def build(self) -> Dict:
        """
        主构建流程 - While循环直到收敛为ROOT
        
        Returns:
            ROOT节点数据
        """
        logger.info(f"🚀 开始构建动态索引: {self.total_chapters}章 (128K上下文)")
        start_time = datetime.now()
        
        # Step 1: 初始化L1节点（并发提取）
        logger.info("Step 1: 初始化L1节点...")
        current_nodes = await self._initialize_l1_nodes()
        self.nodes[0] = current_nodes
        self.current_layer = 0
        
        # 初始化LLM服务（使用extractor的服务）
        self.llm_service = self.l1_extractor.llm_service
        
        logger.info(f"✅ Layer 0 (L1): {len(current_nodes)}个节点")
        
        # Step 2: While循环向上聚合
        iteration = 0
        max_iterations = 10  # 安全上限
        
        while len(current_nodes) > 1:
            iteration += 1
            if iteration > max_iterations:
                logger.error(f"❌ 超过最大迭代次数({max_iterations})，可能存在问题")
                break
            
            # 规划下一层（在增加layer之前）
            plan = self._plan_next_layer_v2(current_nodes)
            
            # 增加层级
            self.current_layer += 1
            
            logger.info(
                f"Layer {self.current_layer} 规划: "
                f"{plan['next_layer_size']}个节点, "
                f"分组={plan['grouping_factor']}, "
                f"策略={plan['prompt_strategy']}"
            )
            
            # 构建下一层
            next_nodes = await self._build_layer(current_nodes, plan)
            
            # 保存并更新
            self.nodes[self.current_layer] = next_nodes
            current_nodes = next_nodes
            
            logger.info(f"✅ Layer {self.current_layer}: 完成，{len(next_nodes)}个节点")
        
        # Step 3: 构建ROOT节点
        logger.info("Step 3: 构建ROOT节点...")
        root = await self._build_root(current_nodes)
        
        elapsed = (datetime.now() - start_time).total_seconds()
        logger.info(
            f"🎉 构建完成: {root['total_layers']}层, "
            f"{root['total_chapters']}章, "
            f"耗时{elapsed:.1f}秒"
        )
        
        return root
    
    async def _initialize_l1_nodes(self) -> Dict:
        """
        初始化L1节点（并发提取所有章节）
        
        Returns:
            L1节点字典 {node_id: node_data}
        """
        # 初始化提取器
        await self.l1_extractor.initialize()
        
        # 创建提取任务
        tasks = []
        for chapter in self.chapters:
            tasks.append(
                self.l1_extractor.extract_chapter_l1(
                    chapter_id=chapter['id'],
                    chapter_order=chapter['order'],
                    chapter_title=chapter['title'],
                    chapter_text=chapter['content']
                )
            )
        
        # 并发提取（带限流）
        semaphore = asyncio.Semaphore(self.max_concurrency)
        
        async def bounded_extract(task):
            async with semaphore:
                return await task
        
        logger.info(f"并发提取{len(tasks)}个章节（并发数={self.max_concurrency}）...")
        results = await asyncio.gather(*[bounded_extract(t) for t in tasks])
        
        # 构建节点字典
        nodes = {}
        for i, l1_data in enumerate(results):
            if l1_data:
                node_id = f"L0_N{i:04d}"
                nodes[node_id] = {
                    "node_id": node_id,
                    "layer": 0,
                    "type": "chapter",
                    "chapter_id": l1_data["chapter_id"],
                    "chapter_order": l1_data["chapter_order"],
                    "data": l1_data
                }
        
        return nodes
    
    def _plan_next_layer_v2(self, current_nodes: Dict) -> Dict:
        """
        动态规划下一层（基于128K上下文）
        
        Args:
            current_nodes: 当前层节点
            
        Returns:
            规划方案
        """
        node_count = len(current_nodes)
        
        # 计算分组因子
        grouping = calculate_grouping_factor_v2(
            current_nodes=node_count,
            layer=self.current_layer,
            max_context=self.max_context
        )
        
        # 分组
        node_ids = sorted(current_nodes.keys())
        groups = [
            node_ids[i:i+grouping] 
            for i in range(0, len(node_ids), grouping)
        ]
        
        # 选择Prompt策略
        next_layer_size = len(groups)
        if self.current_layer == 0:
            # L1 → L2: 剧情弧聚合
            strategy = "arc_aggregation"
        elif next_layer_size == 1:
            # 下一层只有1个节点 → ROOT
            strategy = "root_synthesis"
        else:
            # 中间层 → 篇章综合
            strategy = "section_synthesis"
        
        return {
            "grouping_factor": grouping,
            "groups": groups,
            "prompt_strategy": strategy,
            "next_layer_size": next_layer_size
        }
    
    async def _build_layer(
        self, 
        current_nodes: Dict, 
        plan: Dict
    ) -> Dict:
        """
        并行构建下一层
        
        Args:
            current_nodes: 当前层节点
            plan: 规划方案
            
        Returns:
            下一层节点字典
        """
        groups = plan["groups"]
        strategy = plan["prompt_strategy"]
        
        # 创建聚合任务
        tasks = []
        for i, group_node_ids in enumerate(groups):
            node_id = f"L{self.current_layer}_N{i:04d}"
            group_nodes = [current_nodes[nid] for nid in group_node_ids]
            
            tasks.append(
                self._aggregate_nodes(
                    node_id=node_id,
                    nodes=group_nodes,
                    strategy=strategy,
                    layer=self.current_layer
                )
            )
        
        # 并发执行（限流）
        semaphore = asyncio.Semaphore(self.max_concurrency)
        
        async def bounded_task(task):
            async with semaphore:
                return await task
        
        results = await asyncio.gather(*[bounded_task(t) for t in tasks])
        
        # 构建下一层节点字典
        next_nodes = {}
        for result in results:
            if result:
                next_nodes[result["node_id"]] = result
        
        return next_nodes
    
    async def _aggregate_nodes(
        self,
        node_id: str,
        nodes: List[Dict],
        strategy: str,
        layer: int
    ) -> Optional[Dict]:
        """
        聚合节点（调用LLM）
        
        Args:
            node_id: 新节点ID
            nodes: 要聚合的节点列表
            strategy: Prompt策略
            layer: 目标层级
            
        Returns:
            聚合后的节点数据
        """
        try:
            # 构建prompt（待实现）
            from app.services.summary.dynamic_prompts import build_prompt
            
            prompt = build_prompt(strategy, nodes, self.total_chapters)
            
            # 调用LLM
            response = await self.llm_service.call_deepseek_async(
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3
            )
            
            # 解析结果
            aggregated_data = json.loads(response)
            
            return {
                "node_id": node_id,
                "layer": layer,
                "type": self._get_node_type(layer),
                "children": [n['node_id'] for n in nodes],
                "data": aggregated_data
            }
            
        except Exception as e:
            logger.error(f"聚合节点失败 {node_id}: {e}")
            return None
    
    def _get_node_type(self, layer: int) -> str:
        """获取节点类型名称"""
        types = ["chapter", "arc", "section", "part", "volume", "root"]
        return types[min(layer, len(types)-1)]
    
    async def _build_root(self, final_nodes: Dict) -> Dict:
        """
        构建ROOT节点（最终输出）
        
        Args:
            final_nodes: 最后一层的节点
            
        Returns:
            ROOT节点数据
        """
        nodes_list = list(final_nodes.values())
        
        if len(nodes_list) == 1 and nodes_list[0].get('type') == 'root':
            # 已经是ROOT节点
            root_data = nodes_list[0]['data']
        else:
            # 需要最后一次聚合
            from app.services.summary.dynamic_prompts import build_root_synthesis_prompt
            
            prompt = build_root_synthesis_prompt(nodes_list, self.total_chapters)
            
            response = await self.llm_service.call_deepseek_async(
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3
            )
            
            root_data = json.loads(response)
        
        # 后处理：如果LLM没有识别人物名，从L1数据中提取
        if root_data.get('characters', {}).get('protagonist', {}).get('name') in ['未识别', None, '']:
            # 只从L1层收集人物名（L1有最完整的人物信息）
            all_persons = set()
            person_freq = {}
            
            if 0 in self.nodes:  # Layer 0 = L1
                for node in self.nodes[0].values():
                    # 从events的participants中收集
                    events = node.get('data', {}).get('events', [])
                    for event in events:
                        participants = event.get('participants', [])
                        for person in participants:
                            # 过滤掉描述性名称
                            if person and len(person) < 10 and '囚犯' not in person and '怪兽' not in person:
                                all_persons.add(person)
                                person_freq[person] = person_freq.get(person, 0) + 1
            
            # 按出现频率排序
            sorted_persons = sorted(person_freq.items(), key=lambda x: x[1], reverse=True)
            
            if sorted_persons:
                # 自动填充主角（出现频率最高的）
                protagonist_name = sorted_persons[0][0]
                if 'characters' not in root_data:
                    root_data['characters'] = {}
                if 'protagonist' not in root_data['characters']:
                    root_data['characters']['protagonist'] = {}
                
                root_data['characters']['protagonist']['name'] = protagonist_name
                
                # 填充主要角色
                main_chars = []
                for person, freq in sorted_persons[1:11]:  # 取前10个（除了主角）
                    main_chars.append({
                        'name': person,
                        'role': '重要角色',
                        'importance': min(95, 70 + freq * 5),
                        'relationship_to_protagonist': '待分析',
                        'arc': '待分析'
                    })
                
                root_data['characters']['main_characters'] = main_chars
                
                logger.info(f"✅ 自动填充人物名: 主角={protagonist_name}, 主要角色={len(main_chars)}个")
        
        # 构建完整ROOT结构
        root = {
            "node_id": "ROOT",
            "is_root": True,
            "work_id": self.work_id,
            "total_layers": self.current_layer + 1,
            "total_chapters": self.total_chapters,
            
            # 核心分析数据
            "themes": root_data.get("themes", {}),
            "outline": root_data.get("outline", {}),
            "characters": root_data.get("characters", {}),
            "plot_analysis": root_data.get("plot_analysis", {}),
            
            # 统计数据
            "statistics": self._calculate_statistics(),
            
            # 元数据
            "created_at": datetime.now().isoformat(),
            "builder_version": "2.0_128K"
        }
        
        return root
    
    def _calculate_statistics(self) -> Dict:
        """计算全局统计数据"""
        total_events = 0
        all_characters = set()
        
        # 从L1收集统计
        if 0 in self.nodes:
            for node in self.nodes[0].values():
                l1_data = node['data']
                total_events += len(l1_data.get('events', []))
                
                for event in l1_data.get('events', []):
                    all_characters.update(event.get('participants', []))
        
        return {
            "total_events": total_events,
            "total_characters": len(all_characters),
            "average_chapter_length": 3500,  # 估算
            "estimated_word_count": self.total_chapters * 3500
        }
