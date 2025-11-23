import { useEditor, EditorContent } from '@tiptap/react'
import StarterKit from '@tiptap/starter-kit'
import Placeholder from '@tiptap/extension-placeholder'
import CharacterCount from '@tiptap/extension-character-count'
import { Markdown } from 'tiptap-markdown'
import { useEffect, useState, useRef, useCallback, useMemo } from 'react'
import { useNovelStore } from '@/stores/novel.store'
import { useEditorStore } from '@/stores/editor.store'
import { useEditorSettingsStore } from '@/stores/editorSettings.store'
import { countWords } from '@/utils/wordCount'
import { CharacterHighlight } from '@/extensions/CharacterHighlight'
import { CharacterTooltip } from '@/components/character/CharacterTooltip'
import '@/styles/characterHighlight.css'

export function NovelEditor() {
  const { currentChapter, updateChapterContent, setIsEditing, renameChapter } = useNovelStore()
  const { setEditor, setSelectedText, setCursorPosition } = useEditorStore()
  const { fontFamily, fontSize, lineHeight, maxWidth } = useEditorSettingsStore()
  const [editingTitle, setEditingTitle] = useState('')
  const debounceTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  const lastSavedTitleRef = useRef('')
  
  // Tooltip 状态
  const [tooltip, setTooltip] = useState<{
    characterId: string
    characterName: string
    position: { x: number; y: number }
  } | null>(null)

  const editor = useEditor({
    extensions: [
      StarterKit.configure({
        heading: false, // 禁用标题
        blockquote: false, // 禁用引用
        codeBlock: false, // 禁用代码块
        horizontalRule: false, // 禁用分割线
      }),
      Markdown.configure({
        html: true, // 启用 HTML 以支持角色高亮
        transformPastedText: true, // 粘贴时转换为 Markdown
        transformCopiedText: true, // 复制时转换为 Markdown
      }),
      Placeholder.configure({
        placeholder: '　　开始书写你的故事...',
      }),
      CharacterCount.configure({
        limit: 1000000,
      }),
      CharacterHighlight,
    ],
    content: currentChapter?.content || '',
    editorProps: {
      attributes: {
        class: 'prose-custom focus:outline-none',
      },
    },
    onUpdate: ({ editor }) => {
      // 获取 Markdown 格式内容
      const content = editor.storage.markdown.getMarkdown()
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

  // 高亮角色名称（使用 TipTap 的 mark）
  useEffect(() => {
    console.log('🎨 角色高亮检查:', {
      hasEditor: !!editor,
      mentionedCharacters: currentChapter?.mentionedCharacters,
      chapterId: currentChapter?.id
    })

    if (!editor || !currentChapter?.mentionedCharacters || currentChapter.mentionedCharacters.length === 0) {
      console.log('❌ 跳过高亮：缺少必要数据')
      return
    }

    // 等待编辑器内容加载完成
    const timer = setTimeout(() => {
      try {
        const { state, view } = editor
        const { doc } = state
        let tr = state.tr
        let markCount = 0

        console.log('🔍 开始查找角色名称...')

        // 遍历文档查找角色名称
        doc.descendants((node, pos) => {
          if (!node.isText || !node.text) return

          currentChapter.mentionedCharacters?.forEach(character => {
            const text = node.text!
            let index = 0

            while (index < text.length) {
              const foundIndex = text.indexOf(character.name, index)
              if (foundIndex === -1) break

              const from = pos + foundIndex
              const to = from + character.name.length

              console.log(`✅ 找到角色: ${character.name} at ${from}-${to}`)

              // 添加 characterHighlight mark
              tr = tr.addMark(
                from,
                to,
                editor.schema.marks.characterHighlight.create({
                  characterId: character.id,
                  characterName: character.name,
                })
              )
              markCount++

              index = foundIndex + character.name.length
            }
          })
        })

        // 应用变更
        if (tr.docChanged) {
          view.dispatch(tr)
          console.log(`✨ 应用了 ${markCount} 个高亮标记`)
        } else {
          console.log('⚠️ 没有需要应用的变更')
        }
      } catch (error) {
        console.error('❌ 高亮失败:', error)
      }
    }, 300)

    return () => clearTimeout(timer)
  }, [editor, currentChapter?.mentionedCharacters, currentChapter?.content])

  // 添加鼠标事件监听
  useEffect(() => {
    if (!editor) return

    const handleMouseEnter = (e: MouseEvent) => {
      const target = e.target as HTMLElement
      if (target.classList.contains('character-highlight')) {
        const characterId = target.getAttribute('data-character-id')
        const characterName = target.getAttribute('data-character-name')
        
        if (characterId && characterName) {
          const rect = target.getBoundingClientRect()
          setTooltip({
            characterId,
            characterName,
            position: {
              x: rect.left,
              y: rect.bottom
            }
          })
        }
      }
    }

    const editorElement = editor.view.dom
    editorElement.addEventListener('mouseenter', handleMouseEnter, true)

    return () => {
      editorElement.removeEventListener('mouseenter', handleMouseEnter, true)
    }
  }, [editor])

  // 当章节变化时更新编辑器内容
  useEffect(() => {
    if (editor && currentChapter) {
      // 使用 Markdown 格式比较，避免 HTML 和 Markdown 的格式差异
      const currentMarkdown = editor.storage.markdown.getMarkdown()
      const newMarkdown = currentChapter.content || ''
      
      // 只有内容真正不同时才更新（避免流式生成时的频繁重置）
      if (currentMarkdown !== newMarkdown) {
        // 保存当前光标位置
        const { from, to } = editor.state.selection
        
        // 更新内容
        editor.commands.setContent(newMarkdown)
        
        // 如果是流式生成（内容在增长），将光标移到末尾
        if (newMarkdown.length > currentMarkdown.length) {
          editor.commands.focus('end')
        } else {
          // 否则尝试恢复光标位置
          try {
            editor.commands.setTextSelection({ from, to })
          } catch {
            // 如果恢复失败，移到末尾
            editor.commands.focus('end')
          }
        }
      }
    }
  }, [editor, currentChapter])

  // 当章节切换时，重置标题编辑状态和防抖定时器
  useEffect(() => {
    if (currentChapter) {
      setEditingTitle(currentChapter.title)
      lastSavedTitleRef.current = currentChapter.title
      // 清除之前的防抖定时器
      if (debounceTimerRef.current) {
        clearTimeout(debounceTimerRef.current)
        debounceTimerRef.current = null
      }
    }
  }, [currentChapter?.id])

  // 防抖函数：延迟同步章节标题
  const debouncedRenameChapter = useCallback((chapterId: string, newTitle: string) => {
    // 清除之前的定时器
    if (debounceTimerRef.current) {
      clearTimeout(debounceTimerRef.current)
    }

    // 设置新的定时器
    debounceTimerRef.current = setTimeout(async () => {
      if (newTitle.trim() && newTitle !== lastSavedTitleRef.current) {
        await renameChapter(chapterId, newTitle.trim())
        lastSavedTitleRef.current = newTitle.trim()
      }
    }, 500) // 500ms 防抖延迟
  }, [renameChapter])

  // 组件卸载时清除定时器
  useEffect(() => {
    return () => {
      if (debounceTimerRef.current) {
        clearTimeout(debounceTimerRef.current)
      }
    }
  }, [])

  // 计算字数（使用统一的字数统计工具）
  const wordCount = useMemo(() => {
    if (!currentChapter?.content) return 0
    return countWords(currentChapter.content)
  }, [currentChapter?.content])

  if (!editor || !currentChapter) {
    return null
  }

  return (
    <div className="flex flex-col h-full bg-[#f5f5f5]">
      {/* 编辑区域 */}
      <div className="flex-1 overflow-auto">
        <div 
          className="mx-auto px-8 py-12"
          style={{ maxWidth: `${maxWidth}%` }}
        >
          {/* 章节标题 */}
          <div>
            <input
              type="text"
              value={editingTitle}
              onChange={(e) => {
                const newTitle = e.target.value
                setEditingTitle(newTitle)
                // 使用防抖函数进行同步
                debouncedRenameChapter(currentChapter.id, newTitle)
              }}
              onKeyDown={(e) => {
                if (e.key === 'Enter') {
                  e.preventDefault()
                  // 立即保存，清除防抖定时器
                  if (debounceTimerRef.current) {
                    clearTimeout(debounceTimerRef.current)
                    debounceTimerRef.current = null
                  }
                  if (editingTitle.trim() && editingTitle !== lastSavedTitleRef.current) {
                    renameChapter(currentChapter.id, editingTitle.trim())
                    lastSavedTitleRef.current = editingTitle.trim()
                  }
                  ;(e.target as HTMLInputElement).blur()
                } else if (e.key === 'Escape') {
                  // 取消编辑，恢复上次保存的标题
                  if (debounceTimerRef.current) {
                    clearTimeout(debounceTimerRef.current)
                    debounceTimerRef.current = null
                  }
                  setEditingTitle(lastSavedTitleRef.current)
                  ;(e.target as HTMLInputElement).blur()
                }
              }}
              onBlur={() => {
                // 失去焦点时，如果有待处理的防抖任务，立即执行
                if (debounceTimerRef.current) {
                  clearTimeout(debounceTimerRef.current)
                  debounceTimerRef.current = null
                  if (editingTitle.trim() && editingTitle !== lastSavedTitleRef.current) {
                    renameChapter(currentChapter.id, editingTitle.trim())
                    lastSavedTitleRef.current = editingTitle.trim()
                  }
                }
              }}
              className="text-2xl font-medium text-gray-900 w-full focus:outline-none bg-transparent border-b-2 border-transparent focus:border-blue-500 transition-colors cursor-text"
            />
          </div>

          {/* 角色提示区域 */}
          {currentChapter?.mentionedCharacters && currentChapter.mentionedCharacters.length > 0 && (
            <div className="mb-4 px-2 py-2 bg-blue-50 dark:bg-blue-900/20 rounded-lg border border-blue-200 dark:border-blue-800">
              <div className="flex items-center gap-2 flex-wrap">
                <span className="text-xs text-gray-600 dark:text-gray-400">本章出现角色:</span>
                {currentChapter.mentionedCharacters.map(char => (
                  <span
                    key={char.id}
                    className="character-highlight inline-flex items-center px-2 py-1 text-xs"
                    data-character-id={char.id}
                    data-character-name={char.name}
                  >
                    {char.name}
                  </span>
                ))}
              </div>
            </div>
          )}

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
          <span>字数: {wordCount.toLocaleString()}</span>
        </div>
        <div className="flex items-center gap-4">
          <span>点击时间: 11</span>
          <span>▲</span>
        </div>
      </div>

      {/* 角色详情 Tooltip */}
      {tooltip && (
        <CharacterTooltip
          characterId={tooltip.characterId}
          characterName={tooltip.characterName}
          position={tooltip.position}
          onClose={() => setTooltip(null)}
        />
      )}
    </div>
  )
}

