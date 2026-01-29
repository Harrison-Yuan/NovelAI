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
  isStreaming?: boolean

  // 🔥 折叠状态
  isThinkingCollapsed?: boolean
  isPlanningCollapsed?: boolean

  // 工具执行列表（按顺序展示）
  toolExecutions?: ToolExecution[]

  // 🔥 Artifact 审批（Planning Mode）
  artifact?: CreationPlanArtifact
  mode?: 'planning' | 'fast' | 'execute_approved' | 'cancelled'

  // 🔥 分步思考过程
  thinkingSteps?: ThinkingStep[]
  thinkingStartTime?: number  // 思考开始时间戳

  // 🔥 进度信息
  progress?: {
    current: number
    total: number
    percentage: number
    message?: string
    phase?: string
  }

  // 🔥 阶段性思考结果
  stageSummary?: string

  // 🔥 任务卡片
  taskCard?: {
    title: string
    summary: string
    files_edited?: string[]
  }

  // 🔥 任务块列表（Antigravity 风格分组）
  taskBlocks?: TaskBlock[]

  // 🔥 执行块列表（按顺序独立展示）
  executionBlocks?: ExecutionBlock[]

  // 🔥 三流架构：结构化数据（用于历史消息回显）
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
  
  // 🔥 任务审核数据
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
  currentTaskProgress?: {
    step_index: number
    description: string
    percentage: number
  }

  // 🔥 执行步骤（战略层）
  executionSteps?: Array<{
    step_index: number
    step_name: string
    status: 'pending' | 'running' | 'completed' | 'failed'
    result_summary?: string
    duration_ms?: number
    startTime?: string
    endTime?: string
  }>
  totalSteps?: number
}

// 🔥 思考步骤（分步展示）- 旧版，将被 ExecutionBlock 替代
export interface ThinkingStep {
  step_id: string
  step_name: string
  status: 'running' | 'completed' | 'failed'
  detail?: string
  timestamp?: string
}

// 🔥 任务块（Antigravity 风格）
export interface TaskBlock {
  block_id: string
  title: string
  status: 'running' | 'completed' | 'failed'
  mode?: 'planning' | 'execution' | 'verification'
  steps?: ThinkingStep[]
}

// 🔥 执行块（顺序独立展示）
export type ExecutionBlockType = 'thinking' | 'tool_call' | 'output'

export interface ExecutionBlock {
  id: string              // 唯一ID，每个块必须不同
  type: ExecutionBlockType
  timestamp: string
  status: 'running' | 'completed' | 'failed'

  // 通用内容
  title: string           // 块标题
  content: string         // 块内容（增量累积）

  // 工具调用特有
  tool_name?: string
  tool_args?: Record<string, any>
  tool_result?: {
    success: boolean
    message: string
  }
}

// 🔥 创作计划 Artifact
export interface CreationPlanArtifact {
  artifact_id: string
  artifact_type: string
  created_at: string

  // 计划信息
  chapter_order?: number
  main_plot: string

  // 上下文
  characters: string[]
  character_states: Record<string, string>
  active_hooks: string[]
  hooks_to_resolve: string[]

  // 冲突检测
  potential_conflicts: string[]
  conflict_resolutions: string[]

  // 结构规划
  scene_outline: string[]
  chapter_ending: string
  estimated_words: number

  // 任务
  tasks: Array<{
    step: number
    tool_name: string
    tool_display: string
    tool_args: Record<string, any>
    status: string
  }>

  // 状态
  status: 'pending' | 'approved' | 'rejected' | 'modified'
  user_feedback?: string
}

// ==================== 图标组件 ====================
// 统一使用 Lucide 图标，见 components/ui/StatusIcons.tsx
// - StatusIcon: 状态图标组件
// - PhaseIcon: 阶段图标组件
// - ToolStatusIcon: 工具执行状态图标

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
 * 格式化时长
 */
export function formatDuration(ms: number): string {
  if (ms < 1000) return `${ms}ms`
  if (ms < 60000) return `${(ms / 1000).toFixed(1)}s`
  const minutes = Math.floor(ms / 60000)
  const seconds = Math.floor((ms % 60000) / 1000)
  return `${minutes}m ${seconds}s`
}
