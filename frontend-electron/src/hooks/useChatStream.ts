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
 */

import { useState, useCallback, useRef } from 'react'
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
  type CompleteEvent
} from '@/types/sse.types'
import type { ChatMessage } from '@/types/chat.types'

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
  // 当前消息
  const [currentMessage, setCurrentMessage] = useState<ChatMessage | null>(null)
  
  // Agent 状态列表（按时间顺序）
  const [agentStatuses, setAgentStatuses] = useState<AgentStatus[]>([])
  
  // 思考记录列表
  const [thoughts, setThoughts] = useState<ThoughtRecord[]>([])
  
  // Artifact 列表
  const [artifacts, setArtifacts] = useState<ArtifactRecord[]>([])
  
  // 中断请求
  const [interruptRequest, setInterruptRequest] = useState<InterruptEvent | null>(null)
  
  // 流式内容累积
  const [streamContent, setStreamContent] = useState<string>('')
  
  // 是否正在流式传输
  const [isStreaming, setIsStreaming] = useState<boolean>(false)
  
  // 错误信息
  const [error, setError] = useState<Error | null>(null)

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
        setAgentStatuses(prev => [...prev, {
          agent: statusEvent.agent,
          phase: statusEvent.phase || 'unknown',
          content: statusEvent.content,
          progress: statusEvent.progress,
          timestamp: statusEvent.timestamp
        }])
        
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
            session_id: sessionIdRef.current
          })
          
          setIsStreaming(true)
        }
        break
      }

      case EventType.THOUGHT: {
        const thoughtEvent = event as ThoughtEvent
        
        // 添加思考记录
        setThoughts(prev => [...prev, {
          id: `thought_${Date.now()}_${Math.random()}`,
          agent: thoughtEvent.agent,
          content: thoughtEvent.content,
          thought_type: thoughtEvent.thought_type || 'reasoning',
          timestamp: thoughtEvent.timestamp
        }])
        break
      }

      case EventType.STREAM: {
        const streamEvent = event as StreamEvent
        
        // 累积流式内容
        setStreamContent(prev => prev + streamEvent.delta)
        
        // 更新消息内容
        setCurrentMessage(prev => prev ? {
          ...prev,
          content: prev.content + streamEvent.delta
        } : null)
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
          setCurrentMessage(prev => prev ? {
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
        setCurrentMessage(prev => prev ? {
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
        setCurrentMessage(prev => prev ? {
          ...prev,
          isStreaming: false,
          content: prev.content || `❌ 错误: ${errorEvent.content}`
        } : null)
        
        setIsStreaming(false)
        break
      }

      case EventType.COMPLETE: {
        const completeEvent = event as CompleteEvent
        
        // 完成消息
        if (currentMessage) {
          const completedMessage: ChatMessage = {
            ...currentMessage,
            isStreaming: false,
            content: streamContent || currentMessage.content,
            // 添加元数据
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
            }))
          }
          
          // 通知消息完成
          if (options.onMessageComplete) {
            options.onMessageComplete(completedMessage)
          }
          
          // 清空当前消息
          setCurrentMessage(null)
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
   * 重置状态
   */
  const reset = useCallback(() => {
    setCurrentMessage(null)
    setAgentStatuses([])
    setThoughts([])
    setArtifacts([])
    setInterruptRequest(null)
    setStreamContent('')
    setError(null)
    setIsStreaming(false)
    messageIdRef.current = ''
    sessionIdRef.current = ''
  }, [])

  return {
    // 核心状态
    currentMessage,
    agentStatuses,
    thoughts,
    artifacts,
    interruptRequest,
    streamContent,
    isStreaming,
    error,

    // 方法
    send,
    reset
  }
}

