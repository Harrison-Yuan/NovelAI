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

logger = get_logger(__name__)


class L2ArcExtractor:
    """L2剧情弧提取器"""
    
    def __init__(self, work_id: str):
        self.work_id = work_id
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
        提取L2剧情弧（从本地L1数据）
        
        Args:
            start_chapter: 起始章节号
            end_chapter: 结束章节号
            arc_id: 剧情弧ID（可选）
            
        Returns:
            L2剧情弧数据
        """
        try:
            logger.info(f"📖 开始提取L2剧情弧: 章节{start_chapter}-{end_chapter}")
            
            # 1. 从本地读取L1原子单元
            all_units = self.index_store.get_all_l1()
            
            # 筛选指定范围的章节
            arc_units = [
                u for u in all_units 
                if start_chapter <= u['metadata']['chapter_num'] <= end_chapter
            ]
            
            if not arc_units:
                raise ValueError(f"未找到章节{start_chapter}-{end_chapter}的L1数据")
            
            logger.info(f"📚 读取了{len(arc_units)}个L1原子单元")
            
            # 2. 构建L2提取prompt
            prompt = self._build_l2_prompt(arc_units)
            
            # 3. 调用LLM整体分析
            response = await self.llm_service.call_deepseek_async(
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3
            )
            
            # 4. 解析结果
            l2_data = self._parse_json_response(response)
            
            # 5. 构建L2剧情弧
            arc_id = arc_id or f"arc_{start_chapter:03d}_{end_chapter:03d}"
            
            l2_arc = {
                "arc_id": arc_id,
                "metadata": {
                    "start_chapter": start_chapter,
                    "end_chapter": end_chapter,
                    "chapter_count": len(arc_units),
                    "extracted_at": datetime.now().isoformat()
                },
                "arc_summary": l2_data.get("arc_summary", ""),
                "key_plot_points": l2_data.get("key_plot_points", []),
                "character_development": l2_data.get("character_development", []),
                "themes": l2_data.get("themes", []),
                "conflicts": l2_data.get("conflicts", [])
            }
            
            # 6. 保存L2数据
            self.index_store.save_l2(l2_arc)
            
            logger.info(f"✅ L2剧情弧提取完成: {arc_id}")
            
            return l2_arc
            
        except Exception as e:
            logger.error(f"❌ L2提取失败: {e}", exc_info=True)
            raise
    
    def _build_l2_prompt(self, arc_units: List[Dict]) -> str:
        """
        构建L2提取prompt
        
        输入：10个L1原子单元
        输出：剧情弧分析prompt
        """
        # 提取每章的核心信息
        chapters_info = []
        for unit in arc_units:
            tree_data = unit['tree_data']
            graph_data = unit['graph_data']
            
            chapter_info = {
                "chapter_num": unit['metadata']['chapter_num'],
                "title": unit['metadata']['chapter_title'],
                "summary": tree_data['one_line_summary'],
                "events": [e['summary'] for e in tree_data['events']],
                "entities": [e['name'] for e in graph_data['entities'][:5]],
                "open_loops": [l['desc'] for l in graph_data['open_loops']]
            }
            chapters_info.append(chapter_info)
        
        # 构建prompt
        prompt = f"""你是小说分析专家。请分析以下{len(chapters_info)}章内容，提取剧情弧。

## 章节信息

"""
        for info in chapters_info:
            prompt += f"""
### 第{info['chapter_num']}章：{info['title']}
- 摘要：{info['summary']}
- 关键事件：{', '.join(info['events'][:3])}
- 主要人物：{', '.join(info['entities'])}
- 伏笔：{', '.join(info['open_loops'][:2]) if info['open_loops'] else '无'}
"""
        
        prompt += """

## 提取要求

请整体分析这些章节，提取剧情弧信息：

1. **arc_summary**: 剧情弧总结（200字内）
2. **key_plot_points**: 关键剧情点（5-10个）
3. **character_development**: 人物发展（主要角色的变化）
4. **themes**: 主题（3-5个）
5. **conflicts**: 冲突（主要冲突线）

## 输出格式

严格JSON格式：

```json
{
  "arc_summary": "...",
  "key_plot_points": [
    {
      "chapter": 1,
      "point": "..."
    }
  ],
  "character_development": [
    {
      "character": "罗峰",
      "development": "..."
    }
  ],
  "themes": ["主题1", "主题2"],
  "conflicts": [
    {
      "type": "内心冲突/外部冲突",
      "description": "..."
    }
  ]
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
    
