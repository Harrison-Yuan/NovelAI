"""
Subagent 子图独立状态定义

设计铁律：
- 每个子图拥有独立的 TypedDict 状态
- 子图内部节点只操作自己的状态
- 子图输出通过主图的 scratchpad 字段回写
- Supervisor 通过读取 scratchpad 进行跨 Worker 数据交接

主图 Scratchpad 字段对照：
- LoreKeeper  → core.lore_scratchpad
- Architect   → core.architect_scratchpad
- Ghostwriter → core.draft_scratchpad
- Polisher    → core.polisher_scratchpad
"""

from typing import TypedDict, List, Dict, Any, Optional


# ==================== LoreKeeper 子图状态 (ReAct) ====================

class LoreKeeperState(TypedDict, total=False):
    """
    LoreKeeper 子图状态 - ReAct 模式
    
    流程：plan → execute_tool → observe → (需要更多?) → plan ↩ / output
    """
    # 输入（从主图注入）
    instruction: str           # Supervisor 给的查询指令
    work_id: str               # 作品ID
    user_id: str               # 用户ID
    novel_context: Dict[str, Any]  # 小说上下文（含 model 字段）
    scenario: Optional[str]    # 🔥 场景类型: rewrite, continuation, query, ...
    chapter_meta: Optional[Dict[str, Any]]  # 🔥 章节元数据: {chapter_id, chapter_order}
    
    # ReAct 内部状态
    query_plan: List[Dict[str, Any]]   # 战术规划：查询步骤列表
    current_step: int                  # 当前执行到第几步
    tool_results: List[Dict[str, Any]] # 各步骤工具执行结果
    needs_more: bool                   # 是否需要更多查询
    iteration: int                     # ReAct 循环次数
    max_iterations: int                # 最大循环次数
    max_tool_calls: int                # 🔥 硬上限：工具调用总次数（默认 9 = 3轮×3步）
    
    # 输出
    final_result: str          # 最终汇总结果（回写到主图 lore_scratchpad）


# ==================== Architect 子图状态 (Linear Chain) ====================

class ArchitectState(TypedDict, total=False):
    """
    Architect 子图状态 - Linear Chain 模式
    
    流程：analyze → design → output
    """
    # 输入（从主图注入）
    instruction: str           # Supervisor 给的设计指令
    work_id: str
    user_id: str
    novel_context: Dict[str, Any]
    lore_context: str          # 来自 lore_scratchpad 的设定/前文资料
    scenario: Optional[str]    # 🔥 场景类型
    chapter_meta: Optional[Dict[str, Any]]  # 🔥 章节元数据
    
    # 内部状态
    analysis: str              # 需求分析结果
    
    # 输出
    final_result: str          # 结构设计结果（回写到主图 architect_scratchpad）


# ==================== Ghostwriter 子图状态 (Reflection) ====================

class GhostwriterState(TypedDict, total=False):
    """
    Ghostwriter 子图状态 - Reflection 模式
    
    流程：draft → critic → (score ≥ 85?) → output / refine → critic ↩
    """
    # 输入（从主图注入）
    instruction: str           # Supervisor 给的写作指令
    work_id: str
    user_id: str
    novel_context: Dict[str, Any]
    lore_context: str          # 来自 lore_scratchpad 的设定/前文资料
    outline: str               # 来自 architect_scratchpad 的大纲
    scenario: Optional[str]    # 🔥 场景类型: rewrite, continuation, ...
    chapter_meta: Optional[Dict[str, Any]]  # 🔥 章节元数据: {chapter_id, chapter_order}
    content_type: Optional[str]  # 🔥 内容类型: outline=细纲, draft=正文, polish=润色稿
    writing_spec: Optional[Dict[str, Any]]  # 🔥 结构化写作规格（WritingSpec dict）
    
    # Reflection 内部状态
    draft: str                 # 当前初稿
    critic_score: int          # 审视评分 (0-100)
    critic_feedback: str       # 审视反馈（问题 + 优点 + 建议）
    iteration: int             # 当前迭代轮次
    max_iterations: int        # 最大迭代次数 (默认 3)
    
    # 输出
    final_result: str          # 最终正文（回写到主图 draft_scratchpad）


# ==================== Polisher 子图状态 (Linear Chain) ====================

class PolisherState(TypedDict, total=False):
    """
    Polisher 子图状态 - Linear Chain 模式
    
    流程：analyze_style → rewrite → safety_check → output
    """
    # 输入（从主图注入）
    instruction: str           # Supervisor 给的润色指令
    work_id: str
    user_id: str
    novel_context: Dict[str, Any]
    original_text: str         # 待润色的原文（来自 draft_scratchpad 或用户选中文本）
    scenario: Optional[str]    # 🔥 场景类型
    chapter_meta: Optional[Dict[str, Any]]  # 🔥 章节元数据
    
    # 内部状态
    style_analysis: str        # 风格分析结果
    polished_text: str         # 润色后文本
    safety_check: str          # 安全检查结果
    is_safe: bool              # 是否安全通过
    
    # 输出
    final_result: str          # 最终润色文本（回写到主图 polisher_scratchpad）


# ==================== IDEEditor 子图状态 (Pure Python 执行) ====================

class IDEEditorState(TypedDict, total=False):
    """
    IDEEditor 子图状态 - Pure Python 执行层

    职责：接收已定稿的纯文本内容 + 目标章节元数据，
             将其精确写入项目文件，并完成自闭环错误恢复。

    与内容生成 Agent（Ghostwriter/Polisher）严格解耦：
    - 本子图不做任何文本创作
    - 内容生成 Agent 不关心文件路径、写入状态
    """
    # ==== 输入（从主图注入） ====
    instruction: str           # 操作指令描述（人可读的）
    content: str               # 待写入的纯文本内容
    chapter_id: str            # 目标章节 ID（如 chapter_00001）
    chapter_title: str         # 章节标题（新建时使用）
    is_new: bool               # True = 新建章节，False = 更新现有章节
    project_path: str          # 项目根路径（绝对路径字符串）

    # ==== 内部状态 ====
    edit_plan: Dict[str, Any]  # 操作计划 {action, chapter_file, word_count, is_new}
    attempt: int               # 当前已尝试次数
    max_attempts: int          # 最大重试次数（默认3）
    error_log: List[str]       # 错误历史（自我纠错使用）

    # ==== 输出 ====
    success: bool              # 是否写入成功
    written_chapter_id: str    # 成功写入的章节 ID
    written_word_count: int    # 实际写入的字数
    error_message: str         # 失败时的错误信息
