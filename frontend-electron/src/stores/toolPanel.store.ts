/**
 * 工具入口的开关状态 —— 唯一真源。
 *
 * 版面上有三块互不相干的东西，状态却是同一件事的两个字段：
 *
 * | 字段 | 是什么 | 谁读它 | 持久化 |
 * |---|---|---|---|
 * | `docked` | 右侧侧栏（案头）开着谁 | `App` 的侧栏容器、标题栏那枚「案头」图标 | 是 |
 * | `workspaceOpen` | 工具工作台是否顶掉编辑区 | `App` 的主区、标题栏那枚「工具」图标 | 否 |
 * | `workspaceTool` | 工作台当前停在哪个 tab | `ToolWorkspace` | 是 |
 *
 * 为什么不合并成一个"当前工具"：案头与工作台可以**同时开着**（边看工作台边问 AI），
 * 合并之后它们会互相顶掉。为什么不持久化 `workspaceOpen`：工作台顶掉的是正文，
 * 重启后作者预期先看见稿子，而不是自己上回翻到一半的资料页。
 *
 * 打开/收起动作写在 store 里而不是各自组件里：关闭入口有三处（标题栏图标、面板头部的 X、
 * Esc），它们的判据必须是同一个，否则"两处都在决定谁收这一次点击"。
 */
import { create } from 'zustand'
import { persist } from 'zustand/middleware'

import { DEFAULT_WORKSPACE_TOOL, isWorkspaceTool } from '@/lib/toolPanel'

interface ToolPanelState {
  /** 右侧侧栏开着谁；null = 收起 */
  docked: string | null
  /** 工具工作台是否展开 */
  workspaceOpen: boolean
  /** 工作台当前 tab（收起再展开时回到这里） */
  workspaceTool: string
  /** 点图标：开着就收起来，否则换成它 */
  toggleDocked: (toolId: string) => void
  closeDocked: () => void
  toggleWorkspace: () => void
  /** 展开工作台，可同时指定落到哪个 tab */
  openWorkspace: (toolId?: string) => void
  closeWorkspace: () => void
  setWorkspaceTool: (toolId: string) => void
}

export const useToolPanelStore = create<ToolPanelState>()(
  persist(
    (set, get) => ({
      docked: null,
      workspaceOpen: false,
      workspaceTool: DEFAULT_WORKSPACE_TOOL,
      toggleDocked: (toolId) => set({ docked: get().docked === toolId ? null : toolId }),
      closeDocked: () => set({ docked: null }),
      toggleWorkspace: () => set({ workspaceOpen: !get().workspaceOpen }),
      openWorkspace: (toolId) =>
        set((state) => ({
          workspaceOpen: true,
          workspaceTool: isWorkspaceTool(toolId) ? (toolId as string) : state.workspaceTool,
        })),
      closeWorkspace: () => set({ workspaceOpen: false }),
      setWorkspaceTool: (toolId) => set({ workspaceTool: toolId }),
    }),
    {
      name: 'tool-panel-storage',
      // 只记"案头开着"与"工作台停在哪一页"：工作台是否展开是临时的版面动作，不落盘。
      partialize: (state) => ({ docked: state.docked, workspaceTool: state.workspaceTool }),
    }
  )
)
