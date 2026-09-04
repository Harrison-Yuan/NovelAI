import { create } from 'zustand'
import { devtools } from 'zustand/middleware'
import type { Editor } from '@tiptap/react'

interface EditorState {
  // 编辑器实例
  editor: Editor | null

  // 选中的文本
  selectedText: string

  // 光标位置
  cursorPosition: {
    line?: number
    column?: number
    offset?: number
  } | null

  // Actions
  setEditor: (editor: Editor | null) => void
  setSelectedText: (text: string) => void
  setCursorPosition: (position: EditorState['cursorPosition']) => void
}

export const useEditorStore = create<EditorState>()(
  devtools(
    (set) => ({
      editor: null,
      selectedText: '',
      cursorPosition: null,

      setEditor: (editor) => set({ editor }),

      setSelectedText: (text) => set({ selectedText: text }),

      setCursorPosition: (position) => set({ cursorPosition: position }),
    }),
    {
      name: 'EditorStore',
    }
  )
)
