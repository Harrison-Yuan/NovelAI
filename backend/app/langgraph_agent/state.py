"""
LangGraph Agent 状态定义 - 重构版
分层状态管理: CoreState + RuntimeState + MetricsState
"""

from typing import List, Dict, Any, Optional, TypedDict
from pydantic import BaseModel, Field
from enum import Enum


# ==================== 工作模式枚举 ====================

class WorkMode(str, Enum):
    """
    三阶段工作模式
    
    PLANNING: 分析需求、生成计划（需用户确认）
    EXECUTION: 执行任务（自动执行，不中断）
    REVIEW: 审核结果、应用变更（需用户确认）
    IDLE: 空闲/等待用户输入
    """
    PLANNING = "planning"
    EXECUTION = "execution"
    REVIEW = "review"
    IDLE = "idle"


class CreationPhase(str, Enum):
    """
    🔥 网文创作四阶段
    
    FOUNDATION: 设定期 - 脑洞、世界观、人设
    STRUCTURE: 架构期 - 总纲、卷纲、章纲
    EXECUTION_LOOP: 爆发期 - 日更正文、即时润色 (主战场)
    POLISH: 维护期 - 一致性检查、伏笔回收
    """
    FOUNDATION = "foundation"
    STRUCTURE = "structure"
    EXECUTION_LOOP = "execution_loop"
    POLISH = "polish"


# ==================== Pydantic模型(用于验证) ====================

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


# ==================== TypedDict状态定义 ====================

class CoreState(TypedDict, total=False):
    """
    核心状态 - 必须序列化,跨会话持久化
    
    设计原则:
    1. 只包含业务必需的字段
    2. 最小化冗余
    3. 单一数据源
    
    字段数: 19个
    """
    # ==================== 会话标识 (3个) ====================
    user_id: str  # 6位UUID
    session_id: str
    work_id: Optional[str]  # 单一work_id来源,从context提取
    
    # ==================== 输入输出 (2个) ====================
    user_input: str
    final_output: Optional[str]
    
    # ==================== 任务管理 (3个) ====================
    tasks: List[Dict[str, Any]]  # Task列表
    current_task_index: int
    task_results: Dict[str, Any]  # {task_id: result}
    
    # ==================== 推理链 (1个) ====================
    reasoning_chain: List[Dict[str, Any]]  # ReasoningStep列表
    
    # ==================== 上下文 (3个) ====================
    conversation_history: List[Dict[str, Any]]  # 🔥 保留（向后兼容）
    context_data: Dict[str, Any]  # 🔥 新增：统一上下文数据 {recent_messages, compressed_summary, loaded_at}
    novel_context: Dict[str, Any]  # NovelContext的字典形式
    
    # ==================== 控制 (4个) ====================
    iteration: int  # 统一的迭代计数
    max_iterations: int
    status: str  # running, completed, failed, needs_clarification
    error: Optional[str]
    
    # ==================== 模式管理 (3个) ====================
    mode: str  # running, completed, failed (简化)
    work_mode: str  # 🔥 使用 WorkMode 枚举值
    phase_summary: str  # 🔥 当前阶段摘要（给用户看的）
    
    # ❌ 已删除：静态计划相关
    # plan_document: Optional[str]
    # plan_approved: bool
    # awaiting_confirmation: bool
    # confirmation_prompt: Optional[str]
    
    # ==================== Supervisor 架构 ====================
    # ✅ Supervisor 动态决策
    supervisor_history: List[Dict[str, Any]]  # Supervisor 的决策历史
    subagent_results: List[Dict[str, Any]]  # Subagent 结果列表
    current_worker: Optional[str]  # 当前工作的 Worker
    worker_instruction: str  # 给 Worker 的指令
    
    # ==================== 🔥 Scratchpad - 子图↔主图数据交换 ====================
    # 设计铁律：子图输出必须回到主图 State 的 scratchpad
    # Supervisor 读取 scratchpad，自然地将资料递给下一个 Worker
    lore_scratchpad: str           # LoreKeeper 输出：查询到的设定/前文/角色信息
    architect_scratchpad: str      # Architect 输出：大纲/结构设计/节拍表
    draft_scratchpad: str          # Ghostwriter 输出：初稿/正文
    polisher_scratchpad: str       # Polisher 输出：润色后的文本
    
    # ==================== 🔥 Plan-and-Execute 一致性校验 ====================
    outline_scratchpad: str        # Ghostwriter 输出：章节细纲（100-300字事件列表）
    outline_approved: bool         # 细纲是否通过 LoreKeeper 一致性校验
    consistency_feedback: str      # LoreKeeper 的校验反馈（不通过时的修改意见）
    
    # ==================== 审核相关 (2个) ====================
    review_status: str  # pending, approved, rejected
    review_feedback: Optional[str]  # 用户反馈
    
    # ==================== 🔥 新增：新对话处理 (3个) ====================
    has_new_conversation: bool  # 审核期间用户发送了新对话
    new_user_input: str  # 新对话内容
    task_completion_summary: str  # 任务完成摘要
    
    # ==================== 🔥 已废弃：任务级审核 (3个) ====================
    # 三阶段模式下不再使用，保留字段向后兼容
    pending_task_review: bool  # [DEPRECATED] 是否有待审核的任务
    pending_task_index: Optional[int]  # [DEPRECATED] 待审核的任务索引
    task_review_action: Optional[str]  # [DEPRECATED] 继续/调整/跳过/终止


