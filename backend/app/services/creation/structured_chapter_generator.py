"""
结构化章节生成器 - 使用 NST 框架一次性生成章节内容和抽象

基于叙事结构树（NST - Narrative Structure Tree）理论：
- Narrative Layer（叙事层）：情节点、冲突、转折
- Story Layer（故事层）：场景、人物、地点、时间
- Text Layer（文本层）：语气、节奏、风格
"""

from typing import Dict, Any, Optional
import json
from app.services.search.deepseek_service import DeepSeekService
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class StructuredChapterGenerator:
    """结构化章节生成器"""
    
    def __init__(self, deepseek_service: DeepSeekService):
        self.deepseek_service = deepseek_service
    
    async def generate_chapter_with_abstract(
        self,
        user_id: int,
        work_context: Dict[str, Any],
        chapter_requirements: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        生成章节内容和结构化抽象
        
        Args:
            user_id: 用户ID
            work_context: 作品上下文（世界观、人物、前情提要等）
            chapter_requirements: 章节要求（大纲、情节点等）
        
        Returns:
            {
                "content": str,  # 章节正文
                "abstract": {    # 结构化抽象
                    "nst_structure": {...},
                    "key_elements": {...},
                    "summary": str
                }
            }
        """
        
        # 构建系统提示词
        system_prompt = self._build_system_prompt()
        
        # 构建用户提示词
        user_prompt = self._build_user_prompt(work_context, chapter_requirements)
        
        try:
            # 调用 LLM 生成
            response, tokens_used, cost, cache_stats = await self.deepseek_service.call_deepseek_api(
                user_input=user_prompt,
                system_prompt=system_prompt,
                max_tokens=4000,
                temperature=0.8,
                response_format={"type": "json_object"}  # 强制 JSON 输出
            )
            
            # 解析 JSON 响应
            result = json.loads(response)
            
            # 验证结构
            self._validate_structure(result)
            
            logger.info(f"✅ 结构化章节生成成功，字数：{len(result['content'])}")
            
            return result
            
        except json.JSONDecodeError as e:
            logger.error(f"JSON 解析失败: {e}")
            # 降级：只返回内容，后续使用规则提取
            return {
                "content": response,
                "abstract": None
            }
        except Exception as e:
            logger.error(f"章节生成失败: {e}")
            raise
    
    def _build_system_prompt(self) -> str:
        """构建系统提示词 - NST 作为标准 Schema"""
        return """你是一个专业的小说创作助手。你需要：
1. 根据用户提供的大纲和要求，生成高质量的章节内容
2. 按照 NST（Narrative Structure Tree）标准，对生成的内容进行结构化抽象

# NST Schema 说明

NST 是标准化的章节抽象格式，包含三层结构：

## 1️⃣ Narrative Layer（叙事层）- 情节结构
- `plot_point`: 本章核心情节点
- `conflict`: 主要冲突
- `turning_point`: 转折点（可选）
- `progression`: 情节推进方向

## 2️⃣ Story Layer（故事层）- 场景事件
- `scene`: 主要场景
- `characters`: 出场人物列表
- `location`: 地点
- `time`: 时间
- `atmosphere`: 氛围

## 3️⃣ Text Layer（文本层）- 表现手法
- `mood`: 语气（紧张/轻松/悲伤/欢乐/神秘/浪漫/恐怖/史诗）
- `pace`: 节奏（快速/中等/缓慢）
- `style`: 风格（对话为主/描写为主/动作为主/内心独白为主/混合）
- `pov`: 视角（第一人称/第三人称限知/第三人称全知/第二人称）
- `dialogue_count`: 对话数量
- `scene_count`: 场景数量

## 4️⃣ Key Elements（关键元素）- 可检索信息
- `characters`: 主要人物
- `locations`: 主要地点
- `events`: 关键事件（3-5个）
- `emotions`: 主要情感
- `objects`: 重要物品（可选）
- `foreshadowing`: 伏笔（可选）
- `themes`: 主题（可选）

## 5️⃣ 元信息
- `summary`: 100字以内摘要
- `keywords`: 3-5个关键词

---

# 输出格式（严格 JSON）

```json
{
  "content": "章节正文内容（2000-3000字）",
  "nst": {
    "narrative_layer": {
      "plot_point": "...",
      "conflict": "...",
      "progression": "..."
    },
    "story_layer": {
      "scene": "...",
      "characters": ["...", "..."],
      "location": "...",
      "time": "...",
      "atmosphere": "..."
    },
    "text_layer": {
      "mood": "紧张",
      "pace": "快速",
      "style": "对话为主",
      "pov": "第三人称限知",
      "dialogue_count": 15,
      "scene_count": 3
    },
    "key_elements": {
      "characters": ["...", "..."],
      "locations": ["...", "..."],
      "events": ["...", "..."],
      "emotions": ["...", "..."]
    },
    "summary": "...",
    "keywords": ["...", "...", "..."]
  }
}
```

# 创作要求

1. **内容质量**：文笔流畅，情节合理，人物性格一致
2. **NST 准确性**：基于实际生成的内容进行抽象，不要编造
3. **枚举值**：mood、pace、style、pov 必须使用指定的枚举值
4. **完整性**：所有必填字段都要填写
"""
    
    def _build_user_prompt(
        self,
        work_context: Dict[str, Any],
        chapter_requirements: Dict[str, Any]
    ) -> str:
        """构建用户提示词"""
        
        prompt = "# 作品信息\n\n"
        
        # 作品基本信息
        if "work_name" in work_context:
            prompt += f"**作品名称**：{work_context['work_name']}\n"
        if "genre" in work_context:
            prompt += f"**类型**：{work_context['genre']}\n"
        if "style" in work_context:
            prompt += f"**风格**：{work_context['style']}\n"
        
        prompt += "\n# 世界观\n\n"
        if "worldview" in work_context:
            prompt += f"{work_context['worldview']}\n"
        
        prompt += "\n# 主要人物\n\n"
        if "characters" in work_context:
            for char in work_context["characters"]:
                prompt += f"- **{char['name']}**：{char.get('description', '')}\n"
        
        prompt += "\n# 前情提要\n\n"
        if "previous_summary" in work_context:
            prompt += f"{work_context['previous_summary']}\n"
        
        prompt += "\n# 本章要求\n\n"
        
        # 章节标题
        if "title" in chapter_requirements:
            prompt += f"**标题**：{chapter_requirements['title']}\n"
        
        # 大纲要点
        if "outline_points" in chapter_requirements:
            prompt += "\n**大纲要点**：\n"
            for point in chapter_requirements["outline_points"]:
                prompt += f"- {point}\n"
        
        # 情节要求
        if "plot_requirements" in chapter_requirements:
            prompt += f"\n**情节要求**：{chapter_requirements['plot_requirements']}\n"
        
        # 字数要求
        if "word_count" in chapter_requirements:
            prompt += f"\n**字数要求**：{chapter_requirements['word_count']} 字左右\n"
        
        prompt += "\n---\n\n请根据以上信息，生成章节内容和结构化抽象。"
        
        return prompt
    
    def _validate_structure(self, result: Dict[str, Any]) -> None:
        """验证返回结构的完整性"""
        
        # 检查必需字段
        if "content" not in result:
            raise ValueError("缺少 content 字段")
        
        if "abstract" not in result:
            raise ValueError("缺少 abstract 字段")
        
        abstract = result["abstract"]
        
        # 检查 NST 结构
        if "nst_structure" not in abstract:
            raise ValueError("缺少 nst_structure 字段")
        
        nst = abstract["nst_structure"]
        required_layers = ["narrative_layer", "story_layer", "text_layer"]
        for layer in required_layers:
            if layer not in nst:
                raise ValueError(f"NST 结构缺少 {layer}")
        
        # 检查关键元素
        if "key_elements" not in abstract:
            raise ValueError("缺少 key_elements 字段")
        
        # 检查摘要
        if "summary" not in abstract:
            raise ValueError("缺少 summary 字段")


# 单例模式
_generator: Optional[StructuredChapterGenerator] = None


def get_structured_chapter_generator(
    deepseek_service: Optional[DeepSeekService] = None
) -> StructuredChapterGenerator:
    """获取结构化章节生成器单例"""
    global _generator
    if _generator is None:
        if deepseek_service is None:
            from app.db.session import SessionLocal
            db = SessionLocal()
            deepseek_service = DeepSeekService(db)
        _generator = StructuredChapterGenerator(deepseek_service)
    return _generator
