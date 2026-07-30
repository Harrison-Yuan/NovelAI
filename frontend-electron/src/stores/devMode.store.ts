/**
 * 开发者模式状态管理
 *
 * 用于控制是否展示工具调用时间线等底层调试信息。
 * 不修改对话历史结构，纯前端渲染层开关。
 */

import { create } from 'zustand'

interface DevModeState {
  /** 是否启用开发者模式 */
  isEnabled: boolean
  /** 切换开发者模式 */
  toggle: () => void
  /** 启用 */
  enable: () => void
  /** 禁用 */
  disable: () => void
}

export const useDevModeStore = create<DevModeState>((set) => ({
  isEnabled: false,
  toggle: () => set(state => ({ isEnabled: !state.isEnabled })),
  enable: () => set({ isEnabled: true }),
  disable: () => set({ isEnabled: false }),
}))
