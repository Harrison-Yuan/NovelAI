/**
 * Chat 流式处理 Hook - 完全重构版本
 * 
 * 基于新的 SSE 架构（7 种事件类型）
 * 
 * 核心改进：
 * 1. 类型安全的事件处理
 * 2. 清晰的状态管理
 * 3. 完全对齐后端事件类型
 * 4. 删除所有旧的兼容代码
 * 5. 🔥 使用全局 store 管理 SSE 状态，支持页面切换不断开连接
 */

import { useState, useCallback, useRef, useEffect } from 'react'
import { connectToChatSSE } from '@/api/sse.client'
import {
  type AnySSEEvent,
  EventType,
  AgentType,
  type StatusEvent,
  type ThoughtEvent,
  type StreamEvent,
  type ArtifactEvent,
  type InterruptEvent,
  type ErrorEvent,
} from '@/types/sse.types'
import type { ChatMessage } from '@/types/chat.types'
import { useSSEStore } from '@/stores/sse.store'

interface UseChatStreamOptions {
  onMessageComplete?: (message: ChatMessage) => void
  onError?: (error: Error) => void
}

/**
 * Agent 状态
 */
interface AgentStatus {
  agent: AgentType
  phase: string
  content: string
  progress?: number
  timestamp: string
}

/**
 * 思考记录
 */
interface ThoughtRecord {
  id: string
  agent: AgentType
  content: string
  thought_type: string
  timestamp: string
}

/**
 * 流式内容记录
 */
interface StreamRecord {
  id: string
  agent: AgentType
  content: string
  timestamp: string
}

/**
 * Artifact 记录
 */
interface ArtifactRecord {
  id: string
  agent: AgentType
  artifact_type: string
  artifact_data: Record<string, any>
  timestamp: string
}

