/**
 * Chat 相关的类型定义 - 2026 最佳实践
 * 
 * 基于新的 SSE 架构（分层信息披露）
 */


// ==================== 展示相关类型 ====================

/**
 * 消息元数据 — 与后端 ws_agent 落到会话文件里的键一一对应
 *
 * 这里曾有 file_written / chapter_id / backup_version / word_count / duration：
 * 那几个键属于早已不存在的 push_metadata 通道，后端从没写过。
 * 留着它们，读代码的人会以为"哪一章被写了"能从消息元数据里查到，
 * 而事实是章节写入只通过 content 事件里的 actions 通知前端。
 */
export interface MessageMetadata {
  tokens?: number
  prompt_tokens?: number
  completion_tokens?: number
  cache_hit_rate?: number
  tokens_saved?: number
  context_estimated?: number   // 混合记账：当前消息链估算 token 数
  cost_rmb?: number            // 实际用量 RMB 成本（官方定价，含缓存折扣）
}

/**
 * 执行日志条目。目前唯一的上游是 thought 事件（推理过程独立通道）。
 */
export interface MessageLog {
  id: string
  log_type: 'thought'
  content: string
  round?: number
  timestamp: string
}

/**
 * Chat 消息（2026 最佳实践）
 */
export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  content: string           // L0: 核心内容（最终回复正文，默认展示）
  timestamp: string

  // 🔥 按轮次组织的思考步骤（对齐 Trae/Claude Code Think-Act 节奏）
  // 每轮 = 一段思考 + 阶段回复 + 该轮工具动作，历史从后端 reasoning_steps 恢复。
  // 曾有一个 conclusion 字段承载"LLM 自己汇报的阶段性结论"，整条链路已删：
  // 它转述的正是 actions 里的东西，而实测模型只有 33.9% 的轮次真写了它。
  thinkingSteps?: Array<{
    round: number
    content: string        // 该轮思考文本（模型推理）
    reply?: string         // 该轮阶段回复（思考后的过渡文本；最终轮回复即最终结论）
    actions?: Array<{      // 该轮做了什么（工具名 + 结果摘要）
      name: string
      summary?: string
    }>
  }>

  // 🔥 系统提示（说话人是系统，不是模型）：成本熔断 / 上下文压缩 / 交接 / 撞上限停下 /
  // 审计发现 / 失败。按到达顺序累积，自成一条车道 —— 绝不并进 content 或 thinkingSteps，
  // 那等于把"系统说的话"伪装成"模型的回答"。
  notices?: Array<{
    kind: 'budget' | 'overflow' | 'handoff' | 'limit' | 'quality' | 'failure' | 'info'
    text: string
    timestamp: string
  }>

  // L1: 元数据（底部折叠）
  metadata?: MessageMetadata

  // L2: 执行日志（可选展开）
  logs?: MessageLog[]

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

