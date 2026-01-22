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
        // 🔥 只在首次加载时重置状态，不在错误重连时重置
        // 这样可以保留已经输出的内容
        dispatch({ type: 'RESET' });

        // 创建 EventSource
        const eventSource = new EventSource(url);
        eventSourceRef.current = eventSource;

        // 监听所有事件类型
        const eventTypes = [
            // 三流架构事件
            'plan_generated',
            'plan_approved',
            'subagent_start',
            'subagent_end',
            'internal_thought',
            'content',
            // 旧事件（兼容）
            'status',
            'thought',
            'planning',
            'tool_start',
            'tool_result',
        ];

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
            // ✅ 错误时不清空状态，只关闭连接
            // 用户可以看到错误前的所有输出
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
