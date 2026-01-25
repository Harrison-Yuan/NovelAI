import { useState, useCallback, useReducer, useRef } from 'react';
import { chatApi } from '@/api/chat.api';
import { agentReducer, initialAgentState, handleSSEEvent, AgentState } from '@/types/agent';

interface TokenStats {
    tokens_used: number;
    prompt_tokens: number;
    completion_tokens: number;
    cache_hit_tokens: number;
    cache_miss_tokens: number;
    cache_hit_rate: number;
    tokens_saved: number;
}

interface UseAgentChatOptions {
    onMessageComplete?: (content: string, tokenStats?: TokenStats) => void;
    onError?: (error: Error) => void;
}

export function useAgentChat(options: UseAgentChatOptions = {}) {
    const [state, dispatch] = useReducer(agentReducer, initialAgentState);
    const [isStreaming, setIsStreaming] = useState(false);
    
    // 🔥 使用 ref 保存最新的 state，避免闭包问题
    const stateRef = useRef<AgentState>(state);
    stateRef.current = state;

    const send = useCallback(async (
        message: string,
        context?: Record<string, any>
    ) => {
        try {
            setIsStreaming(true);
            dispatch({ type: 'RESET' });

            await chatApi.sendMessage(message, context, (event) => {
                console.log('📥 [useAgentChat] 收到SSE事件:', event.type, event);
                
                // 创建 MessageEvent 对象
                const messageEvent = new MessageEvent(event.type, {
                    data: JSON.stringify(event)
                });

                // 使用统一的事件处理函数
                handleSSEEvent(messageEvent, dispatch);
                
                console.log('✅ [useAgentChat] 事件已分发到reducer');

                // 处理session_end
                if (event.type === 'session_end') {
                    setIsStreaming(false);
                    if (options.onMessageComplete) {
                        const currentState = stateRef.current;
                        // 🔥 直接从 event 中获取 token 数据，而不是从 state
                        const tokenStats = event.tokens_used ? {
                            tokens_used: event.tokens_used,
                            prompt_tokens: event.prompt_tokens || 0,
                            completion_tokens: event.completion_tokens || 0,
                            cache_hit_tokens: event.cache_hit_tokens || 0,
                            cache_miss_tokens: event.cache_miss_tokens || 0,
                            cache_hit_rate: event.cache_hit_rate || 0,
                            tokens_saved: event.tokens_saved || 0,
                        } : undefined;
                        
                        options.onMessageComplete(
                            currentState.content,
                            tokenStats
                        );
                    }
                }

                // 处理错误
                if (event.type === 'error') {
                    setIsStreaming(false);
                    if (options.onError) {
                        options.onError(new Error(event.error || 'Unknown error'));
                    }
                }
            });
        } catch (error) {
            setIsStreaming(false);
            if (options.onError) {
                options.onError(error as Error);
            }
        }
    }, [dispatch, options]);

    return {
        state,
        isStreaming,
        send,
    };
}
