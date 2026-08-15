/**
 * SSE 客户端 - 完全重构版本
 * 
 * 基于后端新 SSE 架构，支持 7 种标准事件类型
 * 
 * 核心特性：
 * 1. 类型安全的事件处理
 * 2. 自动重连机制
 * 3. 事件流管理
 * 4. 错误处理
 */

import {
  type AnySSEEvent,
  type SSEEventHandler,
  type SSEErrorHandler,
  type SSEConnectionOptions,
  SSEConnectionState,
  EventType
} from '@/types/sse.types'
import { useAuthStore } from '@/stores/auth.store'

export class SSEClient {
  private eventSource: EventSource | null = null
  private url: string
  private state: SSEConnectionState = SSEConnectionState.IDLE
  
  // 事件处理器
  private eventHandler: SSEEventHandler
  private errorHandler?: SSEErrorHandler
  private connectHandler?: () => void
  private disconnectHandler?: () => void
  
  // 重连配置
  private reconnect: boolean
  private reconnectDelay: number
  private maxReconnectAttempts: number
  private reconnectAttempts: number = 0
  private reconnectTimer: NodeJS.Timeout | null = null

  constructor(url: string, options: SSEConnectionOptions) {
    this.url = url
    this.eventHandler = options.onEvent
    this.errorHandler = options.onError
    this.connectHandler = options.onConnect
    this.disconnectHandler = options.onDisconnect
    this.reconnect = options.reconnect ?? true
    this.reconnectDelay = options.reconnectDelay ?? 3000
    this.maxReconnectAttempts = options.maxReconnectAttempts ?? 5
  }

  /**
   * 连接到 SSE 端点
   */
  connect(): void {
    if (this.state === SSEConnectionState.CONNECTED || this.state === SSEConnectionState.CONNECTING) {
      console.warn('[SSE] Already connected or connecting')
      return
    }

    this.state = SSEConnectionState.CONNECTING
    console.log('[SSE] Connecting to:', this.url)

    try {
      this.eventSource = new EventSource(this.url)

      // 连接成功
      this.eventSource.onopen = () => {
        console.log('[SSE] Connected')
        this.state = SSEConnectionState.CONNECTED
        this.reconnectAttempts = 0
        this.connectHandler?.()
      }

      // 接收消息（默认事件）
      this.eventSource.onmessage = (event) => {
        this.handleRawEvent('message', event.data)
      }

      // 错误处理
      this.eventSource.onerror = (error) => {
        console.error('[SSE] Connection error:', error)
        
        if (this.eventSource?.readyState === EventSource.CLOSED) {
          console.log('[SSE] Connection closed')
          this.state = SSEConnectionState.DISCONNECTED
          this.disconnectHandler?.()
          
          // 尝试重连
          if (this.reconnect && this.reconnectAttempts < this.maxReconnectAttempts) {
            this.scheduleReconnect()
          } else if (this.reconnectAttempts >= this.maxReconnectAttempts) {
            console.error('[SSE] Max reconnect attempts reached')
            this.state = SSEConnectionState.ERROR
            this.errorHandler?.(new Error('Max reconnect attempts reached'))
          }
        }
      }

      // 监听所有 7 种标准事件类型
      this.registerEventListeners()

    } catch (error) {
      console.error('[SSE] Failed to connect:', error)
      this.state = SSEConnectionState.ERROR
      this.errorHandler?.(error as Error)
    }
  }

  /**
   * 注册所有标准事件类型的监听器
   */
  private registerEventListeners(): void {
    if (!this.eventSource) return

    // 注册 7 种标准事件类型
    Object.values(EventType).forEach(eventType => {
      this.eventSource!.addEventListener(eventType, (event: any) => {
        this.handleRawEvent(eventType, event.data)
      })
    })
  }

  /**
   * 处理原始 SSE 事件
   */
  private handleRawEvent(eventType: string, data: string): void {
    try {
      const parsedData = JSON.parse(data)
      
      // 构造标准 SSE 事件
      const sseEvent: AnySSEEvent = {
        type: parsedData.type || eventType,
        ...parsedData
      }

      // 调用事件处理器
      this.eventHandler(sseEvent)

    } catch (error) {
      console.error('[SSE] Failed to parse event data:', error, 'Data:', data)
      this.errorHandler?.(new Error(`Failed to parse SSE event: ${error}`))
    }
  }

  /**
   * 安排重连
   */
  private scheduleReconnect(): void {
    if (this.reconnectTimer) {
      clearTimeout(this.reconnectTimer)
    }

    this.reconnectAttempts++
    console.log(`[SSE] Reconnecting in ${this.reconnectDelay}ms (attempt ${this.reconnectAttempts}/${this.maxReconnectAttempts})`)

    this.reconnectTimer = setTimeout(() => {
      this.disconnect()
      this.connect()
    }, this.reconnectDelay)
  }

