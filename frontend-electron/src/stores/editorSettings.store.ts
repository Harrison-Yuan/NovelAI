import { create } from 'zustand'
import { persist } from 'zustand/middleware'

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
  paddingX: number  // 左右页边距（px）
  paddingY: number  // 上下页边距（px）
  paragraphSpacing: number  // 段间距（px，0 = 紧凑无间距）

  setFontFamily: (fontFamily: string) => void
  setFontSize: (fontSize: number) => void
  setLineHeight: (lineHeight: number) => void
  setLineWidth: (lineWidth: number) => void
  setPaddingX: (paddingX: number) => void
  setPaddingY: (paddingY: number) => void
  setParagraphSpacing: (paragraphSpacing: number) => void
}

// 旧版百分比语义的换算基准（px）：v0 持久化的 80% ≈ 现在的 800px
const LEGACY_EDITOR_WIDTH = 1000
export const LINE_WIDTH_RANGE = { min: 480, max: 1200, step: 20, def: 800 } as const

export const useEditorSettingsStore = create<EditorSettingsState>()(
  persist(
    (set) => ({
      // 默认值
      fontFamily: 'system-ui',
      fontSize: 15,
      lineHeight: 1.8,
      lineWidth: LINE_WIDTH_RANGE.def,
      paddingX: 32,
      paddingY: 48,
      paragraphSpacing: 0,

      // Actions
      setFontFamily: (fontFamily) => set({ fontFamily }),
      setFontSize: (fontSize) => set({ fontSize }),
      setLineHeight: (lineHeight) => set({ lineHeight }),
      setLineWidth: (lineWidth) => set({ lineWidth }),
      setPaddingX: (paddingX) => set({ paddingX }),
      setPaddingY: (paddingY) => set({ paddingY }),
      setParagraphSpacing: (paragraphSpacing) => set({ paragraphSpacing }),
    }),
    {
      name: 'editor-settings-storage',
      version: 1,
      // 🔥 v0 存的是 maxWidth（占编辑区宽度的百分比），它正是"拖动分割条→正文整段重排"的根因。
      // 这里把它换算成绝对行宽，避免升级后读者的行宽突然变化；换算基准见 LEGACY_EDITOR_WIDTH。
      migrate: (persisted, version) => {
        const state = (persisted ?? {}) as Record<string, unknown>
        if (version < 1 && typeof state.maxWidth === 'number') {
          const { maxWidth, ...rest } = state
          const px = Math.round(((maxWidth as number) / 100) * LEGACY_EDITOR_WIDTH)
          return {
            ...rest,
            lineWidth: Math.min(LINE_WIDTH_RANGE.max, Math.max(LINE_WIDTH_RANGE.min, px)),
          }
        }
        return state
      },
    }
  )
)
