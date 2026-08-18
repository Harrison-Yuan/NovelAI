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
import { IndexProgressBar } from '@/components/editor/IndexProgressBar'
import { TokensDisplay } from '@/components/editor/TokensDisplay'
import { VersionHistoryBar } from '@/components/editor/VersionHistoryBar'
import { SearchBar } from '@/components/editor/SearchBar'
import { EditorSettingsFloating } from '@/components/editor/EditorSettingsFloating'
import { updateCharacterHighlights } from '@/utils/characterHighlight'
import '@/styles/characterHighlight.css'

export function NovelEditor() {
  const { currentChapter, updateChapterContent, setIsEditing, renameChapter } = useNovelStore()
  const { setEditor, setSelectedText, setCursorPosition } = useEditorStore()
  const { fontFamily, fontSize, lineHeight, maxWidth, paddingX, paddingY, paragraphSpacing } =
    useEditorSettingsStore()
  const [editingTitle, setEditingTitle] = useState('')
  const debounceTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  const lastSavedTitleRef = useRef('')
  const saveTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  const isLoadingChapterRef = useRef(false) // 标记是否正在加载章节
  const lastCharacterIdsRef = useRef<string>('') // 记录上次的角色ID列表
  const activeChapterIdRef = useRef<string | null>(null) // 🔥 当前生效章节 id（竞态防护：延迟回调只作用于最新章节）
  const scrollContainerRef = useRef<HTMLDivElement>(null) // 滚动容器引用

  // Tooltip 状态
  const [tooltip, setTooltip] = useState<{
    characterId: string
    characterName: string
    position: { x: number; y: number }
  } | null>(null)
  const tooltipCloseTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)

  // 🔥 版本预览状态
  const [previewContent, setPreviewContent] = useState<string | null>(null)
  const isPreviewMode = previewContent !== null
  const [showSearch, setShowSearch] = useState(false) // 🔥 查找/替换浮层
  const [versionRefreshKey, setVersionRefreshKey] = useState(0) // 🔥 版本列表刷新触发器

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
    onUpdate: ({ editor, transaction }) => {
      // 获取 Markdown 格式内容
      const content = editor.storage.markdown.getMarkdown()
      if (!currentChapter) return

      // 🔥 跳过程序操作（加载章节、版本预览、角色高亮等）
      if (
        isLoadingChapterRef.current ||
        transaction.getMeta('preventSave') ||
        !transaction.docChanged
      ) {
        return
      }

      // 更新本地内容（仅用户手动编辑时）
      updateChapterContent(currentChapter.id, content)

      // 清除之前的定时器
      if (saveTimerRef.current) {
        clearTimeout(saveTimerRef.current)
      }

      // 3秒后自动保存
      saveTimerRef.current = setTimeout(() => {
        setIsEditing(true)
      }, 3000)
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

  // 现在使用动态高亮方案（见下方章节变化时的 useEffect）

  // 添加鼠标事件监听
  useEffect(() => {
    if (!editor) return

    const handleMouseEnter = (e: MouseEvent) => {
      const target = e.target as HTMLElement
      if (target.classList.contains('character-highlight')) {
        // 清除关闭定时器
        if (tooltipCloseTimerRef.current) {
          clearTimeout(tooltipCloseTimerRef.current)
          tooltipCloseTimerRef.current = null
        }

        const characterId = target.getAttribute('data-character-id')
        const characterName = target.getAttribute('data-character-name')

        if (characterId && characterName) {
          const rect = target.getBoundingClientRect()
          setTooltip({
            characterId,
            characterName,
            position: {
              x: rect.left,
              y: rect.bottom,
            },
          })
        }
      }
    }

    const handleMouseLeave = (e: MouseEvent) => {
      const target = e.target as HTMLElement
      if (target.classList.contains('character-highlight')) {
        // 鼠标移出高亮时立即关闭 tooltip
        setTooltip(null)
      }
    }

    const editorElement = editor.view.dom
    editorElement.addEventListener('mouseenter', handleMouseEnter, true)
    editorElement.addEventListener('mouseleave', handleMouseLeave, true)

    return () => {
      editorElement.removeEventListener('mouseenter', handleMouseEnter, true)
      editorElement.removeEventListener('mouseleave', handleMouseLeave, true)
    }
  }, [editor])

  // 当章节内容变化时更新编辑器
  useEffect(() => {
    if (editor && currentChapter) {
      const currentMarkdown = editor.storage.markdown.getMarkdown()
      const newMarkdown = currentChapter.content || ''

      // 只有内容真正不同时才更新
      if (currentMarkdown !== newMarkdown) {
        // 标记正在加载章节
        isLoadingChapterRef.current = true
        activeChapterIdRef.current = currentChapter.id

        // 清除保存定时器
        if (saveTimerRef.current) {
          clearTimeout(saveTimerRef.current)
          saveTimerRef.current = null
        }

        // 更新内容
        editor.commands.setContent(newMarkdown)

        // ⭐ 立即复位滚动位置（内容已替换、容器仍挂载，无需等 100ms）
        if (scrollContainerRef.current) {
          scrollContainerRef.current.scrollTop = 0
        }

        // 重新应用角色高亮（延迟确保内容渲染完成）
        setTimeout(() => {
          // 🔥 竞态防护：快速连续切换章节时，旧回调只处理自己那一章，
          // 若当前已切换到新章节则直接放弃（避免高亮错乱/滚动复位覆盖）
          if (activeChapterIdRef.current !== currentChapter.id) return
          // 加载完成，重置标志（先复位，避免高亮大事务阻塞期间编辑被误拦截）
          isLoadingChapterRef.current = false

          // ⭐ 内容更新后滚动到顶部（确保在内容渲染后执行）
          if (scrollContainerRef.current) {
            scrollContainerRef.current.scrollTop = 0
          }

          // 🔥 高亮放到空闲时段执行：大章节 + 多角色会产生大量 mark 事务，
          // 同步执行会阻塞主线程（表现为切换后编辑框卡顿/滚轮无响应）
          const applyHighlight = () =>
            updateCharacterHighlights(editor, currentChapter.mentionedCharacters || [])
          const w = window as Window & {
            requestIdleCallback?: (cb: () => void, opts?: { timeout: number }) => number
          }
          if (w.requestIdleCallback) {
            w.requestIdleCallback(applyHighlight, { timeout: 500 })
          } else {
            setTimeout(applyHighlight, 0)
          }
        }, 100)

        // ⭐ 移除光标恢复逻辑，避免导致滚动到底部
        // 章节切换时不需要恢复光标位置
      }
    }
  }, [editor, currentChapter?.content, currentChapter?.id])

  // 当角色列表变化时更新高亮（独立于内容变化）
  useEffect(() => {
    if (editor && currentChapter) {
      // 生成当前角色ID列表的字符串表示
      const currentCharacterIds = (currentChapter.mentionedCharacters || [])
        .map((c) => c.id)
        .sort()
        .join(',')

      // 只有角色列表真正变化时才更新高亮
      if (currentCharacterIds !== lastCharacterIdsRef.current) {
        lastCharacterIdsRef.current = currentCharacterIds

        // 应用动态角色高亮（先清除旧的，再应用新的）
        setTimeout(() => {
          updateCharacterHighlights(editor, currentChapter.mentionedCharacters || [])
        }, 100) // 延迟确保内容已渲染
      }
    }
  }, [editor, currentChapter?.mentionedCharacters])

  // 当章节切换时，清除所有定时器并重置编辑状态
  useEffect(() => {
    if (currentChapter) {
      setEditingTitle(currentChapter.title)
      lastSavedTitleRef.current = currentChapter.title
      activeChapterIdRef.current = currentChapter.id

      // 清除所有定时器
      if (debounceTimerRef.current) {
        clearTimeout(debounceTimerRef.current)
        debounceTimerRef.current = null
      }
      if (saveTimerRef.current) {
        clearTimeout(saveTimerRef.current)
        saveTimerRef.current = null
      }

      // 重置角色ID记录，确保新章节能正确应用高亮
      lastCharacterIdsRef.current = ''

      // 重置编辑状态，避免切换章节时触发保存
      setIsEditing(false)

      // ⭐ 滚动到顶部
      if (scrollContainerRef.current) {
        scrollContainerRef.current.scrollTop = 0
      }
    }
  }, [currentChapter?.id])

  // 防抖函数：延迟同步章节标题
  const debouncedRenameChapter = useCallback(
    (chapterId: string, newTitle: string) => {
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
    },
    [renameChapter]
  )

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

  // 🔥 版本预览处理：
  // - 传入 content → 进入只读预览
  // - 传入 null → 从磁盘重新读取当前版本（确保数据不丢失）
  const handlePreviewContent = useCallback(
    async (content: string | null) => {
      if (!editor) return

      setPreviewContent(content)

      if (content !== null) {
        // 进入预览模式：替换编辑器内容为版本内容，设为只读
        isLoadingChapterRef.current = true
        editor.commands.setContent(content)
        editor.setEditable(false)
        isLoadingChapterRef.current = false
      } else {
        // 🔥 退出预览模式：从磁盘重新读取当前文件内容
        isLoadingChapterRef.current = true
        try {
          if (currentChapter?.id) {
            const { projectApi } = await import('@/api/project.api')
            const res = await projectApi.getChapter(currentChapter.id)
            if (res.success && res.chapter) {
              editor.commands.setContent(res.chapter.content || '')
              // 同步更新 store
              updateChapterContent(currentChapter.id, res.chapter.content || '')
            }
          }
        } catch (err) {
          console.error('[Editor] 从磁盘恢复当前版本失败:', err)
          // fallback: 用 store 中的内容
          editor.commands.setContent(currentChapter?.content || '')
        }
        editor.setEditable(true)
        // 重新应用角色高亮
        setTimeout(() => {
          updateCharacterHighlights(editor, currentChapter?.mentionedCharacters || [])
          isLoadingChapterRef.current = false
        }, 100)
      }
    },
    [
      editor,
      currentChapter?.id,
      currentChapter?.content,
      currentChapter?.mentionedCharacters,
      updateChapterContent,
    ]
  )

  if (!editor || !currentChapter) {
    return null
  }

  // 🔥 全局快捷键：⌘F 查找, ⌘H 替换, ⌘S 保存
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      const isMod = e.metaKey || e.ctrlKey

      if (isMod && e.key === 'f') {
        e.preventDefault()
        setShowSearch(true)
      } else if (isMod && e.key === 'h') {
        e.preventDefault()
        setShowSearch(true)
      } else if (isMod && e.key === 's') {
        e.preventDefault()
        // 🔥 ⌘S 手动保存：立即保存 + 强制创建版本
        if (currentChapter && editor) {
          const content = editor.storage.markdown.getMarkdown()
          updateChapterContent(currentChapter.id, content)
          import('@/api/project.api').then(({ projectApi }) => {
            projectApi
              .saveChapter(currentChapter.id, content, true)
              .then(() => {
                console.log('[Editor] ⌘S 保存成功（含版本备份）')
                setVersionRefreshKey((k) => k + 1) // 🔥 刷新版本列表
              })
              .catch((err) => {
                console.error('[Editor] ⌘S 保存失败:', err)
              })
          })
        }
      }
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [currentChapter, editor, updateChapterContent])

  return (
    <div className="flex flex-col h-full bg-[#f5f5f5] relative">
      {/* 🔥 查找/替换浮层 */}
      {showSearch && editor && <SearchBar editor={editor} onClose={() => setShowSearch(false)} />}

      {/* 🔥 排版配置浮块：贴右侧边缘，点击展开边距/间距/行距设置 */}
      <EditorSettingsFloating />

      {/* 编辑区域 */}
      {/* 🔥 min-h-0 + overflow-y-auto：根治 flex 子元素被长内容撑破溢出、滚动条消失的问题 */}
      <div ref={scrollContainerRef} className="flex-1 min-h-0 overflow-y-auto overflow-x-hidden">
        <div
          className="mx-auto"
          style={
            {
              maxWidth: `${maxWidth}%`,
              paddingLeft: paddingX,
              paddingRight: paddingX,
              paddingTop: paddingY,
              paddingBottom: paddingY,
              // 段间距：通过 CSS 变量传递给 .ProseMirror p（index.css 消费）
              '--para-spacing': `${paragraphSpacing}px`,
            } as React.CSSProperties & { '--para-spacing'?: string }
          }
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
                // IME 组合态按 Enter 是上屏候选词，不触发保存
                if (e.key === 'Enter' && !e.nativeEvent.isComposing) {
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
                {currentChapter.mentionedCharacters.map((char) => (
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
            <EditorContent editor={editor} className="novel-editor-content" />
          </div>
        </div>
      </div>

      {/* 底部状态栏 */}
      <div
        className={`flex items-center justify-between px-6 py-2 border-t text-xs text-gray-500 ${isPreviewMode ? 'bg-amber-50 border-amber-200' : 'bg-white'}`}
      >
        <div className="flex items-center gap-4">
          <span>字数: {wordCount.toLocaleString()}</span>
          <IndexProgressBar />
          {/* 🔥 版本历史栏 */}
          <VersionHistoryBar
            onPreviewContent={handlePreviewContent}
            refreshKey={versionRefreshKey}
          />
        </div>
        <div className="flex items-center gap-4">
          <TokensDisplay />
        </div>
      </div>

      {/* 角色详情 Tooltip */}
      {tooltip && (
        <CharacterTooltip
          characterId={tooltip.characterId}
          characterName={tooltip.characterName}
          position={tooltip.position}
        />
      )}
    </div>
  )
}
