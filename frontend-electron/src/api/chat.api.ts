import apiClient from './client'

// ==================== 类型定义 ====================

export interface ChatContext {
  work_id?: string
  current_chapter?: string  // 6位UUID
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
  model?: 'deepseek' | 'gpt-4o'  // 模型选择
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

// SSE 事件类型（新的结构化事件）
export type SSEEventType =
  | 'session_start'           // 会话开始
  | 'phase_start'             // 阶段开始
  | 'phase_complete'          // 阶段完成
  | 'thinking_chunk'          // 思考过程块（意图分析）
  | 'planning_chunk'          // 规划过程块（任务规划）
  | 'final_summary_chunk'     // 最终总结块（逐字显示）
  | 'reasoning_step'          // 推理步骤（内部分析，不展示）
  | 'tool_complete'           // 工具执行完成
  | 'text_chunk'              // 文本块（中间分析内容，不展示）
  | 'final_summary'           // 最终总结（展示给用户）
  | 'file_operation'          // 文件操作（读取、修改文件）
  | 'analysis_result'         // 分析结果（内部分析，不展示）
  | 'task_list_update'        // 任务列表更新
  | 'task_complete'           // 单个任务完成
  | 'content_stream_start'    // 章节内容流式生成开始
  | 'content_stream_chunk'    // 章节内容流式生成块
  | 'content_stream_end'      // 章节内容流式生成结束
  | 'content_stream_error'    // 章节内容流式生成错误
  | 'session_end'             // 会话结束
  | 'error'                   // 错误

// 内容类型分类
export type ContentCategory =
  | 'user_facing'        // 面向用户的内容（需要展示）
  | 'internal_analysis'  // 内部分析（不展示）
  | 'tool_execution'     // 工具执行（可折叠展示）
  | 'file_operation'     // 文件操作（特殊样式展示）
  | 'error'              // 错误信息（红色展示）

export type Phase =
  | 'analyzing'    // 分析意图
  | 'planning'     // 规划任务
  | 'executing'    // 执行工具
  | 'reviewing'    // 审查结果
  | 'replanning'   // 重新规划
  | 'summarizing'  // 生成总结
  | 'reflecting'   // 反思

export interface ReasoningStep {
  step: number
  thought: string
  action?: string
  action_display?: string
  observation?: string
  status: 'pending' | 'success' | 'failed'
}

export interface ToolCorrection {
  reasoning: string
  retry_status: string
  new_parameters?: any
}

export interface SSEEvent {
  type: SSEEventType
  timestamp: string
  category?: ContentCategory  // 内容分类，用于前端判断展示方式

  // session_start
  session_id?: string
  user_input?: string

  // phase_start / phase_complete
  phase?: Phase
  phase_display?: string
  status?: 'success' | 'failed'  // phase_complete 的状态

  // reasoning_step
  step?: number
  thought?: string
  action?: string
  action_display?: string
  observation?: string

  // tool_complete
  tool_name?: string
  tool_display?: string
  summary?: any
  correction?: ToolCorrection

  // text_chunk / final_summary
  content?: string

  // task_list_update / task_complete
  tasks?: Array<{
    id: string
    description: string
    tool_name?: string
    status: 'pending' | 'running' | 'completed' | 'failed'
  }>
  completed_task_id?: string

  // content_stream_start / content_stream_chunk / content_stream_end
  chapter_id?: string
  chapter_title?: string
  target_word_count?: number
  total_length?: number
  word_count?: number

  // session_end
  total_duration_ms?: number

  // error
  error?: string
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
    // ✅ 自动生成 session_id（基于 work_id）
    let sessionId = context?.sessionId

    if (!sessionId && context?.work_id) {
      // 从 localStorage 获取 user_id
      const authStorage = localStorage.getItem('auth-storage')
      let userId = 'unknown'

      if (authStorage) {
        try {
          const authData = JSON.parse(authStorage)
          userId = authData.state?.userId || 'unknown'
        } catch (e) {
          console.warn('Failed to parse auth storage:', e)
        }
      }

      // 生成格式：session_{user_id}_{work_id}_{timestamp}
      sessionId = `session_${userId}_${context.work_id}_${Date.now()}`
      console.log('🔑 Auto-generated session_id:', sessionId)
    }

    const response = await fetch(`${apiClient.defaults.baseURL}/api/ws-agent/chat`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${localStorage.getItem('authToken') || ''}`,
      },
      body: JSON.stringify({
        message,
        session_id: sessionId,  // ✅ 传递 session_id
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

            // 会话结束事件
            if (event.type === 'session_end') {
              console.log('📝 SSE: Session End')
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
  let pingInterval: ReturnType<typeof setInterval> | null = null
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


