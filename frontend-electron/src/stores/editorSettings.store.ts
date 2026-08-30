import { create } from 'zustand'
import { persist } from 'zustand/middleware'

/**
 * 排版设置：刻意只留四项。
 * - 字体 / 字号 / 行距 直接落在 .ProseMirror 上（见 index.css，取值走 CSS 变量）
 * - 行宽是正文可读性的第一变量，必须能调
 * 曾有的「左右边距 / 上下边距 / 段间距」已移除：
 * - 左右边距与行宽职责重叠（行宽 + mx-auto 居中已经决定了留白），两个滑杆互相干扰；
 * - 上下边距只影响首尾空白，几乎没人调，且旧版还和一条全局 `.ProseMirror { px-4 py-6 }`
 *   叠加，导致滑杆显示的数值与实际渲染不符；
 * - 段间距默认就是 0，中文正文靠首行缩进 + 行距主导节奏，打开它反而更像英文排版。
 */
interface EditorSettingsState {
  fontFamily: string
  fontSize: number
  lineHeight: number
  /**
   * 🔥 正文行宽（px，绝对值）。刻意不用百分比：百分比的基准就是编辑区宽度，
   * 于是拖动任意分割条都会让整段正文重排（ProseMirror 无虚拟化，字数一多就卡）。
   * 绝对行宽下，编辑区比它宽时行宽恒定，只有窄于行宽才被迫收窄。
   */
  lineWidth: number

  setFontFamily: (fontFamily: string) => void
  setFontSize: (fontSize: number) => void
  setLineHeight: (lineHeight: number) => void
  setLineWidth: (lineWidth: number) => void
  /** 恢复默认排版（浮块上的「恢复默认」按钮） */
  resetSettings: () => void
}

// 旧版百分比语义的换算基准（px）：v0 持久化的 80% ≈ 现在的 800px
const LEGACY_EDITOR_WIDTH = 1000
export const LINE_WIDTH_RANGE = { min: 480, max: 1200, step: 20, def: 800 } as const

/** 排版默认值：唯一真源，初始状态与「恢复默认」都用它，避免两处魔法数字漂移 */
export const EDITOR_DEFAULTS = {
  fontFamily: 'system-ui',
  fontSize: 15,
  lineHeight: 1.8,
  lineWidth: LINE_WIDTH_RANGE.def,
} as const

export const useEditorSettingsStore = create<EditorSettingsState>()(
  persist(
    (set) => ({
      ...EDITOR_DEFAULTS,
      setFontFamily: (fontFamily) => set({ fontFamily }),
      setFontSize: (fontSize) => set({ fontSize }),
      setLineHeight: (lineHeight) => set({ lineHeight }),
      setLineWidth: (lineWidth) => set({ lineWidth }),
      resetSettings: () => set({ ...EDITOR_DEFAULTS }),
    }),
    {
      name: 'editor-settings-storage',
      version: 2,
      // 🔥 v0 存的是 maxWidth（占编辑区宽度的百分比），它正是"拖动分割条→正文整段重排"的根因。
      // 这里把它换算成绝对行宽，避免升级后读者的行宽突然变化；换算基准见 LEGACY_EDITOR_WIDTH。
      // v2 起弃用 paddingX / paddingY / paragraphSpacing，必须显式剔除：
      // zustand 的 persist 默认浅合并会把残留键原样塞回 state，读起来像"设置还在生效"。
      migrate: (persisted, version) => {
        const {
          maxWidth,
          paddingX,
          paddingY,
          paragraphSpacing,
          ...state
        } = (persisted ?? {}) as Record<string, unknown>
        if (version < 1 && typeof maxWidth === 'number') {
          const px = Math.round((maxWidth / 100) * LEGACY_EDITOR_WIDTH)
          return {
            ...state,
            lineWidth: Math.min(LINE_WIDTH_RANGE.max, Math.max(LINE_WIDTH_RANGE.min, px)),
          }
        }
        return state
      },
    }
  )
)
