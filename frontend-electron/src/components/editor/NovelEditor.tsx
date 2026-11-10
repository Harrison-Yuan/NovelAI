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
import { saveRejectionText } from '@/lib/saveRejection'
import { IndexProgressBar } from '@/components/editor/IndexProgressBar'
import { TokensDisplay } from '@/components/editor/TokensDisplay'
import { VersionHistoryBar } from '@/components/editor/VersionHistoryBar'
import { ProposalInlineBar } from '@/components/editor/ProposalInlineBar'
import { ExternalChangeBanner } from '@/components/editor/ExternalChangeBanner'
import {
  createProposalPlugin,
  dispatchProposals,
  proposalKey,
} from '@/components/editor/proposalDecorations'
import { selectInlineHunks, useProposalStore } from '@/stores/proposal.store'
import { toast } from '@/stores/toast.store'
import { SearchBar } from '@/components/editor/SearchBar'
import { EditorSettingsFloating } from '@/components/editor/EditorSettingsFloating'
import { useShortcut } from '@/shortcuts/useShortcut'

// 正文固定留白。左右由「行宽 + mx-auto 居中」负责，这里只留窄窗口下不贴边的安全量；
// 上下留白给标题与底部状态栏呼吸空间。四项曾做成滑杆，与行宽职责重叠故移除。
const CONTENT_PADDING_X = 24
const CONTENT_PADDING_TOP = 40
const CONTENT_PADDING_BOTTOM = 64

