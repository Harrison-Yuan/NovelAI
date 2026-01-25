import apiClient from './client'

export interface ChatHistoryMessage {
  role: 'user' | 'assistant'
  content: string
  timestamp: string
  session_id?: string
  // 🔥 Token消耗统计
  tokens_used?: number
  prompt_tokens?: number
  completion_tokens?: number
  // 🔥 缓存统计
  cache_hit_tokens?: number
  cache_miss_tokens?: number
  cache_hit_rate?: number
  tokens_saved?: number
}

export interface ChatHistoryResponse {
  success: boolean
  data: {
    messages: ChatHistoryMessage[]
    total: number
    session_id?: string
  }
}

export interface ChatSession {
  session_id: string
  title?: string  // 会话标题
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

/**
 * 获取对话历史（本地 API）
 */
export async function getChatHistory(
  sessionId: string
): Promise<ChatHistoryResponse> {
  const response = await apiClient.get<ChatHistoryResponse>(
    `/api/project/chat/history/${sessionId}`
  )
  return response.data
}

/**
 * 获取所有会话列表（本地 API）
 */
export async function getChatSessions(): Promise<ChatSessionsResponse> {
  const response = await apiClient.get<ChatSessionsResponse>(
    `/api/project/chat/sessions`
  )
  return response.data
}

export interface SSEEvent {
  type: string
  [key: string]: any
}

/**
 * Chat API 对象
 */
export const chatApi = {
  /**
   * 发送消息到 Agent（SSE 流式响应）
   */
  async sendMessage(
    message: string,
    context: Record<string, any> = {},
    onEvent: (event: SSEEvent) => void
  ): Promise<void> {
    // 使用统一的 API 配置
    const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8888'
    const token = localStorage.getItem('authToken') || localStorage.getItem('token')

    console.log('🔥 [DEBUG_FRONTEND] chatApi.sendMessage called');
    console.log('🔥 [DEBUG_FRONTEND] URL:', `${API_BASE_URL}/api/ws-agent/chat`);

    console.log('🔥 [DEBUG_FRONTEND] chatApi.sendMessage called');
    console.log('🔥 [DEBUG_FRONTEND] URL:', `${API_BASE_URL}/api/ws-agent/chat`);

    const response = await fetch(`${API_BASE_URL}/api/ws-agent/chat`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { 'Authorization': `Bearer ${token}` } : {})
      },
      body: JSON.stringify({
        message,
        ...context
      })
    })

    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`)
    }

    const reader = response.body?.getReader()
    const decoder = new TextDecoder()

    if (!reader) {
      throw new Error('No response body')
    }

    try {
      while (true) {
        const { done, value } = await reader.read()
        if (done) break

        const chunk = decoder.decode(value, { stream: true })
        const lines = chunk.split('\n')

        for (const line of lines) {
          if (line.startsWith('data: ')) {
            try {
              const data = JSON.parse(line.slice(6))
              onEvent(data)
            } catch (e) {
              console.error('Failed to parse SSE data:', e, 'Line:', line)
            }
          }
        }
      }
    } finally {
      reader.releaseLock()
    }
  }
}
