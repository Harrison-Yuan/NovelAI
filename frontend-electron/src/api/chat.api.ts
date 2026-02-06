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
  // 🔥 结构化数据（计划、子代理日志、工具调用、内部思考）
  plan?: any
  subagent_logs?: any[]
  tool_calls?: any[]
  internal_thoughts?: any[]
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

// 🔥 以下类型被 chat.types.ts 使用
export type Phase = 'analyzing' | 'planning' | 'executing' | 'reviewing' | 'generating' | 'summarizing'

export interface ReasoningStep {
  step: number
  thought: string
  action?: string
  action_display?: string
  observation?: string
  status?: 'pending' | 'running' | 'completed' | 'failed'
}

export interface ToolCorrection {
  original_error: string
  correction_strategy: string
  corrected_args?: Record<string, any>
  reasoning?: string        // 🔥 修正推理
  retry_status?: 'success' | 'failed'  // 🔥 重试状态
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
  },

  /**
   * 取消正在执行的会话
   */
  async cancelSession(sessionId: string): Promise<{ cancelled: boolean; reason: string }> {
    const response = await apiClient.post(`/api/ws-agent/sessions/${sessionId}/cancel`)
    return response.data
  },

  /**
   * 列出会话的版本历史
   */
  async listVersions(
    sessionId: string,
    limit: number = 10,
    savepointsOnly: boolean = false
  ): Promise<{
    session_id: string
    versions: Array<{
      checkpoint_id: string
      parent_checkpoint_id: string | null
      created_at: string
      metadata: Record<string, any>
      is_savepoint: boolean
      next_nodes: string[]
    }>
    total: number
  }> {
    const response = await apiClient.get(
      `/api/ws-agent/sessions/${sessionId}/versions`,
      {
        params: { limit, savepoints_only: savepointsOnly }
      }
    )
    return response.data
  },

  /**
   * 回滚到指定版本
   */
  async rollbackToVersion(
    sessionId: string,
    checkpointId: string
  ): Promise<{
    session_id: string
    checkpoint_id: string
    rolled_back: boolean
    created_at: string
  }> {
    const response = await apiClient.post(
      `/api/ws-agent/sessions/${sessionId}/versions/${checkpointId}/rollback`
    )
    return response.data
  },

  /**
   * 创建保存点
   */
  async createSavepoint(
    sessionId: string,
    name: string,
    description?: string
  ): Promise<{
    session_id: string
    checkpoint_id: string
    name: string
    created: boolean
  }> {
    const response = await apiClient.post(
      `/api/ws-agent/sessions/${sessionId}/savepoints`,
      { name, description }
    )
    return response.data
  },

  /**
   * 列出所有保存点
   */
  async listSavepoints(sessionId: string): Promise<{
    session_id: string
    savepoints: Array<{
      checkpoint_id: string
      name: string
      description?: string
      created_at: string
    }>
    total: number
  }> {
    const response = await apiClient.get(
      `/api/ws-agent/sessions/${sessionId}/savepoints`
    )
    return response.data
  }
}
