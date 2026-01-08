"""
场景拆分的中文 Prompt 模板
"""


def build_scene_split_prompt(chapter_text: str) -> str:
    """
    构建场景拆分的中文 Prompt
    
    Args:
        chapter_text: 章节文本
        
    Returns:
        场景拆分的 Prompt
    """
    return f"""你是一个专业的小说场景分析助手。请将以下章节内容拆分为多个场景。

## 场景定义
场景是指在特定时间、地点发生的一组连续事件。当以下任一要素发生明显变化时，应划分为新场景：
1. 地点变化（如从室内到室外，从A地到B地）
2. 时间跨度（如从白天到晚上，时间跳跃）
3. 主要角色变化（如新角色登场，原有角色离开）
4. 事件主题变化（如从对话转为战斗，从回忆转为现实）

## 章节内容
{chapter_text}

## 输出格式
请严格按照以下 JSON 格式输出，只输出一次，不要重复：

```json
{{
  "scenes": [
    {{
      "scene_id": 1,
      "summary": "场景摘要（20字以内）",
      "location": "地点名称（如果明确）",
      "time_period": "时间段（如：清晨、午后、夜晚）",
      "main_characters": ["角色1", "角色2"],
      "content": "场景的完整文本内容",
      "start_pos": 0,
      "end_pos": 500
    }}
  ]
}}
```

## 重要提示
1. 场景不宜过细，一般一个章节包含 2-5 个场景
2. content 字段必须包含该场景的完整原文
3. start_pos 和 end_pos 是该场景在原文中的字符位置
4. 确保所有场景的 content 拼接起来等于原文
5. **只输出 JSON，不要添加任何解释或重复输出**

请输出 JSON：
"""
