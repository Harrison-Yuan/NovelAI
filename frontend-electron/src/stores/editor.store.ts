import { create } from 'zustand'
import { devtools } from 'zustand/middleware'
import type { Editor } from '@tiptap/react'
import type { EditOperation } from './chat.store'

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
  
  // 编辑操作应用
  applyEditOperation: (operation: EditOperation) => boolean
  insertText: (text: string, position?: number) => void
  replaceText: (oldText: string, newText: string) => void
  deleteText: (text: string) => void
}

export const useEditorStore = create<EditorState>()(
  devtools(
    (set, get) => ({
      editor: null,
      selectedText: '',
      cursorPosition: null,
      
      setEditor: (editor) => set({ editor }),
      
      setSelectedText: (text) => set({ selectedText: text }),
      
      setCursorPosition: (position) => set({ cursorPosition: position }),
      
      applyEditOperation: (operation) => {
        const { editor } = get()
        if (!editor) {
          console.error('编辑器未初始化')
          return false
        }
        
        try {
          switch (operation.type) {
            case 'insert':
              if (operation.new_text) {
                const position = operation.position?.offset
                get().insertText(operation.new_text, position)
              }
              break
              
            case 'replace':
            case 'edit':
              if (operation.old_text && operation.new_text) {
                get().replaceText(operation.old_text, operation.new_text)
              }
              break
              
            case 'delete':
              if (operation.old_text) {
                get().deleteText(operation.old_text)
              }
              break
          }
          
          return true
        } catch (error) {
          console.error('应用编辑操作失败:', error)
          return false
        }
      },
      
      insertText: (text, position) => {
        const { editor } = get()
        if (!editor) return
        
        if (position !== undefined) {
          // 在指定位置插入
          editor.chain().focus().insertContentAt(position, text).run()
        } else {
          // 在当前光标位置插入
          editor.chain().focus().insertContent(text).run()
        }
      },
      
      replaceText: (oldText, newText) => {
        const { editor } = get()
        if (!editor) return
        
        const doc = editor.state.doc
        const text = doc.textContent
        
        // 查找要替换的文本位置
        const index = text.indexOf(oldText)
        if (index === -1) {
          console.warn('未找到要替换的文本')
          return
        }
        
        // 替换文本
        editor
          .chain()
          .focus()
          .deleteRange({ from: index + 1, to: index + oldText.length + 1 })
          .insertContentAt(index + 1, newText)
          .run()
      },
      
      deleteText: (text) => {
        const { editor } = get()
        if (!editor) return
        
        const doc = editor.state.doc
        const docText = doc.textContent
        
        // 查找要删除的文本位置
        const index = docText.indexOf(text)
        if (index === -1) {
          console.warn('未找到要删除的文本')
          return
        }
        
        // 删除文本
        editor
          .chain()
          .focus()
          .deleteRange({ from: index + 1, to: index + text.length + 1 })
          .run()
      },
    }),
    {
      name: 'EditorStore',
    }
  )
)

