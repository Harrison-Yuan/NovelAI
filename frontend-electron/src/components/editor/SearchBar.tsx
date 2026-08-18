/**
 * 编辑器内查找/替换浮层
 *
 * ⌘F 打开查找, ⌘H 或点击按钮切换替换模式
 * Enter 下一个, Shift+Enter 上一个, Escape 关闭
 *
 * 🔥 基于 ProseMirror 官方 API 实现（根治直接操作 DOM 被 observer 回滚的问题）：
 * - 高亮：search-highlight Plugin（DecorationSet），运行时注册/注销
 * - 定位：TextSelection 选中匹配 + coordsAtPos 手动滚动编辑器滚动容器
 */

import { useState, useRef, useEffect, useCallback } from 'react'
import type { Editor } from '@tiptap/core'
import { Plugin, PluginKey, TextSelection } from 'prosemirror-state'
import { Decoration, DecorationSet } from 'prosemirror-view'

const searchHighlightKey = new PluginKey<DecorationSet>('searchHighlight')

interface SearchMatch {
  from: number
  to: number
}

/** 在文档中查找所有匹配（大小写不敏感），返回 pos 区间（升序） */
function findMatches(doc: unknown, term: string): SearchMatch[] {
  if (!term) return []
  const matches: SearchMatch[] = []
  const lower = term.toLowerCase()
  const anyDoc = doc as { descendants: (fn: (node: any, pos: number) => void) => void }
  anyDoc.descendants((node: any, pos: number) => {
    if (!node.isText || !node.text) return
    const lowerText = node.text.toLowerCase()
    let idx = 0
    while ((idx = lowerText.indexOf(lower, idx)) !== -1) {
      matches.push({ from: pos + idx, to: pos + idx + term.length })
      idx += term.length
    }
  })
  return matches
}

/** 创建搜索高亮插件（terms/current 通过 dispatch meta 更新，回车后重建 decoration）
 *  - searchTerms: string[]   搜索词
 *  - searchCurrent: number   当前匹配索引（0-based，-1=无），当前项橙色高亮
 */
function createSearchHighlightPlugin() {
  const plugin: Plugin<DecorationSet> = new Plugin({
    key: searchHighlightKey,
    state: {
      init() {
        return DecorationSet.empty
      },
      apply(tr, old) {
        const terms = tr.getMeta('searchTerms') as string[] | undefined
        const current = tr.getMeta('searchCurrent') as number | undefined
        if (terms !== undefined || current !== undefined) {
          const term = (terms?.[0] || '').trim()
          if (!term) return DecorationSet.empty
          const matches = findMatches(tr.doc, term)
          const currentIdx = current ?? -1
          const decorations = matches.map((m, i) =>
            Decoration.inline(m.from, m.to, {
              class: i === currentIdx ? 'search-highlight-current' : 'search-highlight',
            })
          )
          return DecorationSet.create(tr.doc, decorations)
        }
        return old.map(tr.mapping, tr.doc)
      },
    },
    props: {
      decorations(state) {
        return plugin.getState(state)
      },
    },
  })
  return plugin
}

interface SearchBarProps {
  editor: Editor
  onClose: () => void
}