export function NovelEditor() {
  const {
    currentChapter,
    updateChapterContent,
    markChapterDirty,
    saveChapterNow,
    setLastSaved,
    noteSaveOutcome,
    renameChapter,
  } = useNovelStore()
  const { setEditor, setSelectedText, setCursorPosition } = useEditorStore()
  const { fontFamily, fontSize, lineHeight, lineWidth } = useEditorSettingsStore()
  // AI 每落一次盘就多一版快照。版本历史那个 refreshKey 过去只在 ⌘S 成功后自增，
  // 于是"退回 AI 改之前那一版"这一退路在列表里根本没有对应的版本 —— 现在把
  // 本章节的落盘信号也并进这个 key（跨章不并入：换版本列表本来就会自己重取）。
  const diskSaveSignal = useNovelStore((s) => s.diskSaveSignal)
  const [editingTitle, setEditingTitle] = useState('')
  const debounceTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  const lastSavedTitleRef = useRef('')
  const saveTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  const isLoadingChapterRef = useRef(false) // 标记是否正在加载章节
  const activeChapterIdRef = useRef<string | null>(null) // 🔥 当前生效章节 id（竞态防护：延迟回调只作用于最新章节）
  const scrollContainerRef = useRef<HTMLDivElement>(null) // 滚动容器引用
  // 编辑区实测宽度（px），0 = 尚未测量。行宽是 max-width，一旦大于编辑区就不再"绑定"，
  // 滑杆上半段变成死区（用户感知为"行宽不生效"），所以要把实测宽度交给排版浮块收上限。
  const [paneWidth, setPaneWidth] = useState(0)

  // 🔥 版本预览状态
  const [previewContent, setPreviewContent] = useState<string | null>(null)
  const isPreviewMode = previewContent !== null
  const [showSearch, setShowSearch] = useState(false) // 🔥 查找/替换浮层
  const [versionRefreshKey, setVersionRefreshKey] = useState(0) // 🔥 版本列表刷新触发器
  const [repairing, setRepairing] = useState(false) // 🔥 段落修复中（⌘⇧P 唤起）

  const editor = useEditor({
    extensions: [
      StarterKit.configure({
        heading: false, // 禁用标题
        blockquote: false, // 禁用引用
        codeBlock: false, // 禁用代码块
        horizontalRule: false, // 禁用分割线
      }),
      Markdown.configure({
        html: true, // 支持粘贴/复制中的 HTML
        transformPastedText: true, // 粘贴时转换为 Markdown
        transformCopiedText: true, // 复制时转换为 Markdown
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

      // 更新本地内容（仅用户手动编辑时），并记账：这一章有未保存修改
      updateChapterContent(currentChapter.id, content)
      markChapterDirty(currentChapter.id)

      // 清除之前的定时器
      if (saveTimerRef.current) {
        clearTimeout(saveTimerRef.current)
      }

      // 🔥 3 秒防抖到期直接落盘。脏账目已在上面同步记好，因此即便在这 3 秒内
      // 切章/切 tab，openChapter 与 closeChapterTab 也会替这一章 flush，不会丢。
      saveTimerRef.current = setTimeout(() => {
        void saveChapterNow(currentChapter.id)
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

        // ⭐ 内容更新后滚动到顶部（确保在内容渲染后执行）
        setTimeout(() => {
          // 🔥 竞态防护：快速连续切换章节时，旧回调只处理自己那一章，
          // 若当前已切换到新章节则直接放弃（避免滚动复位覆盖）
          if (activeChapterIdRef.current !== currentChapter.id) return
          isLoadingChapterRef.current = false
          if (scrollContainerRef.current) {
            scrollContainerRef.current.scrollTop = 0
          }
        }, 100)

        // ⭐ 移除光标恢复逻辑，避免导致滚动到底部
        // 章节切换时不需要恢复光标位置
      }
    }
  }, [editor, currentChapter?.content, currentChapter?.id])

  // 🔥 换章即换处理对象：留着上一章的未处置改动渲染在新章里，
  // 用户会对着毫不相干的段落点"退回"（那可是会写盘的）。
  useEffect(() => {
    void useProposalStore.getState().focusChapter(currentChapter?.id ?? null)
  }, [currentChapter?.id])

  // 🔥 内联审阅：AI 改的字长在正文原位（高亮 = AI 改成的那几个字，widget = 改前的原文）
  //
  // 走 store.subscribe 而不是 React props：推进编辑器只需要一次 dispatch，
  // 为它重渲染整个 NovelEditor（含 TipTap）不值，也徒增一次 setContent 竞态的机会。
  useEffect(() => {
    if (!editor) return

    editor.registerPlugin(
      createProposalPlugin({
        onSettle: (h) => {
          // 按 h.id 寻址，不按"这是第几处"：另一处被摘掉之后序号会前移，
          // 按序号点就会处理到作者没点的那一处上去
          // 收下这一处：正文一个字都不动，只销账（后端那条 `/drop-hunk`）
          useProposalStore
            .getState()
            .settleHunks(h.proposalId, [h.id])
            .catch((e) => toast.error(`收下失败：${e?.message || e}`))
        },
        onRevert: (h) => {
          // 退回这一处：把那几个字换回原文，**会写盘**（后端那条 `/apply`），
          // store 里随后会从磁盘重读这一章 —— 屏幕不追平就是下一次整章覆盖
          useProposalStore
            .getState()
            .revertHunks(h.proposalId, [h.id])
            .catch((e) => toast.error(`退回失败：${e?.message || e}`))
        },
      })
    )

    const push = () => {
      // 预览历史版本时挂起内联渲染：此刻 doc 里装的是那一版的快照，
      // 提案的段落锚点会去匹配快照文本 —— 命中了就把毫不相干的段落标红，
      // 没命中就什么都不显示。两种都在撒谎，不如整块不画。
      if (isPreviewMode) {
        dispatchProposals(editor.view, [], null)
        return
      }
      const s = useProposalStore.getState()
      dispatchProposals(editor.view, selectInlineHunks(s.proposals, s.chapterId), s.current)
    }
    push()
    const unsubscribe = useProposalStore.subscribe(push)

    return () => {
      unsubscribe()
      editor.unregisterPlugin(proposalKey)
    }
  }, [editor, isPreviewMode])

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

      // 🔥 这里取消待触发的防抖是安全的：切章必然经过 openChapter / closeChapterTab，
      // 它们在改 currentChapter 之前已经替旧章 flush 过；即便计时器先抢跑一步，
      // saveChapterNow 对干净的章节也是空操作，不会重复写盘。
      // （此前这里是 setIsEditing(false)——正是它把未保存的编辑连同标记一起抹掉的。）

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

  // 版本列表的刷新触发器：⌘S 成功 + 本章每一次落盘（含 AI 那一路）
  const versionKey =
    versionRefreshKey +
    (diskSaveSignal && diskSaveSignal.chapterId === currentChapter?.id ? diskSaveSignal.seq : 0)

  // 🔥 一键修复所有章节段落格式（⌘⇧P 唤起）
  const handleRepairParagraphs = useCallback(async () => {
    if (repairing) return
    setRepairing(true)
    try {
      const [{ apiClient }, { toast }] = await Promise.all([
        import('@/api/client'),
        import('@/stores/toast.store'),
      ])
      const res = await apiClient.post('/api/project/repair-paragraphs')
      const { fixed, skipped, errors } = res.data
      const total = fixed + skipped + errors
      if (fixed > 0) {
        toast.success(
          `修复完成：${total}章中修复了${fixed}章${errors ? `，${errors}章失败` : ''}`,
          5000
        )
      } else {
        toast.info('所有章节段落格式已正确，无需修复')
      }
    } catch (e: any) {
      const msg = e?.backendMessage || e?.message || '修复失败'
      const { toast } = await import('@/stores/toast.store')
      toast.error(msg)
    } finally {
      setRepairing(false)
    }
  }, [repairing])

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
        isLoadingChapterRef.current = false
      }
    },
    [editor, currentChapter?.id, currentChapter?.content, updateChapterContent]
  )

  // 🔥 全局快捷键（注册表统一管理，清单见 constants/shortcuts.ts）
  // ⌘F 查找 / ⌘H 替换 → 唤起编辑器内查找浮层
  useShortcut({
    id: 'editor.find',
    combo: 'cmd+f',
    handler: (e) => {
      e.preventDefault()
      setShowSearch(true)
    },
  })
  useShortcut({
    id: 'editor.replace',
    combo: 'cmd+h',
    handler: (e) => {
      e.preventDefault()
      setShowSearch(true)
    },
  })
  // ⌘S 手动保存：立即保存 + 强制创建版本
  useShortcut({
    id: 'editor.save',
    combo: 'cmd+s',
    handler: (e) => {
      e.preventDefault()
      if (currentChapter && editor) {
        const content = editor.storage.markdown.getMarkdown()
        updateChapterContent(currentChapter.id, content)
        import('@/api/project.api').then(({ projectApi }) => {
          projectApi
            .saveChapter(currentChapter.id, content, true)
            .then(() => {
              console.log('[Editor] ⌘S 保存成功（含版本备份）')
              // 🔥 显式清脏：这次连带把防抖未到期编辑一起存了
              markChapterDirty(currentChapter.id, false)
              setLastSaved(new Date())
              noteSaveOutcome(null)
              setVersionRefreshKey((k) => k + 1) // 🔥 刷新版本列表
            })
            .catch((err) => {
              console.error('[Editor] ⌘S 保存失败:', err)
              // 失败不清脏：切章/下一次防抖仍会重试这一章。
              // ⌘S 是作者主动按的，所以 announce=true —— 即便防抖已经报过一次，
              // 这一次也必须当场给回音，否则"按了没反应"就是下一个静默失效。
              noteSaveOutcome(
                saveRejectionText(err, '⌘S 没有生效：你写的字还在编辑器里，可以再按一次'),
                true
              )
            })
        })
      }
    },
  })
  // ⌘⇧P 段落格式修复（一键修复全部章节）
  useShortcut({
    id: 'editor.repair-paragraphs',
    combo: 'cmd+shift+p',
    handler: (e) => {
      e.preventDefault()
      void handleRepairParagraphs()
    },
  })

  // 监听编辑区宽度：拖动分割条、开合右侧面板、缩放窗口都会触发。
  // 用 contentRect（内容盒）而非 borderBox —— 它已经扣掉了纵向滚动条占掉的宽度，
  // 正是正文那一栏能拿到的上限。
  useEffect(() => {
    const el = scrollContainerRef.current
    if (!el) return
    const ro = new ResizeObserver((entries) => {
      const w = entries[0]?.contentRect.width ?? el.clientWidth
      setPaneWidth(Math.round(w))
    })
    ro.observe(el)
    return () => ro.disconnect()
    // 依赖 currentChapter?.id 是必需的：正文未就绪时下方 early return 会让整个滚动容器
    // 卸载（ref 变 null），换章/换作品后容器是重新挂载的新节点，必须重跑一次才观察得到。
  }, [editor, currentChapter?.id])

  if (!editor || !currentChapter) {
    return null
  }

  return (
    <div className="flex flex-col h-full bg-paper-page relative">
      {/* 🔥 查找/替换浮层 */}
      {showSearch && editor && <SearchBar editor={editor} onClose={() => setShowSearch(false)} />}

      {/* 🔥 排版配置浮块：贴右侧边缘，点击展开字体/字号/行距/行宽设置。
          availableWidth 让行宽滑杆的上限跟着编辑区实测宽度走 */}
      <EditorSettingsFloating availableWidth={paneWidth} />

      {/* 🔥 屏幕与磁盘不一致时那条横幅：先于操作条出现。同一章既有未处置改动、
          又有这种外部写入时，"你眼前这份已经不是磁盘那份"是更前一句要说的话 ——
          它决定了下面那些高亮此刻读不读得准（屏幕上这份是旧的）。 */}
      {!isPreviewMode && <ExternalChangeBanner />}

      {/* 🔥 AI 改稿审阅的控制端：常驻编辑器顶部，不跟着正文滚走。
          改动是一路往下读的，处理到第 20 处时"全部收下/全部退回"不该已经滚出屏幕。
          账上是空的时组件自己返回 null，正常写稿看不到这一条。
          预览历史版本时不出现：那时内联渲染已挂起，只留一排"3 处未处置"
          却看不到对应改动，等于摆了个对不上号的计数器。 */}
      {!isPreviewMode && <ProposalInlineBar />}

      {/* 编辑区域 */}
      {/* 🔥 min-h-0 + overflow-y-auto：根治 flex 子元素被长内容撑破溢出、滚动条消失的问题 */}
      {/* data-diag：开发期 layoutDiag() 靠它定位真正的滚动容器（见 utils/layoutDiag.ts） */}
      <div
        ref={scrollContainerRef}
        data-diag="editor-scroll"
        className="flex-1 min-h-0 overflow-y-auto overflow-x-hidden"
      >
        <div
          className="mx-auto"
          style={
            {
              // 🔥 绝对行宽（px）：不随编辑区宽度变化，因此拖动分割条时正文不重排。
              // 编辑区窄于行宽时块级元素自然收窄，这才是唯一需要的重排时机。
              maxWidth: lineWidth,
              paddingLeft: CONTENT_PADDING_X,
              paddingRight: CONTENT_PADDING_X,
              paddingTop: CONTENT_PADDING_TOP,
              paddingBottom: CONTENT_PADDING_BOTTOM,
              // 🔥 排版取值注入点：由 index.css 的 .novel-editor-content .ProseMirror
              // 规则直接消费。自定义属性会一路继承到那里，而该规则一旦写死
              // font-size 等值，靠继承传下来的设置就会被作废（曾经的失效根因）。
              '--editor-font': fontFamily,
              '--editor-font-size': `${fontSize}px`,
              '--editor-line-height': `${lineHeight}`,
            } as React.CSSProperties & Record<`--${string}`, string>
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
              className="text-2xl font-medium text-ink-primary w-full focus:outline-none bg-transparent border-b-2 border-transparent focus:border-brand-500 transition-colors cursor-text"
            />
          </div>

          {/* 章节内容 - TipTap 编辑器。
              排版取值由上方 wrapper 注入的 CSS 变量在 .novel-editor-content .ProseMirror
              规则里消费，这里不再包一层靠继承传递（继承会被该规则的任何直接声明压掉） */}
          <EditorContent editor={editor} className="novel-editor-content" />
        </div>
      </div>

      {/* 底部状态栏 */}
      <div
        className={`flex items-center justify-between px-6 py-2 border-t text-xs text-ink-secondary ${isPreviewMode ? 'bg-warning/10 border-warning/30' : 'bg-paper-card'}`}
      >
        <div className="flex items-center gap-4">
          <span>字数: {wordCount.toLocaleString()}</span>
          <IndexProgressBar />
          {/* 🔥 版本历史栏 */}
          <VersionHistoryBar
            onPreviewContent={handlePreviewContent}
            refreshKey={versionKey}
            // 「当前正文」取 store 里这份（含未落盘改动）：预览历史版本时编辑器内容
            // 被换成了那一版的快照，只有 store 里仍是作者手上正在写的那一份
            getCurrentContent={() => currentChapter?.content ?? null}
          />
          {/* AI 改稿审阅的控制端在编辑器顶部（见上方 ProposalInlineBar）：
              逐处过改动的视线起点在正文里，批量按钮不该待在屏幕另一头。 */}
        </div>
        <div className="flex items-center gap-4">
          <TokensDisplay />
        </div>
      </div>
    </div>
  )
}
