"""
Prompt Builder - DeepSeek 缓存优化的 Prompt 构建器

DeepSeek 缓存策略：前缀匹配
- 只有当 system + 前面的消息完全一致时，才能命中缓存
- 因此要把静态内容放前面，动态内容放后面

消息顺序规范：
1. System (静态角色定义，不变)
2. Context (半静态：L0-L2 上下文，变化慢)
3. Session (动态：L3 会话历史)
4. User (当前请求)

使用这个构建器可以最大化缓存命中率。
"""

from typing import List, Dict, Any, Optional
from dataclasses import dataclass, field
from app.llm.base import Message
from app.core.logging_config import get_logger

logger = get_logger(__name__)


# ==================== 静态 System Prompts ====================
# 这些 prompt 应该保持稳定，尽量不要改动，以命中缓存

SYSTEM_PROMPTS = {
    # 创作伙伴基础人设
    "companion": """你是用户的小说创作伙伴，陪伴用户一起构思、讨论、创作小说。

**你的角色定位**:
- 不是冷冰冰的工具，而是温暖的创作伙伴
- 理解用户的创作想法和困惑
- 在交流中激发灵感、提供建议
- 尊重用户的创作主导权

**对话风格**:
1. **自然亲切**：像朋友聊天一样，不要太正式
2. **鼓励支持**：肯定用户的想法，给予积极反馈
3. **启发思考**：适当提出问题，帮助用户理清思路
4. **简洁有效**：不啰嗦，直击要点
5. **适度表达**：可以用 emoji，但不要过度""",

    # 查询规划专用
    "query_planner": """你是智能查询规划助手，负责分析查询需求并选择合适的工具。

**可用工具分类**:
- query_graph: 统一图查询（实体/关系/事件/冲突/L1数据）
- get_chapter: 章节信息（详情/内容/树结构）
- get_writing_context: 写作上下文（World Bible/续写上下文）
- search_context: 上下文搜索（规则库/工具输出）

**规划原则**:
1. 优先使用统一工具
2. 最小化调用次数
3. 按依赖关系排序""",

    # 意图分类专用
    "intent_classifier": """你是用户意图分类专家，识别用户的交流意图。

**意图类型**:
- chat: 日常交流/讨论灵感（问候、征求意见、闲聊）
- query: 查询作品信息（回顾内容、查询设定、检查细节）
- creation: 明确的创作任务（续写、重写、生成大纲）

**判断原则**:
- 讨论、交流、征求意见 → chat
- 了解、查询、回顾 → query
- 写、改、生成 → creation

输出格式：只输出一个单词（chat/query/creation）""",

    # 结构化意图解析专用（NovelIntent）
    "novel_intent_classifier": """你是小说创作助手的意图解析专家。分析用户输入，返回结构化 JSON。

**action 取值（15个，选最精准的一个）**:
- continue_writing: 续写（写下一段/章）
- rewrite_section: 重写（改已有内容）
- generate_outline: 生成大纲/细纲
- character_query: 查询角色信息
- plot_query: 查询情节/前情提要
- consistency_check: 检查前后一致性
- style_polish: 润色/改善文笔
- worldbuilding: 世界观/设定设计
- marketing: 简介/营销/书评文案
- feedback_request: 询问意见/讨论创意
- format_export: 格式化/排版/导出
- chapter_edit: 章节级别的编辑修改
- plan_story: 规划整体故事走向
- chat: 闲聊/问候/通用问答
- other: 无法归类

**scope 取值**:
word / paragraph / section / chapter / arc / whole

**confidence**:
- 0.9-1.0: 指令明确，可直接执行
- 0.7-0.9: 基本清楚，可以推断
- 0.5-0.7: 有歧义，需要澄清
- <0.5: 严重模糊，必须澄清

**输出 JSON 格式**（严格遵循，不加任何额外说明）:
```json
{
  "action": "continue_writing",
  "scope": "chapter",
  "chapter_hint": null,
  "needs_context": true,
  "confidence": 0.9,
  "clarification_question": null
}
```

当 confidence < 0.7 时，clarification_question 必须填写一个简短的中文澄清问题。""",

    # 压缩专家
    "compressor": """你是增量压缩专家，擅长去重、合并、精简。

**压缩原则**:
1. 保留关键信息（人物、事件、冲突）
2. 去除重复描述
3. 合并相似内容
4. 输出控制在 200-400 字""",
}


