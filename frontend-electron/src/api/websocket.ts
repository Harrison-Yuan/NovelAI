// WebSocket 客户端管理器
class WebSocketClient {
  private ws: WebSocket | null = null
  private url: string
  private reconnectAttempts = 0
  private maxReconnectAttempts = 5
  private reconnectDelay = 3000
  private listeners: Map<string, Set<(data: any) => void>> = new Map()

  constructor(url: string) {
    this.url = url
  }

  connect() {
    if (this.ws?.readyState === WebSocket.OPEN) {
      return
    }

    try {
      this.ws = new WebSocket(this.url)

      this.ws.onopen = () => {
        console.log('WebSocket 连接成功')
        this.reconnectAttempts = 0
        this.emit('connected', {})
      }

      this.ws.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data)
          this.emit('message', data)
          
          // 根据消息类型分发
          if (data.type) {
            this.emit(data.type, data)
          }
        } catch (error) {
          console.error('解析消息失败:', error)
        }
      }

      this.ws.onerror = (error) => {
        console.error('WebSocket 错误:', error)
        this.emit('error', error)
      }

      this.ws.onclose = () => {
        console.log('WebSocket 连接关闭')
        this.emit('disconnected', {})
        this.reconnect()
      }
    } catch (error) {
      console.error('WebSocket 连接失败:', error)
      this.reconnect()
    }
  }

  private reconnect() {
    if (this.reconnectAttempts >= this.maxReconnectAttempts) {
      console.error('达到最大重连次数，停止重连')
      return
    }

    this.reconnectAttempts++
    console.log(`尝试重连 (${this.reconnectAttempts}/${this.maxReconnectAttempts})...`)

    setTimeout(() => {
      this.connect()
    }, this.reconnectDelay)
  }

  send(data: any) {
    if (this.ws?.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify(data))
    } else {
      console.error('WebSocket 未连接')
    }
  }

  on(event: string, callback: (data: any) => void) {
    if (!this.listeners.has(event)) {
      this.listeners.set(event, new Set())
    }
    this.listeners.get(event)!.add(callback)
  }

  off(event: string, callback: (data: any) => void) {
    const callbacks = this.listeners.get(event)
    if (callbacks) {
      callbacks.delete(callback)
    }
  }

  private emit(event: string, data: any) {
    const callbacks = this.listeners.get(event)
    if (callbacks) {
      callbacks.forEach((callback) => callback(data))
    }
  }

  disconnect() {
    if (this.ws) {
      this.ws.close()
      this.ws = null
    }
  }

  isConnected() {
    return this.ws?.readyState === WebSocket.OPEN
  }
}

// SSE 客户端管理器
export class SSEClient {
  private eventSource: EventSource | null = null
  private url: string
  private listeners: Map<string, Set<(data: any) => void>> = new Map()

  constructor(url: string) {
    this.url = url
  }

  connect() {
    if (this.eventSource) {
      this.disconnect()
    }

    try {
      this.eventSource = new EventSource(this.url)

      this.eventSource.onopen = () => {
        console.log('SSE 连接成功')
        this.emit('connected', {})
      }

      this.eventSource.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data)
          this.emit('message', data)
          
          // 根据消息类型分发
          if (data.type) {
            this.emit(data.type, data)
          }
        } catch (error) {
          console.error('解析 SSE 消息失败:', error)
        }
      }

      this.eventSource.onerror = (error) => {
        console.error('SSE 错误:', error)
        this.emit('error', error)
        
        // SSE 会自动重连，但我们可以在这里添加额外的错误处理
        if (this.eventSource?.readyState === EventSource.CLOSED) {
          console.log('SSE 连接已关闭')
          this.emit('disconnected', {})
        }
      }

      // 监听自定义事件类型
      this.eventSource.addEventListener('chunk', (event: any) => {
        this.emit('chunk', event.data)
      })

      this.eventSource.addEventListener('complete', (event: any) => {
        this.emit('complete', event.data)
      })

      this.eventSource.addEventListener('error', (event: any) => {
        this.emit('stream-error', event.data)
      })
    } catch (error) {
      console.error('SSE 连接失败:', error)
    }
  }

  on(event: string, callback: (data: any) => void) {
    if (!this.listeners.has(event)) {
      this.listeners.set(event, new Set())
    }
    this.listeners.get(event)!.add(callback)
  }

  off(event: string, callback: (data: any) => void) {
    const callbacks = this.listeners.get(event)
    if (callbacks) {
      callbacks.delete(callback)
    }
  }

  private emit(event: string, data: any) {
    const callbacks = this.listeners.get(event)
    if (callbacks) {
      callbacks.forEach((callback) => callback(data))
    }
  }

  disconnect() {
    if (this.eventSource) {
      this.eventSource.close()
      this.eventSource = null
    }
  }

  isConnected() {
    return this.eventSource?.readyState === EventSource.OPEN
  }
}

// 导出单例
const WS_URL = import.meta.env.VITE_WS_URL || 'ws://localhost:8888/api/ws-agent/ws'
const SSE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8888'

export const wsClient = new WebSocketClient(WS_URL)
export const createSSEClient = (endpoint: string) => {
  return new SSEClient(`${SSE_URL}${endpoint}`)
}

export default wsClient

