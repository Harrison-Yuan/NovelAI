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
  // 🔥 从全局 store 获取所有状态
  const {
    currentMessage,
    isStreaming,
    error,
    agentStatuses,
    thoughts,
    streamRecords,
    streamContent,
    setCurrentMessage,
    setIsStreaming,
    setError,
    updateCurrentMessage,
    setSSEClient,
    addAgentStatus,
    addThought,
    addStreamRecord,
    setAgentStatuses,
    setThoughts,
    setStreamRecords,
    setStreamContent
  } = useSSEStore()

  // 🔥 Artifact 列表（保留本地状态，因为不需要跨组件共享）
  const [artifacts, setArtifacts] = useState<ArtifactRecord[]>([])

  // 🔥 中断请求（保留本地状态）
  const [interruptRequest, setInterruptRequest] = useState<InterruptEvent | null>(null)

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
          content_type: (statusEvent.metadata?.content_type as string) || 'text',
          progress: statusEvent.progress,
          timestamp: statusEvent.timestamp
        }

        // 🔥 添加到全局 store
        addAgentStatus(newStatus)

        // 🔥 实时更新 currentMessage 的 subagent_logs
        updateCurrentMessage(current => {
          if (!current) return null
          // ✅ 从 store 获取最新状态
          const latestStatuses = useSSEStore.getState().agentStatuses
          return {
            ...current,
            subagent_logs: latestStatuses.map(status => ({
              type: 'end' as const,
              subagent_type: status.agent,
              subagent_display: status.agent,
              success: true,
              summary: status.content,
              content_type: (status as any).content_type || 'text',
              timestamp: status.timestamp
            }))

          }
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

        // 🔥 添加到全局 store
        addThought(newThought)

        // 🔥 实时更新 currentMessage 的 internal_thoughts
        updateCurrentMessage(current => {
          if (!current) return null
          // ✅ 从 store 获取最新状态
          const latestThoughts = useSSEStore.getState().thoughts
          return {
            ...current,
            internal_thoughts: latestThoughts.map(thought => ({
              subagent: thought.agent,
              thought_type: thought.thought_type,
              content: thought.content,
              timestamp: thought.timestamp
            }))
          }
        })
        break
      }

      case EventType.STREAM: {
        const streamEvent = event as StreamEvent

        // 🔥 如果 currentMessage 尚未初始化（没有先收到 STATUS 事件），自动初始化
        // 场景：chat 意图直接走 output_node → push_stream，没有 push_status
        if (!messageIdRef.current) {
          messageIdRef.current = `msg_${Date.now()}`
          sessionIdRef.current = streamEvent.session_id || ''

          setCurrentMessage({
            id: messageIdRef.current,
            role: 'assistant',
            content: '',
            timestamp: streamEvent.timestamp,
            isStreaming: true,
            session_id: sessionIdRef.current,
            subagent_logs: [],
          })

          setIsStreaming(true)
        }

        // 🔥 记录流式内容（用于时间线展示）
        const newStreamRecord = {
          id: `stream_${Date.now()}_${Math.random()}`,
          agent: streamEvent.agent,
          content: streamEvent.content,
          timestamp: streamEvent.timestamp
        }

        // 🔥 添加到全局 store（会自动累积 streamContent）
        addStreamRecord(newStreamRecord)

        // 🔥 实时更新 currentMessage
        updateCurrentMessage(current => {
          if (!current) return null
          // ✅ 从 store 获取最新状态
          const latestRecords = useSSEStore.getState().streamRecords
          const latestContent = useSSEStore.getState().streamContent
          return {
            ...current,
            content: latestContent,
            stream_records: latestRecords
          }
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

        // 📄 处理 result_ref 类型 — 文件链接卡片
        if (artifactEvent.artifact_type === 'result_ref' ||
          (artifactEvent.metadata as any)?.artifact_type === 'result_ref') {
          const resultRef = (artifactEvent.metadata as any)?.result_ref || artifactEvent.artifact_data
          if (resultRef) {
            updateCurrentMessage(prev => prev ? {
              ...prev,
              inline_results: [...(prev.inline_results || []), resultRef]
            } : null)
          }
        }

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
        // ✅ 从 store 获取最新的 currentMessage
        const latestMessage = useSSEStore.getState().currentMessage

        if (latestMessage) {
          // 🔥 从 COMPLETE 事件的 metadata 中提取 Token 统计
          const completeEvent = event as any
          const metadata = completeEvent.metadata || {}

          // ✅ 从 store 获取最新状态
          const latestStatuses = useSSEStore.getState().agentStatuses
          const latestThoughts = useSSEStore.getState().thoughts
          const latestRecords = useSSEStore.getState().streamRecords
          const latestContent = useSSEStore.getState().streamContent

          const completedMessage: ChatMessage = {
            ...latestMessage,
            isStreaming: false,
            content: latestContent || latestMessage.content,
            // 🔥 添加 Token 统计
            tokens_used: metadata.tokens_used || 0,
            prompt_tokens: metadata.prompt_tokens || 0,
            completion_tokens: metadata.completion_tokens || 0,
            cache_hit_tokens: metadata.cache_hit_tokens || 0,
            cache_hit_rate: metadata.cache_hit_rate || 0,
            tokens_saved: metadata.tokens_saved || 0,
            // 🔥 添加完整的元数据（包含 stream_records）
            subagent_logs: latestStatuses.map(status => ({
              type: 'end' as const,
              subagent_type: status.agent,
              subagent_display: status.agent,
              success: true,
              summary: status.content,
              content_type: (status as any).content_type || 'text',
              timestamp: status.timestamp
            })),
            internal_thoughts: latestThoughts.map(thought => ({
              subagent: thought.agent,
              thought_type: thought.thought_type,
              content: thought.content,
              timestamp: thought.timestamp
            })),
            stream_records: latestRecords.map(record => ({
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

          // 🔥 检测 chapter_written 通知，自动刷新前端章节
          if (metadata.chapter_written) {
            const { chapter_id, is_new } = metadata.chapter_written
            if (chapter_id) {
              console.log('[SSE] 📡 检测到章节写入，刷新章节:', chapter_id, '是否新建:', is_new)
              import('@/stores/novel.store').then(({ useNovelStore }) => {
                if (is_new) {
                  // 新建章节 → 重新加载完整章节列表
                  useNovelStore.getState().refreshChapterList()
                } else {
                  // 更新现有章节 → 只刷新该章节内容
                  useNovelStore.getState().refreshChapter(chapter_id)
                }
              }).catch(err => {
                console.error('[SSE] 刷新章节失败:', err)
              })
            }
          }

          // 通知消息完成（携带 inline_results 以便前端在历史重载时可以保留结果卡片）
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
  }, [options])

  /**
   * 发送消息
   */
  const send = useCallback(async (
    message: string,
    context?: Record<string, any>
  ) => {
    try {
      // 🔥 重置全局状态
      useSSEStore.getState().reset()

      // 重置本地状态
      setArtifacts([])
      setInterruptRequest(null)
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
  }, [handleSSEEvent, options, setError, setIsStreaming, setSSEClient])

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

    // 🔥 重置全局状态
    useSSEStore.getState().reset()

    // 重置本地状态
    setArtifacts([])
    setInterruptRequest(null)
    messageIdRef.current = ''
    sessionIdRef.current = ''
  }, [cancel])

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

