"""
LangGraph Agent 状态定义
"""

from typing import List, Dict, Any, Optional, TypedDict
from pydantic import BaseModel, Field


class NovelContext(BaseModel):
    """小说上下文信息"""
    work_id: Optional[str] = Field(None, description="作品ID")
    user_id: str = Field(..., description="用户ID（6位UUID字符串）")
    current_chapter: Optional[str] = Field(None, description="当前章节ID (6位UUID)")
    current_position: Optional[Dict[str, Any]] = Field(None, description="当前位置")
    selected_text: Optional[str] = Field(None, description="选中的文本")
    characters: List[Dict[str, Any]] = Field(default_factory=list, description="角色列表")
    outline: Optional[Dict[str, Any]] = Field(None, description="大纲信息")
    worldbuilding: Optional[Dict[str, Any]] = Field(None, description="世界观设定")
    writing_style: Optional[str] = Field(None, description="写作风格")
    novel_genre: Optional[str] = Field(None, description="小说类型")
    model: Optional[str] = Field("deepseek", description="使用的模型: deepseek, gpt-4o")
    memory_snippets: List[str] = Field(
        default_factory=list,
        description="从 Cognee 检索到的相关记忆片段（世界观/人物/时间线等）",
    )


class EditOperation(BaseModel):
    """编辑操作"""
    type: str = Field(..., description="操作类型: insert, replace, delete")
    position: Dict[str, Any] = Field(default_factory=dict, description="位置信息")
    old_text: Optional[str] = Field(None, description="原文本（replace/delete）")
    new_text: Optional[str] = Field(None, description="新文本（insert/replace）")
    reasoning: Optional[str] = Field(None, description="操作理由")
    confidence: float = Field(0.0, description="置信度 0-1")


class Task(BaseModel):
    """任务定义"""
    task_id: str = Field(..., description="任务ID")
    description: str = Field(..., description="任务描述")
    tool_name: Optional[str] = Field(None, description="使用的工具")
    tool_args: Dict[str, Any] = Field(default_factory=dict, description="工具参数")
    status: str = Field("pending", description="状态: pending, in_progress, completed, failed")
    result: Optional[Any] = Field(None, description="执行结果")
    error: Optional[str] = Field(None, description="错误信息")


class ReasoningStep(BaseModel):
    """推理步骤（ReAct 模式）"""
    step: int = Field(..., description="步骤编号")
    thought: str = Field(..., description="思考过程")
    action: Optional[str] = Field(None, description="执行的动作/工具")
    action_input: Optional[Dict[str, Any]] = Field(None, description="动作输入参数")
    observation: Optional[str] = Field(None, description="观察到的结果")
    status: str = Field("pending", description="状态: pending, success, failed")
    timestamp: Optional[str] = Field(None, description="时间戳")


class AgentState(TypedDict, total=False):
    """
    LangGraph Agent 状态
    所有节点共享的状态
    """
    # 基础信息
    user_id: str  # 6位UUID字符串
    session_id: str
    user_input: str
    
    # 对话历史
    conversation_history: List[Dict[str, Any]]  # 对话历史消息列表
    
    # 小说上下文
    context: Dict[str, Any]  # NovelContext 的字典形式
    
    # 意图和计划
    intent: Optional[str]
    intent_confidence: float
    tasks: List[Dict[str, Any]]  # Task 的字典列表
    current_task_index: int
    
    # ReAct 推理链（新增）
    reasoning_chain: List[Dict[str, Any]]  # ReasoningStep 的字典列表
    current_thought: Optional[str]  # 当前正在思考的内容
    
    # 工具执行
    tool_calls: List[Dict[str, Any]]
    tool_results: List[Dict[str, Any]]
    
    # 编辑操作
    edit_operations: List[Dict[str, Any]]  # EditOperation 的字典列表
    
    # 输出
    llm_response: Optional[str]
    final_output: Optional[str]
    output_chunks: List[str]  # 流式输出的文本块
    thinking: Optional[str]  # 当前思考内容
    
    # 控制
    max_iterations: int
    current_iteration: int
    should_continue: bool
    needs_replan: bool  # 是否需要动态重新规划
    replan_reason: Optional[str]  # 重新规划的原因（新增）
    error: Optional[str]
    
    # 反思
    reflection: Optional[str]
    improvements: List[str]


def create_initial_state(
    user_input: str,
    user_id: str,  # 6位UUID字符串
    session_id: str,
    context: Optional[NovelContext] = None,
    max_iterations: int = 10
) -> AgentState:
    """
    创建初始状态
    
    Args:
        user_input: 用户输入
        user_id: 用户ID
        session_id: 会话ID
        context: 小说上下文
        max_iterations: 最大迭代次数
        db: 数据库会话
        user: 用户对象
        
    Returns:
        初始化的 AgentState
    """
    if context is None:
        context = NovelContext(user_id=user_id)
    
    return AgentState(
        user_id=user_id,
        session_id=session_id,
        user_input=user_input,
        conversation_history=[],  # 初始化为空列表
        context=context.dict(),
        intent=None,
        intent_confidence=0.0,
        tasks=[],
        current_task_index=0,
        reasoning_chain=[],  # 新增：推理链
        current_thought=None,  # 新增：当前思考
        tool_calls=[],
        tool_results=[],
        edit_operations=[],
        llm_response=None,
        final_output=None,
        output_chunks=[],
        thinking=None,
        max_iterations=max_iterations,
        current_iteration=0,
        should_continue=True,
        needs_replan=False,
        replan_reason=None,  # 新增：重新规划原因
        error=None,
        reflection=None,
        improvements=[]
    )

