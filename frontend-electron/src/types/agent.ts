/**
 * SSE 事件类型定义
 * 
 * 基于 Cursor 的"流式结构化"思想
 */

// ==================== 事件类型 ====================

export type SSEEventType =
    | 'status'      // 整体状态
    | 'thought'     // 思考过程
    | 'planning'    // 🔥 任务规划（新增）
    | 'tool_start'  // 工具开始
    | 'tool_result' // 工具结果
    | 'content';    // 正文输出

// ==================== 事件数据结构 ====================

export interface StatusEvent {
    type: 'status';
    phase: 'analyzing' | 'planning' | 'executing' | 'reviewing' | 'generating';
    message: string;
    timestamp: string;
}

export interface ThoughtEvent {
    type: 'thought';
    delta: string;
    full_text_so_far?: string;
    timestamp: string;
}

export interface TaskPlan {
    id: string;
    name: string;
    display: string;
    args: Record<string, any>;
    status: 'pending' | 'running' | 'success' | 'failed';
    description?: string; // Optional description for the task
}

export interface PlanningEvent {
    type: 'planning';
    tasks: TaskPlan[];
    timestamp: string;
}

export interface ToolStartEvent {
    type: 'tool_start';
    tool_call_id: string;
    tool_name: string;
    tool_display: string;
    args: Record<string, any>;
    timestamp: string;
}

export interface ToolResultEvent {
    type: 'tool_result';
    tool_call_id: string;
    status: 'success' | 'failed';
    result_summary: string;
    duration_ms?: number;
    timestamp: string;
}

export interface ContentEvent {
    type: 'content';
    delta: string;
    index?: number;
    timestamp: string;
}

export type SSEEvent =
    | StatusEvent
    | ThoughtEvent
    | PlanningEvent
    | ToolStartEvent
    | ToolResultEvent
    | ContentEvent;

// ==================== Agent 状态 ====================

export interface ToolCall {
    id: string;
    name: string;
    display: string;
    args: Record<string, any>;
    status: 'pending' | 'running' | 'success' | 'failed';
    result_summary?: string;
    duration_ms?: number;
}

export interface AgentState {
    // 当前阶段
    phase: StatusEvent['phase'] | null;
    phaseMessage: string;

    // 思考内容
    thought: string;
    thoughtExpanded: boolean;

    // 🔥 任务规划（新增）
    plannedTasks: TaskPlan[];
    // 工具调用列表
    toolCalls: ToolCall[];

    // 正文输出
    content: string;

    // 是否完成
    isComplete: boolean;
}

// ==================== 初始状态 ====================

export const initialAgentState: AgentState = {
    phase: null,
    phaseMessage: '',
    thought: '',
    thoughtExpanded: false,
    plannedTasks: [],
    toolCalls: [],
    content: '',
    isComplete: false,
};

// ==================== 状态 Reducer ====================

export type AgentAction =
    | { type: 'STATUS'; event: StatusEvent }
    | { type: 'THOUGHT'; event: ThoughtEvent }
    | { type: 'PLANNING'; event: PlanningEvent }
    | { type: 'TOOL_START'; event: ToolStartEvent }
    | { type: 'TOOL_RESULT'; event: ToolResultEvent }
    | { type: 'CONTENT'; event: ContentEvent }
    | { type: 'RESET' };

export function agentReducer(state: AgentState, action: AgentAction): AgentState {
    switch (action.type) {
        case 'STATUS':
            return {
                ...state,
                phase: action.event.phase,
                phaseMessage: action.event.message,
            };

        case 'THOUGHT':
            return {
                ...state,
                thought: state.thought + action.event.delta,
            };

        case 'PLANNING':
            return {
                ...state,
                plannedTasks: action.event.tasks,
            };

        case 'TOOL_START': {
            const newTool: ToolCall = {
                id: action.event.tool_call_id,
                name: action.event.tool_name,
                display: action.event.tool_display,
                args: action.event.args,
                status: 'running',
            };

            // 🔥 同步更新任务状态
            const updatedTasks = state.plannedTasks.map(task =>
                task.id === action.event.tool_call_id
                    ? { ...task, status: 'running' as const }
                    : task
            );

            return {
                ...state,
                plannedTasks: updatedTasks,
                toolCalls: [...state.toolCalls, newTool],
            };
        }

        case 'TOOL_RESULT': {
            const toolIndex = state.toolCalls.findIndex(
                (t) => t.id === action.event.tool_call_id
            );

            if (toolIndex === -1) return state;

            const updatedTools = [...state.toolCalls];
            updatedTools[toolIndex] = {
                ...updatedTools[toolIndex],
                status: action.event.status,
                result_summary: action.event.result_summary,
                duration_ms: action.event.duration_ms,
            };

            return {
                ...state,
                toolCalls: updatedTools,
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
            case 'status':
                dispatch({ type: 'STATUS', event: data });
                break;

            case 'thought':
                dispatch({ type: 'THOUGHT', event: data });
                break;

            case 'planning':
                dispatch({ type: 'PLANNING', event: data });
                break;

            case 'tool_start':
                dispatch({ type: 'TOOL_START', event: data });
                break;

            case 'tool_result':
                dispatch({ type: 'TOOL_RESULT', event: data });
                break;

            case 'content':
                dispatch({ type: 'CONTENT', event: data });
                break;

            default:
                console.warn('Unknown SSE event type:', data);
        }
    } catch (error) {
        console.error('Failed to parse SSE event:', error);
    }
}
