import { create } from 'zustand'
import { devtools, persist, createJSONStorage } from 'zustand/middleware'

// 编辑操作类型
export interface EditOperation {
  type: 'insert' | 'replace' | 'delete' | 'edit'
  position?: {
    line?: number
    column?: number
    offset?: number
  }
  old_text?: string | null
  new_text?: string
  reasoning?: string
  confidence?: number
}

// 消息类型
export interface ChatMessage {
  id: string
  role: 'user' | 'assistant' | 'system'
  content: string
  timestamp: Date
  streaming?: boolean
  error?: boolean
  editOperations?: EditOperation[]  // AI 建议的编辑操作
  metadata?: {
    tokens?: number
    model?: string
    toolCalls?: Array<{
      tool: string
      parameters?: any
      status: 'running' | 'completed' | 'failed'
      result?: any
    }>
    thinking?: string       // AI 的思考过程
    thinkingNode?: string   // 当前思考的节点名称
    status?: string         // 当前状态 (analyzing, planning, executing, etc.)
    statusMessage?: string  // 状态消息
    [key: string]: any
  }
}

// 作品会话类型（按作品隔离）
export interface WorkChatSession {
  workId: string
  messages: ChatMessage[]
  lastUpdated: Date
}

// 会话类型（已废弃，保留兼容性）
export interface ChatSession {
  id: string
  title: string
  messages: ChatMessage[]
  createdAt: Date
  updatedAt: Date
  metadata?: {
    workId?: number
    chapterId?: number
    [key: string]: any
  }
}

// WebSocket 连接状态
export type ConnectionStatus = 'connected' | 'disconnected' | 'connecting' | 'error'

// 本地存储的最大消息数
const MAX_MESSAGES_PER_WORK = 1000

interface ChatState {
  // 按作品存储的会话（新架构）
  workSessions: Record<string, WorkChatSession>
  currentWorkId: string | null
  
  // 旧的会话列表（保留兼容性，已废弃）
  sessions: ChatSession[]
  currentSessionId: string | null
  
  // 连接状态
  wsStatus: ConnectionStatus
  sseStatus: ConnectionStatus
  
  // 当前正在输入的消息
  currentInput: string
  
  // 正在流式响应的消息ID
  streamingMessageId: string | null
  
  // 加载状态
  isLoading: boolean
  
  // 侧边栏展开状态
  chatPanelOpen: boolean
  
  // 模型选择
  selectedModel: 'deepseek' | 'gpt-4o'

  // Actions
  setCurrentInput: (input: string) => void
  setChatPanelOpen: (open: boolean) => void
  toggleChatPanel: () => void
  setSelectedModel: (model: 'deepseek' | 'gpt-4o') => void
  
  // 作品会话操作（新架构）
  switchWork: (workId: string) => void
  addWorkMessage: (message: Omit<ChatMessage, 'id' | 'timestamp'>) => string
  updateWorkMessage: (messageId: string, content: string) => void
  appendToWorkMessage: (messageId: string, chunk: string) => void
  updateWorkMessageMetadata: (messageId: string, metadata: any) => void
  clearWorkHistory: (workId?: string) => void
  getWorkMessages: () => ChatMessage[]
  
  // Session actions（旧架构，保留兼容性）
  createSession: (metadata?: ChatSession['metadata']) => string
  deleteSession: (sessionId: string) => void
  setCurrentSession: (sessionId: string) => void
  updateSessionTitle: (sessionId: string, title: string) => void
  
  // Message actions（旧架构）
  addMessage: (sessionId: string, message: Omit<ChatMessage, 'id' | 'timestamp'>) => string
  updateMessage: (sessionId: string, messageId: string, content: string) => void
  deleteMessage: (sessionId: string, messageId: string) => void
  setMessageStreaming: (sessionId: string, messageId: string, streaming: boolean) => void
  appendToMessage: (sessionId: string, messageId: string, chunk: string) => void
  addEditOperation: (sessionId: string, messageId: string, operation: EditOperation) => void
  updateMessageMetadata: (sessionId: string, messageId: string, metadata: any) => void
  
  // Connection status
  setWSStatus: (status: ConnectionStatus) => void
  setSSEStatus: (status: ConnectionStatus) => void
  
  // Loading
  setIsLoading: (loading: boolean) => void
  setStreamingMessageId: (messageId: string | null) => void
  
  // Helpers
  getCurrentSession: () => ChatSession | null
  clearCurrentSession: () => void
}