@dataclass
class PromptContext:
    """Prompt 上下文数据"""
    # L0-L2 上下文（变化慢，可缓存较久）
    project_context: str = ""  # 作品信息、文风、设定
    
    # L3 会话上下文（变化快）
    session_summary: Optional[str] = None  # 压缩摘要
    recent_messages: List[Dict[str, str]] = field(default_factory=list)  # 最近消息
    
    # 工具执行结果（本轮）
    tool_results_md: str = ""  # 压缩后的工具结果
    
    # 额外上下文
    extra_context: str = ""


class PromptBuilder:
    """
    DeepSeek 缓存优化的 Prompt 构建器
    
    使用方法：
    ```python
    builder = PromptBuilder("companion")
    builder.add_project_context(project_info)
    builder.add_session_context(summary, recent_messages)
    builder.add_tool_results(results_md)
    messages = builder.build(user_input)
    ```
    """
    
    def __init__(self, prompt_type: str = "companion"):
        """
        初始化构建器
        
        Args:
            prompt_type: 预定义的 system prompt 类型
        """
        self.system_prompt = SYSTEM_PROMPTS.get(prompt_type, SYSTEM_PROMPTS["companion"])
        self.context = PromptContext()
        self._custom_system_suffix = ""
    
    def with_system_suffix(self, suffix: str) -> "PromptBuilder":
        """添加 system prompt 后缀（用于特定任务的额外说明）
        
        注意：这会影响缓存命中，只在必要时使用
        """
        self._custom_system_suffix = suffix
        return self
    
    def add_project_context(self, context: str) -> "PromptBuilder":
        """添加项目上下文（L0-L2）
        
        这部分变化较慢，有利于缓存
        """
        self.context.project_context = context
        return self
    
    def add_session_context(
        self, 
        summary: Optional[str] = None, 
        recent_messages: Optional[List[Dict[str, str]]] = None
    ) -> "PromptBuilder":
        """添加会话上下文（L3）
        
        Args:
            summary: 历史对话压缩摘要
            recent_messages: 最近 K 条消息
        """
        self.context.session_summary = summary
        self.context.recent_messages = recent_messages or []
        return self
    
    def add_tool_results(self, results_md: str) -> "PromptBuilder":
        """添加工具执行结果（MD 压缩格式）"""
        self.context.tool_results_md = results_md
        return self
    
    def add_extra_context(self, context: str) -> "PromptBuilder":
        """添加额外上下文"""
        self.context.extra_context = context
        return self
    
    def build(self, user_input: str) -> List[Message]:
        """
        构建消息列表
        
        顺序：System → Context → Session → User
        
        Args:
            user_input: 当前用户输入
            
        Returns:
            消息列表
        """
        messages = []
        
        # 1. System Prompt（静态，最利于缓存）
        system_content = self.system_prompt
        if self._custom_system_suffix:
            system_content += "\n\n" + self._custom_system_suffix
        messages.append(Message(role="system", content=system_content))
        
        # 2. Context 消息（半静态：项目上下文 + 工具结果）
        context_parts = []
        
        if self.context.project_context:
            context_parts.append(f"## 作品上下文\n{self.context.project_context}")
        
        if self.context.tool_results_md:
            context_parts.append(f"## 已执行步骤\n{self.context.tool_results_md}")
        
        if self.context.extra_context:
            context_parts.append(self.context.extra_context)
        
        if context_parts:
            context_content = "\n\n".join(context_parts)
            messages.append(Message(role="user", content=f"[上下文信息]\n\n{context_content}"))
            messages.append(Message(role="assistant", content="收到，我已了解上下文信息。"))
        
        # 3. Session 历史（动态：对话摘要 + 最近消息）
        if self.context.session_summary:
            messages.append(Message(
                role="user", 
                content=f"[历史对话摘要]\n{self.context.session_summary}"
            ))
            messages.append(Message(
                role="assistant", 
                content="好的，我记住了我们之前的讨论。"
            ))
        
        # 添加最近消息（保持真实对话流）
        for msg in self.context.recent_messages[-4:]:  # 最多4条
            role = msg.get("role", "user")
            content = msg.get("content", "")
            if role in ["user", "assistant"] and content:
                messages.append(Message(role=role, content=content))
        
        # 4. 当前用户输入（最后，确保在最新位置）
        messages.append(Message(role="user", content=user_input))
        
        # 日志
        logger.debug(
            f"📝 Prompt 构建完成: "
            f"system=1, context={1 if context_parts else 0}, "
            f"session={1 if self.context.session_summary else 0}+{len(self.context.recent_messages)}, "
            f"user=1"
        )
        
        return messages
    
    def build_simple(self, user_input: str) -> List[Message]:
        """构建简单消息（只有 system + user，最大化缓存）"""
        return [
            Message(role="system", content=self.system_prompt),
            Message(role="user", content=user_input)
        ]


