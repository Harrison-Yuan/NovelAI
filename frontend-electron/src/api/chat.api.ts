import apiClient from './client'

// ==================== 类型定义 ====================

export interface ChatContext {
  work_id?: string
  current_chapter?: number
  selected_text?: string
  current_position?: {
    line?: number
    column?: number
    offset?: number
  }
  characters?: any[]
  outline?: any
  worldbuilding?: any
  writing_style?: string
  novel_genre?: string
}

export interface EditOperation {
  type: 'insert' | 'replace' | 'delete' | 'edit'
  position?: {
    line?: number
    column?: number
    offset?: number
  }
  old_text?: string | null
  new_text?: string
  reasoning?: string
  confidence?: number
}

export interface SSEEvent {
  type: 'start' | 'chunk' | 'text' | 'final_summary' | 'tool_call' | 'tool_result' | 'edit' | 'status' | 'complete' | 'error'
  content?: string | {
    tool?: string
    success?: boolean
    data?: any
    error?: string
    message?: string
  }
  operation?: EditOperation
  tool?: string
  parameters?: any
  status?: string
  result?: any
  message?: string
  data?: any
  error?: string
  summary?: any
  timestamp: string
}

// ==================== API 函数 ====================

// 发送消息（使用 SSE 流式响应）
export async function sendMessage(
  message: string,
  context?: ChatContext & {
    sessionId?: string
  },
  onEvent?: (event: SSEEvent) => void,
  onComplete?: () => void,
  onError?: (error: any) => void
) {
  try {
    const response = await fetch(`${apiClient.defaults.baseURL}/api/ws-agent/chat`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${localStorage.getItem('authToken') || ''}`,
      },
      body: JSON.stringify({
        message,
        context,
      }),
    })

    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`)
    }

    const reader = response.body?.getReader()
    const decoder = new TextDecoder()

    if (!reader) {
      throw new Error('No response body')
    }

    let buffer = ''

    while (true) {
      const { done, value } = await reader.read()
      
      if (done) {
        onComplete?.()
        break
      }

      // 解码数据块
      buffer += decoder.decode(value, { stream: true })
      
      // 处理 SSE 数据格式
      const lines = buffer.split('\n')
      buffer = lines.pop() || ''

      for (const line of lines) {
        if (line.startsWith('data: ')) {
          const data = line.slice(6)
          
          if (data === '[DONE]') {
            console.log('📝 SSE: [DONE]')
            onComplete?.()
            break
          }

          try {
            const event: SSEEvent = JSON.parse(data)
            console.log('📝 SSE Event:', event.type, event)
            onEvent?.(event)
            
            // 错误事件
            if (event.type === 'error' && event.error) {
              onError?.(event.error)
            }
            
            // 完成事件
            if (event.type === 'complete') {
              console.log('📝 SSE: Complete')
              onComplete?.()
            }
          } catch (e) {
            // 解析失败，记录警告
            console.warn('Failed to parse SSE event:', data, e)
          }
        } else if (line.trim()) {
          // 非空行但不是 data:
          console.log('📝 SSE Line (non-data):', line)
        }
      }
    }
  } catch (error) {
    console.error('发送消息失败:', error)
    onError?.(error)
    throw error
  }
}

// WebSocket 连接（用于实时状态通知）
export function connectWebSocket(
  sessionId: string,
  token: string,
  onMessage?: (data: any) => void,
  onConnected?: () => void,
  onDisconnected?: () => void,
  onError?: (error: any) => void
) {
  const base = apiClient.defaults.baseURL ?? import.meta.env.VITE_API_BASE_URL
  const wsUrl = `${base.replace(/^http/, 'ws')}/api/ws-agent/ws/agent/${sessionId}?token=${token}`
  const ws = new WebSocket(wsUrl)
  let pingInterval: number | null = null
  let isClosed = false

  ws.onopen = () => {
    console.log('✅ WebSocket 连接成功:', sessionId)
    onConnected?.()
    
    // 启动心跳检测 (每30秒发送一次 ping)
    pingInterval = setInterval(() => {
      if (ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify({ type: 'ping' }))
      }
    }, 30000)
  }

  ws.onmessage = (event) => {
    try {
      const data = JSON.parse(event.data)
      
      // 忽略 pong 消息
      if (data.type === 'pong') {
        return
      }
      
      onMessage?.(data)
    } catch (error) {
      console.error('解析 WebSocket 消息失败:', error)
    }
  }

  ws.onerror = (error) => {
    console.error('❌ WebSocket 错误:', error)
    onError?.(error)
  }

  ws.onclose = (event) => {
    if (!isClosed) {
      console.log('⚠️  WebSocket 连接关闭:', event.code, event.reason)
      onDisconnected?.()
    }
    
    // 清理心跳定时器
    if (pingInterval) {
      clearInterval(pingInterval)
      pingInterval = null
    }
  }

  return {
    send: (data: any) => {
      if (ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify(data))
      } else {
        console.warn('⚠️  WebSocket 未连接，无法发送消息')
      }
    },
    close: () => {
      isClosed = true
      if (pingInterval) {
        clearInterval(pingInterval)
        pingInterval = null
      }
      ws.close()
    },
    getState: () => ws.readyState,
  }
}

// 获取会话历史
export async function getChatHistory(sessionId: string) {
  const response = await apiClient.get(`/api/ws-agent/sessions/${sessionId}/history`)
  return response.data
}

// 创建新会话
export async function createChatSession(metadata?: any) {
  const response = await apiClient.post('/api/ws-agent/sessions', { metadata })
  return response.data
}

// 删除会话
export async function deleteChatSession(sessionId: string) {
  await apiClient.delete(`/api/ws-agent/sessions/${sessionId}`)
}

export const chatApi = {
  sendMessage,
  connectWebSocket,
  getChatHistory,
  createChatSession,
  deleteChatSession,
}

export default chatApi


