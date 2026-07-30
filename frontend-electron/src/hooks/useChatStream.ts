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

  /**
   * 处理统一 content / done 事件
   */
  const handleSSEEvent = useCallback((event: AnySSEEvent) => {
    if (event.type === EventType.CONTENT) {
      const contentEvent = event as ContentEvent

      // 初始化消息
      if (!messageIdRef.current) {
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
        setCurrentMessage(prev => prev ? {
          ...prev,
          content: prev.content + contentEvent.content,
        } : null)
      }

      // 🔥 处理内嵌的 called_tools（开发者模式展示）
      const ctList = contentEvent.called_tools
      if (ctList && ctList.length > 0) {
        setCurrentMessage(prev => prev ? {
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
        } : null)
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

      // 标记完成
      if (contentEvent.is_final && !completedRef.current) {
        completedRef.current = true
        setCurrentMessage(prev => {
          if (!prev) return null
          const completedMessage: ChatMessage = { ...prev, isStreaming: false }
          options.onMessageComplete?.(completedMessage)
          return null
        })
        setIsStreaming(false)
        messageIdRef.current = ''
        sessionIdRef.current = ''
      }
    } else if (event.type === EventType.DONE) {
      // 会话结束
      if (completedRef.current) return
      completedRef.current = true

      setCurrentMessage(prev => {
        if (!prev) return null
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

      const client = connectToChatSSE(
        message,
        { ...context, session_id: currentSessionId },
        {
          onEvent: handleSSEEvent,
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
