/**
 * SSE Hook
 * 
 * 基于 Cursor 的"流式结构化"思想
 */

import { useReducer, useEffect, useRef } from 'react';
import { agentReducer, initialAgentState, handleSSEEvent, AgentState } from '@/types/agent';

interface UseAgentSSEOptions {
    url: string;
    onComplete?: () => void;
    onError?: (error: Error) => void;
}

export function useAgentSSE({ url, onComplete, onError }: UseAgentSSEOptions) {
    const [state, dispatch] = useReducer(agentReducer, initialAgentState);
    const eventSourceRef = useRef<EventSource | null>(null);

    useEffect(() => {
        // 重置状态
        dispatch({ type: 'RESET' });

        // 创建 EventSource
        const eventSource = new EventSource(url);
        eventSourceRef.current = eventSource;

        // 监听所有事件类型
        const eventTypes = ['status', 'thought', 'tool_start', 'tool_result', 'content'];

        eventTypes.forEach((eventType) => {
            eventSource.addEventListener(eventType, (event) => {
                handleSSEEvent(event, dispatch);
            });
        });

        // 监听完成事件
        eventSource.addEventListener('complete', () => {
            onComplete?.();
            eventSource.close();
        });

        // 监听错误
        eventSource.onerror = (error) => {
            console.error('SSE error:', error);
            onError?.(new Error('SSE connection failed'));
            eventSource.close();
        };

        // 清理
        return () => {
            eventSource.close();
        };
    }, [url, onComplete, onError]);

    return {
        state,
        isConnected: eventSourceRef.current?.readyState === EventSource.OPEN,
    };
}
