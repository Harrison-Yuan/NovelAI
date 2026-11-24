/**
 * Chat API —— 会话清单与过程投影
 *
 * 这里曾有 `getChatHistory` 与那份 `ChatHistoryMessage`（带着 `reasoning_steps`、
 * `logs`、`tool_calls`、`stream_records` 等十来个"后端可能还在返回"的字段）。
 * 它是 UI 的第二个数据源：一份只到"聊了什么"，过程靠前端自己从那些副本里拼。
 * 现在过程与话都在同一份投影里（`getTranscript`），第二份就没有存在的位置了 ——
 * 后端那个 `/chat/history` 端点仍在（跨轮上下文与导出要用），前端不再消费它。
 */

import apiClient from './client'
import type { TranscriptResponse } from '@/types/transcript.types'

// ==================== 会话类型 ====================

export interface ChatSession {
  session_id: string
  title?: string
  created_at: string
  updated_at: string
  message_count: number
  /** 血缘三格由后端 session_meta 一并给出（清单据此已经过滤掉了子运行） */
  parent_session: string | null
  delegation_depth: number
  delegated: boolean
}

export interface ChatSessionsResponse {
  success: boolean
  data: {
    sessions: ChatSession[]
    total: number
  }
}

// ==================== API 函数 ====================

/**
 * 获取会话过程投影（作者看得见的一切：做了什么 / 正在做什么 / 下一步 / 结论）
 *
 * 这是 UI 的**唯一**数据源。`/chat/history` 那份对话事实与它的分工是：
 * - `/history` = 对话事实源（跨轮上下文、导出）；
 * - `/transcript` = 过程投影，包含每一轮的 `user_text`。
 * 两者从同一份事件流派生，但读的不是同一批事件，所以不会互相抄。
 */
export async function getTranscript(sessionId: string): Promise<TranscriptResponse> {
  const response = await apiClient.get<TranscriptResponse>(
    `/api/ws-agent/sessions/${encodeURIComponent(sessionId)}/transcript`
  )
  return response.data
}

/**
 * 获取会话列表
 *
 * 默认拿到的是**用户自己发起的**会话：委派出来的子运行不在平级清单里
 * （它们是父某一格的下属）。`parent` 是"这条会话派了哪几个子"的按需入口。
 */
export async function getChatSessions(options?: {
  parent?: string
  includeChildren?: boolean
}): Promise<ChatSessionsResponse> {
  const response = await apiClient.get<ChatSessionsResponse>(
    `/api/project/chat/sessions`,
    {
      params: {
        ...(options?.parent ? { parent: options.parent } : {}),
        ...(options?.includeChildren ? { include_children: true } : {}),
      },
    }
  )
  return response.data
}

/**
 * Chat API 对象
 *
 * 曾有 `sendMessage`：它是 `connectToChatSSE` 的一层薄壳，标着 @deprecated
 * 且没有任何调用方（发送只走 `hooks/useChatStream` 的 `send`）。
 */
export const chatApi = {
  /**
   * 取消正在执行的会话
   */
  async cancelSession(sessionId: string): Promise<{ cancelled: boolean; reason: string }> {
    const response = await apiClient.post(`/api/ws-agent/sessions/${sessionId}/cancel`)
    return response.data
  },

  /**
   * 删除一条会话（连带它的子会话）
   *
   * 子会话（fork 的与委派的）是独立事件流文件；后端按血缘递归删，
   * 返回的 `deleted_ids` 是这次真正删掉的清单 —— 前端据此把列表与内存投影一起收拾干净。
   * 运行中的会话会 409（必须先停止）：删一个还在往盘上写的流只会留下半份事实。
   */
  async deleteSession(sessionId: string): Promise<{
    session_id: string
    deleted: boolean
    deleted_ids: string[]
  }> {
    const response = await apiClient.delete(`/api/ws-agent/sessions/${sessionId}`)
    return response.data
  },

  /**
   * 从某一轮之后另开一条会话（界面上那枚「从这里继续」）
   *
   * 参数是**轮号**，不是事件编号：作者点的是"我说的那句话之后"，
   * 而"那一轮在哪条事件收的尾"只有事件流自己知道（`SessionEventLog.turn_boundary`）。
   * 这里曾有过一对 `getSessionEvents` + `forkSession(boundary_seq)`：那等于把
   * 内部编号摊给界面去挑边界，挑在轮次中间是个合法请求，而新会话会带着半轮过程开局。
   *
   * 那一轮还在跑时后端会拒绝（400），因为"从它继续"在这时候没有定义。
   */
  async continueFromTurn(
    sessionId: string,
    turn: number
  ): Promise<{
    session_id: string
    parent_session: string
    from_turn: number
    seed_length: number
    title: string
    forked: boolean
  }> {
    const response = await apiClient.post(
      `/api/ws-agent/sessions/${sessionId}/fork`,
      { from_turn: turn }
    )
    return response.data
  }
}

