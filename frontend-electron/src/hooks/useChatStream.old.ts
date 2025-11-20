/**
 * Chat 流式处理 Hook
 * 处理新的结构化 SSE 事件流
 */

import { useState, useCallback, useRef } from 'react'
import { sendMessage, type SSEEvent, type ChatContext } from '@/api/chat.api'
import { groupEventsIntoMessage, type ChatMessage, type PhaseInfo } from '@/types/chat.types'

interface UseChatStreamOptions {
  onMessageComplete?: (message: ChatMessage) => void
  onError?: (error: any) => void
  onChapterUpdate?: () => void  // 章节更新回调
  onContentStream?: (chapterId: string, content: string, isComplete: boolean) => void  // 内容流回调
}

export function useChatStream(options: UseChatStreamOptions = {}) {
  // 当前正在流式输出的消息
  const [currentMessage, setCurrentMessage] = useState<ChatMessage | null>(null)
  
  // 任务列表（独立展示）
  const [tasks, setTasks] = useState<Array<{
    id: string
    description: string
    tool_name?: string
    status: 'pending' | 'running' | 'completed' | 'failed'
  }>>([])  // 任务列表
  
  // 章节内容流状态
  const [streamingChapter, setStreamingChapter] = useState<{
    chapterId: string
    title: string
    content: string
  } | null>(null)
  
  const eventsRef = useRef<SSEEvent[]>([])
  
  /**
   * 处理单个 SSE 事件
   */
  const handleEvent = useCallback((event: SSEEvent) => {
    eventsRef.current.push(event)
    
    switch (event.type) {
      case 'session_start':
        // 开始新会话 - 创建新的消息对象
        const newMessage: ChatMessage = {
          id: event.session_id || `msg_${Date.now()}`,
          role: 'assistant',
          content: '',
          timestamp: event.timestamp || new Date().toISOString(),
          isStreaming: true,
          phases: [],
          toolExecutions: [],
          thinkingProcess: '',
          planningProcess: '',
          isThinkingCollapsed: false,
          isPlanningCollapsed: false
        }
        setCurrentMessage(newMessage)
        setTasks([])  // 清空任务列表
        setStreamingChapter(null)  // 清空章节流
        eventsRef.current = [event]
        break
        
      case 'phase_start':
        // 开始新阶段 - 如果已存在同名 phase，则复用它
        const existingPhaseIndex = phases.findIndex(p => p && p.name === event.phase)
        
        if (existingPhaseIndex >= 0) {
          // 已存在同名 phase，复用它（保持引用）
          const existingPhase = phases[existingPhaseIndex]
          const reusedPhase: PhaseInfo = {
            ...existingPhase,
            status: 'running',
            startTime: existingPhase.startTime || event.timestamp,
          }
          console.log('♻️ Reusing existing phase:', { name: reusedPhase.name, id: reusedPhase.id, tools: reusedPhase.tools.length })
          
          // 更新数组中的 phase
          setPhases(prev => {
            const newPhases = [...prev]
            newPhases[existingPhaseIndex] = reusedPhase
            return newPhases
          })
          setCurrentPhase(reusedPhase)
        } else {
          // 不存在，创建新 phase
          const newPhase: PhaseInfo = {
            name: event.phase!,
            display: event.phase_display || event.phase!,
            status: 'running',
            startTime: event.timestamp,
            tools: [],
            reasoningSteps: [],
            id: `${event.phase}-${Date.now()}-${Math.random().toString(36).substr(2, 9)}`
          }
          console.log('🆕 Created new phase:', { name: newPhase.name, id: newPhase.id })
          setPhases(prev => [...prev, newPhase])
          setCurrentPhase(newPhase)
        }
        break
        
      case 'phase_complete':
        // 完成当前阶段
        if (currentPhase && currentPhase.name === event.phase) {
          // 更新 phases 数组中对应的 phase
          setPhases(prev => {
            const phaseIndex = prev.findIndex(p => p && p.id === currentPhase.id)
            if (phaseIndex >= 0) {
              const newPhases = [...prev]
              newPhases[phaseIndex] = {
                ...currentPhase,
                status: (event.status as any) || 'success',
                endTime: event.timestamp
              }
              return newPhases
            }
            return prev
          })
          setCurrentPhase(null)
        }
        break
        
      case 'reasoning_step':
        // 推理步骤
        if (currentPhase) {
          const step = {
            step: event.step!,
            thought: event.thought!,
            action: event.action,
            action_display: event.action_display,
            observation: event.observation,
            status: (event.status as any) || 'pending',
            timestamp: event.timestamp
          }
          setCurrentPhase(prev => prev ? {
            ...prev,
            reasoningSteps: [...prev.reasoningSteps, step]
          } : null)
        }
        break
        
      case 'tool_complete':
        // 工具执行完成
        console.log('📥 Received tool_complete event:', {
          tool_name: event.tool_name,
          status: event.status,
          currentPhase: currentPhase?.name
        })
        
        const tool = {
          tool_name: event.tool_name!,
          tool_display: event.tool_display || event.tool_name!,
          status: (event.status as any) || 'completed',
          observation: event.observation || '',
          summary: event.summary,
          correction: event.correction,
          step: event.step!,
          timestamp: event.timestamp
        }
        
        // 添加工具到 currentPhase，并同步更新 phases 数组
        if (currentPhase) {
          const updatedPhase = {
            ...currentPhase,
            tools: [...currentPhase.tools, tool]
          }
          
          // 更新 currentPhase
          setCurrentPhase(updatedPhase)
          
          // 同步更新 phases 数组中对应的 phase
          setPhases(prev => {
            const phaseIndex = prev.findIndex(p => p && p.id === currentPhase.id)
            if (phaseIndex >= 0) {
              const newPhases = [...prev]
              newPhases[phaseIndex] = updatedPhase
              console.log('✅ Added tool to phase:', { phase: updatedPhase.name, toolCount: updatedPhase.tools.length })
              return newPhases
            }
            return prev
          })
        }
        
        // 如果是章节相关工具，刷新章节树（无论成功或失败都刷新）
        const chapterTools = [
          'get_chapter_tree',
          'delete_volumes_and_chapters',
          'create_volume',
          'create_chapter',
          'create_volumes_and_chapters',
          'update_chapter_content'
        ]
        
        console.log('🔍 Checking if tool is chapter-related:', {
          tool_name: event.tool_name,
          is_chapter_tool: chapterTools.includes(event.tool_name!),
          chapter_tools: chapterTools
        })
        
        if (chapterTools.includes(event.tool_name!)) {
          // 触发刷新回调（后端已确保数据库事务提交后才发送事件）
          console.log('🔄 Chapter tool completed, refreshing chapter tree:', event.tool_name, 'status:', tool.status)
          if (options.onChapterUpdate) {
            // 立即刷新（后端已经延迟过了）
            console.log('⏰ Triggering chapter tree refresh')
            options.onChapterUpdate!()
          } else {
            console.warn('⚠️ onChapterUpdate callback not provided')
          }
        } else {
          console.log('ℹ️ Tool is not chapter-related, skipping refresh')
        }
        break
        
      case 'thinking_chunk':
        // 意图分析思考块
        if (event.content) {
          setThinkingBuffer(prev => prev + event.content)
        }
        break
        
      case 'planning_chunk':
        // 任务规划思考块
        if (event.content) {
          setPlanningBuffer(prev => prev + event.content)
        }
        break
        
      case 'final_summary_chunk':
        // 最终总结块（逐字显示）
        if (event.content) {
          setSummaryBuffer(prev => prev + event.content)
        }
        break
        
      case 'text_chunk':
        // 文本块 - 只处理 user_facing 内容
        if (event.content && event.category === 'user_facing') {
          setTextBuffer(prev => prev + event.content)
        }
        break
        
      case 'session_end':
        // 会话结束
        if (currentPhase) {
          // 只有当 currentPhase 还没有被添加到 phases 时才添加
          setPhases(prev => {
            const lastPhase = prev[prev.length - 1]
            // 检查最后一个 phase 是否与 currentPhase 相同（通过 name 和 startTime 判断）
            if (lastPhase && lastPhase.name === currentPhase.name && lastPhase.startTime === currentPhase.startTime) {
              return prev  // 已经存在，不重复添加
            }
            return [...prev, currentPhase]
          })
          setCurrentPhase(null)
        }
        
        // 构建完整消息
        const message = groupEventsIntoMessage(eventsRef.current)
        if (message) {
          setCurrentMessage(message)
          options.onMessageComplete?.(message)
        }
        
        // 不要立即设置 isStreaming 为 false
        // 保持流式显示状态，直到下一次会话开始时才清空
        // 这样用户可以看到完整的输出过程
        setIsStreaming(false)
        break
        
      case 'task_list_update':
        // 任务列表更新
        if (event.tasks) {
          // 检查是否所有任务都已完成
          const allCompleted = event.tasks.every(task => task.status === 'completed')
          
          if (allCompleted) {
            // 所有任务完成，延迟 1 秒后清空任务列表
            setTimeout(() => {
              setTasks([])
            }, 1000)
          } else {
            // 还有未完成的任务，更新列表
            setTasks(event.tasks)
          }
        }
        break
        
      case 'task_complete':
        // 单个任务完成
        if (event.completed_task_id) {
          setTasks(prev => prev.map(task => 
            task.id === event.completed_task_id 
              ? { ...task, status: 'completed' as const }
              : task
          ))
        }
        break
        
      case 'content_stream_start':
        // 章节内容流开始
        console.log('📝 章节内容流开始:', event.chapter_title)
        setStreamingChapter({
          chapterId: event.chapter_id!,
          title: event.chapter_title || '',
          content: ''
        })
        break
        
      case 'content_stream_chunk':
        // 章节内容流块
        if (event.chapter_id && event.content) {
          setStreamingChapter(prev => {
            if (!prev || prev.chapterId !== event.chapter_id) {
              return {
                chapterId: event.chapter_id!,
                title: '',
                content: event.content || ''
              }
            }
            const newContent = prev.content + event.content
            // 调用回调，让编辑器更新
            if (options.onContentStream) {
              options.onContentStream(event.chapter_id!, newContent, false)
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
        console.log('✅ 章节内容流结束:', event.word_count, '字')
        if (event.chapter_id && streamingChapter) {
          // 调用回调，标记完成
          if (options.onContentStream) {
            options.onContentStream(event.chapter_id, streamingChapter.content, true)
          }
        }
        setStreamingChapter(null)
        // 刷新章节树
        if (options.onChapterUpdate) {
          options.onChapterUpdate()
        }
        break
        
      case 'content_stream_error':
        // 章节内容流错误
        console.error('❌ 章节内容流错误:', event.error)
        setStreamingChapter(null)
        break
        
      case 'error':
        // 错误
        console.error('SSE Error:', event.error)
        options.onError?.(event.error)
        setIsStreaming(false)
        setTasks([])  // 清空任务列表
        setStreamingChapter(null)  // 清空内容流
        break
    }
  }, [currentPhase, streamingChapter, options])
  
  /**
   * 发送消息
   */
  const send = useCallback(async (
    message: string,
    context?: ChatContext
  ) => {
    try {
      await sendMessage(
        message,
        context,
        handleEvent,
        () => {
          console.log('Stream complete')
        },
        (error) => {
          console.error('Stream error:', error)
          options.onError?.(error)
          setIsStreaming(false)
        }
      )
    } catch (error) {
      console.error('Failed to send message:', error)
      options.onError?.(error)
      setIsStreaming(false)
    }
  }, [handleEvent, options])
  
  /**
   * 重置状态
   */
  const reset = useCallback(() => {
    setIsStreaming(false)
    setCurrentMessage(null)
    setCurrentPhase(null)
    setTextBuffer('')
    setThinkingBuffer('')
    setPlanningBuffer('')
    setSummaryBuffer('')
    setPhases([])
    setTasks([])
    setStreamingChapter(null)
    eventsRef.current = []
  }, [])
  
  return {
    isStreaming,
    currentMessage,
    currentPhase,
    textBuffer,
    thinkingBuffer,
    planningBuffer,
    summaryBuffer,
    phases,
    tasks,
    streamingChapter,
    send,
    reset
  }
}
