/**
 * SSE 事件类型定义
 *
 * 车道分法（对齐后端 sse/schema.py）：
 * - `process`：**投影节点的增量补丁**。"干了什么 / 正在干什么 / 接下来干什么"都在里面。
 *   它是后端 `transcript.Projector` 折出来的，前端只按 node_id 合并（见 lib/transcriptStore.ts）。
 * - `content` / `thought`：模型正在逐字生成的**预览**。它不是事实，
 *   落盘的 `assistant/message` / `assistant/attempt` 会用同一个键覆盖它。
 * - `done`：会话结束。
 *
 * 曾有的一条纪律是"只有 content/done 两种类型，其余信息一律内嵌进 content 的字段"。
 * 它被推翻了：内嵌字段没有身份，前端只能靠猜 —— called_tools 猜"做了什么"、
 * 无轮的 content 猜"谁在说话"。P1/P3/P8/P12 全是这一个原因的四种表现。
 */

import type { TurnPatch } from './transcript.types'

// ==================== 事件类型 ====================

export type AgentType = "Assistant" | "Supervisor" | "Ghostwriter" | "LoreKeeper" | "Architect" | "Polisher"

export enum EventType {
  PROCESS = "process",   // 投影节点增量（三条车道）
  CONTENT = "content",   // 答案逐字预览
  THOUGHT = "thought",   // 推理逐字预览
  DONE = "done",         // 会话结束
}

/**
 * 本轮的 token / 成本记账跟着 `patch.metadata` 走（与答案同格、同时到），
 * 所以它的类型属于投影那一份：见 transcript.types 的 `TurnMetadata`。
 * 它曾单独骑在一帧"正文为空的 content 事件"上（字段名叫 stats）—— 那是一帧反类型。
 */
export type { TurnMetadata } from './transcript.types'

/**
 * 投影增量帧
 */
export interface ProcessEvent {
  type: EventType.PROCESS
  patch: TurnPatch
  session_id?: string
  timestamp: string
}

/**
 * 答案的逐字预览。
 *
 * `turn` / `step` 由**事件流**盖章（后端 `_coordinates()`），不由调用方传 ——
 * 以前这个数叫 `round` 且可传可不传：不传的那几路被前端按轮排序顶到整条链最前（P3），
 * 传的又与事件流那份不一致（P2：前端 `?? 0`、后端 `or 1`）。
 */
export interface ContentEvent {
  type: EventType.CONTENT
  content: string
  is_streaming: boolean
  is_final: boolean
  /**
   * 副作用。type：
   * - chapter_saved：正文已落盘，刷章节列表
   * - proposal_pending：AI 交来待审提案，**磁盘没动**，只刷审阅面板
   */
  actions?: Array<{type: string; [key: string]: string}>
  session_id?: string
  turn?: number | null
  step?: number | null
  timestamp: string
}

/**
 * 推理的逐字预览（独立通道，不混入正文）
 */
export interface ThoughtEvent {
  type: EventType.THOUGHT
  content: string
  is_streaming: boolean
  is_final: boolean
  session_id?: string
  turn?: number | null
  step?: number | null
  timestamp: string
}

/**
 * notice 没有自己的帧类型：系统提示是投影里的 `NoticeNode`，跟着 `process` 帧来。
 * 它曾有第二种上线形态（notice 帧），前端因此必须决定"画哪一遍" —— 而那个决定
 * 就是第二份折叠。主题（kind）的语义见 transcript.types 的 NoticeKind。
 */
export type { NoticeKind } from './transcript.types'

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

export type AnySSEEvent =
  | ProcessEvent
  | ContentEvent
  | ThoughtEvent
  | DoneEvent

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
