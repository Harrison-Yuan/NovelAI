/**
 * SSE 事件类型定义
 * 
 * 基于 Cursor 的"流式结构化"思想
 */

// ==================== 事件类型 ====================

export type SSEEventType =
    // Plan Stream
    | 'plan_generated'
    | 'plan_approved'
    // Thought Stream
    | 'subagent_start'
    | 'subagent_end'
    | 'internal_thought'
    // Content Stream
    | 'content'
    // 旧事件类型（静默忽略，不做兼容）
    | 'status'
    | 'mode_change'
    | 'session_end';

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

// Content Stream
export interface ContentEvent {
    type: 'content';
    delta: string;
    index?: number;
    timestamp: string;
}

export type SSEEvent =
    | PlanGeneratedEvent
    | PlanApprovedEvent
    | SubagentStartEvent
    | SubagentEndEvent
    | InternalThoughtEvent
    | ContentEvent;

// ==================== Agent 状态 ====================

export interface AgentState {
    // Plan Stream
    generatedPlan: PlanStep[] | null;
    waitingForApproval: boolean;
    planApproved: boolean;

    // Thought Stream
    subagentLogs: SubagentLog[];
    internalThoughts: ThoughtLog[];

    // Content Stream
    content: string;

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

// ==================== 初始状态 ====================

export const initialAgentState: AgentState = {
    generatedPlan: null,
    waitingForApproval: false,
    planApproved: false,
    subagentLogs: [],
    internalThoughts: [],
    content: '',
    isComplete: false,
};

// ==================== 状态 Reducer ====================

export type AgentAction =
    | { type: 'PLAN_GENERATED'; event: PlanGeneratedEvent }
    | { type: 'PLAN_APPROVED'; event: PlanApprovedEvent }
    | { type: 'SUBAGENT_START'; event: SubagentStartEvent }
    | { type: 'SUBAGENT_END'; event: SubagentEndEvent }
    | { type: 'INTERNAL_THOUGHT'; event: InternalThoughtEvent }
    | { type: 'CONTENT'; event: ContentEvent }
    | { type: 'RESET' };

export function agentReducer(state: AgentState, action: AgentAction): AgentState {
    switch (action.type) {
        case 'PLAN_GENERATED':
            console.log('🔥 [DEBUG_REDUCER] PLAN_GENERATED action:', action);
            console.log('🔥 [DEBUG_REDUCER] action.event:', action.event);
            console.log('🔥 [DEBUG_REDUCER] action.event.plan:', action.event.plan);
            const newState = {
                ...state,
                generatedPlan: action.event.plan,
                waitingForApproval: action.event.requires_approval,
                planApproved: false,
            };
            console.log('🔥 [DEBUG_REDUCER] New state:', newState);
            return newState;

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

        case 'CONTENT':
            return {
                ...state,
                content: state.content + action.event.delta,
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

            case 'content':
                dispatch({ type: 'CONTENT', event: data });
                break;

            // 🔥 旧事件类型 - 静默忽略（不做兼容，但避免警告）
            case 'status':
            case 'mode_change':
            case 'session_end':  // session_end 在 useAgentChat 中处理
                // 静默忽略，不打印警告
                break;

            default:
                console.warn('Unknown SSE event type:', data);
        }
    } catch (error) {
        console.error('Failed to parse SSE event:', error);
    }
}
