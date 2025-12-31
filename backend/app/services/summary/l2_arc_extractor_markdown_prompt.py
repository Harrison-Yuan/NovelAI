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
