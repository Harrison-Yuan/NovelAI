/**
 * SSE 事件类型定义 — 精简版
 *
 * 设计哲学：工具调用退化为底层事件，用户始终看到单线程流畅对话。
 * 只有 content / done 两种事件类型。
 * 工具调用信息以 called_tools / actions 内嵌在 content 事件中，前端不主动展示。
 */

// ==================== 事件类型 ====================

export type AgentType = "Assistant" | "Supervisor" | "Ghostwriter" | "LoreKeeper" | "Architect" | "Polisher"

export enum EventType {
  CONTENT = "content",   // 统一内容流（文本 + 内嵌工具调用信息）
  DONE = "done",         // 会话结束
}

// ==================== 基础事件结构 ====================

/**
 * 会话级 Token 统计（由 final content 事件的 stats 字段承载）
 */
export interface TokenStatsData {
  tokens?: number
  prompt_tokens?: number
  completion_tokens?: number
  cache_hit_rate?: number
  tokens_saved?: number
  chapter_written?: string
}

/**
 * 统一内容事件（内嵌工具调用信息）
 */
export interface ContentEvent {
  type: EventType.CONTENT
  content: string
  is_streaming: boolean
  is_final: boolean
  called_tools?: Array<Record<string, any>>  // 内嵌的工具调用信息（不主动展示）
  actions?: Array<{type: string; [key: string]: string}>  // 副作用（如刷新章节列表）
  stats?: TokenStatsData  // 会话级 Token 统计（流结束时推送）
  session_id?: string
  timestamp: string
}

/**
 * 会话结束事件
 */
export interface DoneEvent {
  type: EventType.DONE
  content: string
  is_streaming: false
  is_final: true
  session_id?: string
  timestamp: string
}

// ==================== 联合类型 ====================

export type AnySSEEvent = ContentEvent | DoneEvent

// ==================== 辅助类型 ====================

export enum SSEConnectionState {
  IDLE = "idle",
  CONNECTING = "connecting",
  CONNECTED = "connected",
  DISCONNECTED = "disconnected",
  ERROR = "error"
}

export type SSEEventHandler = (event: AnySSEEvent) => void
export type SSEErrorHandler = (error: Error) => void

export interface SSEConnectionOptions {
  onEvent: SSEEventHandler
  onError?: SSEErrorHandler
  onConnect?: () => void
  onDisconnect?: () => void
  reconnect?: boolean
  reconnectDelay?: number
  maxReconnectAttempts?: number
}
