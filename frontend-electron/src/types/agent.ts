/**
 * SSE 事件类型定义
 * 
 * 🔥 三阶段模式：PLANNING → EXECUTION → REVIEW
 */

// ==================== 三阶段工作模式 ====================

/**
 * 三阶段工作模式
 * 
 * PLANNING: 分析需求、生成计划（需用户确认）
 * EXECUTION: 执行任务（自动执行，不中断）
 * REVIEW: 审核结果（需用户确认）
 * IDLE: 空闲/等待用户输入
 */
export type WorkMode = 'planning' | 'execution' | 'review' | 'idle';

// ==================== 事件类型 ====================

export type SSEEventType =
    // Status Stream
    | 'status'
    // Plan Stream
    | 'plan_generated'
    | 'plan_approved'
    // Task Review Stream
    | 'task_progress'
    | 'task_review_request'
    // 🔥 Result Review (EXECUTION 完成后)
    | 'result_review_request'
    | 'task_complete'
    // Main Agent Events (战略层)
    | 'main:session_start'
    | 'main:plan_generated'
    | 'main:plan_approved'
    | 'main:step_start'
    | 'main:step_complete'
    | 'main:all_steps_done'
    | 'main:final_result'
    | 'main:session_end'
    // Subagent Events (战术层)
    | 'subagent_start'
    | 'subagent_end'
    | 'sub:start'
    | 'sub:thinking'
    | 'sub:tool_start'
    | 'sub:tool_result'
    | 'sub:iteration'
    | 'sub:result'
    | 'sub:end'
    // Thought Stream
    | 'internal_thought'
    // Content Stream
    | 'content'
    // Control Stream
    | 'session_end'
    | 'error'
    | 'cancelled'
    | 'error_recovered'
    // 其他事件
    | 'mode_change'
    | 'thinking_step'
    | 'progress'
    | 'planning'
    | 'tool_start'
    | 'tool_result'
    | 'task_block'
    | 'stage_summary'
    | 'task_card'
    | 'task_boundary'
    | 'execution_block'
    | 'subagent_progress'
    | 'step_result_content';  // 🔥 步骤结果 Markdown 内容

// ==================== 事件数据结构 ====================

// Plan Stream
export interface PlanStep {
    step_id: string;
    description: string;
    type: 'architect' | 'lore_keeper' | 'ghostwriter' | 'polisher';
    objective: string;
}

export interface PlanGeneratedEvent {
    type: 'plan_generated';
    plan: PlanStep[];
    reasoning?: string;
    requires_approval: boolean;
    timestamp: string;
}

export interface PlanApprovedEvent {
    type: 'plan_approved';
    approved: boolean;
    modified: boolean;
    timestamp: string;
}

// Task Review Stream (🔥 新增)
export interface TaskProgressEvent {
    type: 'task_progress';
    step_index: number;
    step_id: string;
    description: string;
    total_steps: number;
    percentage: number;
    timestamp: string;
}

export interface TaskReviewRequestEvent {
    type: 'task_review_request';
    step_index: number;
    step: {
        step_id: string;
        description: string;
        type: string;
        objective: string;
    };
    result: {
        success: boolean;
        summary: string;
        error?: string;
    };
    progress: {
        completed: number;
        total: number;
        percentage: number;
    };
    review_reason: string;
    options: Array<{
        id: string;
        label: string;
    }>;
    timestamp: string;
}

// 🔥 Result Review (EXECUTION 完成后)
export interface ResultReviewRequestEvent {
    type: 'result_review_request';
    phase: 'review';
    total_steps: number;
    success_count: number;
    fail_count: number;
    results: Array<{
        step: number;
        type: string;
        success: boolean;
        summary: string;
    }>;
    preview: string;
    options: Array<{
        id: string;
        label: string;
        description?: string;
    }>;
    timestamp: string;
}

export interface TaskCompleteEvent {
    type: 'task_complete';
    success: boolean;
    summary: string;
    applied_changes?: number;
    timestamp: string;
}

// Thought Stream
export interface SubagentStartEvent {
    type: 'subagent_start';
    subagent_type: string;
    subagent_display: string;
    objective: string;
    step_id: string;
    timestamp: string;
}

