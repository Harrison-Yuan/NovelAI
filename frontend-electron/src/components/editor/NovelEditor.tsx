import { useEditor, EditorContent } from '@tiptap/react'
import StarterKit from '@tiptap/starter-kit'
import Placeholder from '@tiptap/extension-placeholder'
import CharacterCount from '@tiptap/extension-character-count'
import { useEffect } from 'react'
import { useNovelStore } from '@/stores/novel.store'
import { useEditorStore } from '@/stores/editor.store'
import { EditorToolbar } from './EditorToolbar'
import { cn } from '@/lib/utils'

interface NovelEditorProps {
  className?: string
  onContentChange?: (content: string) => void
}

export function NovelEditor({ className, onContentChange }: NovelEditorProps) {
  const { currentChapter, updateChapterContent, setIsEditing } = useNovelStore()
  const { setEditor, setSelectedText, setCursorPosition } = useEditorStore()

  const editor = useEditor({
    extensions: [
      StarterKit.configure({
        heading: {
          levels: [1, 2, 3],
        },
      }),
      Placeholder.configure({
        placeholder: '开始书写你的故事...',
      }),
      CharacterCount.configure({
        limit: 1000000, // 100万字符限制
      }),
    ],
    content: currentChapter?.content || '',
    editorProps: {
      attributes: {
        class: cn(
          'prose prose-lg dark:prose-invert max-w-none',
          'focus:outline-none',
          className
        ),
      },
    },
    onUpdate: ({ editor }) => {
      const content = editor.getHTML()
      if (currentChapter) {
        updateChapterContent(currentChapter.id, content)
      }
      onContentChange?.(content)
      setIsEditing(true)
    },
    onSelectionUpdate: ({ editor }) => {
      // 更新选中的文本
      const { from, to } = editor.state.selection
      const selectedText = editor.state.doc.textBetween(from, to, ' ')
      setSelectedText(selectedText)
      
      // 更新光标位置
      setCursorPosition({
        offset: from,
      })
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

  if (!editor) {
    return null
  }

  return (
    <div className="flex flex-col h-full">
      <EditorToolbar editor={editor} />
      <div className="flex-1 overflow-auto">
        <EditorContent editor={editor} className="h-full" />
      </div>
      <div className="flex items-center justify-between px-6 py-2 border-t text-xs text-muted-foreground">
        <div>
          字数: {editor.storage.characterCount.characters().toLocaleString()} / 词数:{' '}
          {editor.storage.characterCount.words().toLocaleString()}
        </div>
        {currentChapter && (
          <div>章节: {currentChapter.title}</div>
        )}
      </div>
    </div>
  )
}

