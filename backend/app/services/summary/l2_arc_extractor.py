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
from app.services.summary.index_store import IndexStore
from app.services.summary.l2_arc_store import L2ArcStore
from app.services.summary.l2_markdown_converter import L2MarkdownConverter  # 🔥 新增

logger = get_logger(__name__)


class L2ArcExtractor:
    """L2剧情弧提取器"""
    
    def __init__(self, work_id: str, project_path: Path = None):
        self.work_id = work_id
        self.project_path = project_path  # 🔥 新增：直接传递项目路径
        self.index_store = IndexStore(work_id)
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
            l2_arc = {
                "arc_id": arc_id,
                "chapter_range": initial_l2.get("chapter_range"),
                "chapter_count": initial_l2.get("chapter_count"),
                
                # LLM 提取的核心数据
                "core_events": l2_data.get("core_events", []),
                "core_persons": l2_data.get("core_persons", []),
                "core_relationships": l2_data.get("core_relationships", []),
                "causality_chain": l2_data.get("causality_chain", []),
                
                # 剧情弧摘要
                "arc_summary": {
                    "arc_conflict": l2_data.get("arc_conflict", ""),
                    "plot_flow": l2_data.get("plot_flow", ""),
                    "key_turning_points": l2_data.get("key_turning_points", []),
                    "character_development": l2_data.get("character_development", []),
                    "themes": l2_data.get("themes", []),
                    "state_updates": l2_data.get("state_updates", []),
                    "keywords": l2_data.get("keywords", [])
                },
                
                "extracted_at": datetime.now().isoformat(),
                "is_final": True  # 标记为最终数据
            }
            
            # 6. 保存最终L2数据（覆盖初始数据）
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
        prompt = f"""你是小说分析助手。请从以下剧情弧数据中提取核心信息。

{markdown_text}

请提取以下内容（JSON 格式）：

1. **核心事件**（5-10 个最重要的）
   - 从所有事件中筛选出推动剧情发展的关键事件
   - 保留重要性 >= 8 的事件
   - 确保事件之间有因果关系

2. **核心人物**（3-5 个主要角色）
   - 筛选出对剧情影响最大的人物
   - 包含人物的角色定位和重要性

3. **核心关系**（重要的人物关系）
   - 筛选出影响剧情的关键关系
   - 包含关系类型和强度

4. **剧情弧冲突**（主要矛盾）
   - 总结这个剧情弧的核心冲突
   - 100 字以内

5. **剧情流程**（因果逻辑）
   - 描述剧情的发展脉络
   - 强调因果关系
   - 200 字以内

6. **关键转折点**（3-5 个）
   - 剧情的重要转折
   - 每个 50 字以内

7. **角色发展**（主要角色的变化）
   - 描述核心角色的成长或变化
   - 每个角色 50 字以内

8. **主题**（2-3 个）
   - 这个剧情弧的主题
   - 每个 20 字以内

输出格式：
```json
{{
  "core_events": [
    {{
      "id": "evt_001",
      "summary": "事件摘要",
      "type": "Climax",
      "importance": 9,
      "participants": ["人物1", "人物2"]
    }}
  ],
  "core_persons": [
    {{
      "name": "人物名",
      "role": "角色定位",
      "importance": 9
    }}
  ],
  "core_relationships": [
    {{
      "source": "人物1",
      "target": "人物2",
      "relation_type": "关系类型",
      "strength": 0.8
    }}
  ],
  "arc_conflict": "核心冲突描述",
  "plot_flow": "剧情流程描述",
  "key_turning_points": ["转折点1", "转折点2"],
  "character_development": [
    {{
      "character": "人物名",
      "development": "发展描述"
    }}
  ],
  "themes": ["主题1", "主题2"]
}}
```

请严格按照 JSON 格式输出，不要添加任何注释或额外内容。
"""
        return prompt
