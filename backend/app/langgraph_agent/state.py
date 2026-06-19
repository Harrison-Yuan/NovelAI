"""
LangGraph Agent 状态定义 - 重构版
分层状态管理: EphemeralState (L0) + CoreState (L1+L2) + RuntimeState + MetricsState + HistoricalState (L3)

基于 2026 年最佳实践：
- L0: 临时状态（不持久化）
- L1: 会话状态（持久化到 Checkpoint）
- L2: 任务元数据（持久化到 Checkpoint）
- L3: 历史状态（持久化到独立数据库）
"""

from typing import List, Dict, Any, Optional, TypedDict
from pydantic import BaseModel, Field
from enum import Enum
from app.langgraph_agent.token_budget import SUPERVISOR_MAX_ITERATIONS
from app.core.logging_config import get_logger

logger = get_logger(__name__)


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
    STRUCTURE: 架构期 - 总纲、章纲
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
# 🔥 状态分层架构（基于 2026 最佳实践）
# L0: EphemeralState - 临时状态（不持久化）
# L1: SessionState - 会话状态（持久化到 Checkpoint）
# L2: TaskMetadata - 任务元数据（持久化到 Checkpoint，与 L1 合并到 CoreState）
# L3: HistoricalState - 历史状态（持久化到独立存储）

class EphemeralState(TypedDict, total=False):
    """
    L0: 临时状态 - 不持久化，执行完即丢弃
    
    特点：
    1. 只在当前 LLM 调用中有效
    2. 不写入 Checkpoint
    3. 会话恢复时不需要
    
    用途：
    - LLM 流式输出缓冲
    - 当前思考过程
    - 临时工具调用状态
    """
    current_thought: Optional[str]  # 当前思考
    current_tool: Optional[str]  # 当前执行的工具
    llm_streaming_buffer: str  # LLM 流式输出缓冲
    output_buffer: List[str]  # 输出缓冲区


class StateEvent(TypedDict, total=False):
    """状态变更事件（用于事件溯源）"""
    event_id: str
    event_type: str  # phase_changed, worker_started, scratchpad_updated, etc.
    timestamp: str
    data: Dict[str, Any]


class ScratchpadVersion(TypedDict, total=False):
    """Scratchpad 版本"""
    version: int
    content: str
    created_at: str
    created_by: str  # worker name
    word_count: int