export interface SubagentEndEvent {
    type: 'subagent_end';
    subagent_type: string;
    success: boolean;
    summary: string;
    timestamp: string;
}

export interface InternalThoughtEvent {
    type: 'internal_thought';
    subagent: string;
    thought_type: string;
    content?: string;
    delta?: string;
    timestamp: string;
}

// 🔥 步骤结果 Markdown 内容（让用户看到具体查询/生成结果）
export interface StepResultContentEvent {
    type: 'step_result_content';
    step_index: number;
    step_type: 'query' | 'generation' | 'editing' | 'consistency';
    objective: string;
    success: boolean;
    content: string;       // Markdown 格式的详细结果
    content_type: 'markdown';
    timestamp?: string;
}

export interface SubagentToolStartEvent {
    type: 'sub:tool_start';
    tool_name: string;
    tool_display_name: string;
    args?: Record<string, any>;
    timestamp: string;
}

export interface SubagentToolResultEvent {
    type: 'sub:tool_result';
    tool_name: string;
    success: boolean;
    result_summary?: string;
    duration_ms?: number;
    timestamp: string;
}

export interface ErrorEvent {
    type: 'error';
    error: string;
    timestamp: string;
}

export interface SessionEndEvent {
    type: 'session_end';
    tokens_used?: number;
    prompt_tokens?: number;
    completion_tokens?: number;
    cache_hit_tokens?: number;
    cache_miss_tokens?: number;
    cache_hit_rate?: number;
    tokens_saved?: number;
    timestamp: string;
}

// Status Stream
export interface StatusEvent {
    type: 'status';
    phase: 'analyzing' | 'planning' | 'executing' | 'reviewing' | 'generating';
    message: string;
    timestamp: string;
}

// 🔥 三阶段模式变更事件
export interface ModeChangeEvent {
    type: 'mode_change';
    mode: WorkMode;
    reason?: string;
    timestamp: string;
}

// Content Stream
export interface ContentEvent {
    type: 'content';
    delta: string;
    index?: number;
    timestamp: string;
}

// Main Agent Events (战略层)
export interface MainStepStartEvent {
    type: 'main:step_start';
    step_index: number;
    step_name: string;
    total_steps: number;
    timestamp: string;
}

export interface MainStepCompleteEvent {
    type: 'main:step_complete';
    step_index: number;
    step_name: string;
    result_summary: string;
    duration_ms?: number;
    timestamp: string;
}

export interface MainAllStepsDoneEvent {
    type: 'main:all_steps_done';
    total_steps: number;
    timestamp: string;
}

// 其他事件类型（暂时忽略，不影响核心功能）
export interface GenericEvent {
    type: string;
    timestamp: string;
    [key: string]: any;
}

// Control Stream
export interface CancelledEvent {
    type: 'cancelled';
    reason: string;
    timestamp: string;
}

export interface ErrorRecoveredEvent {
    type: 'error_recovered';
    strategy: string;
    message: string;
    timestamp: string;
}

export type SSEEvent =
    | StatusEvent
    | PlanGeneratedEvent
    | PlanApprovedEvent
    | TaskProgressEvent
    | TaskReviewRequestEvent
    | ResultReviewRequestEvent  // 🔥 新增
    | TaskCompleteEvent         // 🔥 新增
    | SubagentStartEvent
    | SubagentEndEvent
    | InternalThoughtEvent
    | SubagentToolStartEvent
    | SubagentToolResultEvent
    | ContentEvent
    | MainStepStartEvent
    | MainStepCompleteEvent
    | MainAllStepsDoneEvent
    | CancelledEvent
    | ErrorRecoveredEvent
    | ErrorEvent
    | SessionEndEvent
    | GenericEvent;

// ==================== Agent 状态 ====================

export interface AgentState {
    // 🔥 三阶段工作模式
    workMode: WorkMode;
    phaseSummary: string;

    // Status Stream
    currentPhase: string | null;
    currentPhaseMessage: string | null;

    // Plan Stream
    generatedPlan: PlanStep[] | null;
    waitingForApproval: boolean;
    planApproved: boolean;

    // 🔥 [DEPRECATED] Task Review - 三阶段模式下不再使用
    currentTaskProgress: {
        step_index: number;
        description: string;
        percentage: number;
    } | null;
    /** @deprecated 三阶段模式下不再逐步审核 */
    waitingForTaskReview: boolean;
    /** @deprecated 三阶段模式下不再逐步审核 */
    taskReviewRequest: TaskReviewRequestEvent | null;

