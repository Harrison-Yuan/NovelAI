/**
 * Chat 流式处理 Hook - 重构版本
 * 支持完整的对话历史、可折叠的推理过程、按顺序展示的工具执行
 */

import { useState, useCallback, useRef, useEffect } from 'react'
import { chatApi, type SSEEvent } from '@/api/chat.api'
import { type ChatMessage, type PhaseInfo, type ToolExecution } from '@/types/chat.types'

interface UseChatStreamOptions {
  onMessageComplete?: (message: ChatMessage) => void
  onError?: (error: any) => void
  onChapterUpdate?: () => void  // 章节更新回调
  onContentStream?: (chapterId: string, content: string, isComplete: boolean) => void  // 内容流回调
}

export function useChatStream(options: UseChatStreamOptions = {}) {
  // 当前正在流式输出的消息
  const [currentMessage, setCurrentMessage] = useState<ChatMessage | null>(null)

  // 任务列表（独立展示，不属于消息）
  const [tasks, setTasks] = useState<Array<{
    id: string
    description: string
    tool_name?: string
    status: 'pending' | 'running' | 'completed' | 'failed'
  }>>([])

  // 章节内容流状态
  const [streamingChapter, setStreamingChapter] = useState<{
    chapterId: string
    title: string
    content: string
  } | null>(null)

  const eventsRef = useRef<SSEEvent[]>([])
  const currentPhaseRef = useRef<PhaseInfo | null>(null)
  const currentMessageRef = useRef<ChatMessage | null>(null)
  const toolStartsRef = useRef<Record<string, ToolExecution>>({})
  const idCounterRef = useRef(0)  // 🔥 唯一 ID 计数器

  // 同步 currentMessage 到 ref
  useEffect(() => {
    currentMessageRef.current = currentMessage
  }, [currentMessage])

  /**
   * 处理单个 SSE 事件
   */
  const handleEvent = useCallback((event: SSEEvent) => {
    eventsRef.current.push(event)

    switch (event.type) {
      // ==================== 新格式事件 (来自新节点架构) ====================

      case 'status':
        // 新格式：状态更新事件
        if (!currentMessageRef.current) {
          // 如果还没有消息，创建一个
          const newMessage: ChatMessage = {
            id: `msg_${Date.now()}`,
            role: 'assistant',
            content: '',
            timestamp: event.timestamp || new Date().toISOString(),
            isStreaming: true,
            phases: [],
            toolExecutions: [],
            thinkingSteps: []
          }
          setCurrentMessage(newMessage)
          currentMessageRef.current = newMessage
        }

        // 转换为phase格式
        const phase = (event as any).phase
        const message = (event as any).message

        if (phase) {
          // 检查是否已有相同phase
          const existingPhase = currentMessageRef.current.phases?.find(p => p.name === phase && p.status === 'running')

          if (!existingPhase) {
            const newPhase: PhaseInfo = {
              name: phase,
              display: message || phase,
              status: 'running',
              startTime: event.timestamp,
              tools: [],
              reasoningSteps: [],
              id: `${phase}_${Date.now()}_${idCounterRef.current++}`
            }

            currentPhaseRef.current = newPhase

            setCurrentMessage(prev => prev ? {
              ...prev,
              phases: [...(prev.phases || []), newPhase]
            } : prev)
          }
        }
        break

      // 🔥 旧版 thought 事件已废弃，统一使用 thinking_step
      // case 'thought' 已删除

      case 'planning':
        // 新格式：任务规划
        if (!currentMessageRef.current) break

        const tasks = (event as any).tasks
        if (tasks && Array.isArray(tasks)) {
          const newTasks = tasks.map((task: any) => ({
            id: task.id || task.task_id || `task_${Date.now()}`,
            description: task.description || task.name || task.display || '',
            tool_name: task.tool_name,
            status: task.status || 'pending'
          }))
          setTasks(newTasks)
        }

        // 🔥 检查是否包含 Artifact（Planning Mode）
        const artifactData = (event as any).artifact
        const eventMode = (event as any).mode
        if (artifactData && eventMode === 'planning') {
          console.log('📋 Received artifact:', artifactData.artifact_id)
          setCurrentMessage(prev => prev ? {
            ...prev,
            artifact: artifactData,
            mode: 'planning',
            content: prev.content || '📋 已生成创作计划，请确认后回复"好"开始创作，或输入修改建议。'
          } : prev)
        }
        break

      case 'thinking_step':
        // 🔥 分步思考过程
        if (!currentMessageRef.current) {
          const newMessage: ChatMessage = {
            id: `msg_${Date.now()}`,
            role: 'assistant',
            content: '',
            timestamp: event.timestamp || new Date().toISOString(),
            isStreaming: true,
            thinkingSteps: [],
            thinkingStartTime: Date.now(),  // 🔥 记录思考开始时间
            phases: [],
            toolExecutions: []
          }
          setCurrentMessage(newMessage)
          currentMessageRef.current = newMessage
        }

        const stepData = event as any

        // 🔥 修复竞态条件：在 setCurrentMessage 回调内部查找和更新
        setCurrentMessage(prev => {
          if (!prev) return prev

          const existingSteps = prev.thinkingSteps || []
          const existingIndex = existingSteps.findIndex(s => s.step_id === stepData.step_id)

          if (existingIndex >= 0) {
            // 更新现有步骤
            const newSteps = [...existingSteps]
            const currentStep = newSteps[existingIndex]

            // 🔥 处理流式 delta 累积
            let newDetail = stepData.detail || currentStep.detail
            if (stepData.delta) {
              // delta 是增量内容，需要累积
              newDetail = (currentStep.detail || '') + stepData.delta
            }

            newSteps[existingIndex] = {
              ...currentStep,
              status: stepData.status,
              detail: newDetail
            }
            return { ...prev, thinkingSteps: newSteps }
          } else {
            // 添加新步骤
            return {
              ...prev,
              thinkingSteps: [...existingSteps, {
                step_id: stepData.step_id,
                step_name: stepData.step_name,
                status: stepData.status,
                detail: stepData.delta || stepData.detail,  // 🔥 支持 delta 作为初始内容
                timestamp: stepData.timestamp
              }]
            }
          }
        })

        // 同步更新 ref（也需要正确累积 delta）
        if (currentMessageRef.current) {
          const steps = currentMessageRef.current.thinkingSteps || []
          const idx = steps.findIndex(s => s.step_id === stepData.step_id)
          if (idx >= 0) {
            // 🔥 修复：ref 同步也需要累积 delta
            let newDetail = stepData.detail || steps[idx].detail
            if (stepData.delta) {
              newDetail = (steps[idx].detail || '') + stepData.delta
            }
            steps[idx] = { ...steps[idx], status: stepData.status, detail: newDetail }
          } else {
            steps.push({
              step_id: stepData.step_id,
              step_name: stepData.step_name,
              status: stepData.status,
              detail: stepData.delta || stepData.detail,
              timestamp: stepData.timestamp
            })
          }
          currentMessageRef.current.thinkingSteps = steps
        }
        break

      case 'progress':
        // 🔥 进度更新
        if (currentMessageRef.current) {
          const progressData = event as any
          currentMessageRef.current.progress = {
            current: progressData.current,
            total: progressData.total,
            percentage: progressData.percentage,
            message: progressData.message,
            phase: progressData.phase
          }
          setCurrentMessage(prev => prev ? {
            ...prev,
            progress: {
              current: progressData.current,
              total: progressData.total,
              percentage: progressData.percentage,
              message: progressData.message,
              phase: progressData.phase
            }
          } : prev)
        }
        break

      case 'task_block':
        // 🔥 任务块事件（Antigravity 风格）
        if (!currentMessageRef.current) break

        const blockData = event as any
        setCurrentMessage(prev => {
          if (!prev) return prev

          const existingBlocks = prev.taskBlocks || []
          const existingIndex = existingBlocks.findIndex(b => b.block_id === blockData.block_id)

          if (existingIndex >= 0) {
            // 更新现有任务块
            const newBlocks = [...existingBlocks]
            newBlocks[existingIndex] = {
              ...newBlocks[existingIndex],
              status: blockData.status,
              title: blockData.title || newBlocks[existingIndex].title
            }
            return { ...prev, taskBlocks: newBlocks }
          } else {
            // 添加新任务块
            return {
              ...prev,
              taskBlocks: [...existingBlocks, {
                block_id: blockData.block_id,
                title: blockData.title,
                status: blockData.status,
                mode: blockData.mode,
                steps: []
              }]
            }
          }
        })
        break

      case 'mode_change':
        // 🔥 模式切换
        const modeData = event as any
        console.log(`🔄 模式切换: ${modeData.mode}`, modeData.reason)
        if (currentMessageRef.current) {
          currentMessageRef.current.mode = modeData.mode
          setCurrentMessage(prev => prev ? {
            ...prev,
            mode: modeData.mode
          } : prev)
        }
        break

      case 'stage_summary':
        // 🔥 阶段性思考结果
        if (!currentMessageRef.current) {
          const newMessage: ChatMessage = {
            id: `msg_${Date.now()}`,
            role: 'assistant',
            content: '',
            timestamp: event.timestamp || new Date().toISOString(),
            isStreaming: true,
            thinkingSteps: [],
            phases: [],
            toolExecutions: []
          }
          setCurrentMessage(newMessage)
          currentMessageRef.current = newMessage
        }

        const summaryData = event as any
        setCurrentMessage(prev => prev ? {
          ...prev,
          stageSummary: summaryData.summary
        } : prev)
        break

      case 'task_card':
        // 🔥 任务卡片
        if (!currentMessageRef.current) {
          const newMessage: ChatMessage = {
            id: `msg_${Date.now()}`,
            role: 'assistant',
            content: '',
            timestamp: event.timestamp || new Date().toISOString(),
            isStreaming: true,
            thinkingSteps: [],
            phases: [],
            toolExecutions: []
          }
          setCurrentMessage(newMessage)
          currentMessageRef.current = newMessage
        }

        const cardData = event as any
        setCurrentMessage(prev => prev ? {
          ...prev,
          taskCard: {
            title: cardData.title,
            summary: cardData.summary,
            files_edited: cardData.files_edited
          }
        } : prev)
        break

      case 'tool_start':
        // 新格式：工具开始执行 - 保存工具信息供 tool_result 使用
        if (!currentMessageRef.current) break

        const toolStartId = (event as any).tool_call_id
        const toolStartName = (event as any).tool_name
        const toolStartDisplay = (event as any).tool_display || toolStartName

        // 添加一个「运行中」的工具记录
        const runningTool: ToolExecution = {
          tool_name: toolStartName || 'unknown',
          tool_display: toolStartDisplay,
          status: 'completed', // 暂时用 completed，结果出来后设置
          observation: '',
          step: 0,
          timestamp: event.timestamp,
        }

        // 保存到临时映射以备 tool_result 使用
        toolStartsRef.current[toolStartId] = runningTool
        break

      case 'tool_result':
        // 新格式：工具执行结果
        if (!currentMessageRef.current) break

        const toolCallId = (event as any).tool_call_id
        const toolStatus = (event as any).status
        const resultSummary = (event as any).result_summary

        // 从 tool_start 保存的信息中获取工具名称
        const savedToolInfo = toolStartsRef.current?.[toolCallId]
        const toolName = savedToolInfo?.tool_name || 'unknown'
        const toolDisplay = savedToolInfo?.tool_display || toolName

        const toolExec: ToolExecution = {
          tool_name: toolName,
          tool_display: toolDisplay,  // 使用工具显示名，不是结果摘要
          status: toolStatus === 'success' ? 'completed' : 'failed',
          observation: resultSummary || '',  // 结果摘要作为观察
          summary: undefined,  // 不再重复显示 summary
          step: 0,
          timestamp: event.timestamp,
          duration_ms: (event as any).duration_ms
        }

        setCurrentMessage(prev => prev ? {
          ...prev,
          toolExecutions: [...(prev.toolExecutions || []), toolExec]
        } : prev)
        break

      case 'content':
        // 新格式：内容输出
        // 🔥 修复：如果还没有消息对象，自动创建一个（避免丢弃 content 事件）
        if (!currentMessageRef.current) {
          console.warn('⚠️ Content event received before message init, creating message...')
          const contentMessage: ChatMessage = {
            id: `msg_${Date.now()}`,
            role: 'assistant',
            content: '',
            timestamp: event.timestamp || new Date().toISOString(),
            isStreaming: true,
            phases: [],
            toolExecutions: [],
            thinkingSteps: []
          }
          currentMessageRef.current = contentMessage
          setCurrentMessage(contentMessage)
        }

        const contentDelta = (event as any).delta
        if (contentDelta && currentMessageRef.current) {
          // 🔥 修复：直接操作 ref（同步），然后触发 state 更新
          const updated = {
            ...currentMessageRef.current,
            content: currentMessageRef.current.content + contentDelta
          }
          currentMessageRef.current = updated
          setCurrentMessage(updated)
        }
        break

      // ==================== 会话管理事件 ====================

      case 'session_start':
        // 开始新会话 - 创建新的消息对象
        // console.log('🚀 Session started, creating new message. Previous message:', currentMessageRef.current?.id)
        const newMessage: ChatMessage = {
          id: event.session_id || `msg_${Date.now()}`,
          role: 'assistant',
          content: '',
          timestamp: event.timestamp || new Date().toISOString(),
          isStreaming: true,
          phases: [],
          toolExecutions: [],
          thinkingSteps: [],
          session_id: event.session_id
        }
        setCurrentMessage(newMessage)
        setTasks([])
        setStreamingChapter(null)
        currentPhaseRef.current = null
        eventsRef.current = [event]
        // console.log('✅ New message created:', newMessage.id)
        break

      case 'phase_start':
        // 开始新阶段
        if (!currentMessageRef.current) break

        const oldPhase: PhaseInfo = {
          name: event.phase!,
          display: event.phase_display || event.phase!,
          status: 'running',
          startTime: event.timestamp,
          tools: [],
          reasoningSteps: [],
          id: `${event.phase}_${Date.now()}_${idCounterRef.current++}`
        }

        currentPhaseRef.current = oldPhase

        setCurrentMessage(prev => prev ? {
          ...prev,
          phases: [...(prev.phases || []), oldPhase]
        } : prev)
        break

      case 'phase_complete':
        // 完成当前阶段
        if (!currentMessageRef.current || !currentPhaseRef.current) break

        setCurrentMessage(prev => {
          if (!prev) return prev
          return {
            ...prev,
            phases: (prev.phases || []).map(phase =>
              phase.id === currentPhaseRef.current?.id
                ? { ...phase, status: event.status as any || 'success', endTime: event.timestamp }
                : phase
            )
          }
        })

        currentPhaseRef.current = null
        break

      case 'thinking_chunk':
      case 'planning_chunk':
        // 🔥 旧版事件，已迁移到 thinking_step
        console.log('⚠️ 收到旧版 chunk 事件，已迁移到 thinking_step')
        break

      case 'final_summary_chunk':
        // 最终总结块（逐字显示）
        if (!currentMessageRef.current || !event.content) {
          console.warn('⚠️ Skipping final_summary_chunk: no currentMessage or content')
          break
        }
        // console.log('📝 Appending final summary chunk:', event.content.substring(0, 50))

        setCurrentMessage(prev => prev ? {
          ...prev,
          content: prev.content + event.content
        } : prev)
        break

      case 'tool_complete':
        // 工具执行完成
        if (!currentMessageRef.current || !event.tool_name) break

        const toolExecution: ToolExecution = {
          tool_name: event.tool_name,
          tool_display: event.tool_display || event.tool_name,
          status: event.status as any || 'completed',
          observation: event.observation || '',
          summary: event.summary,
          correction: event.correction,
          step: event.step || 0,
          timestamp: event.timestamp,
          duration_ms: (event as any).duration_ms
        }

        setCurrentMessage(prev => prev ? {
          ...prev,
          toolExecutions: [...(prev.toolExecutions || []), toolExecution]
        } : prev)

        // 触发章节更新回调（如果是章节相关工具）
        const chapterRelatedTools = [
          'get_chapter_tree', 'create_chapter', 'update_chapter', 'delete_chapter',
          'create_volume', 'update_volume', 'delete_volume', 'get_chapter_content',
          'update_chapter_content', 'generate_chapter_content'
        ]

        if (chapterRelatedTools.includes(event.tool_name)) {
          if (options.onChapterUpdate) {
            // console.log('⏰ Triggering chapter tree refresh')
            options.onChapterUpdate()
          }
        }
        break

      case 'task_list_update':
        // 任务列表更新
        // console.log('📋 Task list update received:', event.tasks)
        if (event.tasks) {
          const newTasks = event.tasks.map((task: any) => ({
            id: task.task_id || task.id || `task_${Date.now()}`,
            description: task.description || task.task || '',
            tool_name: task.tool_name,
            status: task.status || 'pending'
          }))
          // console.log('📋 Setting tasks:', newTasks)
          setTasks(newTasks)
        }
        break

      case 'content_stream_start':
        // 章节内容流开始
        if (event.chapter_id && event.chapter_title) {
          setStreamingChapter({
            chapterId: event.chapter_id,
            title: event.chapter_title,
            content: ''
          })
        }
        break

      case 'content_stream_chunk':
        // 章节内容流块
        if (event.chapter_id && event.content) {
          const chapterId = event.chapter_id
          setStreamingChapter(prev => {
            if (!prev) return prev

            const newContent = prev.content + event.content

            // 传递累积的完整内容，而不是单个 chunk
            if (options.onContentStream) {
              options.onContentStream(chapterId, newContent, false)
            }

            return {
              ...prev,
              content: newContent
            }
          })
        }
        break

      case 'content_stream_end':
        // 章节内容流结束
        if (event.chapter_id && options.onContentStream && streamingChapter) {
          options.onContentStream(event.chapter_id, streamingChapter.content, true)
        }
        setStreamingChapter(null)
        break

      case 'session_end':
        // 会话结束 - 完成当前消息
        if (!currentMessageRef.current) break

        const completedMessage: ChatMessage = {
          ...currentMessageRef.current,
          isStreaming: false,
          duration_ms: event.total_duration_ms || 0,
          // 🔥 添加token消耗统计
          tokens_used: (event as any).tokens_used || 0,
          prompt_tokens: (event as any).prompt_tokens || 0,
          completion_tokens: (event as any).completion_tokens || 0,
          // 🔥 缓存统计
          cache_hit_tokens: (event as any).cache_hit_tokens || 0,
          cache_hit_rate: (event as any).cache_hit_rate || 0,
          tokens_saved: (event as any).tokens_saved || 0
        }

        // 通知消息完成
        if (options.onMessageComplete) {
          options.onMessageComplete(completedMessage)
        }

        // 清空当前消息，避免重复显示
        setCurrentMessage(null)
        // console.log('✅ Session ended, message completed and cleared')
        break

      case 'error':
        // 错误处理
        if (options.onError) {
          options.onError(event.error || 'Unknown error')
        }

        // 标记当前消息为错误状态
        if (currentMessageRef.current) {
          setCurrentMessage(prev => prev ? {
            ...prev,
            isStreaming: false,
            content: prev.content || '抱歉，处理过程中出现了错误。'
          } : prev)
        }
        break

      default:
        console.warn('Unknown event type:', event.type)
    }
  }, [streamingChapter, options])

  /**
   * 发送消息
   */
  const send = useCallback(async (
    message: string,
    context?: Record<string, any>
  ) => {
    try {
      // 从 chat store 获取当前 session_id
      const { currentSessionId } = await import('@/stores/chat.store').then(m => m.useChatStore.getState())

      // 将 session_id 添加到 context 中
      const contextWithSession = {
        ...context,
        session_id: currentSessionId
      }

      await chatApi.sendMessage(message, contextWithSession, handleEvent)
    } catch (error) {
      console.error('Failed to send message:', error)
      if (options.onError) {
        options.onError(error)
      }
    }
  }, [handleEvent, options])

  /**
   * 重置状态
   */
  const reset = useCallback(() => {
    setCurrentMessage(null)
    setTasks([])
    setStreamingChapter(null)
    currentPhaseRef.current = null
    eventsRef.current = []
  }, [])

  /**
   * 切换思考过程折叠状态
   */
  const toggleThinkingCollapsed = useCallback(() => {
    setCurrentMessage(prev => prev ? {
      ...prev,
      isThinkingCollapsed: !prev.isThinkingCollapsed
    } : prev)
  }, [])

  /**
   * 切换规划过程折叠状态
   */
  const togglePlanningCollapsed = useCallback(() => {
    setCurrentMessage(prev => prev ? {
      ...prev,
      isPlanningCollapsed: !prev.isPlanningCollapsed
    } : prev)
  }, [])

  return {
    // 核心状态
    currentMessage,
    tasks,
    streamingChapter,

    // 计算属性
    isStreaming: currentMessage?.isStreaming || false,

    // 方法
    send,
    reset,
    toggleThinkingCollapsed,
    togglePlanningCollapsed
  }
}
