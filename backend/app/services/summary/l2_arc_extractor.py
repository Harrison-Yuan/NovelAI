"""
L2剧情弧提取器
从10个L1原子单元中，通过LLM整体分析提取剧情弧
"""

import json
from typing import Dict, List
from datetime import datetime
from pathlib import Path

from app.core.logging_config import get_logger
from app.services.deepseek_service import DeepSeekService
from app.db.session import SessionLocal
from app.services.summary.l2_arc_store import L2ArcStore
from app.services.summary.l2_markdown_converter import L2MarkdownConverter  # 🔥 新增

logger = get_logger(__name__)


class L2ArcExtractor:
    """L2剧情弧提取器"""
    
    def __init__(self, work_id: str, project_path: Path = None):
        self.work_id = work_id
        self.project_path = project_path  # 🔥 新增：直接传递项目路径
        self.llm_service = None
    
    
    async def initialize(self):
        """初始化LLM服务"""
        db = SessionLocal()
        self.llm_service = DeepSeekService(db)
        logger.info("✅ L2提取器初始化完成")
    
    async def extract_arc(
        self,
        start_chapter: int,
        end_chapter: int,
        arc_id: str = None
    ) -> Dict:
        """
        提取L2剧情弧（从初始L2数据）
        
        Args:
            start_chapter: 起始章节号
            end_chapter: 结束章节号
            arc_id: 剧情弧ID（可选）
            
        Returns:
            L2剧情弧数据
        """
        try:
            arc_id = arc_id or f"arc_{start_chapter:03d}_{end_chapter:03d}"
            logger.info(f"📖 开始提取L2剧情弧: {arc_id} (章节{start_chapter}-{end_chapter})")
            
            # 🔥 从 Markdown 文件读取数据（而非 JSON）
            if not self.project_path:
                raise ValueError("project_path 未设置，无法加载 Markdown 数据")
            
            try:
                markdown_text = L2MarkdownConverter.load_markdown(
                    arc_id=arc_id,
                    project_path=self.project_path
                )
                logger.info(f"📚 已加载 Markdown 数据: {arc_id}.md ({len(markdown_text)} 字符)")
            except FileNotFoundError:
                logger.error(f"❌ Markdown 文件不存在: {arc_id}.md")
                raise ValueError(f"未找到剧情弧 {arc_id} 的 Markdown 数据")
            
            # 2. 构建L2提取prompt（使用 Markdown 数据）
            prompt = self._build_l2_prompt_from_markdown(markdown_text, arc_id)
            
            # 3. 调用LLM整体分析
            response = await self.llm_service.call_deepseek_async(
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3
            )
            
            # 4. 解析结果
            l2_data = self._parse_json_response(response)
            
            # 5. 构建最终L2剧情弧
            # 5. 构建最终L2剧情弧（使用 tree_data 和 graph_data 分层）
            l2_arc = {
                "arc_id": arc_id,
                "type": "arc",
                "layer": "L2",
                "scope": {
                    "start_chapter": start_chapter,
                    "end_chapter": end_chapter,
                    "chapter_count": end_chapter - start_chapter + 1
                },
                
                # ========== Tree 数据（结构化数据）==========
                "tree_data": {
                    "entities": l2_data.get("entities", []),
                    "events": l2_data.get("events", []),
                    "relationships": l2_data.get("relationships", []),
                    "conflicts": l2_data.get("conflicts", []),
                    "state_changes": l2_data.get("state_changes", []),
                    "open_loops": l2_data.get("open_loops", []),
                    "concepts": [],  # 🔥 过滤：规则设定在 L1 已完整，L2 不重复提取
                    "hierarchies": l2_data.get("hierarchies", [])  # 🔥 新增：层级树
                },
                
                # ========== Graph 数据（图数据库）==========
                "graph_data": {
                    "nodes": [],  # 🔥 暂不生成（未来可选）
                    "edges": []   # 🔥 暂不生成（未来可选）
                },
                
                # ========== 摘要 ==========
                "summary": l2_data.get("summary", {
                    "brief": "",
                    "detailed": "",
                    "themes": [],
                    "key_turning_points": []
                }),
                
                "extracted_at": datetime.now().isoformat(),
                "is_final": True
            }
            
            # 6. 保存最终L2数据
            from app.services.summary.l2_arc_store import L2ArcStore
            l2_store = L2ArcStore(self.project_path)
            l2_store.save_l2(l2_arc)
            
            logger.info(f"✅ L2剧情弧提取完成: {arc_id}")
            
            return l2_arc
            
        except Exception as e:
            logger.error(f"❌ L2提取失败: {e}", exc_info=True)
            raise
    
    def _build_l2_prompt_from_raw_data(
        self,
        raw_data: Dict,
        stats: Dict,
        arc_id: str
    ) -> str:
        """
        从原始数据构建L2提取prompt
        
        输入：所有合并的原始L1数据
        输出：剧情弧分析prompt
        """
        events = raw_data.get("events", [])
        persons = raw_data.get("persons", [])
        relationships = raw_data.get("relationships", [])
        state_changes = raw_data.get("state_changes", [])
        open_loops = raw_data.get("open_loops", [])
        summaries = raw_data.get("summaries", [])
        
        # 构建prompt
        prompt = f"""你是小说分析专家。请分析以下剧情弧的原始数据，提取核心信息。

## 剧情弧信息

- 剧情弧ID: {arc_id}
- 章节数: {len(summaries)}
- 总事件数: {len(events)}
- 总人物数: {stats.get('total_persons', 0)}
- 唯一人物数: {stats.get('unique_persons', 0)}
- 总关系数: {len(relationships)}

## 原始数据

### 1. 所有事件（按章节顺序）

"""
        
        # 添加所有事件
        for i, event in enumerate(events[:50]):  # 最多显示前50个
            prompt += f"""
事件 {i+1}:
- 章节: 第{event.get('chapter_order')}章
- 摘要: {event.get('summary')}
- 类型: {event.get('type')}
- 重要性: {event.get('importance')}
- 参与者: {', '.join(event.get('participants', []))}
- 因果: caused_by={event.get('caused_by')}
"""
        
        if len(events) > 50:
            prompt += f"\n... 还有 {len(events) - 50} 个事件\n"
        
        prompt += """

### 2. 所有人物

"""
        
        # 添加所有人物（去重显示）
        unique_persons = {}
        for person in persons:
            name = person.get('name')
            if name not in unique_persons or person.get('importance', 0) > unique_persons[name].get('importance', 0):
                unique_persons[name] = person
        
        for i, (name, person) in enumerate(list(unique_persons.items())[:30]):  # 最多显示前30个
            prompt += f"""
人物 {i+1}:
- 名字: {name}
- 类型: {person.get('type')}
- 角色: {person.get('role')}
- 重要性: {person.get('importance')}
- 首次出现: 第{person.get('chapter_order')}章
"""
        
        if len(unique_persons) > 30:
            prompt += f"\n... 还有 {len(unique_persons) - 30} 个人物\n"
        
        prompt += """

### 3. 所有关系

"""
        
        # 添加关系（最多显示前30个）
        for i, rel in enumerate(relationships[:30]):
            prompt += f"""
关系 {i+1}:
- 源: {rel.get('source')}
- 目标: {rel.get('target')}
- 类型: {rel.get('relation_type')}
- 情感: {rel.get('sentiment')}
- 章节: 第{rel.get('chapter_order')}章
"""
        
        if len(relationships) > 30:
            prompt += f"\n... 还有 {len(relationships) - 30} 个关系\n"
        
        prompt += """

### 4. 章节摘要

"""
        
        for summary in summaries:
            prompt += f"""
第{summary.get('chapter_order')}章: {summary.get('chapter_title')}
- 核心冲突: {summary.get('core_conflict')}
- 剧情流程: {summary.get('plot_flow')}
- 关键词: {', '.join(summary.get('keywords', []))}
"""
        
        prompt += """

## 提取要求

请整体分析这些原始数据，提取剧情弧的核心信息：

### 1. 核心事件筛选 (core_events)

从所有事件中筛选出推动剧情发展的核心事件（5-10个）：
- 优先选择重要性高的事件（importance >= 8）
- 保持事件的因果链完整
- 每个事件包含：summary, type, importance, participants, caused_by, chapter_order

### 2. 核心人物合并 (core_persons)

合并并筛选出核心人物（5-10个）：
- 去重同名人物，保留重要性最高的版本
- 按重要性排序
- 每个人物包含：name, type, role, importance, first_chapter

### 3. 核心关系提取 (core_relationships)

提取核心人物之间的关系（10-20个）：
- 只保留核心人物之间的关系
- 去重相同的关系
- 每个关系包含：source, target, relation_type, sentiment, chapter_order

### 4. 因果链构建 (causality_chain)

根据事件的 caused_by 字段构建因果链（5-10个）：
- 每个因果关系包含：from_event, to_event, causality_type

### 5. 剧情弧摘要

- **arc_conflict**: 剧情弧的核心冲突（50字内）
- **plot_flow**: 剧情流程（200字内，强调因果逻辑）
- **key_turning_points**: 关键转折点（3-5个）
- **character_development**: 人物发展（主要角色的变化，3-5个）
- **themes**: 主题（3-5个）
- **state_updates**: 状态变更摘要（3-5个）
- **keywords**: 关键词（5-10个）

## 输出格式

严格JSON格式：

```json
{
  "core_events": [
    {
      "summary": "...",
      "type": "Climax/Setup/Daily",
      "importance": 8,
      "participants": ["..."],
      "caused_by": "evt_xxx",
      "chapter_order": 1
    }
  ],
  "core_persons": [
    {
      "name": "...",
      "type": "Person",
      "role": "主角/配角/反派",
      "importance": 10,
      "first_chapter": 1
    }
  ],
  "core_relationships": [
    {
      "source": "...",
      "target": "...",
      "relation_type": "TALKS_TO/FIGHTS/...",
      "sentiment": 0.8,
      "chapter_order": 1
    }
  ],
  "causality_chain": [
    {
      "from_event": "...",
      "to_event": "...",
      "causality_type": "导致/触发/影响"
    }
  ],
  "arc_conflict": "...",
  "plot_flow": "...",
  "key_turning_points": ["...", "..."],
  "character_development": [
    {
      "character": "...",
      "development": "..."
    }
  ],
  "themes": ["...", "..."],
  "state_updates": ["...", "..."],
  "keywords": ["...", "..."]
}
```

请输出JSON：
"""
        return prompt

    
    def _parse_json_response(self, response: str) -> Dict:
        """解析JSON响应"""
        try:
            return json.loads(response)
        except json.JSONDecodeError:
            # 尝试提取JSON代码块
            import re
            json_match = re.search(r'```json\s*(\{.*?\})\s*```', response, re.DOTALL)
            if json_match:
                return json.loads(json_match.group(1))
            
            # 尝试提取第一个JSON对象
            json_match = re.search(r'\{.*\}', response, re.DOTALL)
            if json_match:
                return json.loads(json_match.group(0))
            
            raise ValueError("无法解析JSON响应")
    
    def _build_l2_prompt_from_markdown(
        self,
        markdown_text: str,
        arc_id: str
    ) -> str:
        """
        从 Markdown 数据构建 L2 提取 prompt
        
        Args:
            markdown_text: Markdown 格式的剧情弧数据
            arc_id: 剧情弧 ID
            
        Returns:
            L2 提取 prompt
        """
        prompt = f"""你是小说分析助手。请对以下剧情弧数据（10 章内容）进行整合和精炼。

    {markdown_text}

    **任务目标**：
    将 10 章的详细数据整合为精炼的剧情弧数据。这不是筛选，而是整合和精炼：
    - 合并重复内容（去重）
    - 提炼语言表达（更简洁）
    - 补充因果关系（更完整）
    - 从整体视角重新评估（重要性）

    请按以下策略整合数据（JSON 格式）：

    ---

    ## 1. 事件整合（events）

    **策略**：
    - 按时间线排序所有事件
    - 合并重复或相似事件（例如：多章的"修炼" → "持续修炼"）
    - 构建完整的因果链（每个事件标注前因后果）
    - 用简洁语言重新表达
    - 从剧情弧整体视角重新评估重要性

    **数量控制**：15-30 个事件（L1 有 50-100 个，压缩 60-70%）

    **输出格式**：
    ```json
    "events": [
      {{
    "id": "arc_001_evt_001",
    "summary": "事件概括（简洁，10字内）",
    "type": "Climax/Plot/Setup",
    "importance": 8,
    "participants": ["人物1", "人物2"],
    "chapter_range": [1, 2],
    "caused_by": ["前置事件ID"],
    "leads_to": ["后续事件ID"]
      }}
    ]
    ```

    ---

    ## 2. 实体整合（entities）

    **策略**：
    - 按 name 去重合并
    - 取最高重要性（或平均值）
    - 统计出现次数和章节
    - 从剧情弧整体视角重新定位角色
    - 补充实体的背景和特征描述

    **数量控制**：10-20 个实体（L1 有 50-100 个，压缩 70-80%）

    **输出格式**：
    ```json
    "entities": [
      {{
    "name": "人物名",
    "type": "Person/Organization/Location/Item",
    "role": "角色定位（从剧情弧整体视角）",
    "importance": 9,
    "appearance_chapters": [1, 2, 3],
    "appearance_count": 3,
    "description": "背景和特征描述（简洁）"
      }}
    ]
    ```

    ---

    ## 3. 关系整合（relationships）

    **策略**：
    - 按 source + target + type 去重
    - 取最高强度（关系最强时）
    - 记录关系的演化过程
    - 补充关系的背景和发展

    **数量控制**：8-15 个关系（L1 有 30-50 个，压缩 60-70%）

    **输出格式**：
    ```json
    "relationships": [
      {{
    "source": "人物1",
    "target": "人物2",
    "type": "关系类型",
    "strength": 0.9,
    "description": "关系背景和发展",
    "evolution": [
      {{"chapter": 1, "strength": 0.5, "status": "初识"}},
      {{"chapter": 5, "strength": 0.9, "status": "深化"}}
    ]
      }}
    ]
    ```

    ---

    ## 4. 冲突整合（conflicts）

    **策略**：
    - 分类：主要冲突（贯穿剧情弧）vs 次要冲突
    - 合并相似冲突
    - 记录冲突的发展和解决过程
    - 提炼核心矛盾

    **数量控制**：3-5 个冲突（L1 有 10-20 个，压缩 70-80%）

    **输出格式**：
    ```json
    "conflicts": [
      {{
    "description": "冲突描述",
    "type": "内部冲突/外部冲突/人物冲突/环境冲突",
    "participants": ["人物1"],
    "status": "进行中/已解决/部分解决",
    "resolution": "解决方案（如果已解决）",
    "chapter_range": [2, 3, 4],
    "evolution": [
      {{"chapter": 2, "status": "出现", "description": "冲突开始"}},
      {{"chapter": 4, "status": "缓解", "description": "部分解决"}}
    ]
      }}
    ]
    ```

    ---

    ## 5. 概念/规则设定整合（concepts）

    **策略**：
    - 按 name 去重
    - 补充详细说明
    - 体系化（组织成相关概念群）
    - 统计出现频率

    **数量控制**：5-10 个概念（L1 有 10-30 个，压缩 60-70%）

    **输出格式**：
    ```json
    "concepts": [
      {{
    "name": "概念名",
    "category": "能力体系/等级体系/世界观/规则设定",
    "importance": 9,
    "description": "详细说明（简洁）",
    "appearance_chapters": [1, 3, 5],
    "related_concepts": ["相关概念1", "相关概念2"]
      }}
    ]
    ```

    ---

    ## 5.5 层级树整合（hierarchies）🔥新增

    **策略**：
    - 从concepts中识别具有层级关系的设定
    - 构建树形结构（父节点→子节点）
    - 分为两类：等级体系、组织架构

    **识别规则**：
    - 等级体系：如"武者→战士→战将→战神"
    - 组织架构：如"极限武馆→馆主→长老→弟子"

    **输出格式**：
    ```json
    "hierarchies": [
      {{
        "tree_type": "等级体系",
        "name": "武者等级",
        "description": "武者境界划分体系",
        "root": {{
          "name": "武者",
          "description": "通过修炼获得超凡力量的人类",
          "children": [
            {{"name": "战士", "description": "武者初级", "children": []}},
            {{"name": "战将", "description": "武者中级", "children": []}},
            {{"name": "战神", "description": "武者顶级", "children": []}}
          ]
        }}
      }},
      {{
        "tree_type": "组织架构",
        "name": "极限武馆",
        "description": "全球两大武馆之一",
        "root": {{
          "name": "极限武馆",
          "description": "全球顶级武者培训机构",
          "children": [
            {{"name": "馆主", "description": "武馆最高领导", "children": []}},
            {{"name": "长老", "description": "武馆核心成员", "children": []}},
            {{"name": "弟子", "description": "武馆学员", "children": []}}
          ]
        }}
      }}
    ]
    ```

    **注意**：
    - 只提取有明确层级关系的设定
    - 如果无法确定层级，不要强行构建
    - 优先提取书中明确描述的层级体系

    ---

    ## 6. 状态变化整合（state_changes）

    **策略**：
    - 合并相似的状态变化
    - 保留关键的状态转换
    - 记录变化的原因

    **数量控制**：5-10 个状态变化

    **输出格式**：
    ```json
    "state_changes": [
      {{
    "entity": "实体名",
    "attribute": "属性",
    "old_value": "旧值",
    "new_value": "新值",
    "chapter": 3,
    "reason": "变化原因"
      }}
    ]
    ```

    ---

    ## 7. 伏笔整合（open_loops）

    **策略**：
    - 合并相关伏笔
    - 记录伏笔的状态（未解决/已解决）

    **数量控制**：3-5 个伏笔

    **输出格式**：
    ```json
    "open_loops": [
      {{
    "description": "伏笔描述",
    "status": "未解决/已解决/部分解决",
    "introduced_chapter": 2,
    "resolved_chapter": 8,
    "resolution": "解决方式（如果已解决）"
      }}
    ]
    ```

    ---

    ## 8. 摘要（summary）

    **输出格式**：
    ```json
    "summary": {{
      "brief": "简短摘要（50字）",
      "detailed": "详细摘要（200字）",
      "themes": ["主题1", "主题2"],
      "key_turning_points": [
    {{"point": "转折点", "chapter": 3, "impact": "影响"}}
      ]
    }}
    ```

    ---

    **完整输出格式**：

    ```json
    {{
      "events": [...],
      "entities": [...],
      "relationships": [...],
      "conflicts": [...],
      "concepts": [...],
      "hierarchies": [...],
      "state_changes": [...],
      "open_loops": [...],
      "summary": {{...}}
    }}
    ```

    **重要提示**：
    - 保留所有关键信息，不要丢失
    - 合并重复内容，不要筛选
    - 语言精炼，但信息完整
    - 从剧情弧整体视角进行整合
    - 严格按照 JSON 格式输出，不要添加任何注释或额外内容

    请开始整合。
    """
        return prompt