    // Execution Steps
    executionSteps: ExecutionStepLog[];
    totalSteps: number;

    // Thought Stream
    subagentLogs: SubagentLog[];
    internalThoughts: ThoughtLog[];
    toolCalls: ToolCallLog[];

    // Content Stream
    content: string;

    // Token Statistics
    tokenStats: {
        tokens_used: number;
        prompt_tokens: number;
        completion_tokens: number;
        cache_hit_tokens: number;
        cache_miss_tokens: number;
        cache_hit_rate: number;
        tokens_saved: number;
    } | null;

    // Error
    error: string | null;

    // 完成状态
    isComplete: boolean;

    // 🔥 结果审核 (REVIEW 阶段)
    resultReviewRequest: ResultReviewRequestEvent | null;
    waitingForResultReview: boolean;
    taskComplete: TaskCompleteEvent | null;
}

// 🔥 执行步骤日志
export interface ExecutionStepLog {
    step_index: number;
    step_name: string;
    status: 'pending' | 'running' | 'completed' | 'failed';
    result_summary?: string;
    duration_ms?: number;
    startTime?: string;
    endTime?: string;
}

// 数据结构
export interface SubagentLog {
    step_id: string;
    subagent_type: string;
    subagent_display: string;
    objective: string;
    status: 'running' | 'success' | 'failed';
    summary?: string;
    startTime: string;
    endTime?: string;
}

export interface ThoughtLog {
    id: string;
    subagent: string;
    thought_type: string;
    content: string;
    timestamp: string;
}

export interface ToolCallLog {
    id: string;
    tool_name: string;
    tool_display_name: string;
    args?: Record<string, any>;
    status: 'running' | 'success' | 'failed';
    result_summary?: string;
    duration_ms?: number;
    startTime: string;
    endTime?: string;
}

// ==================== 初始状态 ====================

export const initialAgentState: AgentState = {
    // 🔥 三阶段工作模式
    workMode: 'idle',
    phaseSummary: '',

    currentPhase: null,
    currentPhaseMessage: null,
    generatedPlan: null,
    waitingForApproval: false,
    planApproved: false,
    currentTaskProgress: null,
    waitingForTaskReview: false,
    taskReviewRequest: null,
    executionSteps: [],
    totalSteps: 0,
    subagentLogs: [],
    internalThoughts: [],
    toolCalls: [],
    content: '',
    tokenStats: null,
    error: null,
    isComplete: false,
    // 🔥 结果审核
    resultReviewRequest: null,
    waitingForResultReview: false,
    taskComplete: null,
};

// ==================== 状态 Reducer ====================

export type AgentAction =
    | { type: 'STATUS'; event: StatusEvent }
    | { type: 'MODE_CHANGE'; event: ModeChangeEvent }  // 🔥 三阶段模式
    | { type: 'PLAN_GENERATED'; event: PlanGeneratedEvent }
    | { type: 'PLAN_APPROVED'; event: PlanApprovedEvent }
    | { type: 'TASK_PROGRESS'; event: TaskProgressEvent }
    | { type: 'TASK_REVIEW_REQUEST'; event: TaskReviewRequestEvent }
    | { type: 'MAIN_STEP_START'; event: MainStepStartEvent }
    | { type: 'MAIN_STEP_COMPLETE'; event: MainStepCompleteEvent }
    | { type: 'MAIN_ALL_STEPS_DONE'; event: MainAllStepsDoneEvent }
    | { type: 'SUBAGENT_START'; event: SubagentStartEvent }
    | { type: 'SUBAGENT_END'; event: SubagentEndEvent }
    | { type: 'INTERNAL_THOUGHT'; event: InternalThoughtEvent }
    | { type: 'TOOL_START'; event: SubagentToolStartEvent }
    | { type: 'TOOL_RESULT'; event: SubagentToolResultEvent }
    | { type: 'CONTENT'; event: ContentEvent }
    | { type: 'CANCELLED'; event: CancelledEvent }
    | { type: 'ERROR_RECOVERED'; event: ErrorRecoveredEvent }
    | { type: 'ERROR'; event: ErrorEvent }
    | { type: 'SESSION_END'; event: SessionEndEvent }
    | { type: 'RESET' }
    | { type: 'APPEND_CONTENT'; payload: string }
    // 🔥 结果审核事件
    | { type: 'RESULT_REVIEW_REQUEST'; event: ResultReviewRequestEvent }
    | { type: 'TASK_COMPLETE'; event: TaskCompleteEvent }
    // 🔥 步骤结果 Markdown 内容
    | { type: 'STEP_RESULT_CONTENT'; event: StepResultContentEvent };