class CoreState(TypedDict, total=False):
    """
    L1+L2: 核心状态 - 会话状态 + 任务元数据（持久化到 Checkpoint）
    
    设计原则:
    1. L1（会话状态）：任务执行的核心数据
    2. L2（任务元数据）：进度、阶段、Worker 信息
    3. 单一数据源，支持中断恢复
    """
    # ==================== L1: 会话状态 ====================
    # 会话标识
    user_id: str  # 6位UUID
    session_id: str
    
    # 输入输出
    user_input: str
    final_output: Optional[str]
    
    # 任务管理
    tasks: List[Dict[str, Any]]  # Task列表
    current_task_index: int
    task_results: Dict[str, Any]  # {task_id: result}
    
    # 推理链
    reasoning_chain: List[Dict[str, Any]]  # ReasoningStep列表
    
    # 上下文
    conversation_history: List[Dict[str, Any]]  # 保留（向后兼容）
    context_data: Dict[str, Any]  # 统一上下文数据
    novel_context: Dict[str, Any]  # NovelContext的字典形式
    
    # 控制
    iteration: int  # 统一的迭代计数
    max_iterations: int
    status: str  # running, completed, failed, needs_clarification
    error: Optional[str]
    
    # 模式管理
    mode: str  # running, completed, failed
    work_mode: str  # WorkMode 枚举值
    phase_summary: str  # 当前阶段摘要（给用户看的）
    
    # ==================== L2: 任务元数据（进度管理）====================
    current_phase: str  # 当前阶段
    progress_percent: int  # 进度百分比 0-100
    awaiting_input: bool  # 是否等待用户输入
    phase_intent: str  # 前瞻性: "下一步做什么"
    scenario: Optional[str]  # 场景类型
    chapter_id: Optional[str]  # 当前操作的章节ID
    current_worker: Optional[str]  # 当前工作的 Worker
    
    # ==================== 🔥 叙事追踪：情绪张力状态（Writing Rule Engine 驱动）====================
    plot_phase: str              # 剧情阶段: exposition/suppression/crisis/release/aftermath
    tension_level: int           # 情绪张力值 1-10
    user_affinity: int           # 角色对用户好感度 0-100
    current_conflict: str        # 当前活跃的矛盾简述
    new_foreshadowing: List[str] # 当前会话中埋下的新伏笔列表
    unresolved_conflict: str     # 当前未解决的矛盾或危机
    character_hidden_state: str  # 角色当前心里真正想的（但没有说出口的内容）
    
    # ==================== 事件溯源（轻量级）====================
    events: List[Dict[str, Any]]  # 状态变更事件日志（最近100条）
    
    # ==================== Supervisor 架构 ====================
    supervisor_history: List[Dict[str, Any]]  # Supervisor 的决策历史
    subagent_results: List[Dict[str, Any]]  # Subagent 结果列表
    worker_instruction: str  # 给 Worker 的指令
    
    # ==================== Scratchpad - 子图↔主图数据交换 ====================
    lore_scratchpad: str           # LoreKeeper 输出（当前版本）
    architect_scratchpad: str      # Architect 输出（当前版本）
    draft_scratchpad: str          # Ghostwriter 输出：初稿/正文（当前版本）
    polisher_scratchpad: str       # Polisher 输出（当前版本）
    ide_editor_scratchpad: Dict[str, Any]  # IDEEditor 输出
    
    # 🔥 Scratchpad 版本管理
    outline_scratchpad_versions: List[Dict[str, Any]]  # 细纲版本历史
    draft_scratchpad_versions: List[Dict[str, Any]]    # 正文版本历史
    polisher_scratchpad_versions: List[Dict[str, Any]] # 润色版本历史
    
    # Plan-and-Execute 一致性校验
    outline_scratchpad: str        # Ghostwriter 输出：章节细纲
    outline_approved: bool         # 细纲是否通过校验
    consistency_feedback: str      # 校验反馈
    
    # 审核相关
    review_status: str  # pending, approved, rejected
    review_feedback: Optional[str]
    
    # 新对话处理
    has_new_conversation: bool
    new_user_input: str
    task_completion_summary: str
    
    # [DEPRECATED] 任务级审核（向后兼容）
    pending_task_review: bool
    pending_task_index: Optional[int]
    task_review_action: Optional[str]

    # 🔥 上下文管理：AutoCompact + 熔断
    compact_failures: int          # 连续压缩失败次数（熔断计数器）
    results_compact_summary: str   # AutoCompact 嫹 subagent_results 生成的摘要


class HistoricalState(TypedDict, total=False):
    """
    L3: 历史状态 - 持久化到独立存储（数据库）
    
    用途：
    1. 任务执行历史查询
    2. 审计和分析
    3. 用户历史记录
    
    注意：不存储在 Checkpoint 中，使用独立的数据库表
    """
    task_id: str  # 任务唯一ID
    session_id: str  # 会话ID
    user_id: str  # 用户ID
    created_at: str  # 创建时间
    completed_at: Optional[str]  # 完成时间
    task_type: str  # 任务类型：query, chapter_creation, etc.
    final_status: str  # 最终状态：completed, failed, cancelled
    final_result: Optional[str]  # 最终结果
    events: List[Dict[str, Any]]  # 完整的事件日志
    metadata: Dict[str, Any]  # 额外元数据


