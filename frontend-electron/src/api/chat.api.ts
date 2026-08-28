/**
 * Chat API - 完全重构版本
 * 
 * 基于新的 SSE 架构
 */

import apiClient from './client'
import { connectToChatSSE } from './sse.client'
import type { AnySSEEvent } from '@/types/sse.types'

// ==================== 历史消息类型 ====================

export interface ChatHistoryMessage {
  role: 'user' | 'assistant'
  content: string
  timestamp: string
  session_id?: string
  
  // 新版字段（2026 最佳实践）
  metadata?: {
    tokens?: number
    prompt_tokens?: number
    completion_tokens?: number
    cache_hit_rate?: number
    duration?: number
    file_written?: string
    chapter_id?: string
    [key: string]: any
  }
  
  logs?: Array<{
    id: string
    log_type: 'dispatch' | 'tool_call' | 'thought' | 'phase_change'
    content: string
    internal_agent?: string
    tool_name?: string
    phase?: string
    timestamp: string
  }>
  
  debug?: Array<{
    id: string
    content: string
    event_type?: string
    node_id?: string
    state_snapshot?: Record<string, any>
    timestamp: string
  }>
  
  inline_results?: Array<{
    result_id: string
    title: string
    result_type: string
    preview: string
    word_count: number
    created_at: string
    session_id: string
    file_name: string
  }>
  
  taskReviewRequest?: {
    reason: string
    options: Array<{
      id: string
      label: string
      description?: string
    }>
    timestamp: string
  }
  
  // 旧版字段（向后兼容，后端可能还在返回）
  tokens_used?: number
  prompt_tokens?: number
  completion_tokens?: number
  cache_hit_tokens?: number
  cache_miss_tokens?: number
  cache_hit_rate?: number
  tokens_saved?: number
  plan?: any
  subagent_logs?: any[]
  tool_calls?: any[]
  internal_thoughts?: any[]
  stream_records?: any[]

  // 🔥 按轮次组织的思考步骤（后端保存，每轮思考 + 阶段回复 + 该轮动作决策=阶段性结论）
  reasoning_steps?: Array<{
    round: number
    thought: string
    reply?: string
    conclusion?: string   // 该轮阶段性结论（查了什么→结果→进展→下一步）
    actions?: Array<{ name: string; summary?: string }>
  }>
}

export interface ChatHistoryResponse {
  success: boolean
  data: {
    messages: ChatHistoryMessage[]
    total: number
    session_id?: string
  }
}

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
 * 获取对话历史
 */
export async function getChatHistory(
  sessionId: string
): Promise<ChatHistoryResponse> {
  const response = await apiClient.get<ChatHistoryResponse>(
    `/api/ws-agent/chat/history?session_id=${encodeURIComponent(sessionId)}`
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

