/**
 * SSE 全局状态管理
 * 
 * 将 SSE 连接状态提升到全局，使其独立于组件生命周期
 * 这样切换页面时不会断开连接
 */

import { create } from 'zustand'
import type { ChatMessage } from '@/types/chat.types'
import type { AnySSEEvent } from '@/types/sse.types'

interface SSEState {
  // 当前消息
  currentMessage: ChatMessage | null
  
  // 是否正在流式传输
  isStreaming: boolean
  
  // SSE 客户端引用
  sseClient: any | null
  
  // 错误信息
  error: Error | null
  
  // Actions
  setCurrentMessage: (message: ChatMessage | null) => void
  setIsStreaming: (streaming: boolean) => void
  setSSEClient: (client: any) => void
  setError: (error: Error | null) => void
  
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
  
  setCurrentMessage: (message) => set({ currentMessage: message }),
  
  setIsStreaming: (streaming) => set({ isStreaming: streaming }),
  
  setSSEClient: (client) => set({ sseClient: client }),
  
  setError: (error) => set({ error: error }),
  
  updateCurrentMessage: (updater) => set((state) => ({
    currentMessage: updater(state.currentMessage)
  })),
  
  reset: () => set({
    currentMessage: null,
    isStreaming: false,
    sseClient: null,
    error: null
  })
}))

