/**
 * 右侧工具的开关状态 —— 唯一真源。
 *
 * 为什么从 `App` 的一个 `useState` 搬到 store（三条都是上一条形式缺陷的直接后果）：
 *
 * 1. **关闭按钮在面板头部，而开关在 App 里。** 中间隔着 App → 面板 → PanelShell 三层，
 *    按老写法要给 5 个面板各穿一个 `onClose`，而"哪个面板忘了传"不会有任何报错 ——
 *    它只是没有 X。搬进 store 之后，**画壳的那一处自己就能关**，不必穿参。
 * 2. **切换即卸载会重置面板。** 状态放在 store 里，"开着谁"是数据，不是某个组件活着的副产品。
 * 3. **宽度早就持久化了，而"开着哪个"没有。** 同一个作者调好的版面，重启后宽度还在、
 *    面板却全关了，这自相矛盾。这里用 `persist` 补上，且**只记驻留面板**
 *    （判据在 `lib/rightPanel.ts::persistedActive`）。
 *
 * 不持久化 `panelForm === 'docked'` 之外的值，理由见 `persistedActive` 的注释。
 */
import { create } from 'zustand'
import { persist } from 'zustand/middleware'

import { nextActive, persistedActive } from '@/lib/rightPanel'

interface RightPanelState {
  /** 当前开着的右侧工具 id；null = 一个都没开 */
  active: string | null
  /** 直接打开某个工具（不看当前开着谁） */
  open: (toolId: string) => void
  /** 点图标：开着就收起来，否则换成它 */
  toggle: (toolId: string) => void
  close: () => void
}

export const useRightPanelStore = create<RightPanelState>()(
  persist(
    (set, get) => ({
      active: null,
      open: (toolId) => set({ active: toolId }),
      toggle: (toolId) => set({ active: nextActive(get().active, toolId) }),
      close: () => set({ active: null }),
    }),
    {
      name: 'right-panel-storage',
      // 只存 `active`，且过一遍 persistedActive：浮层/弹窗类的值不会写进去。
      // 存成一个对象而不是裸字符串，是为了以后加"上次滚动到哪"之类仍有位置放，
      // 且 zustand 的 `partialize` 本来就要求给一个对象。
      partialize: (state) => ({ active: persistedActive(state.active) }),
    }
  )
)
