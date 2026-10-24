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
 *
 * 会话 id 的**产地也在后端**（`event_log.new_session_id`）：这里曾自己
 * `session-${Date.now()}` 造号，于是同一毫秒开两个窗口会撞进同一个会话文件，
 * 而刚造出来的号在磁盘上还不存在，就去看它的投影必然 404。
 * 前端只在 `null`（还没有会话）与"后端告诉我的那个号"之间切换。
 */

import { create } from 'zustand'
import { devtools } from 'zustand/middleware'

interface ChatState {
  /** 当前会话 id（服务端会话文件的键）；null = 还没有会话（新对话，第一条消息之后才有号） */
  currentSessionId: string | null
  /** 输入框内容 */
  currentInput: string
  /**
   * 本轮请求使用的模型：**平台清单里的别名**，null = 还没选。
   *
   * 这里原本写死 `'deepseek' | 'gpt-4o'`——那是第三个产地（后端 6 个别名、网关真正配了 key
   * 的那几个、前端这两项，三者没有任何同步机制）。3b 换边之后，"哪个模型能用"的事实源在网关，
   * 清单由 `ChatPanel` 向后端取（`api/model-catalog.api.ts`），这里只存"作者选了哪一个"。
   */
  selectedModel: string | null
  /**
   * 「同时保留本章待审改动」这枚勾选框此刻勾着没有（§E5 第二半）。
   *
   * **默认 false，且刻意不记住**：后端那边 `bool(body.get("approve_land_pending"))`
   * 缺省就是 false，授权是作者的一次显式动作、落在他那一条消息上。这里若持久化或
   * 跨轮保留勾选，等于把他的每一句话都当成一次整批放行 —— "没看 diff 就点头"就成了常态。
   * 它也不进任何"会话状态"：值在 `ChatPanel` 按下发送那一刻就被花掉并写回 false
   * （一次一投，见 `lib/approveLandPending` 的 `spendApproveLandPending`）。
   */
  approveLandPending: boolean

  /** 开一条新会话：只是"没有会话"，号由后端发（见 `event_log.new_session_id`） */
  startNewSession: () => void
  /** 后端在第一帧里带回来的号 —— 前端采纳它，不自己造 */
  adoptSession: (sessionId: string) => void
  setCurrentSession: (sessionId: string) => void
  setCurrentInput: (input: string) => void
  setSelectedModel: (alias: string) => void
  /** 只由勾选框自己写；发送时由 `ChatPanel` 无条件写回 false（一次一投） */
  setApproveLandPending: (checked: boolean) => void
}

export const useChatStore = create<ChatState>()(
  devtools(
    (set) => ({
      currentSessionId: null,
      currentInput: '',
      selectedModel: null,
      approveLandPending: false,

      startNewSession: () => set({ currentSessionId: null }),
      adoptSession: (sessionId) => set({ currentSessionId: sessionId }),

      setCurrentSession: (sessionId) => set({ currentSessionId: sessionId }),
      setCurrentInput: (input) => set({ currentInput: input }),
      setSelectedModel: (alias) => set({ selectedModel: alias }),
      setApproveLandPending: (checked) => set({ approveLandPending: checked }),
    }),
    { name: 'ChatStore' }
  )
)
