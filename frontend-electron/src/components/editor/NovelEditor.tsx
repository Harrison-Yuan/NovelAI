import { useEditor, EditorContent } from '@tiptap/react'
import StarterKit from '@tiptap/starter-kit'
import Placeholder from '@tiptap/extension-placeholder'
import CharacterCount from '@tiptap/extension-character-count'
import { useEffect } from 'react'
import { useNovelStore } from '@/stores/novel.store'
import { useEditorStore } from '@/stores/editor.store'
import { useEditorSettingsStore } from '@/stores/editorSettings.store'

export function NovelEditor() {
  const { currentChapter, updateChapterContent, setIsEditing } = useNovelStore()
  const { setEditor, setSelectedText, setCursorPosition } = useEditorStore()
  const { fontFamily, fontSize, lineHeight, maxWidth } = useEditorSettingsStore()

  const editor = useEditor({
    extensions: [
      StarterKit.configure({
        heading: false, // 禁用标题
        blockquote: false, // 禁用引用
        codeBlock: false, // 禁用代码块
        horizontalRule: false, // 禁用分割线
      }),
      Placeholder.configure({
        placeholder: '　　开始书写你的故事...',
      }),
      CharacterCount.configure({
        limit: 1000000,
      }),
    ],
    content: currentChapter?.content || '',
    editorProps: {
      attributes: {
        class: 'prose-custom focus:outline-none',
      },
    },
    onUpdate: ({ editor }) => {
      const content = editor.getHTML()
      if (currentChapter) {
        updateChapterContent(currentChapter.id, content)
      }
      setIsEditing(true)
    },
    onSelectionUpdate: ({ editor }) => {
      const { from, to } = editor.state.selection
      const selectedText = editor.state.doc.textBetween(from, to, ' ')
      setSelectedText(selectedText)
      setCursorPosition({ offset: from })
    },
  })

  // 设置编辑器实例到全局 Store
  useEffect(() => {
    if (editor) {
      setEditor(editor)
    }
    return () => {
      setEditor(null)
    }
  }, [editor, setEditor])

  // 当章节变化时更新编辑器内容
  useEffect(() => {
    if (editor && currentChapter) {
      const currentContent = editor.getHTML()
      if (currentContent !== currentChapter.content) {
        editor.commands.setContent(currentChapter.content)
      }
    }
  }, [currentChapter, editor])

  // 计算字数（不包括空格和换行）
  const wordCount = editor?.storage.characterCount.characters() || 0

  if (!editor || !currentChapter) {
    return null
  }

  return (
    <div className="flex flex-col h-full bg-[#f5f5f5]">
      {/* 编辑区域 */}
      <div className="flex-1 overflow-auto">
        <div 
          className="mx-auto px-16 py-12"
          style={{ maxWidth: `${maxWidth}%` }}
        >
          {/* 章节标题 */}
          <div className="text-2xl font-medium mb-8 text-gray-900">
            {currentChapter.title}
          </div>

          {/* 章节内容 - TipTap 编辑器 */}
          <div
            style={{
              fontFamily,
              fontSize: `${fontSize}px`,
              lineHeight: `${lineHeight}`,
            }}
          >
            <EditorContent 
              editor={editor} 
              className="novel-editor-content"
            />
          </div>
        </div>
      </div>

      {/* 底部状态栏 */}
      <div className="flex items-center justify-between px-6 py-2 border-t bg-white text-xs text-gray-500">
        <div className="flex items-center gap-4">
          <button className="text-blue-600 hover:text-blue-700">+ 新建章节</button>
          <span>字数: {wordCount.toLocaleString()}</span>
        </div>
        <div className="flex items-center gap-4">
          <span>点击时间: 11</span>
          <span>▲</span>
        </div>
      </div>
    </div>
  )
}

