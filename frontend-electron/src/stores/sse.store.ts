/**
 * SSE 全局状态管理
 * 
 * 将 SSE 连接状态提升到全局，使其独立于组件生命周期
 * 这样切换页面时不会断开连接
 */

import { create } from 'zustand'
import type { ChatMessage } from '@/types/chat.types'
import type { AgentType } from '@/types/sse.types'

/**
 * Agent 状态
 */
interface AgentStatus {
  agent: AgentType
  phase: string
  content: string
  progress?: number
  timestamp: string
}

/**
 * 思考记录
 */
interface ThoughtRecord {
  id: string
  agent: AgentType
  content: string
  thought_type: string
  timestamp: string
}

/**
 * 流式内容记录
 */
interface StreamRecord {
  id: string
  agent: AgentType
  content: string
  timestamp: string
}

interface SSEState {
  // 当前消息
  currentMessage: ChatMessage | null
  
  // 是否正在流式传输
  isStreaming: boolean
  
  // SSE 客户端引用
  sseClient: any | null
  
  // 错误信息
  error: Error | null
  
  // 🔥 Agent 状态列表
  agentStatuses: AgentStatus[]
  
  // 🔥 思考记录列表
  thoughts: ThoughtRecord[]
  
  // 🔥 流式内容记录列表
  streamRecords: StreamRecord[]
  
  // 🔥 流式内容累积
  streamContent: string
  
  // Actions
  setCurrentMessage: (message: ChatMessage | null) => void
  setIsStreaming: (streaming: boolean) => void
  setSSEClient: (client: any) => void
  setError: (error: Error | null) => void
  
  // 🔥 新增 Actions
  setAgentStatuses: (statuses: AgentStatus[]) => void
  addAgentStatus: (status: AgentStatus) => void
  setThoughts: (thoughts: ThoughtRecord[]) => void
  addThought: (thought: ThoughtRecord) => void
  setStreamRecords: (records: StreamRecord[]) => void
  addStreamRecord: (record: StreamRecord) => void
  setStreamContent: (content: string) => void
  
  // 更新当前消息
  updateCurrentMessage: (updater: (msg: ChatMessage | null) => ChatMessage | null) => void
  
  // 重置状态
  reset: () => void
}

export const useSSEStore = create<SSEState>((set) => ({
  currentMessage: null,
  isStreaming: false,
  sseClient: null,
  error: null,
  agentStatuses: [],
  thoughts: [],
  streamRecords: [],
  streamContent: '',
  
  setCurrentMessage: (message) => set({ currentMessage: message }),
  
  setIsStreaming: (streaming) => set({ isStreaming: streaming }),
  
  setSSEClient: (client) => set({ sseClient: client }),
  
  setError: (error) => set({ error: error }),
  
  setAgentStatuses: (statuses) => set({ agentStatuses: statuses }),
  
  addAgentStatus: (status) => set((state) => ({
    agentStatuses: [...state.agentStatuses, status]
  })),
  
  setThoughts: (thoughts) => set({ thoughts: thoughts }),
  
  addThought: (thought) => set((state) => ({
    thoughts: [...state.thoughts, thought]
  })),
  
  setStreamRecords: (records) => set({ streamRecords: records }),
  
  addStreamRecord: (record) => set((state) => {
    const updated = [...state.streamRecords, record]
    const accumulatedContent = updated.map(r => r.content).join('')
    return {
      streamRecords: updated,
      streamContent: accumulatedContent
    }
  }),
  
  setStreamContent: (content) => set({ streamContent: content }),
  
  updateCurrentMessage: (updater) => set((state) => ({
    currentMessage: updater(state.currentMessage)
  })),
  
  reset: () => set({
    currentMessage: null,
    isStreaming: false,
    sseClient: null,
    error: null,
    agentStatuses: [],
    thoughts: [],
    streamRecords: [],
    streamContent: ''
  })
}))

