import { useState, useCallback, useReducer, useRef, useMemo } from 'react';
import { chatApi } from '@/api/chat.api';
import { agentReducer, initialAgentState, handleSSEEvent, AgentState } from '@/types/agent';
import type { ChatMessage } from '@/types/chat.types';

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
    onMessageSaved?: (sessionId: string, messageId: string) => void;  // 🔥 新增：消息保存回调
    onError?: (error: Error) => void;
}

export function useAgentChat(options: UseAgentChatOptions = {}) {
    const [state, dispatch] = useReducer(agentReducer, initialAgentState);
    const [isStreaming, setIsStreaming] = useState(false);
    
    // 🔥 使用 ref 保存最新的 state，避免闭包问题
    const stateRef = useRef<AgentState>(state);
    stateRef.current = state;

    // 🔥 将实时状态转换为 ChatMessage 格式（用于统一渲染）
    const streamingMessage = useMemo<ChatMessage | null>(() => {
        if (!isStreaming && !state.waitingForApproval && !state.waitingForTaskReview) {
            return null;
        }

        // 🔥 构建统一的消息格式
        return {
            id: 'streaming',
            role: 'assistant',
            content: state.content,
            timestamp: new Date().toISOString(),
            isStreaming: isStreaming,
            // 🔥 结构化数据
            plan: state.generatedPlan || undefined,
            executionSteps: state.executionSteps.length > 0 ? state.executionSteps : undefined,
            totalSteps: state.totalSteps > 0 ? state.totalSteps : undefined,
            subagent_logs: state.subagentLogs.map(log => ({
                type: log.status === 'running' ? 'start' : 'end' as 'start' | 'end',
                subagent_type: log.subagent_type,
                subagent_display: log.subagent_display,
                objective: log.objective,
                step_id: log.step_id,
                success: log.status === 'success',
                summary: log.summary,
                timestamp: log.endTime || log.startTime
            })),
            tool_calls: state.toolCalls.map(call => ({
                type: call.status === 'running' ? 'start' : 'result' as 'start' | 'result',
                tool_name: call.tool_name,
                tool_display_name: call.tool_display_name,
                args: call.args,
                success: call.status === 'success',
                result_summary: call.result_summary,
                duration_ms: call.duration_ms,
                timestamp: call.endTime || call.startTime
            })),
            internal_thoughts: state.internalThoughts.map(thought => ({
                subagent: thought.subagent,
                thought_type: thought.thought_type,
                content: thought.content,
                timestamp: thought.timestamp
            })),
            // 🔥 任务审核数据
            taskReviewRequest: state.taskReviewRequest || undefined,
            currentTaskProgress: state.currentTaskProgress || undefined
        };
    }, [state, isStreaming]);

    const send = useCallback(async (
        message: string,
        context?: Record<string, any>
    ) => {
        try {
            setIsStreaming(true);
            dispatch({ type: 'RESET' });

            await chatApi.sendMessage(message, context, (event) => {
                // 创建 MessageEvent 对象
                const messageEvent = new MessageEvent(event.type, {
                    data: JSON.stringify(event)
                });

                // 使用统一的事件处理函数
                handleSSEEvent(messageEvent, dispatch);

                // 🔥 处理 message_saved 事件（后端保存消息后推送）
                if (event.type === 'message_saved') {
                    console.log('📥 收到 message_saved 事件:', event);
                    // 通知前端重新加载该消息
                    if (options.onMessageSaved) {
                        options.onMessageSaved(event.session_id, event.message_id);
                    }
                }

                // 处理session_end
                if (event.type === 'session_end') {
                    setIsStreaming(false);
                    // 🔥 清空 state，确保 streamingMessage 变为 null
                    dispatch({ type: 'RESET' });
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

                // 🔥 处理取消事件
                if (event.type === 'cancelled') {
                    setIsStreaming(false);
                    dispatch({ 
                        type: 'APPEND_CONTENT', 
                        payload: '\n\n⚠️ 操作已取消' 
                    });
                    if (options.onMessageComplete) {
                        const currentState = stateRef.current;
                        options.onMessageComplete(
                            currentState.content + '\n\n⚠️ 操作已取消',
                            undefined
                        );
                    }
                }

                // 🔥 处理错误恢复事件
                if (event.type === 'error_recovered') {
                    dispatch({ 
                        type: 'APPEND_CONTENT', 
                        payload: `\n\n✅ 已从错误中恢复（策略：${event.strategy}）\n\n` 
                    });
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
        streamingMessage,  // 🔥 新增：统一格式的流式消息
    };
}
