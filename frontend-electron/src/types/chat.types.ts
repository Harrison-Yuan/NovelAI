/**
 * Chat 相关的类型定义 - 2026 最佳实践
 * 
 * 基于新的 SSE 架构（分层信息披露）
 */


// ==================== 展示相关类型 ====================

/**
 * Chat 消息（2026 最佳实践）
 */
export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  content: string           // L0: 核心内容（最终回复正文，默认展示）
  timestamp: string

  // 🔥 思考过程（独立通道，来自 thought 事件，折叠展示）
  thinking?: string

  // L1: 元数据（底部折叠）
  metadata?: {
    tokens?: number
    prompt_tokens?: number
    completion_tokens?: number
    cache_hit_rate?: number
    context_estimated?: number   // 混合记账：当前消息链估算 token 数
    cost_rmb?: number            // 实际用量 RMB 成本（官方定价，含缓存折扣）
    duration?: number
    file_written?: string
    chapter_id?: string
    // 🔥 [Harness] 章节版本信息（由 applier_node push_metadata 携带）
    backup_version?: number     // ChapterVersionManager 写入前备份的版本号
    word_count?: number         // 写入字数
    [key: string]: any
  }

  // L2: 执行日志（可选展开）
  logs?: Array<{
    id: string
    log_type: 'dispatch' | 'tool_call' | 'thought' | 'phase_change' | 'answer'
    content: string
    internal_agent?: string
    tool_name?: string
    phase?: string
    timestamp: string
  }>

  // L3: 调试信息（开发者模式）
  debug?: Array<{
    id: string
    content: string
    event_type?: string
    node_id?: string
    state_snapshot?: Record<string, any>
    timestamp: string
  }>

  // 流式状态
  isStreaming?: boolean
  // 思考状态（已发送请求，等待首个 SSE 事件前的即时反馈）
  isThinking?: boolean

  // 会话信息
  session_id?: string

  // 🔧 工具调用信息（开发者模式展示）
  called_tools?: Array<{
    name: string
    args: Record<string, string>
    success: boolean
    summary?: string
  }>

  // 任务审核数据
  taskReviewRequest?: {
    reason: string
    options: Array<{
      id: string
      label: string
      description?: string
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

