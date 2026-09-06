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
  type NoticeEvent,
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
    if (event.type === EventType.NOTICE) {
      // 🔥 系统提示自成一条车道：按到达顺序追加，绝不并进正文或思考步骤。
      // 这些句子以前走 push_content(不带 round)，前端按 round 排序时它们被顶到
      // 整条链最前 —— 作者先看到"⏳ 剩余轮次"再看到 Agent 干了什么，顺序是反的。
      const noticeEvent = event as NoticeEvent

      if (completedRef.current) return
      if (!noticeEvent.content) return

      setCurrentMessage(prev => {
        const base: ChatMessage = prev ?? {
          id: messageIdRef.current || `msg_${Date.now()}`,
          role: 'assistant',
          content: '',
          timestamp: noticeEvent.timestamp,
          isStreaming: true,
          session_id: noticeEvent.session_id || '',
          metadata: {},
          logs: [],
          debug: [],
        }
        if (!messageIdRef.current) messageIdRef.current = base.id
        if (!sessionIdRef.current) sessionIdRef.current = base.session_id || ''
        setIsStreaming(true)
        return {
          ...base,
          notices: [
            ...(base.notices || []),
            {
              kind: noticeEvent.kind || 'info',
              text: noticeEvent.content,
              timestamp: noticeEvent.timestamp,
            },
          ],
        }
      })
      return
    }

    if (event.type === EventType.THOUGHT) {
      // 🔥 推理过程独立通道：按 tool loop 轮次（round）累积到 thinkingSteps，
      // 每轮一段思考；无 round 时归入兜底步骤 0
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

        const round = thoughtEvent.round ?? 0
        const steps = [...(base.thinkingSteps || [])]
        const idx = steps.findIndex(s => s.round === round)
        if (idx >= 0) {
          steps[idx] = { ...steps[idx], content: steps[idx].content + thoughtEvent.content }
        } else {
          steps.push({ round, content: thoughtEvent.content })
        }
        return {
          ...base,
          thinkingSteps: steps,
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
              // 🔥 阶段回复归属到该轮思考步骤
              thinkingSteps: [
                { round: contentEvent.round ?? 0, content: '', reply: contentEvent.content },
              ],
            }
          }
          console.log('[SSE] 📝 Appending content, prev.len=', prev.content.length, '+', contentEvent.content.length)
          // 🔥 阶段回复按轮次归属：追加到 thinkingSteps[round].reply
          const steps = [...(prev.thinkingSteps || [])]
          const round = contentEvent.round ?? 0
          const idx = steps.findIndex(s => s.round === round)
          if (contentEvent.content) {
            if (idx >= 0) {
              steps[idx] = {
                ...steps[idx],
                reply: (steps[idx].reply || '') + contentEvent.content,
              }
            } else {
              steps.push({ round, content: '', reply: contentEvent.content })
            }
          }
          return {
            ...prev,
            content: prev.content + contentEvent.content,
            thinkingSteps: steps,
          }
        })
      }

      // 🔥 处理内嵌的 called_tools / conclusion（阶段性结论归属到对应思考步骤）
      const ctList = contentEvent.called_tools
      const conclusion = contentEvent.conclusion
      if ((ctList && ctList.length > 0) || conclusion) {
        setCurrentMessage(prev => {
          if (!prev) return prev  // prev 为 null 无法携带，跳过
          const round = contentEvent.round ?? 0
          const steps = [...(prev.thinkingSteps || [])]
          const actions = ctList ? ctList.map(ct => ({
            name: String(ct.name || ''),
            summary: ct.summary ? String(ct.summary) : undefined,
          })) : []
          const idx = steps.findIndex(s => s.round === round)
          if (idx >= 0) {
            steps[idx] = {
              ...steps[idx],
              ...(conclusion ? { conclusion } : {}),
              ...(actions.length > 0
                ? { actions: [...(steps[idx].actions || []), ...actions] }
                : {}),
            }
          } else {
            const newStep: { round: number; content: string; conclusion?: string; actions?: typeof actions } = { round, content: '' }
            if (conclusion) newStep.conclusion = conclusion
            if (actions.length > 0) newStep.actions = actions
            steps.push(newStep)
          }
          return {
            ...prev,
            thinkingSteps: steps,
            called_tools: ctList
              ? [
                  ...(prev.called_tools || []),
                  ...ctList.map(ct => ({
                    name: String(ct.name || ''),
                    args: (ct.args || {}) as Record<string, string>,
                    success: Boolean(ct.success),
                    summary: ct.summary ? String(ct.summary) : undefined,
                  })),
                ]
              : prev.called_tools,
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
          } else if (action.type === 'proposal_pending' && action.chapter_id) {
            // AI 交来的不是"已改好的正文"而是"等你点同意的提案"：磁盘没动，
            // 所以这里绝不刷章节列表（那只会重读一份没变的正文），
            // 只刷审阅面板 —— 面板展开就是这套流程唯一的"改完了"信号。
            console.log('[SSE] 📝 待审提案:', action.chapter_id)
            import('@/stores/proposal.store').then(({ useProposalStore }) => {
              void useProposalStore.getState().refresh()
            }).catch(err => {
              console.error('[SSE] ❌ 刷新待审提案失败:', err)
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
        // 🔥 收敛正文为最终回复（最后一个有 reply 的轮次），与后端保存语义一致：
        // 阶段回复留在 thinkingSteps[].reply，正文区只显示最终结论
        const steps = prev.thinkingSteps || []
        let lastReply = ''
        for (const s of steps) {
          if (s.reply) lastReply = s.reply
        }
        const completedMessage: ChatMessage = {
          ...prev,
          isStreaming: false,
          content: lastReply || prev.content,
        }
        options.onMessageComplete?.(completedMessage)
        return null
      })
      setIsStreaming(false)
      messageIdRef.current = ''
      sessionIdRef.current = ''

      // 🔥 回合收尾无条件重拉一次章节列表。
      //
      // 为什么要有这层兜底：列表是磁盘的派生视图，而"通知前端重拉"是一串按工具名
      // 点名的白名单——漏一个（create_chapter 就漏过）作者就得重开作品才看见新章。
      // 逐条通知仍保留（长任务中途就该看见），但正确性不该依赖"每个写盘工具都记得推"。
      // 一次回合就一个廉价请求，换来的是任何漏推都会在回合结束时自动纠偏。
      import('@/stores/novel.store').then(({ useNovelStore }) => {
        useNovelStore.getState().refreshChapterList()
      }).catch(err => {
        console.error('[SSE] ❌ 回合结束刷新章节列表失败:', err)
      })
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
