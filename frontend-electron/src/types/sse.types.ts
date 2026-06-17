/**
 * SSE 事件类型定义 - 2026 最佳实践
 * 
 * 基于后端 backend/app/langgraph_agent/sse/schema.py
 * 
 * 6 种标准事件类型（分层信息披露）：
 * - content: L0 核心内容（默认展示）
 * - metadata: L1 元数据（底部折叠）
 * - log: L2 执行日志（可选展开）
 * - debug: L3 调试信息（开发者模式）
 * - interrupt: 中断请求（需要用户输入）
 * - error: 错误信息
 */

// ==================== 枚举类型 ====================

/**
 * Agent 类型（统一身份）
 */
export enum AgentType {
  ASSISTANT = "Assistant",      // 统一对外身份
  SUPERVISOR = "Supervisor",     // 内部角色（仅在 metadata 中）
  GHOSTWRITER = "Ghostwriter",   // 内部角色
  ARCHITECT = "Architect",       // 内部角色
  POLISHER = "Polisher",         // 内部角色
  LORE_KEEPER = "LoreKeeper"     // 内部角色
}

/**
 * 事件类型（2026 最佳实践）
 */
export enum EventType {
  CONTENT = "content",       // L0: 核心内容
  METADATA = "metadata",     // L1: 元数据
  LOG = "log",               // L2: 执行日志
  DEBUG = "debug",           // L3: 调试信息
  INTERRUPT = "interrupt",   // 特殊事件：中断
  ERROR = "error",           // 特殊事件：错误
  DONE = "done"              // 特殊事件：会话结束
}

// ==================== 基础事件结构 ====================

/**
 * SSE 事件基础结构
 */
export interface SSEEvent {
  type: EventType
  agent: AgentType
  content: string
  metadata?: Record<string, any>
  timestamp: string
}

/**
 * 核心内容事件（L0：默认展示）
 */
export interface ContentEvent extends SSEEvent {
  type: EventType.CONTENT
  content: string
  metadata?: {
    word_count?: number
    is_streaming?: boolean
    is_final?: boolean
    content_type?: 'text' | 'markdown' | 'code'
  }
}

/**
 * 元数据事件（L1：底部折叠）
 */
export interface MetadataEvent extends SSEEvent {
  type: EventType.METADATA
  content: ""  // 元数据事件 content 为空
  metadata: {
    tokens?: number
    prompt_tokens?: number
    completion_tokens?: number
    cache_hit_rate?: number
    duration?: number
    file_written?: string
    chapter_id?: string
    [key: string]: any  // 支持额外字段
  }
}

/**
 * 执行日志事件（L2：可选展开）
 */
export interface LogEvent extends SSEEvent {
  type: EventType.LOG
  content: string
  metadata?: {
    log_type: 'dispatch' | 'tool_call' | 'thought' | 'phase_change' | 'answer'
    internal_agent?: string
    tool_name?: string
    phase?: string
  }
}

/**
 * 调试信息事件（L3：开发者模式）
 */
export interface DebugEvent extends SSEEvent {
  type: EventType.DEBUG
  content: string
  metadata?: {
    event_type?: string
    node_id?: string
    state_snapshot?: Record<string, any>
  }
}

/**
 * 中断事件（需要用户输入）
 */
export interface InterruptEvent extends SSEEvent {
  type: EventType.INTERRUPT
  content: string
  metadata: {
    reason: string
    requires_input: boolean
    options?: Array<{
      id: string
      label: string
      description?: string
    }>
  }
}

/**
 * 错误事件
 */
export interface ErrorEvent extends SSEEvent {
  type: EventType.ERROR
  content: string
  metadata?: {
    error_type?: string
    traceback?: string
  }
}

/**
 * 会话结束事件
 */
export interface DoneEvent extends SSEEvent {
  type: EventType.DONE
  content: string
  metadata?: Record<string, any>
}

// ==================== 联合类型 ====================

/**
 * 所有 SSE 事件的联合类型
 */
export type AnySSEEvent =
  | ContentEvent
  | MetadataEvent
  | LogEvent
  | DebugEvent
  | InterruptEvent
  | ErrorEvent
  | DoneEvent

// ==================== 辅助类型 ====================

/**
 * SSE 连接状态
 */
export enum SSEConnectionState {
  IDLE = "idle",
  CONNECTING = "connecting",
  CONNECTED = "connected",
  DISCONNECTED = "disconnected",
  ERROR = "error"
}

/**
 * SSE 事件处理器
 */
export type SSEEventHandler = (event: AnySSEEvent) => void

/**
 * SSE 错误处理器
 */
export type SSEErrorHandler = (error: Error) => void

/**
 * SSE 连接选项
 */
export interface SSEConnectionOptions {
  onEvent: SSEEventHandler
  onError?: SSEErrorHandler
  onConnect?: () => void
  onDisconnect?: () => void
  reconnect?: boolean
  reconnectDelay?: number
  maxReconnectAttempts?: number
}

