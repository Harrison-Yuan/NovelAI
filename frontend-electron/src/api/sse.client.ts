/**
 * SSE 客户端 —— 一条 POST 出去、流式回来的连接
 *
 * 这里曾有两个类：`SSEClient`（浏览器原生 EventSource）与 `createFetchSSEClient`。
 * 后者整体覆盖前者的 `connect()`，因为 EventSource 不支持 POST —— 于是
 * `connect` / `registerEventListeners` / `handleRawEvent` / `scheduleReconnect`
 * 那一整套连同 `SSEConnectionState` 状态机全是**不可达代码**，
 * 注释里还写着"支持 7 种标准事件类型"（`EventType` 只有 4 种）。
 *
 * 更实在的一条：那个假 `disconnect()` 只关 EventSource（从来没建过），
 * fetch 的 reader 没人中止 —— 点"取消"之后旧流还在往投影上并事件。
 * 现在 `disconnect()` 真的中止那条流。
 */

import { EventType, type AnySSEEvent } from '@/types/sse.types'
import { useAuthStore } from '@/stores/auth.store'

/** 一帧解析失败之外的唯一对外接口 */
export interface ChatStreamHandle {
  connect: () => void
  disconnect: () => void
}

export interface ChatSSEOptions {
  onEvent: (event: AnySSEEvent) => void
  onError?: (error: Error) => void
}

/**
 * 连接 Chat 端点（`/api/ws-agent/chat`：POST 请求体 + SSE 响应流）
 */
export function connectToChatSSE(
  message: string,
  context: Record<string, any>,
  options: ChatSSEOptions
): ChatStreamHandle {
  const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:18888'
  // 桌面端 access token 仅存于 zustand store（内存）；localStorage 仅兼容旧版本
  const token =
    useAuthStore.getState().token ||
    localStorage.getItem('authToken') ||
    localStorage.getItem('token')

  const controller = new AbortController()

  /** 把一帧 data 交给上层；解析失败只记账，不中断整条流 */
  const emit = (eventName: string, raw: string) => {
    try {
      const parsed = JSON.parse(raw)
      options.onEvent({ type: parsed.type || eventName || EventType.CONTENT, ...parsed } as AnySSEEvent)
    } catch (e) {
      console.error('[SSE] Failed to parse data:', e, 'Data:', raw)
    }
  }

  const connect = async () => {
    try {
      const response = await fetch(`${API_BASE_URL}/api/ws-agent/chat`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
        body: JSON.stringify({ message, session_id: context.session_id, context }),
        signal: controller.signal,
      })

      if (!response.ok) throw new Error(`HTTP error! status: ${response.status}`)

      const reader = response.body?.getReader()
      if (!reader) throw new Error('No response body')

      const decoder = new TextDecoder()
      let buffer = ''
      let currentEvent = ''
      let currentData = ''

      for (;;) {
        const { done, value } = await reader.read()
        if (done) break
        buffer += decoder.decode(value, { stream: true })

        // 按行消费：最后一行可能不完整，留在缓冲区等下一块
        const lines = buffer.split('\n')
        buffer = lines.pop() || ''

        for (const line of lines) {
          const trimmed = line.trim()
          if (trimmed.startsWith('event: ')) {
            currentEvent = trimmed.slice(7).trim()
          } else if (trimmed.startsWith('data: ')) {
            currentData = trimmed.slice(6).trim()
          } else if (trimmed === '') {
            // 空行 = 一条 SSE 消息结束
            if (currentData) emit(currentEvent, currentData)
            currentEvent = ''
            currentData = ''
          }
        }
      }

      // 流末尾没有空行时补一发
      if (currentData) emit(currentEvent, currentData)
    } catch (error) {
      // 主动取消不是错误：上层已经知道这轮结束了
      if ((error as Error)?.name === 'AbortError') return
      console.error('[SSE] Fetch error:', error)
      options.onError?.(error as Error)
    }
  }

  return {
    connect: () => void connect(),
    disconnect: () => controller.abort(),
  }
}
