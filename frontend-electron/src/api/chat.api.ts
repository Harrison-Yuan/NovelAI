/**
 * Chat API —— 会话清单与过程投影
 *
 * 这里曾有 `getChatHistory` 与那份 `ChatHistoryMessage`（带着 `reasoning_steps`、
 * `logs`、`tool_calls`、`stream_records` 等十来个"后端可能还在返回"的字段）。
 * 它是 UI 的第二个数据源：一份只到"聊了什么"，过程靠前端自己从那些副本里拼。
 * 现在过程与话都在同一份投影里（`getTranscript`），第二份就没有存在的位置了 ——
 * 后端那个 `/chat/history` 端点仍在（跨轮上下文与导出要用），前端不再消费它。
 */

import apiClient from './client'
import { connectToChatSSE } from './sse.client'
import type { AnySSEEvent } from '@/types/sse.types'
import type { TranscriptResponse } from '@/types/transcript.types'

// ==================== 会话类型 ====================

export interface ChatSession {
  session_id: string
  title?: string
  created_at: string
  updated_at: string
  message_count: number
}

export interface ChatSessionsResponse {
  success: boolean
  data: {
    sessions: ChatSession[]
    total: number
  }
}

// ==================== API 函数 ====================

/**
 * 获取会话过程投影（作者看得见的一切：做了什么 / 正在做什么 / 下一步 / 结论）
 *
 * 这是 UI 的**唯一**数据源。`/chat/history` 那份对话事实与它的分工是：
 * - `/history` = 对话事实源（跨轮上下文、导出）；
 * - `/transcript` = 过程投影，包含每一轮的 `user_text`。
 * 两者从同一份事件流派生，但读的不是同一批事件，所以不会互相抄。
 */
export async function getTranscript(sessionId: string): Promise<TranscriptResponse> {
  const response = await apiClient.get<TranscriptResponse>(
    `/api/ws-agent/sessions/${encodeURIComponent(sessionId)}/transcript`
  )
  return response.data
}

/**
 * 获取所有会话列表
 */
export async function getChatSessions(): Promise<ChatSessionsResponse> {
  const response = await apiClient.get<ChatSessionsResponse>(
    `/api/project/chat/sessions`
  )
  return response.data
}

/**
 * Chat API 对象
 */
export const chatApi = {
  /**
   * 发送消息到 Agent（SSE 流式响应）
   * 
   * @deprecated 使用 connectToChatSSE 替代
   */
  async sendMessage(
    message: string,
    context: Record<string, any> = {},
    onEvent: (event: AnySSEEvent) => void
  ): Promise<void> {
    console.warn('[chatApi.sendMessage] This method is deprecated, use connectToChatSSE instead')
    
    const client = connectToChatSSE(message, context, {
      onEvent,
      onError: (error) => {
        console.error('[chatApi] SSE error:', error)
      }
    })
    
    client.connect()
  },

  /**
   * 取消正在执行的会话
   */
  async cancelSession(sessionId: string): Promise<{ cancelled: boolean; reason: string }> {
    const response = await apiClient.post(`/api/ws-agent/sessions/${sessionId}/cancel`)
    return response.data
  },

  /**
   * 获取会话事件时间线（事件溯源视图，分叉点选择器数据源）
   */
  async getSessionEvents(
    sessionId: string,
    limit: number = 200
  ): Promise<{
    session_id: string
    events: Array<{
      seq: number
      ts: string
      type: string
      summary: string
    }>
    total: number
    seed_info: {
      session_id: string
      parent_session: string | null
      boundary_seq: number | null
      seed_length: number
      forked: boolean
    }
  }> {
    const response = await apiClient.get(
      `/api/ws-agent/sessions/${sessionId}/events`,
      { params: { limit } }
    )
    return response.data
  },

  /**
   * 从指定边界分叉新会话（事件溯源，对齐 harness SessionStore.fork）
   */
  async forkSession(
    sessionId: string,
    boundarySeq?: number,
    title?: string
  ): Promise<{
    session_id: string
    parent_session: string
    boundary_seq: number | null
    seed_length: number
    title: string
    forked: boolean
  }> {
    const response = await apiClient.post(
      `/api/ws-agent/sessions/${sessionId}/fork`,
      { boundary_seq: boundarySeq, title }
    )
    return response.data
  }
}