class RuntimeState(TypedDict, total=False):
    """
    运行时状态 - 不需要序列化,当前执行临时数据
    
    特点:
    1. 只在当前执行中有效
    2. 会话恢复时重新计算
    3. 不占用checkpoint空间
    
    字段数: 9个
    """
    # ==================== 当前执行 (4个) ====================
    current_thought: Optional[str]  # 当前思考
    current_tool: Optional[str]  # 当前执行的工具
    output_buffer: List[str]  # 输出缓冲区
    intent: Optional[str]  # 当前意图
    
    # ==================== 控制标志 (4个) ====================
    should_continue: bool
    needs_replan: bool
    replan_reason: Optional[str]
    needs_clarification: bool
    
    # ==================== Supervisor 架构 (2个) ====================
    supervisor_decision: Optional[str]  # 🔥 Supervisor 决策的下一个 Worker
    current_subagent: Optional[str]  # 当前 Subagent 类型
    # ❌ 已删除：subagent_context, plan_completed（子图内部状态不应泄露到主图）
    
    # ==================== 🔥 结构化决策扩展 (3个) ====================
    scenario: Optional[str]          # 场景类型: rewrite, continuation, polish, ...
    chapter_meta: Optional[Dict[str, Any]]  # 章节元数据: {chapter_id, chapter_order}
    context_needs: Optional[List[str]]  # 上下文需求列表: ["current_chapter_l1", "character_states", ...]


class MetricsState(TypedDict, total=False):
    """
    指标状态 - 可选序列化,用于监控和调试
    
    用途:
    1. 性能监控
    2. 调试分析
    3. 质量评估
    
    字段数: 6个
    """
    # ==================== 性能指标 (3个) ====================
    total_duration_ms: float
    llm_call_count: int
    tool_call_count: int
    
    # ==================== 质量指标 (3个) ====================
    error_count: int
    retry_count: int
    success_rate: float


class AgentState(TypedDict, total=False):
    """
    完整的Agent状态 - 组合三层状态
    
    序列化策略:
    - core: 总是序列化
    - runtime: 从不序列化
    - metrics: 可配置(默认序列化)
    
    总字段数: 29个 (vs 旧版47个,减少38%)
    """
    core: CoreState
    runtime: RuntimeState
    metrics: MetricsState


# ==================== 辅助类 ====================

class AgentStateHelper:
    """Agent状态辅助类 - 提供计算属性和便捷方法"""
    
    def __init__(self, state: AgentState):
        self.state = state
    
    @property
    def thoughts(self) -> List[str]:
        """从reasoning_chain提取所有思考"""
        return [
            step.get("thought", "") 
            for step in self.state["core"]["reasoning_chain"]
        ]
    
    @property
    def current_task(self) -> Optional[Dict[str, Any]]:
        """获取当前任务"""
        tasks = self.state["core"]["tasks"]
        index = self.state["core"]["current_task_index"]
        if 0 <= index < len(tasks):
            return tasks[index]
        return None
    
    @property
    def pending_tasks(self) -> List[Dict[str, Any]]:
        """获取待处理任务"""
        return [
            task for task in self.state["core"]["tasks"]
            if task.get("status") == "pending"
        ]
    
    @property
    def completed_tasks(self) -> List[Dict[str, Any]]:
        """获取已完成任务"""
        return [
            task for task in self.state["core"]["tasks"]
            if task.get("status") == "completed"
        ]
    
    @property
    def failed_tasks(self) -> List[Dict[str, Any]]:
        """获取失败任务"""
        return [
            task for task in self.state["core"]["tasks"]
            if task.get("status") == "failed"
        ]
    
    def get_task_result(self, task_id: str) -> Optional[Any]:
        """获取任务结果"""
        return self.state["core"]["task_results"].get(task_id)
    
    def is_running(self) -> bool:
        """是否正在运行"""
        return self.state["core"]["status"] == "running"
    
    def is_completed(self) -> bool:
        """是否已完成"""
        return self.state["core"]["status"] == "completed"
    
    def is_failed(self) -> bool:
        """是否失败"""
        return self.state["core"]["status"] == "failed"