export function agentReducer(state: AgentState, action: AgentAction): AgentState {
    switch (action.type) {
        case 'STATUS':
            return {
                ...state,
                currentPhase: action.event.phase,
                currentPhaseMessage: action.event.message,
            };

        // 🔥 三阶段模式变更
        case 'MODE_CHANGE':
            return {
                ...state,
                workMode: action.event.mode,
                phaseSummary: action.event.reason || '',
            };

        case 'PLAN_GENERATED':
            return {
                ...state,
                generatedPlan: action.event.plan,
                waitingForApproval: action.event.requires_approval,
                planApproved: false,
                // 🔥 初始化执行步骤（所有步骤初始状态为 pending）
                totalSteps: action.event.plan.length,
                executionSteps: action.event.plan.map((step, index) => ({
                    step_index: index,
                    step_name: step.description,
                    status: 'pending' as const,
                })),
                // 🔥 清除状态提示（计划已生成）
                currentPhase: null,
                currentPhaseMessage: null,
            };

        case 'PLAN_APPROVED':
            return {
                ...state,
                waitingForApproval: false,
                planApproved: action.event.approved,
            };

        case 'TASK_PROGRESS':
            return {
                ...state,
                currentTaskProgress: {
                    step_index: action.event.step_index,
                    description: action.event.description,
                    percentage: action.event.percentage,
                },
            };

        case 'TASK_REVIEW_REQUEST':
            return {
                ...state,
                waitingForTaskReview: true,
                taskReviewRequest: action.event,
                currentTaskProgress: null,
            };

        case 'MAIN_STEP_START': {
            const stepIndex = action.event.step_index;
            const updatedSteps = [...state.executionSteps];

            if (updatedSteps[stepIndex]) {
                updatedSteps[stepIndex] = {
                    ...updatedSteps[stepIndex],
                    status: 'running',
                    startTime: action.event.timestamp,
                };
            }

            return {
                ...state,
                executionSteps: updatedSteps,
            };
        }

        case 'MAIN_STEP_COMPLETE': {
            const stepIndex = action.event.step_index;
            const updatedSteps = [...state.executionSteps];

            if (updatedSteps[stepIndex]) {
                updatedSteps[stepIndex] = {
                    ...updatedSteps[stepIndex],
                    status: 'completed',
                    result_summary: action.event.result_summary,
                    duration_ms: action.event.duration_ms,
                    endTime: action.event.timestamp,
                };
            }

            return {
                ...state,
                executionSteps: updatedSteps,
            };
        }

        case 'MAIN_ALL_STEPS_DONE':
            return {
                ...state,
                // 所有步骤完成，可以在这里添加额外的状态更新
            };

        // 🔥 结果审核请求
        case 'RESULT_REVIEW_REQUEST':
            return {
                ...state,
                resultReviewRequest: action.event,
                waitingForResultReview: true,
                workMode: 'review',
                phaseSummary: `创作完成，成功 ${action.event.success_count}/${action.event.total_steps} 步，请审核`,
            };

        // 🔥 任务完成
        case 'TASK_COMPLETE':
            return {
                ...state,
                taskComplete: action.event,
                waitingForResultReview: false,
                isComplete: true,
                content: state.content + (state.content ? '\n\n' : '') + action.event.summary,
            };

        case 'SUBAGENT_START': {
            const newLog: SubagentLog = {
                step_id: action.event.step_id,
                subagent_type: action.event.subagent_type,
                subagent_display: action.event.subagent_display,
                objective: action.event.objective,
                status: 'running',
                startTime: action.event.timestamp,
            };

            return {
                ...state,
                subagentLogs: [...state.subagentLogs, newLog],
            };
        }

        case 'SUBAGENT_END': {
            const logIndex = state.subagentLogs.findIndex(
                (log) => log.status === 'running' && log.subagent_type === action.event.subagent_type
            );

            if (logIndex === -1) return state;

            const updatedLogs = [...state.subagentLogs];
            updatedLogs[logIndex] = {
                ...updatedLogs[logIndex],
                status: action.event.success ? 'success' : 'failed',
                summary: action.event.summary,
                endTime: action.event.timestamp,
            };

            return {
                ...state,
                subagentLogs: updatedLogs,
            };
        }

        case 'INTERNAL_THOUGHT': {
            const newThought: ThoughtLog = {
                id: Date.now().toString(),
                subagent: action.event.subagent,
                thought_type: action.event.thought_type,
                content: action.event.delta || action.event.content || '',
                timestamp: action.event.timestamp,
            };

            return {
                ...state,
                internalThoughts: [...state.internalThoughts, newThought],
            };
        }

        case 'TOOL_START': {
            const newToolCall: ToolCallLog = {
                id: Date.now().toString(),
                tool_name: action.event.tool_name,
                tool_display_name: action.event.tool_display_name,
                args: action.event.args,
                status: 'running',
                startTime: action.event.timestamp,
            };

            return {
                ...state,
                toolCalls: [...state.toolCalls, newToolCall],
            };
        }

        case 'TOOL_RESULT': {
            const toolIndex = state.toolCalls.findIndex(
                (call) => call.status === 'running' && call.tool_name === action.event.tool_name
            );

            if (toolIndex === -1) return state;

            const updatedToolCalls = [...state.toolCalls];
            updatedToolCalls[toolIndex] = {
                ...updatedToolCalls[toolIndex],
                status: action.event.success ? 'success' : 'failed',
                result_summary: action.event.result_summary,
                duration_ms: action.event.duration_ms,
                endTime: action.event.timestamp,
            };

            return {
                ...state,
                toolCalls: updatedToolCalls,
            };
        }

        case 'CONTENT':
            return {
                ...state,
                content: state.content + action.event.delta,
            };

        case 'APPEND_CONTENT':
            return {
                ...state,
                content: state.content + action.payload,
            };

        // 🔥 步骤结果 Markdown 内容（让用户看到具体查询/生成结果）
        case 'STEP_RESULT_CONTENT': {
            const stepResult = action.event;
            // 将 Markdown 结果追加到 content，用户可以在消息中看到
            const separator = state.content ? '\n\n' : '';
            return {
                ...state,
                content: state.content + separator + stepResult.content,
            };
        }

        case 'CANCELLED':
            return {
                ...state,
                content: state.content + `\n\n⚠️ ${action.event.reason}`,
                isComplete: true,
            };

        case 'ERROR_RECOVERED':
            return {
                ...state,
                content: state.content + `\n\n✅ ${action.event.message}`,
            };

        case 'ERROR':
            return {
                ...state,
                error: action.event.error,
            };

        case 'SESSION_END':
            return {
                ...state,
                isComplete: true,
                tokenStats: action.event.tokens_used ? {
                    tokens_used: action.event.tokens_used,
                    prompt_tokens: action.event.prompt_tokens || 0,
                    completion_tokens: action.event.completion_tokens || 0,
                    cache_hit_tokens: action.event.cache_hit_tokens || 0,
                    cache_miss_tokens: action.event.cache_miss_tokens || 0,
                    cache_hit_rate: action.event.cache_hit_rate || 0,
                    tokens_saved: action.event.tokens_saved || 0,
                } : null,
            };

        case 'RESET':
            return initialAgentState;

        default:
            return state;
    }
}