  /**
   * 断开连接
   */
  disconnect(): void {
    if (this.reconnectTimer) {
      clearTimeout(this.reconnectTimer)
      this.reconnectTimer = null
    }

    if (this.eventSource) {
      this.eventSource.close()
      this.eventSource = null
    }

    if (this.state !== SSEConnectionState.IDLE) {
      this.state = SSEConnectionState.DISCONNECTED
      this.disconnectHandler?.()
    }

    console.log('[SSE] Disconnected')
  }

  /**
   * 获取连接状态
   */
  getState(): SSEConnectionState {
    return this.state
  }

  /**
   * 是否已连接
   */
  isConnected(): boolean {
    return this.state === SSEConnectionState.CONNECTED
  }
}

/**
 * 创建 SSE 客户端
 */
export function createSSEClient(url: string, options: SSEConnectionOptions): SSEClient {
  return new SSEClient(url, options)
}

/**
 * 便捷函数：连接到 Chat SSE 端点
 */
export function connectToChatSSE(
  message: string,
  context: Record<string, any>,
  options: Omit<SSEConnectionOptions, 'onConnect' | 'onDisconnect'>
): SSEClient {
  const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8888'
  // 桌面端 access token 仅存于 zustand store（内存）；localStorage 仅兼容旧版本
  const token =
    useAuthStore.getState().token ||
    localStorage.getItem('authToken') ||
    localStorage.getItem('token')

  // 构造 URL（使用 POST 请求体，所以这里只是端点）
  const url = `${API_BASE_URL}/api/ws-agent/chat`

  // 注意：EventSource 不支持 POST，需要使用 fetch + ReadableStream
  // 这里我们需要重构为使用 fetch
  
  console.warn('[SSE] EventSource does not support POST, using fetch instead')
  
  // 返回一个特殊的 SSE 客户端，内部使用 fetch
  return createFetchSSEClient(url, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { 'Authorization': `Bearer ${token}` } : {})
    },
    body: JSON.stringify({
      message,
      session_id: context.session_id,
      context,
    })
  }, options)
}

/**
 * 基于 Fetch 的 SSE 客户端（支持 POST）
 */
function createFetchSSEClient(
  url: string,
  fetchOptions: RequestInit,
  sseOptions: Omit<SSEConnectionOptions, 'onConnect' | 'onDisconnect'>
): SSEClient {
  // 创建一个虚拟的 SSE 客户端
  const client = new SSEClient('', {
    ...sseOptions,
    onConnect: () => {}, // 添加空的 onConnect
    onDisconnect: () => {}, // 添加空的 onDisconnect
    reconnect: false // Fetch 不支持自动重连
  })

  // 覆盖 connect 方法
  client.connect = async () => {
    try {
      const response = await fetch(url, fetchOptions)

      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`)
      }

      const reader = response.body?.getReader()
      const decoder = new TextDecoder()

      if (!reader) {
        throw new Error('No response body')
      }

      // 通知连接成功
      // sseOptions 没有 onConnect，所以不调用

      // 读取流
      let buffer = ''
      let currentEvent = ''
      let currentData = ''

      while (true) {
        const { done, value } = await reader.read()
        if (done) break

        // 将新数据追加到缓冲区
        buffer += decoder.decode(value, { stream: true })
        
        // 按行分割（保留未完成的行在缓冲区）
        const lines = buffer.split('\n')
        buffer = lines.pop() || '' // 最后一行可能不完整，保留在缓冲区

        for (const line of lines) {
          const trimmedLine = line.trim()
          
          if (trimmedLine.startsWith('event: ')) {
            currentEvent = trimmedLine.slice(7).trim()
          } else if (trimmedLine.startsWith('data: ')) {
            currentData = trimmedLine.slice(6).trim()
          } else if (trimmedLine === '') {
            // 空行表示一个完整的 SSE 消息结束
            if (currentData) {
              try {
                const parsedData = JSON.parse(currentData)
                const sseEvent: AnySSEEvent = {
                  type: parsedData.type || currentEvent || EventType.CONTENT,
                  ...parsedData
                }
                sseOptions.onEvent(sseEvent)
              } catch (e) {
                console.error('[SSE] Failed to parse data:', e, 'Data:', currentData)
              }
            }
            
            // 重置
            currentEvent = ''
            currentData = ''
          }
        }
      }

      // 处理缓冲区中剩余的数据
      if (currentData) {
        try {
          const parsedData = JSON.parse(currentData)
          const sseEvent: AnySSEEvent = {
            type: parsedData.type || currentEvent || EventType.CONTENT,
            ...parsedData
          }
          sseOptions.onEvent(sseEvent)
        } catch (e) {
          console.error('[SSE] Failed to parse final data:', e, 'Data:', currentData)
        }
      }

      // 流结束
      // sseOptions 没有 onDisconnect，所以不调用

    } catch (error) {
      console.error('[SSE] Fetch error:', error)
      sseOptions.onError?.(error as Error)
    }
  }

  return client
}