export const useChatStore = create<ChatState>()(
  devtools(
    persist(
      (set, get) => ({
        // 初始状态
        workSessions: {},
        currentWorkId: null,
        sessions: [],
        currentSessionId: null,
        wsStatus: 'disconnected',
        sseStatus: 'disconnected',
        currentInput: '',
        streamingMessageId: null,
        isLoading: false,
        chatPanelOpen: true,
        selectedModel: 'deepseek',

        // Input actions
        setCurrentInput: (input) => set({ currentInput: input }),
        
        setChatPanelOpen: (open) => set({ chatPanelOpen: open }),
        
        toggleChatPanel: () => set((state) => ({ chatPanelOpen: !state.chatPanelOpen })),
        
        setSelectedModel: (model) => set({ selectedModel: model }),

        // 作品会话操作（新架构）
        switchWork: (workId) => {
          set({ currentWorkId: workId })
          
          // 如果该作品还没有会话，创建一个
          const state = get()
          if (!state.workSessions[workId]) {
            set((state) => ({
              workSessions: {
                ...state.workSessions,
                [workId]: {
                  workId,
                  messages: [],
                  lastUpdated: new Date()
                }
              }
            }))
          }
        },

        addWorkMessage: (message) => {
          const workId = get().currentWorkId
          if (!workId) {
            console.warn('No current work selected')
            return ''
          }

          const messageId = `msg-${Date.now()}-${Math.random().toString(36).substr(2, 9)}`
          const newMessage: ChatMessage = {
            ...message,
            id: messageId,
            timestamp: new Date(),
          }

          set((state) => {
            const session = state.workSessions[workId] || {
              workId,
              messages: [],
              lastUpdated: new Date()
            }

            const updatedMessages = [...session.messages, newMessage]
            
            // 自动清理：只保留最近 MAX_MESSAGES_PER_WORK 条
            const trimmedMessages = updatedMessages.length > MAX_MESSAGES_PER_WORK
              ? updatedMessages.slice(-MAX_MESSAGES_PER_WORK)
              : updatedMessages

            return {
              workSessions: {
                ...state.workSessions,
                [workId]: {
                  ...session,
                  messages: trimmedMessages,
                  lastUpdated: new Date()
                }
              }
            }
          })

          return messageId
        },

        updateWorkMessage: (messageId, content) => {
          const workId = get().currentWorkId
          if (!workId) return

          set((state) => ({
            workSessions: {
              ...state.workSessions,
              [workId]: {
                ...state.workSessions[workId],
                messages: state.workSessions[workId].messages.map((msg) =>
                  msg.id === messageId ? { ...msg, content } : msg
                ),
                lastUpdated: new Date()
              }
            }
          }))
        },

        appendToWorkMessage: (messageId, chunk) => {
          const workId = get().currentWorkId
          if (!workId) return

          set((state) => ({
            workSessions: {
              ...state.workSessions,
              [workId]: {
                ...state.workSessions[workId],
                messages: state.workSessions[workId].messages.map((msg) =>
                  msg.id === messageId ? { ...msg, content: msg.content + chunk } : msg
                ),
                lastUpdated: new Date()
              }
            }
          }))
        },

        updateWorkMessageMetadata: (messageId, metadata) => {
          const workId = get().currentWorkId
          if (!workId) return

          set((state) => ({
            workSessions: {
              ...state.workSessions,
              [workId]: {
                ...state.workSessions[workId],
                messages: state.workSessions[workId].messages.map((msg) =>
                  msg.id === messageId
                    ? { ...msg, metadata: { ...msg.metadata, ...metadata } }
                    : msg
                ),
                lastUpdated: new Date()
              }
            }
          }))
        },

        clearWorkHistory: (workId) => {
          const targetWorkId = workId || get().currentWorkId
          if (!targetWorkId) return

          set((state) => ({
            workSessions: {
              ...state.workSessions,
              [targetWorkId]: {
                workId: targetWorkId,
                messages: [],
                lastUpdated: new Date()
              }
            }
          }))
        },

        getWorkMessages: () => {
          const workId = get().currentWorkId
          if (!workId) return []
          
          return get().workSessions[workId]?.messages || []
        },

      // Session actions
      createSession: (metadata) => {
        const sessionId = `session-${Date.now()}`
        const newSession: ChatSession = {
          id: sessionId,
          title: '新对话',
          messages: [],
          createdAt: new Date(),
          updatedAt: new Date(),
          metadata,
        }
        
        set((state) => ({
          sessions: [...state.sessions, newSession],
          currentSessionId: sessionId,
        }))
        
        return sessionId
      },

      deleteSession: (sessionId) =>
        set((state) => ({
          sessions: state.sessions.filter((s) => s.id !== sessionId),
          currentSessionId:
            state.currentSessionId === sessionId ? null : state.currentSessionId,
        })),

      setCurrentSession: (sessionId) => set({ currentSessionId: sessionId }),

      updateSessionTitle: (sessionId, title) =>
        set((state) => ({
          sessions: state.sessions.map((s) =>
            s.id === sessionId ? { ...s, title, updatedAt: new Date() } : s
          ),
        })),

      // Message actions
      addMessage: (sessionId, message) => {
        const messageId = `msg-${Date.now()}-${Math.random().toString(36).substr(2, 9)}`
        const newMessage: ChatMessage = {
          ...message,
          id: messageId,
          timestamp: new Date(),
        }

        set((state) => ({
          sessions: state.sessions.map((s) =>
            s.id === sessionId
              ? {
                  ...s,
                  messages: [...s.messages, newMessage],
                  updatedAt: new Date(),
                }
              : s
          ),
        }))

        return messageId
      },

      updateMessage: (sessionId, messageId, content) =>
        set((state) => ({
          sessions: state.sessions.map((s) =>
            s.id === sessionId
              ? {
                  ...s,
                  messages: s.messages.map((m) =>
                    m.id === messageId ? { ...m, content } : m
                  ),
                  updatedAt: new Date(),
                }
              : s
          ),
        })),

      deleteMessage: (sessionId, messageId) =>
        set((state) => ({
          sessions: state.sessions.map((s) =>
            s.id === sessionId
              ? {
                  ...s,
                  messages: s.messages.filter((m) => m.id !== messageId),
                  updatedAt: new Date(),
                }
              : s
          ),
        })),

      setMessageStreaming: (sessionId, messageId, streaming) =>
        set((state) => ({
          sessions: state.sessions.map((s) =>
            s.id === sessionId
              ? {
                  ...s,
                  messages: s.messages.map((m) =>
                    m.id === messageId ? { ...m, streaming } : m
                  ),
                }
              : s
          ),
        })),

      appendToMessage: (sessionId, messageId, chunk) =>
        set((state) => ({
          sessions: state.sessions.map((s) =>
            s.id === sessionId
              ? {
                  ...s,
                  messages: s.messages.map((m) =>
                    m.id === messageId ? { ...m, content: m.content + chunk } : m
                  ),
                  updatedAt: new Date(),
                }
              : s
          ),
        })),

      addEditOperation: (sessionId, messageId, operation) =>
        set((state) => ({
          sessions: state.sessions.map((s) =>
            s.id === sessionId
              ? {
                  ...s,
                  messages: s.messages.map((m) =>
                    m.id === messageId
                      ? {
                          ...m,
                          editOperations: [...(m.editOperations || []), operation],
                        }
                      : m
                  ),
                  updatedAt: new Date(),
                }
              : s
          ),
        })),

      updateMessageMetadata: (sessionId, messageId, metadata) =>
        set((state) => ({
          sessions: state.sessions.map((s) =>
            s.id === sessionId
              ? {
                  ...s,
                  messages: s.messages.map((m) =>
                    m.id === messageId
                      ? {
                          ...m,
                          metadata: { ...m.metadata, ...metadata },
                        }
                      : m
                  ),
                  updatedAt: new Date(),
                }
              : s
          ),
        })),

      // Connection status
      setWSStatus: (status) => set({ wsStatus: status }),
      setSSEStatus: (status) => set({ sseStatus: status }),

      // Loading
      setIsLoading: (loading) => set({ isLoading: loading }),
      setStreamingMessageId: (messageId) => set({ streamingMessageId: messageId }),

      // Helpers
      getCurrentSession: () => {
        const state = get()
        return (
          state.sessions.find((s) => s.id === state.currentSessionId) || null
        )
      },

      clearCurrentSession: () => {
        const state = get()
        if (state.currentSessionId) {
          set((state) => ({
            sessions: state.sessions.map((s) =>
              s.id === state.currentSessionId ? { ...s, messages: [] } : s
            ),
          }))
        }
      },
    }),
      {
        name: 'novel-chat-sessions',
        storage: createJSONStorage(() => localStorage),
        // 只持久化作品会话，不持久化连接状态等临时数据
        partialize: (state) => ({
          workSessions: state.workSessions,
          currentWorkId: state.currentWorkId,
        }),
      }
    ),
    {
      name: 'ChatStore',
    }
  )
)

