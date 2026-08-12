import { create } from 'zustand'
import { persist } from 'zustand/middleware'

interface EditorSettingsState {
  fontFamily: string
  fontSize: number
  lineHeight: number
  maxWidth: number
  paddingX: number  // 左右页边距（px）
  paddingY: number  // 上下页边距（px）
  paragraphSpacing: number  // 段间距（px，0 = 紧凑无间距）

  setFontFamily: (fontFamily: string) => void
  setFontSize: (fontSize: number) => void
  setLineHeight: (lineHeight: number) => void
  setMaxWidth: (maxWidth: number) => void
  setPaddingX: (paddingX: number) => void
  setPaddingY: (paddingY: number) => void
  setParagraphSpacing: (paragraphSpacing: number) => void
}

export const useEditorSettingsStore = create<EditorSettingsState>()(
  persist(
    (set) => ({
      // 默认值
      fontFamily: 'system-ui',
      fontSize: 15,
      lineHeight: 1.8,
      maxWidth: 80,
      paddingX: 32,
      paddingY: 48,
      paragraphSpacing: 0,

      // Actions
      setFontFamily: (fontFamily) => set({ fontFamily }),
      setFontSize: (fontSize) => set({ fontSize }),
      setLineHeight: (lineHeight) => set({ lineHeight }),
      setMaxWidth: (maxWidth) => set({ maxWidth }),
      setPaddingX: (paddingX) => set({ paddingX }),
      setPaddingY: (paddingY) => set({ paddingY }),
      setParagraphSpacing: (paragraphSpacing) => set({ paragraphSpacing }),
    }),
    {
      name: 'editor-settings-storage',
    }
  )
)
