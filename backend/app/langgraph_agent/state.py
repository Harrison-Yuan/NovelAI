

from typing import List, Dict, Any, Optional, TypedDict
from pydantic import BaseModel, Field
from app.core.logging_config import get_logger

logger = get_logger(__name__)


# ==================== Pydantic模型(用于验证) ====================

class NovelContext(BaseModel):
    """小说上下文信息

    ⚠️ 这两个字段之外**别再往回补**。此前它还挂着
    `current_position` / `selected_text` / `characters` / `outline` / `worldbuilding` /
    `writing_style` / `novel_genre` / `model` 八个字段，全部经 `runtime.py` 从
    `context_data` 逐轮赋值 —— 而：

    · **零读者**：`novel_context` 全仓只有两处取值（`providers/builtin.py:588` 与 `:610`），
      读的都是 `current_chapter`。
    · **零产地**：前端每轮发的 `context` 只有 `session_id` / `work_id` /
      `current_chapter` / `model`（`ChatPanel.tsx:329-334`）；`writing_style` 那一族住在
      `Work` SQL 表上，而 `api/router.py` **从没挂过 works 路由**，
      `WorkCreate` / `WorkResponse` 零 import ⇒ 作者没有任何地方能填它。

    所以这不是"作者填了而 agent 没看见"，是**一条早就断掉的旧通路还在每轮搬运 None**。
    它与已删的 `plot_phase` 段同族（`docs/harness-alignment.md`：挂载等于每轮对每本书
    宣称一件没有产地的事）。那些事实现在各在自己的家里，且都有产地：
    设定/人物/矛盾/大纲 → 文件层世界圣经（`foundation` / `outline_context` 两段）；
    文风 → 由现稿量出来的 `style_baseline` 段；选中文字 → 前端选区不走后端状态；
    用哪个模型 → `get_worker_model()`（界面那一格经 `PUT /api/model-config/default` 落盘）。
    """
    user_id: str = Field(..., description="用户ID（自建账号 Integer 主键的字符串形式）")
    current_chapter: Optional[str] = Field(
        None,
        description="当前章节标识 = 规范形态 chapter_%05d（如 chapter_00042），"
                    "不是文件名 stem、也不是第几章",
    )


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
    status: str  # running, completed, failed
    error: Optional[str]

    # ==================== L2: 任务元数据（进度管理）====================
    current_phase: str  # 当前阶段
    progress_percent: int  # 进度百分比 0-100
    awaiting_input: bool  # 是否等待用户输入
    phase_intent: str  # 前瞻性: "下一步做什么"
    scenario: Optional[str]  # 场景类型

    # ==================== 叙事追踪：已整块删除 ====================
    # 这里曾有 7 个字段（plot_phase / tension_level / user_affinity /
    # current_conflict / new_foreshadowing / unresolved_conflict /
    # character_hidden_state），是旧 Writing Rule Engine 的遗产。
    # 删它们的理由不是"没人用所以可惜"，而是**它们会造假**：
    # `plot_phase_section` 读的就是这 7 个，而全仓唯一的写入点是
    # `create_initial_state` 里的一组常量（exposition / 张力 3 / 好感度 50 / 其余空）。
    # 于是那段一旦挂载，就是每轮对每一本书宣称"当前处于铺垫期、角色好感度 50/100"——
    # 一句永远不存在数据来源、却永远以事实口吻出现在上下文里的话。
    # 「注册 ≠ 挂载」有两种坏法：挂上没人写的段（这次），和写了没人挂的段（quality_debt）。
    # 判据是同一个：**一段注入必须有一个真的生产者**。

    # ==================== 事件溯源（轻量级）====================
    # 已废弃：事件溯源随 SqliteCheckpointer 退役移除（无消费方）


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
) -> AgentState:
    """
    创建初始状态
    
    Args:
        user_input: 用户输入
        user_id: 用户ID
        session_id: 会话ID
        context: 小说上下文
        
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
            status="running",
            error=None,

            # L2: 任务元数据
            current_phase="idle",
            progress_percent=0,
            awaiting_input=False,
            phase_intent="",
            scenario=None,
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

