/**
 * Chat 流式处理 Hook — 精简版
 *
 * 设计哲学：只处理 content / done 两种事件类型。
 * 所有工具调用信息通过 content 事件的 called_tools / actions 字段内嵌，
 * 前端不主动展示，仅用于触发副作用（如刷新章节列表）。
 */

import { useState, useCallback, useRef } from 'react'
import { connectToChatSSE } from '@/api/sse.client'
import {
  type AnySSEEvent,
  EventType,
  type ContentEvent,
  type ThoughtEvent,
} from '@/types/sse.types'
import type { ChatMessage } from '@/types/chat.types'

interface UseChatStreamOptions {
  onMessageComplete?: (message: ChatMessage) => void
  onError?: (error: Error) => void
}

export function useChatStream(options: UseChatStreamOptions = {}) {
  const [currentMessage, setCurrentMessage] = useState<ChatMessage | null>(null)
  const [isStreaming, setIsStreaming] = useState(false)
  const [error, setError] = useState<Error | null>(null)

  const messageIdRef = useRef<string>('')
  const sessionIdRef = useRef<string>('')
  const sseClientRef = useRef<any>(null)
  const completedRef = useRef(false)
  const requestIdRef = useRef(0)  // 🔥 递增序号，过滤旧连接延迟事件

  /**
   * 处理统一 content / done 事件
   */
  const handleSSEEvent = useCallback((event: AnySSEEvent) => {
    if (event.type === EventType.THOUGHT) {
      // 🔥 推理过程独立通道：追加到 message.thinking（不混入 content）
      const thoughtEvent = event as ThoughtEvent

      // ⛔ 消息已完成，忽略后续事件
      if (completedRef.current) return

      if (!thoughtEvent.content) return

      setCurrentMessage(prev => {
        const base: ChatMessage = prev ?? {
          id: messageIdRef.current || `msg_${Date.now()}`,
          role: 'assistant',
          content: '',
          timestamp: thoughtEvent.timestamp,
          isStreaming: true,
          session_id: thoughtEvent.session_id || '',
          metadata: {},
          logs: [],
          debug: [],
        }
        // 首次事件也初始化 messageIdRef / sessionIdRef（thought 可能先于 content 到达）
        if (!messageIdRef.current) messageIdRef.current = base.id
        if (!sessionIdRef.current) sessionIdRef.current = base.session_id || ''
        setIsStreaming(true)
        return {
          ...base,
          thinking: (base.thinking || '') + thoughtEvent.content,
        }
      })
      return
    }

    if (event.type === EventType.CONTENT) {
      const contentEvent = event as ContentEvent

      // ⛔ 消息已完成，忽略后续事件（防止质量审计等后置事件污染）
      if (completedRef.current) {
        console.log('[SSE] ⛔ CONTENT ignored: completedRef=true')
        return
      }

      // 初始化消息
      if (!messageIdRef.current) {
        console.log('[SSE] 🆕 Initializing message from content event')
        messageIdRef.current = `msg_${Date.now()}`
        sessionIdRef.current = contentEvent.session_id || ''

        setCurrentMessage({
          id: messageIdRef.current,
          role: 'assistant',
          content: contentEvent.content,
          timestamp: contentEvent.timestamp,
          isStreaming: true,
          session_id: sessionIdRef.current,
          metadata: {},
          logs: [],
          debug: [],
        })

        setIsStreaming(true)
      } else {
        // 追加内容
        setCurrentMessage(prev => {
          if (!prev) {
            console.log('[SSE] ⚠️ CONTENT prev=null, creating fresh')
            // 🔥 修复 race condition：send() 的占位消息尚未提交，
            // SSE 事件就先到了，prev 为 null。在此直接创建新消息。
            messageIdRef.current = messageIdRef.current || `msg_${Date.now()}`
            sessionIdRef.current = contentEvent.session_id || ''
            return {
              id: messageIdRef.current,
              role: 'assistant',
              content: contentEvent.content,
              timestamp: contentEvent.timestamp,
              isStreaming: true,
              session_id: sessionIdRef.current,
              metadata: {},
              logs: [],
              debug: [],
            }
          }
          console.log('[SSE] 📝 Appending content, prev.len=', prev.content.length, '+', contentEvent.content.length)
          return {
            ...prev,
            content: prev.content + contentEvent.content,
          }
        })
      }

      // 🔥 处理内嵌的 called_tools（开发者模式展示）
      const ctList = contentEvent.called_tools
      if (ctList && ctList.length > 0) {
        setCurrentMessage(prev => {
          if (!prev) return prev  // prev 为 null 无法携带 called_tools，跳过
          return {
            ...prev,
            called_tools: [
              ...(prev.called_tools || []),
              ...ctList.map(ct => ({
                name: String(ct.name || ''),
                args: (ct.args || {}) as Record<string, string>,
                success: Boolean(ct.success),
                summary: ct.summary ? String(ct.summary) : undefined,
              })),
            ],
          }
        })
      }

      // 🔥 处理内嵌的副作用（如刷新章节列表）
      if (contentEvent.actions) {
        for (const action of contentEvent.actions) {
          if (action.type === 'chapter_saved' && action.chapter_id) {
            console.log('[SSE] 📡 章节保存，刷新列表:', action.chapter_id)
            import('@/stores/novel.store').then(({ useNovelStore }) => {
              useNovelStore.getState().refreshChapterList()
            }).catch(err => {
              console.error('[SSE] ❌ 刷新章节列表失败:', err)
            })
          }
        }
      }

      // 🔥 处理会话级 Token 统计（final content 事件携带）
      if (contentEvent.stats) {
        const s = contentEvent.stats
        setCurrentMessage(prev => {
          if (!prev) return prev
          return {
            ...prev,
            metadata: {
              ...(prev.metadata || {}),
              tokens: s.tokens,
              prompt_tokens: s.prompt_tokens,
              completion_tokens: s.completion_tokens,
              cache_hit_rate: s.cache_hit_rate,
              tokens_saved: s.tokens_saved,
              context_estimated: s.context_estimated,
              cost_rmb: s.cost_rmb,
            },
          }
        })
      }

      // 🔥 注意：不再通过 content.is_final 标记完成
      // 所有完成事件统一由 DONE 事件处理，防止后置事件污染消息状态
    } else if (event.type === EventType.DONE) {
      // 会话结束
      if (completedRef.current) {
        console.log('[SSE] ⛔ DONE ignored: completedRef=true')
        return
      }
      console.log('[SSE] 🏁 DONE received, about to complete')
      completedRef.current = true

      setCurrentMessage(prev => {
        if (!prev) {
          console.log('[SSE] ⛔ DONE handler: prev is null, message lost!')
          return null
        }
        console.log('[SSE] ✅ DONE handler: completing message, content len=', prev.content.length)
        const completedMessage: ChatMessage = { ...prev, isStreaming: false }
        options.onMessageComplete?.(completedMessage)
        return null
      })
      setIsStreaming(false)
      messageIdRef.current = ''
      sessionIdRef.current = ''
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
      setError(null)
      completedRef.current = false
      setIsStreaming(true)

      // 立即显示占位消息
      const thinkingId = `msg_${Date.now()}`
      messageIdRef.current = thinkingId
      sessionIdRef.current = ''
      setCurrentMessage({
        id: thinkingId,
        role: 'assistant',
        content: '',
        timestamp: new Date().toISOString(),
        isStreaming: true,
        session_id: '',
        metadata: {},
        logs: [],
        debug: [],
      })

      const { currentSessionId } = await import('@/stores/chat.store').then(m => m.useChatStore.getState())

      // 🔥 递增请求序号，旧连接的延迟事件会因序号不匹配而被丢弃
      const currentRequestId = ++requestIdRef.current
      console.log(`[SSE] 🚀 send() requestId=${currentRequestId}, completedRef reset to false`)

      const client = connectToChatSSE(
        message,
        { ...context, session_id: currentSessionId },
        {
          onEvent: (event) => {
            // 🔥 丢弃旧连接的延迟事件（序号不匹配说明有新请求取代了当前连接）
            if (requestIdRef.current !== currentRequestId) {
              console.log('[SSE] 🗑️ Dropping stale event, expected requestId:', currentRequestId, 'actual:', requestIdRef.current)
              return
            }
            console.log('[SSE] Event received:', event.type, JSON.stringify(event).substring(0, 100))
            handleSSEEvent(event)
          },
          onError: (error) => {
            console.error('[SSE] Connection error:', error)
            setError(error)
            setIsStreaming(false)
            options.onError?.(error)
          },
        }
      )

      sseClientRef.current = client
      client.connect()
    } catch (error) {
      const err = error as Error
      setError(err)
      setIsStreaming(false)
      options.onError?.(err)
    }
  }, [handleSSEEvent, options])

  const cancel = useCallback(() => {
    if (sseClientRef.current) {
      try {
        sseClientRef.current.disconnect()
      } catch (error) {
        console.error('[SSE] Failed to disconnect:', error)
      }
      sseClientRef.current = null
    }
    setIsStreaming(false)
    setError(null)
  }, [])

  const reset = useCallback(() => {
    cancel()
    setCurrentMessage(null)
    setError(null)
    messageIdRef.current = ''
    sessionIdRef.current = ''
  }, [cancel])

  return {
    currentMessage,
    isStreaming,
    error,
    send,
    cancel,
    reset,
  }
}
