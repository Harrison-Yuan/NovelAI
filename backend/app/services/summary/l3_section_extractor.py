"""
L3篇章提取器
从多个L2剧情弧中，通过LLM整体分析提取篇章
"""

import json
from typing import Dict, List
from datetime import datetime

from app.core.logging_config import get_logger
from app.services.deepseek_service import DeepSeekService
from app.db.session import SessionLocal
from app.services.summary.index_store import IndexStore

logger = get_logger(__name__)


class L3SectionExtractor:
    """L3篇章提取器"""
    
    def __init__(self, work_id: str):
        self.work_id = work_id
        self.index_store = IndexStore(work_id)
        self.llm_service = None
    
    async def initialize(self):
        """初始化LLM服务"""
        db = SessionLocal()
        self.llm_service = DeepSeekService(db)
        logger.info("✅ L3提取器初始化完成")
    
    async def extract_section(
        self,
        arc_ids: List[str],
        section_id: str = None
    ) -> Dict:
        """
        提取L3篇章（从多个L2剧情弧）
        
        Args:
            arc_ids: L2剧情弧ID列表
            section_id: 篇章ID（可选）
            
        Returns:
            L3篇章数据
        """
        try:
            logger.info(f"📖 开始提取L3篇章: {len(arc_ids)}个剧情弧")
            
            # 1. 从本地读取L2剧情弧
            arcs = []
            for arc_id in arc_ids:
                arc = self.index_store.get_l2(arc_id)
                if arc:
                    arcs.append(arc)
                else:
                    logger.warning(f"⚠️  未找到L2剧情弧: {arc_id}")
            
            if not arcs:
                raise ValueError(f"未找到任何L2剧情弧")
            
            logger.info(f"📚 读取了{len(arcs)}个L2剧情弧")
            
            # 2. 构建L3提取prompt
            prompt = self._build_l3_prompt(arcs)
            
            # 3. 调用LLM整体分析
            response = await self.llm_service.call_deepseek_async(
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3
            )
            
            # 4. 解析结果
            l3_data = self._parse_json_response(response)
            
            # 5. 构建L3篇章
            if not section_id:
                # 根据起始章节生成ID
                start_chapter = min(arc['metadata']['start_chapter'] for arc in arcs)
                section_id = f"section_{start_chapter:03d}"
            
            l3_section = {
                "section_id": section_id,
                "metadata": {
                    "arc_ids": arc_ids,  # 引用L2
                    "arc_count": len(arcs),
                    "chapter_range": [
                        min(arc['metadata']['start_chapter'] for arc in arcs),
                        max(arc['metadata']['end_chapter'] for arc in arcs)
                    ],
                    "extracted_at": datetime.now().isoformat()
                },
                "section_title": l3_data.get("section_title", ""),
                "section_summary": l3_data.get("section_summary", ""),
                "main_storyline": l3_data.get("main_storyline", ""),
                "character_arcs": l3_data.get("character_arcs", []),
                "world_building": l3_data.get("world_building", []),
                "themes": l3_data.get("themes", [])
            }
            
            # 6. 保存L3数据
            self.index_store.save_l3(l3_section)
            
            logger.info(f"✅ L3篇章提取完成: {section_id}")
            
            return l3_section
            
        except Exception as e:
            logger.error(f"❌ L3提取失败: {e}", exc_info=True)
            raise
    
    def _build_l3_prompt(self, arcs: List[Dict]) -> str:
        """
        构建L3提取prompt
        
        输入：多个L2剧情弧
        输出：篇章分析prompt
        """
        # 提取每个剧情弧的核心信息
        arcs_info = []
        for arc in arcs:
            arc_info = {
                "arc_id": arc['arc_id'],
                "chapters": f"{arc['metadata']['start_chapter']}-{arc['metadata']['end_chapter']}",
                "summary": arc['arc_summary'],
                "key_points": [p['point'] for p in arc['key_plot_points'][:3]],
                "themes": arc.get('themes', [])
            }
            arcs_info.append(arc_info)
        
        # 构建prompt
        prompt = f"""你是小说分析专家。请分析以下{len(arcs_info)}个剧情弧，提取篇章级别的整体信息。

## 剧情弧信息

"""
        for i, info in enumerate(arcs_info, 1):
            prompt += f"""
### 剧情弧{i}：{info['arc_id']} (章节{info['chapters']})
- 摘要：{info['summary']}
- 关键点：{', '.join(info['key_points'])}
- 主题：{', '.join(info['themes'][:3])}
"""
        
        prompt += """

## 提取要求

请整体分析这些剧情弧，提取篇章级别的信息：

1. **section_title**: 篇章标题（10字内）
2. **section_summary**: 篇章总结（300字内）
3. **main_storyline**: 主线剧情（描述整体故事走向）
4. **character_arcs**: 人物弧光（主要角色的完整成长轨迹）
5. **world_building**: 世界观构建（新增的世界观元素）
6. **themes**: 核心主题（3-5个）

## 输出格式

严格JSON格式：

```json
{
  "section_title": "...",
  "section_summary": "...",
  "main_storyline": "...",
  "character_arcs": [
    {
      "character": "罗峰",
      "arc": "从普通学生到武者的蜕变"
    }
  ],
  "world_building": [
    {
      "element": "武者体系",
      "description": "..."
    }
  ],
  "themes": ["成长", "奋斗", "家庭"]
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
