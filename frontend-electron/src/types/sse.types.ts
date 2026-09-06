/**
 * SSE 事件类型定义 — 精简版
 *
 * 设计哲学：推理与回复在协议层分离（对齐 Anthropic thinking block / DeepSeek reasoning_content）。
 * 事件类型：content（正文）/ thought（推理过程，折叠展示）/ done（会话结束）。
 * 工具调用信息以 called_tools / actions 内嵌在 content 事件中，前端不主动展示。
 */

// ==================== 事件类型 ====================

export type AgentType = "Assistant" | "Supervisor" | "Ghostwriter" | "LoreKeeper" | "Architect" | "Polisher"

export enum EventType {
  CONTENT = "content",   // 最终回复正文（流式追加）
  THOUGHT = "thought",   // 模型推理过程（独立通道，折叠展示）
  NOTICE = "notice",     // 系统提示（说话人是系统，不是模型）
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
  context_estimated?: number   // 混合记账：当前消息链估算 token 数
  cost_rmb?: number            // 实际用量 RMB 成本（官方定价，含缓存折扣）
}

/**
 * 正文内容事件（内嵌工具调用信息）
 */
export interface ContentEvent {
  type: EventType.CONTENT
  content: string
  is_streaming: boolean
  is_final: boolean
  called_tools?: Array<Record<string, any>>  // 内嵌的工具调用信息（不主动展示）
  conclusion?: string                        // 该轮阶段性结论（查了什么→结果→进展→下一步）
  /**
   * 副作用。type：
   * - chapter_saved：正文已落盘，刷章节列表
   * - proposal_pending：AI 交来待审提案，**磁盘没动**，只刷审阅面板
   */
  actions?: Array<{type: string; [key: string]: string}>
  stats?: TokenStatsData  // 会话级 Token 统计（流结束时推送）
  session_id?: string
  round?: number  // tool loop 轮次（thought/called_tools 归属到同一思考步骤）
  timestamp: string
}

/**
 * 推理过程事件（独立通道，不混入正文）
 */
export interface ThoughtEvent {
  type: EventType.THOUGHT
  content: string
  is_streaming: boolean
  is_final: boolean
  session_id?: string
  round?: number  // tool loop 轮次（1-based）
  timestamp: string
}

/**
 * notice 的主题：记的是"这件事是什么"，不是"听起来多严重"。
 * 语气从主题派生很容易（见 AgentMessageCard 的 NOTICE_TONE），反过来不行 ——
 * 存成 warn 就永远不知道它 warn 的是什么，也就没法给"成本熔断"配已花费金额、
 * 给"撞到上限"配「继续」按钮。
 */
export type NoticeKind =
  | "budget"     // 会话成本触顶
  | "overflow"   // 上下文超窗，已压缩后重试
  | "handoff"    // 上下文交接重置
  | "limit"      // 撞到轮次 / 输出预算上限并因此停下
  | "quality"    // 审查与审计发现
  | "failure"    // 这轮炸了
  | "info"       // 其余状态播报

export interface NoticeEvent {
  type: EventType.NOTICE
  content: string
  kind: NoticeKind
  is_streaming: false
  is_final: false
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

export type AnySSEEvent = ContentEvent | ThoughtEvent | NoticeEvent | DoneEvent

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