// ==================== SSE 事件处理 ====================

export function handleSSEEvent(
    event: MessageEvent,
    dispatch: React.Dispatch<AgentAction>
): void {
    try {
        // 🔥 使用 any 避免 GenericEvent 的 type: string 破坏类型窄化
        const data = JSON.parse(event.data) as any;

        switch (data.type) {
            case 'status':
                dispatch({ type: 'STATUS', event: data as StatusEvent });
                break;

            // 🔥 三阶段模式变更
            case 'mode_change':
                dispatch({ type: 'MODE_CHANGE', event: data as ModeChangeEvent });
                break;

            case 'plan_generated':
                dispatch({ type: 'PLAN_GENERATED', event: data as PlanGeneratedEvent });
                break;

            case 'plan_approved':
                dispatch({ type: 'PLAN_APPROVED', event: data as PlanApprovedEvent });
                break;

            case 'task_progress':
                dispatch({ type: 'TASK_PROGRESS', event: data as TaskProgressEvent });
                break;

            case 'task_review_request':
                dispatch({ type: 'TASK_REVIEW_REQUEST', event: data as TaskReviewRequestEvent });
                break;

            // 🔥 结果审核请求 (EXECUTION 完成后)
            case 'result_review_request':
                console.log('📋 [Result Review] 收到审核请求:', data);
                dispatch({ type: 'RESULT_REVIEW_REQUEST', event: data as ResultReviewRequestEvent });
                break;

            // 🔥 任务完成
            case 'task_complete':
                console.log('✅ [Task Complete] 任务完成:', data);
                dispatch({ type: 'TASK_COMPLETE', event: data as TaskCompleteEvent });
                break;

            case 'subagent_start':
                dispatch({ type: 'SUBAGENT_START', event: data as SubagentStartEvent });
                break;

            case 'subagent_end':
                dispatch({ type: 'SUBAGENT_END', event: data as SubagentEndEvent });
                break;

            case 'internal_thought':
                dispatch({ type: 'INTERNAL_THOUGHT', event: data as InternalThoughtEvent });
                break;

            case 'sub:tool_start':
                dispatch({ type: 'TOOL_START', event: data as SubagentToolStartEvent });
                break;

            case 'sub:tool_result':
                dispatch({ type: 'TOOL_RESULT', event: data as SubagentToolResultEvent });
                break;

            case 'content':
                dispatch({ type: 'CONTENT', event: data as ContentEvent });
                break;

            // 🔥 步骤结果 Markdown 内容（让用户看到具体查询/生成结果）
            case 'step_result_content':
                console.log('📄 [Step Result] 步骤结果内容:', (data as StepResultContentEvent).objective);
                dispatch({ type: 'STEP_RESULT_CONTENT', event: data as StepResultContentEvent });
                break;

            // 🔥 Main Agent Events - 更新执行步骤状态
            case 'main:step_start':
                console.log('📋 [Main Agent] 步骤开始:', (data as MainStepStartEvent).step_name);
                dispatch({ type: 'MAIN_STEP_START', event: data as MainStepStartEvent });
                break;

            case 'main:step_complete':
                console.log('✅ [Main Agent] 步骤完成:', (data as MainStepCompleteEvent).step_name);
                dispatch({ type: 'MAIN_STEP_COMPLETE', event: data as MainStepCompleteEvent });
                break;

            case 'main:all_steps_done':
                console.log('🎉 [Main Agent] 所有步骤完成');
                dispatch({ type: 'MAIN_ALL_STEPS_DONE', event: data as MainAllStepsDoneEvent });
                break;

            case 'cancelled':
                dispatch({ type: 'CANCELLED', event: data as CancelledEvent });
                break;

            case 'error_recovered':
                dispatch({ type: 'ERROR_RECOVERED', event: data as ErrorRecoveredEvent });
                break;

            case 'error':
                dispatch({ type: 'ERROR', event: data as ErrorEvent });
                break;

            case 'session_end':
                dispatch({ type: 'SESSION_END', event: data as SessionEndEvent });
                break;

            // 🔥 其他事件类型 - 记录到控制台但不报错
            case 'main:session_start':
            case 'main:plan_generated':
            case 'main:plan_approved':
            case 'main:final_result':
            case 'main:session_end':
            case 'sub:start':
            case 'sub:thinking':
            case 'sub:iteration':
            case 'sub:result':
            case 'sub:end':
            case 'mode_change':
            case 'thinking_step':
            case 'progress':
            case 'planning':
            case 'tool_start':
            case 'tool_result':
            case 'task_block':
            case 'stage_summary':
            case 'task_card':
            case 'task_boundary':
            case 'execution_block':
            case 'subagent_progress':
                console.log(`📡 [SSE Event] ${data.type}:`, data);
                break;

            default:
                console.warn('Unknown SSE event type:', data);
                break;
        }
    } catch (error) {
        console.error('Failed to parse SSE event:', error);
    }
}