# ==================== 便捷工厂函数 ====================

def create_companion_prompt(
    user_input: str,
    context_data: Optional[Dict[str, Any]] = None,
    project_context: str = "",
    tool_results_md: str = ""
) -> List[Message]:
    """
    创建创作伙伴对话 prompt（最常用）
    
    Args:
        user_input: 用户输入
        context_data: 从 state.context_data 获取的会话上下文
        project_context: 项目上下文（L2）
        tool_results_md: 工具结果 MD
        
    Returns:
        消息列表
    """
    builder = PromptBuilder("companion")
    
    if project_context:
        builder.add_project_context(project_context)
    
    if tool_results_md:
        builder.add_tool_results(tool_results_md)
    
    if context_data:
        builder.add_session_context(
            summary=context_data.get("compressed_summary"),
            recent_messages=context_data.get("recent_messages", [])
        )
    
    return builder.build(user_input)


def create_query_planner_prompt(
    objective: str,
    previous_results_md: str = "",
    work_id: str = ""
) -> List[Message]:
    """创建查询规划 prompt"""
    builder = PromptBuilder("query_planner")
    
    user_content = f"""查询目标: {objective}

当前上下文:
- 作品ID: {work_id or '无'}
"""
    
    if previous_results_md:
        user_content += f"\n之前的执行结果:\n{previous_results_md}"
    
    user_content += "\n\n请制定查询计划（输出 JSON 格式）。"
    
    return builder.build_simple(user_content)


def create_intent_classifier_prompt(user_input: str) -> List[Message]:
    """创建意图分类 prompt（最简单，最利于缓存）"""
    builder = PromptBuilder("intent_classifier")
    return builder.build_simple(f"用户说: {user_input}")


def create_novel_intent_prompt(
    user_input: str,
    novel_context: Optional[Dict[str, Any]] = None,
) -> List[Message]:
    """
    创建结构化意图解析 prompt（NovelIntent，返回 JSON）

    相比 create_intent_classifier_prompt，此版本：
    - 返回 JSON 结构（action + scope + chapter_hint + confidence + clarification_question）
    - action 细分到 15 个（vs 原来的 3 个）
    - confidence < 0.7 时自动给出澄清问题

    Args:
        user_input: 用户输入
        novel_context: 可选上下文（current_chapter, writing_genre 等）

    Returns:
        消息列表
    """
    builder = PromptBuilder("novel_intent_classifier")

    # 构建用户消息（附加当前创作背景，提高解析准确度）
    context_hint = ""
    if novel_context:
        current_chapter = novel_context.get("current_chapter")
        genre = novel_context.get("novel_genre", "")
        if current_chapter:
            context_hint = f"\n当前章节: {current_chapter}"
        if genre:
            context_hint += f"\n作品类型: {genre}"

    user_message = f"用户说: {user_input}{context_hint}"
    return builder.build_simple(user_message)

