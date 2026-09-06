/**
 * Chat UI 的本地状态：只有"当前在看哪条会话"与输入框那点临时态。
 *
 * 这里曾有 450 行：一份按作品隔离的 `workSessions`（消息正文 + 元数据 + 持久化）、
 * 一份旧架构的 `sessions` + 六种消息增删改、四个连接状态、`isLoading`、侧栏开关。
 * 它们的读者是零个 —— 而"消息"这个概念在投影重构之后已经没有本地归属了：
 * 每一轮干了什么、说了什么，权威在事件流，形状在后端投影，前端只读不存
 * （见 hooks/useChatStream 与 lib/transcriptStore）。
 * 留着那份 store 就等于留着一个"消息可以存在前端"的假选项。
 *
 * 因此这里不接 persist：唯一需要跨刷新活下来的 `currentSessionId` 也没被持久化过
 * （旧 partialize 只存 workSessions），会话清单由服务端 `/api/project/chat/sessions` 给。
 */

import { create } from 'zustand'
import { devtools } from 'zustand/middleware'

export type ModelChoice = 'deepseek' | 'gpt-4o'

interface ChatState {
  /** 当前会话 id（服务端会话文件的键） */
  currentSessionId: string | null
  /** 输入框内容 */
  currentInput: string
  /** 本轮请求使用的模型 */
  selectedModel: ModelChoice

  /** 开一条新会话：只发号并切过去，会话文件由后端在第一次收到消息时建 */
  createSession: () => string
  setCurrentSession: (sessionId: string) => void
  setCurrentInput: (input: string) => void
  setSelectedModel: (model: ModelChoice) => void
}

export const useChatStore = create<ChatState>()(
  devtools(
    (set) => ({
      currentSessionId: null,
      currentInput: '',
      selectedModel: 'deepseek',

      createSession: () => {
        const sessionId = `session-${Date.now()}`
        set({ currentSessionId: sessionId })
        return sessionId
      },

      setCurrentSession: (sessionId) => set({ currentSessionId: sessionId }),
      setCurrentInput: (input) => set({ currentInput: input }),
      setSelectedModel: (model) => set({ selectedModel: model }),
    }),
    { name: 'ChatStore' }
  )
)
