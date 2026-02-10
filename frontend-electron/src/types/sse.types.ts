/**
 * SSE 事件类型定义 - 完全对齐后端新架构
 * 
 * 基于后端 backend/app/langgraph_agent/sse/schema.py
 * 
 * 7 种标准事件类型：
 * - status: 状态更新
 * - thought: 内部思考
 * - stream: 流式内容
 * - artifact: 结构化数据
 * - interrupt: 中断请求
 * - error: 错误信息
 * - complete: 完成通知
 */

// ==================== 枚举类型 ====================

/**
 * Agent 类型
 */
export enum AgentType {
  SUPERVISOR = "Supervisor",
  GHOSTWRITER = "Ghostwriter",
  ARCHITECT = "Architect",
  POLISHER = "Polisher",
  LORE_KEEPER = "LoreKeeper"
}

/**
 * 事件类型
 */
export enum EventType {
  STATUS = "status",
  THOUGHT = "thought",
  STREAM = "stream",
  ARTIFACT = "artifact",
  INTERRUPT = "interrupt",
  ERROR = "error",
  COMPLETE = "complete"
}

// ==================== 基础事件结构 ====================

/**
 * SSE 事件基础结构
 */
export interface SSEEvent {
  type: EventType
  agent: AgentType
  timestamp: string
  session_id?: string
  node_id?: string
}

/**
 * 状态事件 - 节点状态更新
 */
export interface StatusEvent extends SSEEvent {
  type: EventType.STATUS
  content: string
  phase?: string
  progress?: number
  metadata?: Record<string, any>
}

/**
 * 思考事件 - 内部推理过程
 */
export interface ThoughtEvent extends SSEEvent {
  type: EventType.THOUGHT
  content: string
  thought_type?: "reasoning" | "planning" | "reflection"
  metadata?: Record<string, any>
}

/**
 * 流式事件 - 增量内容输出
 */
export interface StreamEvent extends SSEEvent {
  type: EventType.STREAM
  delta: string
  content_type?: "text" | "code" | "markdown"
  metadata?: Record<string, any>
}

/**
 * Artifact 事件 - 结构化数据
 */
export interface ArtifactEvent extends SSEEvent {
  type: EventType.ARTIFACT
  artifact_type: string
  artifact_data: Record<string, any>
  metadata?: Record<string, any>
}

/**
 * 中断事件 - 需要用户交互
 */
export interface InterruptEvent extends SSEEvent {
  type: EventType.INTERRUPT
  reason: string
  options?: Array<{
    id: string
    label: string
    description?: string
  }>
  metadata?: Record<string, any>
}

/**
 * 错误事件 - 错误信息
 */
export interface ErrorEvent extends SSEEvent {
  type: EventType.ERROR
  content: string
  error_type?: string
  traceback?: string
  metadata?: Record<string, any>
}

/**
 * 完成事件 - 任务完成通知
 */
export interface CompleteEvent extends SSEEvent {
  type: EventType.COMPLETE
  content: string
  success: boolean
  summary?: string
  metadata?: Record<string, any>
}

// ==================== 联合类型 ====================

/**
 * 所有 SSE 事件的联合类型
 */
export type AnySSEEvent =
  | StatusEvent
  | ThoughtEvent
  | StreamEvent
  | ArtifactEvent
  | InterruptEvent
  | ErrorEvent
  | CompleteEvent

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

