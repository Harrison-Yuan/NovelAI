"""
NST 编译器

将章节内容编译为 NST 结构

支持两种编译方式：
1. LLM 编译（高质量，需要 API）
2. 规则编译（快速，离线可用）
"""

from typing import Dict, Any, Optional, Callable
import json
from .schema import NSTStructure


class NSTCompiler:
    """NST 编译器"""
    
    def __init__(self, llm_provider: Optional[Callable] = None):
        """
        初始化编译器
        
        Args:
            llm_provider: LLM 提供者函数，签名为：
                async def llm_provider(prompt: str, system_prompt: str) -> str
        """
        self.llm_provider = llm_provider
    
    async def compile(
        self,
        content: str,
        title: str = "",
        context: Optional[Dict[str, Any]] = None
    ) -> NSTStructure:
        """
        使用 LLM 按照 NST Schema 分析章节内容
        
        Args:
            content: 章节内容
            title: 章节标题
            context: 上下文信息（作品信息、前情提要等）
        
        Returns:
            NSTStructure 对象
        
        Raises:
            ValueError: 如果未配置 LLM provider
        """
        
        if not self.llm_provider:
            raise ValueError(
                "NST 需要 LLM 进行分析。规则编译已移除，因为无法处理不规则的小说文本。"
            )
        
        return await self._compile_with_llm(content, title, context)
    
    async def _compile_with_llm(
        self,
        content: str,
        title: str,
        context: Optional[Dict[str, Any]]
    ) -> NSTStructure:
        """使用 LLM 编译"""
        
        system_prompt = self._build_llm_system_prompt()
        user_prompt = self._build_llm_user_prompt(content, title, context)
        
        # 调用 LLM
        response = await self.llm_provider(user_prompt, system_prompt)
        
        # 清理响应内容（移除 markdown 代码块标记）
        cleaned_response = response.strip()
        
        # 移除 ```json 和 ``` 标记
        if cleaned_response.startswith("```json"):
            cleaned_response = cleaned_response[7:]  # 移除 ```json
        elif cleaned_response.startswith("```"):
            cleaned_response = cleaned_response[3:]  # 移除 ```
        
        if cleaned_response.endswith("```"):
            cleaned_response = cleaned_response[:-3]  # 移除结尾的 ```
        
        cleaned_response = cleaned_response.strip()
        
        # 解析 JSON 响应
        try:
            data = json.loads(cleaned_response)
            nst = NSTStructure(**data)
            nst.source = "llm"
            nst.confidence = 0.9  # LLM 生成的置信度较高
            return nst
        except (json.JSONDecodeError, ValueError) as e:
            raise ValueError(
                f"LLM 返回的数据格式不正确: {e}\n"
                f"原始响应: {response[:200]}\n"
                f"清理后: {cleaned_response[:200]}"
            )
    
    def _build_llm_system_prompt(self) -> str:
        """构建 LLM 系统提示词 - NST 作为标准 Schema"""
        return """你是一个专业的小说内容分析助手。你需要按照 NST（Narrative Structure Tree，叙事结构树）标准，对章节内容进行结构化抽象。

# NST Schema 说明

NST 是一个三层结构的标准化 Schema，用于抽象小说章节的核心信息：

## 1️⃣ Narrative Layer（叙事层）
**作用**：描述情节在整体叙事中的位置和作用

必填字段：
- `plot_point` (string): 本章的核心情节点，用一句话概括
- `conflict` (string): 本章的主要冲突是什么
- `progression` (string): 情节如何推进（从A到B）

可选字段：
- `turning_point` (string): 转折点（如果有明显转折）
- `stakes` (string): 利害关系/赌注（角色面临什么风险）

## 2️⃣ Story Layer（故事层）
**作用**：描述具体发生的场景和事件

必填字段：
- `scene` (string): 主要场景的简短描述
- `characters` (array): 本章出场的主要人物名字列表
- `location` (string): 主要地点
- `time` (string): 时间（早上/中午/晚上/深夜等）
- `atmosphere` (string): 整体氛围（紧张/轻松/压抑等）

可选字段：
- `props` (array): 重要道具或物品

## 3️⃣ Text Layer（文本层）
**作用**：描述写作风格和表现手法

必填字段：
- `mood` (enum): 整体语气，必须从以下选项中选择：
  * "紧张" | "轻松" | "悲伤" | "欢乐" | "神秘" | "浪漫" | "恐怖" | "史诗"
- `pace` (enum): 叙事节奏，必须从以下选项中选择：
  * "快速" | "中等" | "缓慢"
- `style` (enum): 叙事风格，必须从以下选项中选择：
  * "对话为主" | "描写为主" | "动作为主" | "内心独白为主" | "混合"
- `pov` (enum): 叙事视角，必须从以下选项中选择：
  * "第一人称" | "第三人称限知" | "第三人称全知" | "第二人称"
- `dialogue_count` (integer): 对话数量（大致统计）
- `scene_count` (integer): 场景数量

可选字段：
- `techniques` (array): 使用的写作技巧（如"倒叙"、"伏笔"等）

## 4️⃣ Key Elements（关键元素）
**作用**：提取可检索的核心信息

必填字段：
- `characters` (array): 主要人物（与 story_layer.characters 可以相同）
- `locations` (array): 主要地点
- `events` (array): 关键事件列表（3-5个）
- `emotions` (array): 主要情感（如"愤怒"、"恐惧"、"喜悦"）

可选字段：
- `objects` (array): 重要物品
- `foreshadowing` (array): 伏笔（如果有）
- `themes` (array): 主题（如"复仇"、"成长"）

## 5️⃣ 元信息
- `summary` (string): 100字以内的章节摘要
- `keywords` (array): 3-5个关键词

---

# 输出格式（严格 JSON）

```json
{
  "narrative_layer": {
    "plot_point": "...",
    "conflict": "...",
    "turning_point": "...",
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
```

# 重要提示

1. **不要编造内容**：只提取章节中实际存在的信息
2. **保持客观**：基于文本内容进行分析，不要加入主观臆断
3. **遵守枚举值**：mood、pace、style、pov 必须使用指定的枚举值
4. **数组不为空**：characters、locations、events 至少要有1个元素
5. **简洁准确**：摘要和描述要简洁有力，抓住核心
"""
    
    def _build_llm_user_prompt(
        self,
        content: str,
        title: str,
        context: Optional[Dict[str, Any]]
    ) -> str:
        """构建 LLM 用户提示词"""
        
        prompt = "# 章节信息\n\n"
        
        if title:
            prompt += f"**标题**：{title}\n\n"
        
        if context:
            if "work_name" in context:
                prompt += f"**作品**：{context['work_name']}\n"
            if "genre" in context:
                prompt += f"**类型**：{context['genre']}\n"
            if "previous_summary" in context:
                prompt += f"\n**前情提要**：{context['previous_summary']}\n"
            prompt += "\n"
        
        prompt += "# 章节内容\n\n"
        prompt += content[:3000]  # 限制长度
        
        if len(content) > 3000:
            prompt += "\n\n...(内容过长，已截断)..."
        
        prompt += "\n\n---\n\n请分析以上章节内容，提取 NST 结构。"
        
        return prompt


# 便捷函数
async def compile_chapter(
    content: str,
    title: str = "",
    context: Optional[Dict[str, Any]] = None,
    llm_provider: Optional[Callable] = None
) -> NSTStructure:
    """
    使用 LLM 按照 NST Schema 分析章节内容（便捷函数）
    
    Args:
        content: 章节内容
        title: 章节标题
        context: 上下文信息
        llm_provider: LLM 提供者函数（必需）
    
    Returns:
        NSTStructure 对象
    
    Raises:
        ValueError: 如果未提供 llm_provider
    """
    if not llm_provider:
        raise ValueError("必须提供 llm_provider。NST 需要 LLM 进行分析。")
    
    compiler = NSTCompiler(llm_provider)
    return await compiler.compile(content, title, context)