export function useChatStream(options: UseChatStreamOptions = {}) {
  // 🔥 从全局 store 获取状态
  const {
    currentMessage,
    isStreaming,
    error,
    setCurrentMessage,
    setIsStreaming,
    setError,
    updateCurrentMessage,
    sseClient: globalSSEClient,
    setSSEClient
  } = useSSEStore()
  
  // Agent 状态列表（按时间顺序）
  const [agentStatuses, setAgentStatuses] = useState<AgentStatus[]>([])
  
  // 思考记录列表
  const [thoughts, setThoughts] = useState<ThoughtRecord[]>([])
  
  // 流式内容记录列表
  const [streamRecords, setStreamRecords] = useState<StreamRecord[]>([])
  
  // Artifact 列表
  const [artifacts, setArtifacts] = useState<ArtifactRecord[]>([])
  
  // 中断请求
  const [interruptRequest, setInterruptRequest] = useState<InterruptEvent | null>(null)
  
  // 流式内容累积
  const [streamContent, setStreamContent] = useState<string>('')

  // Refs
  const messageIdRef = useRef<string>('')
  const sessionIdRef = useRef<string>('')

  /**
   * 处理 SSE 事件
   */
  const handleSSEEvent = useCallback((event: AnySSEEvent) => {
    console.log('[SSE Event]', event.type, event)

    switch (event.type) {
      case EventType.STATUS: {
        const statusEvent = event as StatusEvent
        
        // 添加状态记录
        const newStatus = {
          agent: statusEvent.agent,
          phase: statusEvent.phase || 'unknown',
          content: statusEvent.content,
          progress: statusEvent.progress,
          timestamp: statusEvent.timestamp
        }
        
        setAgentStatuses(prev => {
          const updated = [...prev, newStatus]
          
          // 🔥 实时更新 currentMessage 的 subagent_logs
          updateCurrentMessage(current => current ? {
            ...current,
            subagent_logs: updated.map(status => ({
              type: 'end' as const,
              subagent_type: status.agent,
              subagent_display: status.agent,
              success: true,
              summary: status.content,
              timestamp: status.timestamp
            }))
          } : null)
          
          return updated
        })
        
        // 如果是第一个事件，初始化消息
        if (!messageIdRef.current) {
          messageIdRef.current = `msg_${Date.now()}`
          sessionIdRef.current = statusEvent.session_id || ''
          
          setCurrentMessage({
            id: messageIdRef.current,
            role: 'assistant',
            content: '',
            timestamp: statusEvent.timestamp,
            isStreaming: true,
            session_id: sessionIdRef.current,
            subagent_logs: [{
              type: 'end' as const,
              subagent_type: newStatus.agent,
              subagent_display: newStatus.agent,
              success: true,
              summary: newStatus.content,
              timestamp: newStatus.timestamp
            }]
          })
          
          setIsStreaming(true)
        }
        
        break
      }

      case EventType.THOUGHT: {
        const thoughtEvent = event as ThoughtEvent
        
        // 添加思考记录
        const newThought = {
          id: `thought_${Date.now()}_${Math.random()}`,
          agent: thoughtEvent.agent,
          content: thoughtEvent.content,
          thought_type: thoughtEvent.thought_type || 'reasoning',
          timestamp: thoughtEvent.timestamp
        }
        
        setThoughts(prev => {
          const updated = [...prev, newThought]
          
          // 🔥 实时更新 currentMessage 的 internal_thoughts
          updateCurrentMessage(current => current ? {
            ...current,
            internal_thoughts: updated.map(thought => ({
              subagent: thought.agent,
              thought_type: thought.thought_type,
              content: thought.content,
              timestamp: thought.timestamp
            }))
          } : null)
          
          return updated
        })
        break
      }

      case EventType.STREAM: {
        const streamEvent = event as StreamEvent
        
        // 🔥 记录流式内容（用于时间线展示）
        const newStreamRecord = {
          id: `stream_${Date.now()}_${Math.random()}`,
          agent: streamEvent.agent,
          content: streamEvent.content,
          timestamp: streamEvent.timestamp
        }
        
        setStreamRecords(prev => {
          const updated = [...prev, newStreamRecord]
          
          // 累积流式内容
          const accumulatedContent = updated.map(r => r.content).join('')
          setStreamContent(accumulatedContent)
          
          // 🔥 实时更新 currentMessage
          updateCurrentMessage(current => current ? {
            ...current,
            content: accumulatedContent,
            // 🔥 添加流式记录到 subagent_logs（用于时间线展示）
            stream_records: updated
          } : null)
          
          return updated
        })
        
        break
      }

      case EventType.ARTIFACT: {
        const artifactEvent = event as ArtifactEvent
        
        // 添加 Artifact 记录
        setArtifacts(prev => [...prev, {
          id: `artifact_${Date.now()}_${Math.random()}`,
          agent: artifactEvent.agent,
          artifact_type: artifactEvent.artifact_type,
          artifact_data: artifactEvent.artifact_data,
          timestamp: artifactEvent.timestamp
        }])
        
        // 如果是计划类型的 Artifact，更新消息
        if (artifactEvent.artifact_type === 'plan') {
          updateCurrentMessage(prev => prev ? {
            ...prev,
            plan: artifactEvent.artifact_data.steps || []
          } : null)
        }
        break
      }

      case EventType.INTERRUPT: {
        const interruptEvent = event as InterruptEvent
        
        // 设置中断请求
        setInterruptRequest(interruptEvent)
        
        // 更新消息状态
        updateCurrentMessage(prev => prev ? {
          ...prev,
          taskReviewRequest: {
            step_index: 0,
            step: {
              step_id: '',
              description: interruptEvent.reason,
              type: 'review',
              objective: interruptEvent.reason
            },
            result: {
              success: false,
              summary: ''
            },
            progress: {
              completed: 0,
              total: 1,
              percentage: 0
            },
            review_reason: interruptEvent.reason,
            options: interruptEvent.options || [],
            timestamp: interruptEvent.timestamp
          }
        } : null)
        break
      }

      case EventType.ERROR: {
        const errorEvent = event as ErrorEvent
        
        // 设置错误
        const err = new Error(errorEvent.content)
        setError(err)
        
        // 通知错误处理器
        if (options.onError) {
          options.onError(err)
        }
        
        // 更新消息状态
        updateCurrentMessage(prev => prev ? {
          ...prev,
          isStreaming: false,
          content: prev.content || `❌ 错误: ${errorEvent.content}`
        } : null)
        
        setIsStreaming(false)
        break
      }

      case EventType.COMPLETE: {
        // 完成消息
        if (currentMessage) {
          // 🔥 从 COMPLETE 事件的 metadata 中提取 Token 统计
          const completeEvent = event as any
          const metadata = completeEvent.metadata || {}
          
          const completedMessage: ChatMessage = {
            ...currentMessage,
            isStreaming: false,
            content: streamContent || currentMessage.content,
            // 🔥 添加 Token 统计
            tokens_used: metadata.tokens_used || 0,
            prompt_tokens: metadata.prompt_tokens || 0,
            completion_tokens: metadata.completion_tokens || 0,
            cache_hit_tokens: metadata.cache_hit_tokens || 0,
            cache_hit_rate: metadata.cache_hit_rate || 0,
            tokens_saved: metadata.tokens_saved || 0,
            // 🔥 添加完整的元数据（包含 stream_records）
            subagent_logs: agentStatuses.map(status => ({
              type: 'end' as const,
              subagent_type: status.agent,
              subagent_display: status.agent,
              success: true,
              summary: status.content,
              timestamp: status.timestamp
            })),
            internal_thoughts: thoughts.map(thought => ({
              subagent: thought.agent,
              thought_type: thought.thought_type,
              content: thought.content,
              timestamp: thought.timestamp
            })),
            stream_records: streamRecords.map(record => ({
              id: record.id,
              agent: record.agent,
              content: record.content,
              timestamp: record.timestamp
            }))
          }
          
          console.log('[SSE] 消息完成，Token 统计:', {
            tokens_used: completedMessage.tokens_used,
            prompt_tokens: completedMessage.prompt_tokens,
            completion_tokens: completedMessage.completion_tokens,
            cache_hit_rate: completedMessage.cache_hit_rate
          })
          
          // 通知消息完成
          if (options.onMessageComplete) {
            options.onMessageComplete(completedMessage)
          }
          
          // 🔥 清空当前消息并重置流式状态
          setCurrentMessage(null)
          setIsStreaming(false)
        } else {
          // 🔥 即使没有 currentMessage，也要重置流式状态
          setIsStreaming(false)
        }
        break
      }

      default:
        console.warn('[SSE] Unknown event type:', event.type)
    }
  }, [currentMessage, streamContent, agentStatuses, thoughts, options])

  /**
   * 发送消息
   */
  const send = useCallback(async (
    message: string,
    context?: Record<string, any>
  ) => {
    try {
      // 重置状态
      setCurrentMessage(null)
      setAgentStatuses([])
      setThoughts([])
      setStreamRecords([])
      setArtifacts([])
      setInterruptRequest(null)
      setStreamContent('')
      setError(null)
      messageIdRef.current = ''
      sessionIdRef.current = ''

      // 从 chat store 获取当前 session_id
      const { currentSessionId } = await import('@/stores/chat.store').then(m => m.useChatStore.getState())

      // 连接 SSE
      const client = connectToChatSSE(
        message,
        {
          ...context,
          session_id: currentSessionId
        },
        {
          onEvent: handleSSEEvent,
          onError: (error) => {
            console.error('[SSE] Connection error:', error)
            setError(error)
            setIsStreaming(false)
            if (options.onError) {
              options.onError(error)
            }
          }
        }
      )

      // 🔥 保存客户端引用到全局 store
      setSSEClient(client)

      // 连接
      client.connect()

    } catch (error) {
      console.error('[SSE] Failed to send message:', error)
      const err = error as Error
      setError(err)
      setIsStreaming(false)
      if (options.onError) {
        options.onError(err)
      }
    }
  }, [handleSSEEvent, options])

  /**
   * 取消当前请求
   */
  const cancel = useCallback(() => {
    // 🔥 从全局 store 获取客户端引用
    const client = useSSEStore.getState().sseClient
    
    // 断开 SSE 连接
    if (client) {
      try {
        client.disconnect()
        console.log('[SSE] Connection cancelled')
      } catch (error) {
        console.error('[SSE] Failed to disconnect:', error)
      }
      setSSEClient(null)
    }

    // 重置状态
    setIsStreaming(false)
    setError(null)
  }, [setSSEClient, setIsStreaming, setError])

  /**
   * 重置状态
   */
  const reset = useCallback(() => {
    // 先取消连接
    cancel()
    
    // 清空所有状态
    setCurrentMessage(null)
    setAgentStatuses([])
    setThoughts([])
    setStreamRecords([])
    setArtifacts([])
    setInterruptRequest(null)
    setStreamContent('')
    setError(null)
    setIsStreaming(false)
    messageIdRef.current = ''
    sessionIdRef.current = ''
  }, [cancel, setCurrentMessage, setError, setIsStreaming])

  return {
    // 核心状态
    currentMessage,
    agentStatuses,
    thoughts,
    streamRecords,
    artifacts,
    interruptRequest,
    streamContent,
    isStreaming,
    error,

    // 方法
    send,
    cancel,
    reset
  }
}

