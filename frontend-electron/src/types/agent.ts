/**
 * SSE 事件类型定义
 * 
 * 基于 Cursor 的"流式结构化"思想
 */

// ==================== 事件类型 ====================

export type SSEEventType =
    // Status Stream
    | 'status'
    // Plan Stream
    | 'plan_generated'
    | 'plan_approved'
    // Thought Stream
    | 'subagent_start'
    | 'subagent_end'
    | 'internal_thought'
    | 'sub:tool_start'
    | 'sub:tool_result'
    // Content Stream
    | 'content'
    // Control Stream
    | 'session_end'
    | 'error'
    | 'cancelled'
    | 'error_recovered'
    // 已废弃事件类型
    | 'mode_change';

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

// Content Stream
export interface ContentEvent {
    type: 'content';
    delta: string;
    index?: number;
    timestamp: string;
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
    | SubagentStartEvent
    | SubagentEndEvent
    | InternalThoughtEvent
    | SubagentToolStartEvent
    | SubagentToolResultEvent
    | ContentEvent
    | CancelledEvent
    | ErrorRecoveredEvent
    | ErrorEvent
    | SessionEndEvent;

// ==================== Agent 状态 ====================

export interface AgentState {
    // Status Stream
    currentPhase: string | null;
    currentPhaseMessage: string | null;

    // Plan Stream
    generatedPlan: PlanStep[] | null;
    waitingForApproval: boolean;
    planApproved: boolean;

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
    currentPhase: null,
    currentPhaseMessage: null,
    generatedPlan: null,
    waitingForApproval: false,
    planApproved: false,
    subagentLogs: [],
    internalThoughts: [],
    toolCalls: [],
    content: '',
    tokenStats: null,
    error: null,
    isComplete: false,
};

// ==================== 状态 Reducer ====================

export type AgentAction =
    | { type: 'STATUS'; event: StatusEvent }
    | { type: 'PLAN_GENERATED'; event: PlanGeneratedEvent }
    | { type: 'PLAN_APPROVED'; event: PlanApprovedEvent }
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
    | { type: 'RESET' };

export function agentReducer(state: AgentState, action: AgentAction): AgentState {
    switch (action.type) {
        case 'STATUS':
            return {
                ...state,
                currentPhase: action.event.phase,
                currentPhaseMessage: action.event.message,
            };

        case 'PLAN_GENERATED':
            return {
                ...state,
                generatedPlan: action.event.plan,
                waitingForApproval: action.event.requires_approval,
                planApproved: false,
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
        const data: SSEEvent = JSON.parse(event.data);

        switch (data.type) {
            case 'status':
                dispatch({ type: 'STATUS', event: data });
                break;

            case 'plan_generated':
                dispatch({ type: 'PLAN_GENERATED', event: data });
                break;

            case 'plan_approved':
                dispatch({ type: 'PLAN_APPROVED', event: data });
                break;

            case 'subagent_start':
                dispatch({ type: 'SUBAGENT_START', event: data });
                break;

            case 'subagent_end':
                dispatch({ type: 'SUBAGENT_END', event: data });
                break;

            case 'internal_thought':
                dispatch({ type: 'INTERNAL_THOUGHT', event: data });
                break;

            case 'sub:tool_start':
                dispatch({ type: 'TOOL_START', event: data });
                break;

            case 'sub:tool_result':
                dispatch({ type: 'TOOL_RESULT', event: data });
                break;

            case 'content':
                dispatch({ type: 'CONTENT', event: data });
                break;

            case 'cancelled':
                dispatch({ type: 'CANCELLED', event: data });
                break;

            case 'error_recovered':
                dispatch({ type: 'ERROR_RECOVERED', event: data });
                break;

            case 'error':
                dispatch({ type: 'ERROR', event: data });
                break;

            case 'session_end':
                dispatch({ type: 'SESSION_END', event: data });
                break;


            default:
                console.warn('Unknown SSE event type:', data);
                break;
        }
    } catch (error) {
        console.error('Failed to parse SSE event:', error);
    }
}
