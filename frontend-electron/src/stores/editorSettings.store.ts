import { create } from 'zustand'
import { persist } from 'zustand/middleware'

interface EditorSettingsState {
  fontFamily: string
  fontSize: number
  lineHeight: number
  maxWidth: number
  autoIndent: boolean
  
  setFontFamily: (fontFamily: string) => void
  setFontSize: (fontSize: number) => void
  setLineHeight: (lineHeight: number) => void
  setMaxWidth: (maxWidth: number) => void
  setAutoIndent: (autoIndent: boolean) => void
}

export const useEditorSettingsStore = create<EditorSettingsState>()(
  persist(
    (set) => ({
      // 默认值
      fontFamily: 'system-ui',
      fontSize: 15,
      lineHeight: 1.8,
      maxWidth: 80,
      autoIndent: true,
      
      // Actions
      setFontFamily: (fontFamily) => set({ fontFamily }),
      setFontSize: (fontSize) => set({ fontSize }),
      setLineHeight: (lineHeight) => set({ lineHeight }),
      setMaxWidth: (maxWidth) => set({ maxWidth }),
      setAutoIndent: (autoIndent) => set({ autoIndent }),
    }),
    {
      name: 'editor-settings-storage',
    }
  )
)
