/**
 * Chat 相关的类型定义
 * 用于前端展示和状态管理
 */

import { SSEEvent, Phase, ReasoningStep as APIReasoningStep, ToolCorrection } from '../api/chat.api'

// ==================== 展示相关类型 ====================

export interface PhaseInfo {
  name: Phase
  display: string
  status: 'running' | 'success' | 'failed'
  startTime?: string
  endTime?: string
  tools: ToolExecution[]
  reasoningSteps: ReasoningStep[]
  id?: string  // 唯一标识符，用于 React key
}

export interface ReasoningStep extends APIReasoningStep {
  timestamp?: string
}

export interface ToolExecution {
  tool_name: string
  tool_display: string
  status: 'completed' | 'failed' | 'failed_then_corrected'
  observation: string
  summary?: any
  correction?: ToolCorrection
  step: number
  timestamp?: string
  duration_ms?: number
}

export interface ChatMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  timestamp: string

  // Assistant 消息的额外信息
  phases?: PhaseInfo[]
  reasoning_chain?: ReasoningStep[]
  duration_ms?: number
  session_id?: string

  // 🔥 Token消耗统计
  tokens_used?: number  // 总tokens消耗
  prompt_tokens?: number  // 输入tokens
  completion_tokens?: number  // 输出tokens
  // 🔥 缓存统计
  cache_hit_tokens?: number  // 缓存命中 tokens
  cache_hit_rate?: number  // 缓存命中率 (0-100)
  tokens_saved?: number  // 节省的 tokens

  // 流式状态
  isStreaming?: boolean  // 是否正在流式输出

  // 思考过程（可折叠）
  thinkingProcess?: string  // 意图分析思考
  planningProcess?: string  // 任务规划思考
  isThinkingCollapsed?: boolean  // 思考过程是否折叠
  isPlanningCollapsed?: boolean  // 规划过程是否折叠

  // 工具执行列表（按顺序展示）
  toolExecutions?: ToolExecution[]
}

// ==================== 状态图标映射 ====================

export const StatusIcons = {
  pending: '⏳',
  running: '🔄',
  success: '✅',
  failed: '❌',
  corrected: '⚠️→✅',
  thinking: '🤔',
  analyzing: '🔍',
  planning: '📋',
  executing: '🔧',
  reviewing: '👀',
  replanning: '🔄',
  summarizing: '📝',
  reflecting: '💭'
} as const

export const PhaseIcons: Record<Phase, string> = {
  analyzing: '🤔',
  planning: '📋',
  executing: '🔧',
  reviewing: '👀',
  replanning: '🔄',
  summarizing: '📝',
  reflecting: '💭'
}

// ==================== 工具函数 ====================

/**
 * 将 SSE 事件流分组为消息
 */
export function groupEventsIntoMessage(events: SSEEvent[]): ChatMessage | null {
  if (events.length === 0) return null

  const firstEvent = events[0]
  if (firstEvent.type !== 'session_start') return null

  const phases: PhaseInfo[] = []
  const reasoning_chain: ReasoningStep[] = []
  let currentPhase: PhaseInfo | null = null
  let textContent = ''
  let duration_ms = 0

  for (const event of events) {
    switch (event.type) {
      case 'session_start':
        // 初始化
        break

      case 'phase_start':
        // 开始新阶段
        if (currentPhase) {
          phases.push(currentPhase)
        }
        currentPhase = {
          name: event.phase!,
          display: event.phase_display || event.phase!,
          status: 'running',
          startTime: event.timestamp,
          tools: [],
          reasoningSteps: []
        }
        break

      case 'phase_complete':
        // 完成当前阶段
        if (currentPhase && currentPhase.name === event.phase) {
          currentPhase.status = event.status as any || 'success'
          currentPhase.endTime = event.timestamp
        }
        break

      case 'reasoning_step':
        // 添加推理步骤
        const reasoningStep: ReasoningStep = {
          step: event.step!,
          thought: event.thought!,
          action: event.action,
          action_display: event.action_display,
          observation: event.observation,
          status: event.status as any || 'pending',
          timestamp: event.timestamp
        }
        reasoning_chain.push(reasoningStep)
        if (currentPhase) {
          currentPhase.reasoningSteps.push(reasoningStep)
        }
        break

      case 'tool_complete':
        // 添加工具执行结果
        const toolExecution: ToolExecution = {
          tool_name: event.tool_name!,
          tool_display: event.tool_display || event.tool_name!,
          status: event.status as any || 'completed',
          observation: event.observation || '',
          summary: event.summary,
          correction: event.correction,
          step: event.step!,
          timestamp: event.timestamp
        }
        if (currentPhase) {
          currentPhase.tools.push(toolExecution)
        }
        break

      case 'text_chunk':
      case 'final_summary':
        // 累积文本内容
        if (event.content) {
          textContent += event.content
        }
        break

      case 'session_end':
        // 会话结束
        if (currentPhase) {
          phases.push(currentPhase)
          currentPhase = null
        }
        duration_ms = event.total_duration_ms || 0
        break
    }
  }

  // 如果还有未完成的阶段，也添加进去
  if (currentPhase) {
    phases.push(currentPhase)
  }

  return {
    id: firstEvent.session_id || `msg_${Date.now()}`,
    role: 'assistant',
    content: textContent,
    timestamp: firstEvent.timestamp,
    phases,
    reasoning_chain,
    duration_ms,
    session_id: firstEvent.session_id
  }
}

/**
 * 获取阶段的状态图标
 */
export function getPhaseIcon(phase: Phase, status: 'running' | 'success' | 'failed'): string {
  if (status === 'running') return StatusIcons.running
  if (status === 'failed') return StatusIcons.failed
  return PhaseIcons[phase]
}

/**
 * 获取工具执行的状态图标
 */
export function getToolStatusIcon(status: ToolExecution['status']): string {
  switch (status) {
    case 'completed':
      return StatusIcons.success
    case 'failed':
      return StatusIcons.failed
    case 'failed_then_corrected':
      return StatusIcons.corrected
    default:
      return StatusIcons.pending
  }
}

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
