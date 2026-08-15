

from typing import List, Dict, Any, Optional, TypedDict
from pydantic import BaseModel, Field
from app.langgraph_agent.token_budget import SUPERVISOR_MAX_ITERATIONS
from app.core.logging_config import get_logger

logger = get_logger(__name__)


# ==================== Pydantic模型(用于验证) ====================

class NovelContext(BaseModel):
    """小说上下文信息"""
    user_id: str = Field(..., description="用户ID（自建账号 Integer 主键的字符串形式）")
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
    # 已废弃：事件溯源随 SqliteCheckpointer 退役移除（无消费方）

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
    ⚠️ 已废弃：RuntimeState 已移除。

    旧 Supervisor 架构的运行时控制标志（should_continue/needs_replan/
    supervisor_decision/current_subagent/intent/scenario/writing_spec 等）
    在单核循环中不再需要——决策完全由 conversation_history 消息链承载，
    运行时控制由 agent_node 内的局部变量完成。

    保留类定义仅为兼容历史 checkpoint 中可能残留的 runtime 键，
    不写入新状态。
    """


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
    - metrics: 性能指标，可选持久化
    
    注意：L3（历史状态）存储在独立数据库，不在此结构中
    """
    ephemeral: EphemeralState  # L0: 临时状态
    core: CoreState  # L1+L2: 核心状态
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

            # 结果记录（跨会话记忆/快照使用）
            subagent_results=[],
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

def update_core(state: AgentState, strict_mode: bool = False, **updates) -> AgentState:
    """
    更新 core 状态（纯字段合并）

    Args:
        state: 当前状态
        strict_mode: 保留参数（兼容），不再使用
        **updates: 要更新的字段

    🔥 架构变更：事件溯源已随 SqliteCheckpointer 退役移除，
    本函数仅做 core 字段合并。
    """
    return {
        **state,
        "core": {**state["core"], **updates}
    }