class RuntimeState(TypedDict, total=False):
    """
    运行时状态 - 不持久化，当前执行的控制标志
    
    特点:
    1. 只在当前执行中有效
    2. 会话恢复时重新计算
    3. 不占用 checkpoint 空间
    
    注意：临时数据已移到 EphemeralState（L0）
    """
    # ==================== 控制标志 ====================
    should_continue: bool
    needs_replan: bool
    replan_reason: Optional[str]
    needs_clarification: bool
    intent: Optional[str]  # 当前意图（legacy: chat/query/creation）
    novel_intent: Optional[Dict[str, Any]]  # 🔥 结构化意图（NovelIntent dict，含 action/scope/confidence）
    

    # ==================== Supervisor 架构 ====================
    supervisor_decision: Optional[str]  # Supervisor 决策的下一个 Worker
    current_subagent: Optional[str]  # 当前 Subagent 类型
    
    # ==================== 结构化决策扩展 ====================
    scenario: Optional[str]          # 场景类型
    chapter_meta: Optional[Dict[str, Any]]  # 章节元数据
    context_needs: Optional[List[str]]  # 上下文需求列表
    content_type: Optional[str]       # 内容类型：outline/draft/polish
    writing_spec: Optional[Dict[str, Any]]  # 🔥 结构化写作规格（WritingSpec）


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
    完整的Agent状态 - 四层状态架构
    
    状态分层（基于 2026 最佳实践）：
    - ephemeral (L0): 临时状态，不持久化
    - core (L1+L2): 会话状态 + 任务元数据，持久化到 Checkpoint
    - runtime: 运行时控制标志，不持久化
    - metrics: 性能指标，可选持久化
    
    注意：L3（历史状态）存储在独立数据库，不在此结构中
    """
    ephemeral: EphemeralState  # L0: 临时状态
    core: CoreState  # L1+L2: 核心状态
    runtime: RuntimeState  # 运行时状态
    metrics: MetricsState  # 指标状态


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
    max_iterations: int = SUPERVISOR_MAX_ITERATIONS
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
    
    return AgentState(
        ephemeral=EphemeralState(
            # L0: 临时状态（不持久化）
            current_thought=None,
            current_tool=None,
            llm_streaming_buffer="",
            output_buffer=[],
        ),
        core=CoreState(
            # 会话标识
            user_id=user_id,
            session_id=session_id,
            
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
            
            # L2: 任务元数据
            current_phase="idle",
            progress_percent=0,
            awaiting_input=False,
            phase_intent="",
            scenario=None,
            chapter_id=None,
            current_worker=None,

            # 🔥 叙事追踪：情绪张力状态
            plot_phase="exposition",
            tension_level=3,
            user_affinity=50,
            current_conflict="",
            new_foreshadowing=[],
            unresolved_conflict="",
            character_hidden_state="",

            # 事件溯源（轻量级）
            events=[],
            
            # Supervisor 架构
            supervisor_history=[],
            subagent_results=[],
            worker_instruction="",
            
            # Scratchpad
            lore_scratchpad="",
            architect_scratchpad="",
            draft_scratchpad="",
            polisher_scratchpad="",
            ide_editor_scratchpad={},
            
            # 🔥 Scratchpad 版本管理
            outline_scratchpad_versions=[],
            draft_scratchpad_versions=[],
            polisher_scratchpad_versions=[],
            
            # Plan-and-Execute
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
            task_review_action=None,

            # 🔥 上下文管理 - AutoCompact + 熔断
            compact_failures=0,
            results_compact_summary="",
        ),
        runtime=RuntimeState(
            # 控制标志
            should_continue=True,
            needs_replan=False,
            replan_reason=None,
            needs_clarification=False,
            intent=None,
            
            # Supervisor 架构
            current_subagent=None,
            supervisor_decision=None,
            
            # 结构化决策扩展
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


# ==================== 🔥 状态转换验证 ====================

# Phase 配置（包含默认进度和描述）
PHASE_CONFIG = {
    "idle": {
        "next": ["routing", "gathering_context", "generating_outline", "generating_draft"],
        "progress": 0,
        "description": "空闲状态",
    },
    "routing": {
        "next": ["gathering_context", "generating_outline", "generating_draft", "designing", "completed", "error"],
        "progress": 10,
        "description": "路由决策中",
    },
    "gathering_context": {
        "next": ["generating_outline", "generating_draft", "designing", "polishing", "completed", "error"],
        "progress": 20,
        "description": "收集上下文",
    },
    "generating_outline": {
        "next": ["awaiting_outline_review", "gathering_context", "error"],
        "progress": 30,
        "description": "生成细纲",
    },
    "awaiting_outline_review": {
        "next": ["generating_draft", "generating_outline", "completed", "error"],
        "progress": 35,
        "description": "等待细纲审核",
    },
    "generating_draft": {
        "next": ["polishing", "applying", "completed", "error"],
        "progress": 60,
        "description": "生成正文",
    },
    "designing": {
        "next": ["generating_outline", "generating_draft", "completed", "error"],
        "progress": 40,
        "description": "设计大纲",
    },
    "polishing": {
        "next": ["applying", "completed", "error"],
        "progress": 80,
        "description": "润色文本",
    },
    "applying": {
        "next": ["completed", "error"],
        "progress": 90,
        "description": "应用变更",
    },
    "completed": {
        "next": ["idle", "routing"],
        "progress": 100,
        "description": "已完成",
    },
    "error": {
        "next": ["idle", "routing", "gathering_context", "generating_outline"],
        "progress": 0,
        "description": "错误状态",
    },
}

# 合法的状态转换表（从 PHASE_CONFIG 生成）
VALID_PHASE_TRANSITIONS = {
    phase: config["next"]
    for phase, config in PHASE_CONFIG.items()
}


class InvalidPhaseTransitionError(Exception):
    """非法状态转换异常"""
    pass


# Phase 转换钩子（可选）
_phase_transition_hooks = {
    "before": [],  # List[Callable[[str, str, AgentState], None]]
    "after": [],   # List[Callable[[str, str, AgentState], None]]
}


def register_phase_transition_hook(hook_type: str, callback: callable):
    """
    注册 Phase 转换钩子
    
    Args:
        hook_type: "before" 或 "after"
        callback: 回调函数 (from_phase, to_phase, state) -> None
    
    示例：
        def log_transition(from_phase, to_phase, state):
            print(f"Phase 转换: {from_phase} → {to_phase}")
        
        register_phase_transition_hook("after", log_transition)
    """
    if hook_type in _phase_transition_hooks:
        _phase_transition_hooks[hook_type].append(callback)


def _trigger_phase_hooks(hook_type: str, from_phase: str, to_phase: str, state: AgentState):
    """触发 Phase 转换钩子"""
    for hook in _phase_transition_hooks.get(hook_type, []):
        try:
            hook(from_phase, to_phase, state)
        except Exception as e:
            logger.error(f"❌ Phase 钩子执行失败 ({hook_type}): {e}")


def is_valid_phase_transition(from_phase: str, to_phase: str) -> bool:
    """检查状态转换是否合法"""
    if from_phase == to_phase:
        return True  # 允许保持当前状态
    
    allowed_transitions = VALID_PHASE_TRANSITIONS.get(from_phase, [])
    return to_phase in allowed_transitions


# ==================== 🔥 智能进度计算 ====================

# 任务进度权重配置
TASK_PROGRESS_WEIGHTS = {
    "simple_query": {
        "routing": 10,
        "gathering_context": 80,
        "completed": 100,
    },
    "chapter_creation": {
        "routing": 5,
        "gathering_context": 10,
        "generating_outline": 20,
        "awaiting_outline_review": 25,
        "generating_draft": 60,
        "polishing": 80,
        "applying": 95,
        "completed": 100,
    },
    "chapter_rewrite": {
        "routing": 5,
        "gathering_context": 15,
        "generating_outline": 25,
        "awaiting_outline_review": 30,
        "generating_draft": 70,
        "polishing": 85,
        "applying": 95,
        "completed": 100,
    },
    "outline_design": {
        "routing": 10,
        "gathering_context": 20,
        "designing": 70,
        "completed": 100,
    },
    "polish_only": {
        "routing": 10,
        "gathering_context": 20,
        "polishing": 80,
        "applying": 95,
        "completed": 100,
    },
}


def detect_task_type(core: Dict[str, Any]) -> str:
    """
    检测任务类型
    
    Args:
        core: CoreState 字典
    
    Returns:
        任务类型：simple_query, chapter_creation, chapter_rewrite, outline_design, polish_only
    """
    user_input = core.get("user_input", "").lower()
    scenario = core.get("scenario", "")
    
    # 检测场景类型
    if scenario == "entity_query" or scenario == "relation_query" or scenario == "plot_query":
        return "simple_query"
    elif scenario == "outline_design":
        return "outline_design"
    elif scenario == "polish":
        return "polish_only"
    elif scenario == "rewrite":
        return "chapter_rewrite"
    elif scenario == "continuation" or "写" in user_input or "续写" in user_input:
        return "chapter_creation"
    
    # 降级：根据用户输入判断
    if any(kw in user_input for kw in ["查询", "查", "什么", "谁", "哪里", "为什么"]):
        return "simple_query"
    elif any(kw in user_input for kw in ["大纲", "结构", "设计"]):
        return "outline_design"
    elif any(kw in user_input for kw in ["润色", "优化", "修改"]):
        return "polish_only"
    elif any(kw in user_input for kw in ["重写", "改写"]):
        return "chapter_rewrite"
    else:
        return "chapter_creation"


def calculate_smart_progress(state: AgentState) -> int:
    """
    智能计算任务进度
    
    考虑因素：
    1. 任务类型（不同任务类型有不同的进度权重）
    2. 当前 Phase
    3. 子任务进度（如正文生成的字数）
    
    Returns:
        进度百分比 (0-100)
    """
    core = state["core"]
    current_phase = core.get("current_phase", "idle")
    
    # 检测任务类型
    task_type = detect_task_type(core)
    
    # 获取进度权重
    weights = TASK_PROGRESS_WEIGHTS.get(task_type, TASK_PROGRESS_WEIGHTS["chapter_creation"])
    base_progress = weights.get(current_phase, PHASE_CONFIG.get(current_phase, {}).get("progress", 0))
    
    # 🔥 考虑子任务进度
    if current_phase == "generating_draft":
        draft = core.get("draft_scratchpad", "")
        if draft:
            # 假设目标字数 3000
            target_words = 3000
            current_words = len(draft)
            word_progress = min(current_words / target_words, 1.0)
            
            # 在基础进度上叠加子进度（20% 权重）
            next_phase_progress = weights.get("polishing", 80)
            sub_progress = word_progress * (next_phase_progress - base_progress) * 0.5
            return int(base_progress + sub_progress)
    
    elif current_phase == "polishing":
        polished = core.get("polisher_scratchpad", "")
        if polished:
            # 润色进度：假设润色完成度
            draft = core.get("draft_scratchpad", "")
            if draft:
                polish_ratio = len(polished) / len(draft) if len(draft) > 0 else 1.0
                polish_ratio = min(polish_ratio, 1.0)
                
                next_phase_progress = weights.get("applying", 95)
                sub_progress = polish_ratio * (next_phase_progress - base_progress) * 0.5
                return int(base_progress + sub_progress)
    
    return base_progress


# ==================== 🔥 Scratchpad 版本管理 ====================

def add_scratchpad_version(
    state: AgentState,
    key: str,
    content: str,
    created_by: str = "unknown"
) -> AgentState:
    """
    添加 Scratchpad 版本
    
    Args:
        state: 当前状态
        key: scratchpad 键名（outline_scratchpad, draft_scratchpad, polisher_scratchpad）
        content: 内容
        created_by: 创建者（worker 名称）
    
    Returns:
        更新后的状态
    """
    from datetime import datetime
    
    version_key = f"{key}_versions"
    versions = list(state["core"].get(version_key, []))
    
    # 创建新版本
    new_version = {
        "version": len(versions) + 1,
        "content": content,
        "created_at": datetime.now().isoformat(),
        "created_by": created_by,
        "word_count": len(content),
    }
    
    versions.append(new_version)
    
    # 限制版本数量（保留最近 10 个版本）
    if len(versions) > 10:
        versions = versions[-10:]
        # 重新编号
        for i, v in enumerate(versions):
            v["version"] = i + 1
    
    # 更新状态
    return update_core(state, **{
        key: content,  # 更新当前版本
        version_key: versions,  # 更新版本历史
    })


def get_scratchpad_version(
    state: AgentState,
    key: str,
    version: int
) -> Optional[str]:
    """
    获取指定版本的 Scratchpad 内容
    
    Args:
        state: 当前状态
        key: scratchpad 键名
        version: 版本号
    
    Returns:
        内容，如果版本不存在则返回 None
    """
    version_key = f"{key}_versions"
    versions = state["core"].get(version_key, [])
    
    for v in versions:
        if v.get("version") == version:
            return v.get("content")
    
    return None


def rollback_scratchpad(
    state: AgentState,
    key: str,
    version: int
) -> AgentState:
    """
    回滚 Scratchpad 到指定版本
    
    Args:
        state: 当前状态
        key: scratchpad 键名
        version: 目标版本号
    
    Returns:
        更新后的状态
    """
    content = get_scratchpad_version(state, key, version)
    if content is None:
        logger.warning(f"⚠️ 版本不存在: {key} v{version}")
        return state
    
    logger.info(f"🔄 回滚 {key} 到版本 {version}")
    return update_core(state, **{key: content})


# ==================== 🔥 Scratchpad 与 Phase 自动同步 ====================

def sync_phase_with_scratchpad(state: AgentState, updates: dict) -> dict:
    """
    根据 Scratchpad 更新自动同步 Phase
    
    规则：
    - outline_scratchpad 有内容 → current_phase = "outline_completed"
    - draft_scratchpad 有内容 → current_phase = "draft_completed"
    - polisher_scratchpad 有内容 → current_phase = "polishing_completed"
    - ide_editor_scratchpad.success = True → current_phase = "completed"
    """
    core = state["core"]
    
    # 检查是否有 scratchpad 更新
    if "outline_scratchpad" in updates and updates["outline_scratchpad"]:
        # 细纲完成，但还需要审核
        if "current_phase" not in updates:
            updates["current_phase"] = "awaiting_outline_review"
            updates["progress_percent"] = 35
    
    elif "draft_scratchpad" in updates and updates["draft_scratchpad"]:
        # 正文完成
        if "current_phase" not in updates:
            updates["current_phase"] = "generating_draft"  # 保持在 generating_draft
            updates["progress_percent"] = 70
    
    elif "polisher_scratchpad" in updates and updates["polisher_scratchpad"]:
        # 润色完成
        if "current_phase" not in updates:
            updates["current_phase"] = "polishing"  # 保持在 polishing
            updates["progress_percent"] = 85
    
    elif "ide_editor_scratchpad" in updates:
        ide_result = updates["ide_editor_scratchpad"]
        if isinstance(ide_result, dict) and ide_result.get("success"):
            # 文件写入成功
            if "current_phase" not in updates:
                updates["current_phase"] = "completed"
                updates["progress_percent"] = 100
    
    return updates


# ==================== 状态更新辅助函数 ====================

def update_core(state: AgentState, strict_mode: bool = False, **updates) -> AgentState:
    """
    更新core状态（带状态转换验证 + Scratchpad 同步 + 事件溯源）
    
    Args:
        state: 当前状态
        strict_mode: 严格模式（True=抛异常，False=记录警告）
        **updates: 要更新的字段
    
    功能：
    1. 自动验证 phase 转换是否合法
    2. 根据 scratchpad 更新自动同步 phase
    3. 自动设置默认进度（如果未指定）
    4. 触发 before/after 钩子
    5. 记录状态变更事件（事件溯源）
    """
    import uuid
    from datetime import datetime
    
    # 🔥 Scratchpad 与 Phase 自动同步
    updates = sync_phase_with_scratchpad(state, updates)
    
    # 🔥 事件溯源：记录状态变更事件
    events = list(state["core"].get("events", []))
    
    # 🔥 验证 phase 转换
    if "current_phase" in updates:
        old_phase = state["core"].get("current_phase", "idle")
        new_phase = updates["current_phase"]
        
        # 触发 before 钩子
        _trigger_phase_hooks("before", old_phase, new_phase, state)
        
        if not is_valid_phase_transition(old_phase, new_phase):
            msg = (
                f"非法状态转换: {old_phase} → {new_phase}，"
                f"允许的转换: {VALID_PHASE_TRANSITIONS.get(old_phase, [])}"
            )
            if strict_mode:
                raise InvalidPhaseTransitionError(msg)
            else:
                logger.warning(f"⚠️ {msg}")
        
        # 🔥 自动设置默认进度（如果未指定）
        if "progress_percent" not in updates:
            # 使用智能进度计算
            temp_state = {
                **state,
                "core": {**state["core"], **updates}
            }
            smart_progress = calculate_smart_progress(temp_state)
            updates["progress_percent"] = smart_progress
            logger.debug(f"📊 智能进度计算: {new_phase} → {smart_progress}%")
        
        # 🔥 记录 phase_changed 事件
        events.append({
            "event_id": str(uuid.uuid4()),
            "event_type": "phase_changed",
            "timestamp": datetime.now().isoformat(),
            "data": {
                "from": old_phase,
                "to": new_phase,
                "progress": updates.get("progress_percent", state["core"].get("progress_percent", 0)),
            }
        })
    
    # 🔥 记录 worker_started 事件
    if "current_worker" in updates and updates["current_worker"]:
        events.append({
            "event_id": str(uuid.uuid4()),
            "event_type": "worker_started",
            "timestamp": datetime.now().isoformat(),
            "data": {
                "worker": updates["current_worker"],
                "instruction": updates.get("worker_instruction", ""),
            }
        })
    
    # 🔥 记录 scratchpad_updated 事件 + 版本管理
    scratchpad_keys = ["outline_scratchpad", "draft_scratchpad", "polisher_scratchpad"]
    for key in scratchpad_keys:
        if key in updates and updates[key]:
            # 记录事件
            events.append({
                "event_id": str(uuid.uuid4()),
                "event_type": "scratchpad_updated",
                "timestamp": datetime.now().isoformat(),
                "data": {
                    "key": key,
                    "size": len(updates[key]) if isinstance(updates[key], str) else 0,
                }
            })
            
            # 🔥 版本管理：自动创建版本
            version_key = f"{key}_versions"
            versions = list(state["core"].get(version_key, []))
            
            new_version = {
                "version": len(versions) + 1,
                "content": updates[key],
                "created_at": datetime.now().isoformat(),
                "created_by": state["core"].get("current_worker", "unknown"),
                "word_count": len(updates[key]) if isinstance(updates[key], str) else 0,
            }
            
            versions.append(new_version)
            
            # 限制版本数量（保留最近 10 个版本）
            if len(versions) > 10:
                versions = versions[-10:]
                # 重新编号
                for i, v in enumerate(versions):
                    v["version"] = i + 1
            
            updates[version_key] = versions
    
    # 🔥 限制事件数量（保留最近 100 条）
    if len(events) > 100:
        events = events[-100:]
    
    updates["events"] = events
    
    # 更新状态
    new_state = {
        **state,
        "core": {**state["core"], **updates}
    }
    
    # 触发 after 钩子
    if "current_phase" in updates:
        _trigger_phase_hooks("after", old_phase, new_phase, new_state)
    
    return new_state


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