export function SearchBar({ editor, onClose }: SearchBarProps) {
  const [searchTerm, setSearchTerm] = useState('')
  const [replaceTerm, setReplaceTerm] = useState('')
  const [showReplace, setShowReplace] = useState(false)
  const [matchCount, setMatchCount] = useState(0)
  const [currentMatch, setCurrentMatch] = useState(0)
  const searchInputRef = useRef<HTMLInputElement>(null)
  const termRef = useRef('') // 🔥 当前搜索词（切换高亮时复用）
  const currentIdxRef = useRef(-1) // 🔥 当前匹配索引（0-based）

  // 聚焦搜索框
  useEffect(() => {
    setTimeout(() => searchInputRef.current?.focus(), 50)
  }, [])

  // 🔥 运行时注册高亮插件（卸载自动注销，不污染编辑器）
  useEffect(() => {
    editor.registerPlugin(createSearchHighlightPlugin())
    return () => {
      editor.unregisterPlugin(searchHighlightKey)
    }
  }, [editor])

  // 分发高亮更新（terms + current 一起传入，插件据此重建 decoration）
  const dispatchHighlights = useCallback(
    (term: string, currentIdx: number) => {
      const tr = editor.state.tr
        .setMeta('searchTerms', [term])
        .setMeta('searchCurrent', currentIdx)
        .setMeta('preventSave', true)
      editor.view.dispatch(tr)
    },
    [editor]
  )

  // 更新高亮 + 匹配计数
  const updateSearch = useCallback(
    (term: string) => {
      termRef.current = term
      currentIdxRef.current = term.trim() ? 0 : -1
      dispatchHighlights(term, currentIdxRef.current)
      const count = findMatches(editor.state.doc, term).length
      setMatchCount(count)
      setCurrentMatch(count > 0 ? 1 : 0)
    },
    [editor, dispatchHighlights]
  )

  // 🔥 定位到第 idx 个匹配（0-based）：选中 + 当前高亮 + 手动滚动编辑器滚动容器
  const jumpToMatch = useCallback(
    (idx: number) => {
      const matches = findMatches(editor.state.doc, termRef.current)
      const m = matches[idx]
      if (!m) return
      // 更新当前匹配高亮（橙色）
      currentIdxRef.current = idx
      dispatchHighlights(termRef.current, idx)

      const { view } = editor
      const tr = view.state.tr.setSelection(TextSelection.create(view.state.doc, m.from, m.to))
      view.dispatch(tr.setMeta('preventSave', true))
      // ⛔ 不调用 view.focus()：保持焦点留在搜索输入框，回车/上下切换时不跳出

      // 手动滚动：按匹配坐标将目标滚到容器中部（scrollIntoView 在 contenteditable 中不可靠）
      const coords = view.coordsAtPos(m.from)
      let container: HTMLElement | null = view.dom.parentElement
      while (container && !(container.scrollHeight > container.clientHeight)) {
        container = container.parentElement
      }
      if (container) {
        const containerRect = container.getBoundingClientRect()
        container.scrollTop += coords.top - containerRect.top - container.clientHeight / 2
      }
    },
    [editor, dispatchHighlights]
  )

  // 搜索词变化 → 防抖更新高亮
  useEffect(() => {
    const timer = setTimeout(() => updateSearch(searchTerm), 200)
    return () => clearTimeout(timer)
  }, [searchTerm, updateSearch])

  // 下一个匹配
  const goNext = () => {
    if (matchCount === 0) return
    const next = currentMatch >= matchCount ? 1 : currentMatch + 1
    setCurrentMatch(next)
    jumpToMatch(next - 1)
  }

  // 上一个匹配
  const goPrev = () => {
    if (matchCount === 0) return
    const prev = currentMatch <= 1 ? matchCount : currentMatch - 1
    setCurrentMatch(prev)
    jumpToMatch(prev - 1)
  }

  // 替换当前匹配（当前选中即目标匹配）
  const handleReplace = () => {
    const { from, to } = editor.state.selection
    if (from === to) return
    const selected = editor.state.doc.textBetween(from, to, ' ')
    if (selected.toLowerCase() !== searchTerm.toLowerCase()) return
    const tr = editor.state.tr.replaceWith(from, to, editor.state.schema.text(replaceTerm))
    editor.view.dispatch(tr.setMeta('preventSave', true))
    updateSearch(searchTerm)
  }

  // 全部替换（从后往前替换，避免位置偏移）
  const handleReplaceAll = () => {
    if (!searchTerm) return
    const matches = findMatches(editor.state.doc, searchTerm)
    if (matches.length === 0) return
    let tr = editor.state.tr
    for (let i = matches.length - 1; i >= 0; i--) {
      tr = tr.replaceWith(matches[i].from, matches[i].to, editor.state.schema.text(replaceTerm))
    }
    editor.view.dispatch(tr.setMeta('preventSave', true))
    updateSearch(searchTerm)
  }

  // 关闭时清除高亮
  const handleClose = () => {
    const tr = editor.state.tr.setMeta('searchTerms', []).setMeta('preventSave', true)
    editor.view.dispatch(tr)
    onClose()
  }

  return (
    <div
      className="absolute top-2 right-4 z-50 flex min-w-[360px] flex-col gap-2 rounded-xl border border-line-1 bg-surface-1/95 p-3 shadow-apple"
      style={{ backdropFilter: 'blur(8px)' }}
    >
      {/* 查找行 */}
      <div className="flex items-center gap-2">
        <input
          ref={searchInputRef}
          type="text"
          value={searchTerm}
          onChange={(e) => setSearchTerm(e.target.value)}
          onKeyDown={(e) => {
            // IME 组合态按 Enter 是上屏候选词，不触发跳转
            if (e.key === 'Enter' && e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault()
              goPrev()
            } else if (e.key === 'Enter' && !e.nativeEvent.isComposing) {
              e.preventDefault()
              goNext()
            } else if (e.key === 'Escape') {
              handleClose()
            }
          }}
          placeholder="查找..."
          className="flex-1 px-3 py-1.5 text-[13px] border border-line-1 rounded-md focus:outline-none focus:ring-2 focus:ring-brand/40 focus:border-transparent"
        />
        <span className="min-w-[50px] text-center text-xs text-ink-tertiary">
          {matchCount > 0 ? `${currentMatch}/${matchCount}` : '无结果'}
        </span>
        <button
          onClick={goPrev}
          className="rounded p-1 text-ink-secondary transition-colors hover:bg-surface-2"
          title="上一个 (Shift+Enter)"
        >
          <svg
            className="h-4 w-4"
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
            strokeWidth={2}
          >
            <path strokeLinecap="round" strokeLinejoin="round" d="M5 15l7-7 7 7" />
          </svg>
        </button>
        <button
          onClick={goNext}
          className="rounded p-1 text-ink-secondary transition-colors hover:bg-surface-2"
          title="下一个 (Enter)"
        >
          <svg
            className="h-4 w-4"
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
            strokeWidth={2}
          >
            <path strokeLinecap="round" strokeLinejoin="round" d="M19 9l-7 7-7-7" />
          </svg>
        </button>
        <button
          onClick={() => setShowReplace(!showReplace)}
          className={`rounded p-1 text-xs ${showReplace ? 'bg-brand/10 text-brand' : 'text-ink-secondary transition-colors hover:bg-surface-2'}`}
          title="替换 (⌘H)"
        >
          <svg
            className="h-4 w-4"
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
            strokeWidth={2}
          >
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              d="M8 7h12m0 0l-4-4m4 4l-4 4m0 6H4m0 0l4 4m-4-4l4-4"
            />
          </svg>
        </button>
        <button
          onClick={handleClose}
          className="rounded p-1 text-ink-tertiary transition-colors hover:bg-surface-2"
          title="关闭 (Esc)"
        >
          <svg
            className="h-4 w-4"
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
            strokeWidth={2}
          >
            <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
          </svg>
        </button>
      </div>

      {/* 替换行 */}
      {showReplace && (
        <div className="flex items-center gap-2">
          <input
            type="text"
            value={replaceTerm}
            onChange={(e) => setReplaceTerm(e.target.value)}
            onKeyDown={(e) => {
              // IME 组合态按 Enter 是上屏候选词，不触发替换
              if (e.key === 'Enter' && !e.nativeEvent.isComposing) {
                e.preventDefault()
                handleReplace()
              } else if (e.key === 'Escape') {
                handleClose()
              }
            }}
            placeholder="替换为..."
            className="flex-1 px-3 py-1.5 text-[13px] border border-line-1 rounded-md focus:outline-none focus:ring-2 focus:ring-brand/40 focus:border-transparent"
          />
          <button
            onClick={handleReplace}
            className="rounded bg-brand/10 px-2 py-1 text-xs text-brand transition-colors hover:bg-brand/20"
          >
            替换
          </button>
          <button
            onClick={handleReplaceAll}
            className="rounded bg-brand/10 px-2 py-1 text-xs text-brand transition-colors hover:bg-brand/20"
          >
            全部替换
          </button>
        </div>
      )}
    </div>
  )
}
