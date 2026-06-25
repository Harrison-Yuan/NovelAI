/**
 * Chat 流式处理 Hook - 2026 最佳实践
 * 
 * 基于新的 SSE 架构（6 种事件类型）
 * 
 * 核心改进：
 * 1. 适配新的事件类型（content, metadata, log, debug, interrupt, error）
 * 2. 分层信息管理（L0-L3）
 * 3. 类型安全的事件处理
 * 4. 不做向后兼容
 */

import { useState, useCallback, useRef } from 'react'
import { connectToChatSSE } from '@/api/sse.client'
import {
  type AnySSEEvent,
  EventType,
  type ContentEvent,
  type MetadataEvent,
  type LogEvent,
  type DebugEvent,
  type InterruptEvent,
  type ErrorEvent,
  type DoneEvent,
} from '@/types/sse.types'
import type { ChatMessage } from '@/types/chat.types'

interface UseChatStreamOptions {
  onMessageComplete?: (message: ChatMessage) => void
  onError?: (error: Error) => void
}

export function useChatStream(options: UseChatStreamOptions = {}) {
  // 当前消息状态
  const [currentMessage, setCurrentMessage] = useState<ChatMessage | null>(null)
  const [isStreaming, setIsStreaming] = useState(false)
  const [error, setError] = useState<Error | null>(null)

  // Refs
  const messageIdRef = useRef<string>('')
  const sessionIdRef = useRef<string>('')
  const sseClientRef = useRef<any>(null)
  const completedRef = useRef(false)  // 防止 onMessageComplete 被多次调用

  /**
   * 处理 SSE 事件
   */
  const handleSSEEvent = useCallback((event: AnySSEEvent) => {
    console.log('[SSE Event]', event.type, event)

    switch (event.type) {
      case EventType.CONTENT: {
        const contentEvent = event as ContentEvent

        // 如果 currentMessage 尚未初始化，自动初始化
        if (!messageIdRef.current) {
          messageIdRef.current = `msg_${Date.now()}`
          sessionIdRef.current = (event.metadata as any)?.session_id || ''

          setCurrentMessage({
            id: messageIdRef.current,
            role: 'assistant',
            content: contentEvent.content,
            timestamp: contentEvent.timestamp,
            isStreaming: true,
            session_id: sessionIdRef.current,
            metadata: {},
            logs: [],
            debug: []
          })

          setIsStreaming(true)
        } else {
          // 追加内容（同时清除思考中状态）
          setCurrentMessage(prev => prev ? {
            ...prev,
            isThinking: false,
            content: prev.content + contentEvent.content
          } : null)
        }

        // 检查是否为最后一块
        if (contentEvent.metadata?.is_final && !completedRef.current) {
          completedRef.current = true
          setCurrentMessage(prev => {
            if (!prev) return null

            const completedMessage: ChatMessage = {
              ...prev,
              isStreaming: false
            }

            // 通知消息完成
            if (options.onMessageComplete) {
              options.onMessageComplete(completedMessage)
            }

            // 🔥 立即返回 null，避免重复显示
            return null
          })

          setIsStreaming(false)

          // 清空引用
          messageIdRef.current = ''
          sessionIdRef.current = ''
        }

        break
      }

      case EventType.METADATA: {
        const metadataEvent = event as MetadataEvent

        console.log('[SSE] Metadata event:', metadataEvent.metadata)

        // 🔥 章节写入通知 → 刷新章节列表
        if (metadataEvent.metadata?.action === "chapter_saved" && metadataEvent.metadata?.chapter_id) {
          console.log('[SSE] 📡 收到章节写入通知:', metadataEvent.metadata?.chapter_id)
          import('@/stores/novel.store').then(({ useNovelStore }) => {
            useNovelStore.getState().refreshChapterList()
            console.log('[SSE] ✅ 章节列表刷新已触发:', metadataEvent.metadata?.chapter_id)
          }).catch(err => {
            console.error('[SSE] ❌ 刷新章节列表失败:', err)
          })
        }

        // 如果消息未初始化，先初始化
        if (!messageIdRef.current) {
          messageIdRef.current = `msg_${Date.now()}`
          sessionIdRef.current = (event.metadata as any)?.session_id || ''

          setCurrentMessage({
            id: messageIdRef.current,
            role: 'assistant',
            content: '',
            timestamp: metadataEvent.timestamp,
            isStreaming: true,
            session_id: sessionIdRef.current,
            metadata: metadataEvent.metadata || {},
            logs: [],
            debug: []
          })

          setIsStreaming(true)
        } else {
          // 合并元数据
          setCurrentMessage(prev => prev ? {
            ...prev,
            metadata: {
              ...prev.metadata,
              ...metadataEvent.metadata
            }
          } : null)
        }

        // 🔥 检查是否标记为完成
        if (metadataEvent.metadata?.completed) {
          console.log('[SSE] Session completed (metadata.completed=true)')
          console.log('[SSE] Final metadata:', metadataEvent.metadata)

          // ✅ 只标记为非流式状态，不清空消息（等待 done 事件）
          setCurrentMessage(prev => prev ? {
            ...prev,
            isStreaming: false
          } : null)

          setIsStreaming(false)

          // ❌ 不要在这里清空！等待 done 事件或后续 content 事件
          console.log('[SSE] Waiting for done event to complete...')
        }

        break
      }

      case EventType.LOG: {
        const logEvent = event as LogEvent

        // 如果消息未初始化，先初始化
        if (!messageIdRef.current) {
          messageIdRef.current = `msg_${Date.now()}`
          sessionIdRef.current = (event.metadata as any)?.session_id || ''

          setCurrentMessage({
            id: messageIdRef.current,
            role: 'assistant',
            content: '',
            timestamp: logEvent.timestamp,
            isStreaming: true,
            isThinking: true,
            session_id: sessionIdRef.current,
            metadata: {},
            logs: [{
              id: `log_${Date.now()}_${Math.random()}`,
              log_type: logEvent.metadata?.log_type || 'thought',
              content: logEvent.content,
              internal_agent: logEvent.metadata?.internal_agent,
              tool_name: logEvent.metadata?.tool_name,
              phase: logEvent.metadata?.phase,
              timestamp: logEvent.timestamp
            }],
            debug: []
          })

          setIsStreaming(true)
        } else {
          // 记录日志：thought 保持思考中状态，其他类型清除
          const isThought = (logEvent.metadata?.log_type || 'thought') === 'thought'
          setCurrentMessage(prev => prev ? {
            ...prev,
            isThinking: isThought ? prev.isThinking : false,
            logs: [
              ...(prev.logs || []),
              {
                id: `log_${Date.now()}_${Math.random()}`,
                log_type: logEvent.metadata?.log_type || 'thought',
                content: logEvent.content,
                internal_agent: logEvent.metadata?.internal_agent,
                tool_name: logEvent.metadata?.tool_name,
                phase: logEvent.metadata?.phase,
                timestamp: logEvent.timestamp
              }
            ]
          } : null)
        }

        break
      }

      case EventType.DEBUG: {
        const debugEvent = event as DebugEvent

        // 添加调试信息
        setCurrentMessage(prev => prev ? {
          ...prev,
          debug: [
            ...(prev.debug || []),
            {
              id: `debug_${Date.now()}_${Math.random()}`,
              content: debugEvent.content,
              event_type: debugEvent.metadata?.event_type,
              node_id: debugEvent.metadata?.node_id,
              state_snapshot: debugEvent.metadata?.state_snapshot,
              timestamp: debugEvent.timestamp
            }
          ]
        } : null)

        break
      }

      case EventType.INTERRUPT: {
        const interruptEvent = event as InterruptEvent

        // 设置中断请求
        setCurrentMessage(prev => prev ? {
          ...prev,
          taskReviewRequest: {
            reason: interruptEvent.metadata.reason,
            options: interruptEvent.metadata.options || [],
            timestamp: interruptEvent.timestamp
          },
          isStreaming: false
        } : null)

        setIsStreaming(false)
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

      case EventType.DONE: {
        // 🔥 会话结束事件
        if (completedRef.current) break  // 已通过 is_final 完成，跳过
        completedRef.current = true
        console.log('[SSE] Session done')

        setCurrentMessage(prev => {
          if (!prev) return null

          const completedMessage: ChatMessage = {
            ...prev,
            isStreaming: false
          }

          // 通知消息完成
          if (options.onMessageComplete) {
            options.onMessageComplete(completedMessage)
          }

          // 🔥 立即返回 null，避免重复显示
          return null
        })

        setIsStreaming(false)

        // 清空引用
        messageIdRef.current = ''
        sessionIdRef.current = ''

        break
      }

      default:
        console.warn('[SSE] Unknown event type:', (event as any).type)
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
      // 重置状态
      setError(null)
      completedRef.current = false

      // 🔥 立即标记为 streaming，防止后续消息在首个 SSE 事件到来前绕过队列
      setIsStreaming(true)

      // 🔥 立即显示"思考中"占位消息，消除用户感知延迟
      const thinkingId = `msg_${Date.now()}`
      messageIdRef.current = thinkingId
      sessionIdRef.current = ''
      setCurrentMessage({
        id: thinkingId,
        role: 'assistant',
        content: '',
        timestamp: new Date().toISOString(),
        isStreaming: true,
        isThinking: true,
        session_id: '',
        metadata: {},
        logs: [],
        debug: []
      })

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

      // 保存客户端引用
      sseClientRef.current = client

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
    // 断开 SSE 连接
    if (sseClientRef.current) {
      try {
        sseClientRef.current.disconnect()
        console.log('[SSE] Connection cancelled')
      } catch (error) {
        console.error('[SSE] Failed to disconnect:', error)
      }
      sseClientRef.current = null
    }

    // 重置状态
    setIsStreaming(false)
    setError(null)
  }, [])

  /**
   * 重置状态
   */
  const reset = useCallback(() => {
    // 先取消连接
    cancel()

    // 重置状态
    setCurrentMessage(null)
    setError(null)
    messageIdRef.current = ''
    sessionIdRef.current = ''
  }, [cancel])

  return {
    // 核心状态
    currentMessage,
    isStreaming,
    error,

    // 方法
    send,
    cancel,
    reset
  }
}
