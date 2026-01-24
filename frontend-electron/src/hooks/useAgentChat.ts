import { useState, useCallback, useReducer } from 'react';
import { chatApi } from '@/api/chat.api';
import { agentReducer, initialAgentState, handleSSEEvent } from '@/types/agent';

interface UseAgentChatOptions {
    onMessageComplete?: (content: string) => void;
    onError?: (error: Error) => void;
}

export function useAgentChat(options: UseAgentChatOptions = {}) {
    const [state, dispatch] = useReducer(agentReducer, initialAgentState);
    const [isStreaming, setIsStreaming] = useState(false);

    const send = useCallback(async (
        message: string,
        context?: Record<string, any>
    ) => {
        try {
            console.log('🔥 [DEBUG_FRONTEND] useAgentChat.send() called');
            console.log('🔥 [DEBUG_FRONTEND] message:', message);
            console.log('🔥 [DEBUG_FRONTEND] context:', context);
            setIsStreaming(true);
            dispatch({ type: 'RESET' });

            await chatApi.sendMessage(message, context, (event) => {
                console.log('🔥 [DEBUG_FRONTEND] Received SSE event:', event.type);

                // 创建 MessageEvent 对象
                const messageEvent = new MessageEvent(event.type, {
                    data: JSON.stringify(event)
                });

                // 使用统一的事件处理函数
                handleSSEEvent(messageEvent, dispatch);

                // 处理session_end
                if (event.type === 'session_end') {
                    setIsStreaming(false);
                    if (options.onMessageComplete) {
                        // 使用 state.content 需要通过 ref，这里先用 event 中的数据
                        options.onMessageComplete(event.content || '');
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
