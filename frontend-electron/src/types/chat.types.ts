/**
 * Chat 相关的类型定义 - 完全重构版本
 * 
 * 基于新的 SSE 架构（7 种事件类型）
 */

import type { AgentType } from './sse.types'

// ==================== 展示相关类型 ====================

/**
 * Chat 消息
 */
export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  timestamp: string

  // Token 消耗统计
  tokens_used?: number
  prompt_tokens?: number
  completion_tokens?: number
  cache_hit_tokens?: number
  cache_hit_rate?: number
  tokens_saved?: number

  // 流式状态
  isStreaming?: boolean

  // 会话信息
  session_id?: string
  duration_ms?: number

  // 结构化数据（用于历史消息回显）
  plan?: Array<{
    step_id: string
    description: string
    type: string
    objective: string
  }>

  subagent_logs?: Array<{
    type: 'start' | 'end'
    subagent_type?: string
    subagent_display?: string
    objective?: string
    step_id?: string
    success?: boolean
    summary?: string
    content_type?: string    // 'text' | 'json' — from backend StatusMetadata
    timestamp: string
  }>

  tool_calls?: Array<{
    type: 'start' | 'result'
    tool_name: string
    tool_display_name?: string
    args?: Record<string, any>
    success?: boolean
    result_summary?: string
    duration_ms?: number
    timestamp: string
  }>

  internal_thoughts?: Array<{
    subagent: string
    thought_type: string
    content: string
    timestamp: string
  }>

  // 流式内容记录（用于时间线展示）
  stream_records?: Array<{
    id: string
    agent: string
    content: string
    timestamp: string
  }>

  // 任务审核数据
  taskReviewRequest?: {
    step_index: number
    step: {
      step_id: string
      description: string
      type: string
      objective: string
    }
    result: {
      success: boolean
      summary: string
      error?: string
    }
    progress: {
      completed: number
      total: number
      percentage: number
    }
    review_reason: string
    options: Array<{
      id: string
      label: string
    }>
    timestamp: string
  }

  // 📄 结果文件链接（File Index + Selective Read）
  inline_results?: ResultRef[]
}

/**
 * 结果文件引用
 */
export interface ResultRef {
  result_id: string
  title: string
  result_type: string    // query_result / chapter_draft / analysis / outline
  preview: string
  word_count: number
  created_at: string
  session_id: string
  file_name: string
}

/**
 * Agent 状态信息
 */
export interface AgentStatusInfo {
  agent: AgentType
  phase: string
  content: string
  progress?: number
  timestamp: string
}

/**
 * 思考记录
 */
export interface ThoughtRecord {
  id: string
  agent: AgentType
  content: string
  thought_type: 'reasoning' | 'planning' | 'reflection'
  timestamp: string
}

/**
 * Artifact 记录
 */
export interface ArtifactRecord {
  id: string
  agent: AgentType
  artifact_type: string
  artifact_data: Record<string, any>
  timestamp: string
}

// ==================== 工具函数 ====================

/**
 * 格式化时长
 */
export function formatDuration(ms: number): string {
  if (ms < 1000) return `${ms}ms`
  if (ms < 60000) return `${(ms / 1000).toFixed(1)}s`
  const minutes = Math.floor(ms / 60000)
  const seconds = Math.floor((ms % 60000) / 1000)
  return `${minutes}m ${seconds}s`
}

/**
 * 格式化 Token 数量
 */
export function formatTokens(tokens: number): string {
  if (tokens < 1000) return `${tokens}`
  if (tokens < 1000000) return `${(tokens / 1000).toFixed(1)}K`
  return `${(tokens / 1000000).toFixed(1)}M`
}

/**
 * 计算缓存节省的成本（假设 $0.01 per 1K tokens）
 */
export function calculateCacheSavings(tokensSaved: number): string {
  const costPerToken = 0.00001 // $0.01 per 1K tokens
  const savings = tokensSaved * costPerToken
  if (savings < 0.01) return `$${savings.toFixed(4)}`
  return `$${savings.toFixed(2)}`
}

