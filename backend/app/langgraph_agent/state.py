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
from app.langgraph_agent.token_budget import SUPERVISOR_MAX_ITERATIONS
from app.core.logging_config import get_logger

logger = get_logger(__name__)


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

    已收敛为单核 Agent 所需的最小字段集：
    旧的 Supervisor/Worker 多子图字段（scratchpad、任务审核、Supervisor 决策等）
    均已移除，对话上下文完全由 conversation_history 消息链承载。
    """
    # ==================== L1: 会话状态 ====================
    # 会话标识
    user_id: str  # 6位UUID
    session_id: str

    # 输入输出
    user_input: str
    final_output: Optional[str]

    # 上下文（LLM 消息链为唯一事实源）
    conversation_history: List[Dict[str, Any]]  # 跨轮透传的消息链（含 tool 消息）
    context_data: Dict[str, Any]  # 统一上下文数据
    novel_context: Dict[str, Any]  # NovelContext的字典形式

    # 控制
    iteration: int  # 统一的迭代计数
    max_iterations: int
    status: str  # running, completed, failed
    error: Optional[str]

    # ==================== L2: 任务元数据（进度管理）====================
    current_phase: str  # 当前阶段
    progress_percent: int  # 进度百分比 0-100
    awaiting_input: bool  # 是否等待用户输入
    phase_intent: str  # 前瞻性: "下一步做什么"
    scenario: Optional[str]  # 场景类型
    chapter_id: Optional[str]  # 当前操作的章节ID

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

    # ==================== 结果记录 ====================
    subagent_results: List[Dict[str, Any]]  # 本轮执行结果摘要（跨会话记忆/快照使用）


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

            # 上下文（消息链为唯一事实源）
            conversation_history=[],
            context_data={},
            novel_context=context_dict,

            # 控制
            iteration=0,
            max_iterations=max_iterations,
            status="running",
            error=None,

            # L2: 任务元数据
            current_phase="idle",
            progress_percent=0,
            awaiting_input=False,
            phase_intent="",
            scenario=None,
            chapter_id=None,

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

            # 结果记录（跨会话记忆/快照使用）
            subagent_results=[],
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


# ==================== 状态更新辅助函数 ====================

def update_core(state: AgentState, strict_mode: bool = False, **updates) -> AgentState:
    """
    更新core状态（带状态转换验证 + 事件溯源）

    Args:
        state: 当前状态
        strict_mode: 严格模式（True=抛异常，False=记录警告）
        **updates: 要更新的字段

    功能：
    1. 自动验证 phase 转换是否合法
    2. 触发 before/after 钩子
    3. 记录状态变更事件（事件溯源）
    """
    import uuid
    from datetime import datetime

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