# ==================== 初始化函数 ====================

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
        
    Returns:
        初始化的 AgentState
    """
    if context is None:
        context = NovelContext(user_id=user_id)
    
    context_dict = context.dict()
    work_id = context_dict.get("work_id")
    
    return AgentState(
        core=CoreState(
            # 会话标识
            user_id=user_id,
            session_id=session_id,
            work_id=work_id,
            
            # 输入输出
            user_input=user_input,
            final_output=None,
            
            # 任务管理
            tasks=[],
            current_task_index=0,
            task_results={},
            
            # 推理链
            reasoning_chain=[],
            
            # 上下文
            conversation_history=[],
            context_data={},
            novel_context=context_dict,
            
            # 控制
            iteration=0,
            max_iterations=max_iterations,
            status="running",
            error=None,
            
            # 模式管理
            mode="idle",
            work_mode=WorkMode.IDLE.value,
            phase_summary="",
            
            # Supervisor 架构
            supervisor_history=[],
            subagent_results=[],
            current_worker=None,
            worker_instruction="",
            
            # 🔥 Scratchpad - 子图↔主图数据交换
            lore_scratchpad="",
            architect_scratchpad="",
            draft_scratchpad="",
            polisher_scratchpad="",
            
            # Plan-and-Execute 一致性校验
            outline_scratchpad="",
            outline_approved=False,
            consistency_feedback="",
            
            # 审核相关
            review_status="pending",
            review_feedback=None,
            
            # 新对话处理
            has_new_conversation=False,
            new_user_input="",
            task_completion_summary="",
            
            # [DEPRECATED] 任务级审核
            pending_task_review=False,
            pending_task_index=None,
            task_review_action=None
        ),
        runtime=RuntimeState(
            # 当前执行
            current_thought=None,
            current_tool=None,
            output_buffer=[],
            intent=None,
            
            # 控制标志
            should_continue=True,
            needs_replan=False,
            replan_reason=None,
            needs_clarification=False,
            
            # Supervisor 架构
            current_subagent=None,
            supervisor_decision=None,
            
            # 🔥 结构化决策扩展
            scenario=None,
            chapter_meta=None,
            context_needs=None
        ),
        metrics=MetricsState(
            # 性能指标
            total_duration_ms=0.0,
            llm_call_count=0,
            tool_call_count=0,
            
            # 质量指标
            error_count=0,
            retry_count=0,
            success_rate=1.0
        )
    )


# ==================== 状态更新辅助函数 ====================

def update_core(state: AgentState, **updates) -> AgentState:
    """更新core状态"""
    return {
        **state,
        "core": {**state["core"], **updates}
    }


def update_runtime(state: AgentState, **updates) -> AgentState:
    """更新runtime状态"""
    return {
        **state,
        "runtime": {**state["runtime"], **updates}
    }


def update_metrics(state: AgentState, **updates) -> AgentState:
    """更新metrics状态"""
    return {
        **state,
        "metrics": {**state["metrics"], **updates}
    }


def increment_iteration(state: AgentState) -> AgentState:
    """增加迭代计数"""
    return update_core(state, iteration=state["core"]["iteration"] + 1)


def increment_llm_calls(state: AgentState) -> AgentState:
    """增加LLM调用计数"""
    return update_metrics(state, llm_call_count=state["metrics"]["llm_call_count"] + 1)


def increment_tool_calls(state: AgentState) -> AgentState:
    """增加工具调用计数"""
    return update_metrics(state, tool_call_count=state["metrics"]["tool_call_count"] + 1)


def add_reasoning_step(state: AgentState, step: Dict[str, Any]) -> AgentState:
    """添加推理步骤"""
    return update_core(
        state,
        reasoning_chain=state["core"]["reasoning_chain"] + [step]
    )


def add_task_result(state: AgentState, task_id: str, result: Any) -> AgentState:
    """添加任务结果"""
    return update_core(
        state,
        task_results={**state["core"]["task_results"], task_id: result}
    )
