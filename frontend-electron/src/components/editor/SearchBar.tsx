/**
 * 编辑器内查找/替换浮层
 * 
 * ⌘F 打开查找, ⌘H 或点击按钮切换替换模式
 * Enter 下一个, Shift+Enter 上一个, Escape 关闭
 */

import { useState, useRef, useEffect, useCallback } from 'react'
import type { Editor } from '@tiptap/core'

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

    // 聚焦搜索框
    useEffect(() => {
        setTimeout(() => searchInputRef.current?.focus(), 50)
    }, [])

    // 使用 DOM 原生 window.find 或手动高亮
    const clearHighlights = useCallback(() => {
        const editorEl = editor.view.dom
        const marks = editorEl.querySelectorAll('mark[data-search]')
        marks.forEach(mark => {
            const parent = mark.parentNode
            if (parent) {
                parent.replaceChild(document.createTextNode(mark.textContent || ''), mark)
                parent.normalize()
            }
        })
    }, [editor])

    const performSearch = useCallback((term: string) => {
        clearHighlights()
        if (!term.trim()) {
            setMatchCount(0)
            setCurrentMatch(0)
            return
        }

        const editorEl = editor.view.dom
        const textContent = editorEl.textContent || ''

        // 计算匹配数
        const regex = new RegExp(term.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'gi')
        const matches = textContent.match(regex)
        const count = matches ? matches.length : 0
        setMatchCount(count)

        if (count === 0) {
            setCurrentMatch(0)
            return
        }

        // 在 DOM 中高亮所有匹配
        const walker = document.createTreeWalker(
            editorEl,
            NodeFilter.SHOW_TEXT,
            null
        )

        const textNodes: Text[] = []
        let node: Node | null
        while ((node = walker.nextNode())) {
            textNodes.push(node as Text)
        }

        let matchIdx = 0
        for (const textNode of textNodes) {
            const nodeText = textNode.textContent || ''
            const nodeRegex = new RegExp(term.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'gi')
            let match: RegExpExecArray | null
            const fragments: (string | HTMLElement)[] = []
            let lastIndex = 0

            while ((match = nodeRegex.exec(nodeText)) !== null) {
                if (match.index > lastIndex) {
                    fragments.push(nodeText.slice(lastIndex, match.index))
                }
                const mark = document.createElement('mark')
                mark.setAttribute('data-search', 'true')
                mark.setAttribute('data-match-idx', String(matchIdx))
                mark.style.backgroundColor = matchIdx === 0 ? '#f97316' : '#fde68a'
                mark.style.color = matchIdx === 0 ? 'white' : 'inherit'
                mark.style.borderRadius = '2px'
                mark.style.padding = '0 1px'
                mark.textContent = match[0]
                fragments.push(mark)
                lastIndex = nodeRegex.lastIndex
                matchIdx++
            }

            if (fragments.length > 0) {
                if (lastIndex < nodeText.length) {
                    fragments.push(nodeText.slice(lastIndex))
                }
                const parent = textNode.parentNode
                if (parent) {
                    for (const frag of fragments) {
                        if (typeof frag === 'string') {
                            parent.insertBefore(document.createTextNode(frag), textNode)
                        } else {
                            parent.insertBefore(frag, textNode)
                        }
                    }
                    parent.removeChild(textNode)
                }
            }
        }

        setCurrentMatch(1)
        // 滚动到第一个匹配
        scrollToMatch(0)
    }, [editor, clearHighlights])

    const scrollToMatch = (idx: number) => {
        const editorEl = editor.view.dom
        const mark = editorEl.querySelector(`mark[data-match-idx="${idx}"]`)
        if (mark) {
            mark.scrollIntoView({ behavior: 'smooth', block: 'center' })
        }
    }

    const highlightCurrent = (idx: number) => {
        const editorEl = editor.view.dom
        // 重置所有
        const marks = editorEl.querySelectorAll('mark[data-search]')
        marks.forEach(mark => {
            ; (mark as HTMLElement).style.backgroundColor = '#fde68a'
                ; (mark as HTMLElement).style.color = 'inherit'
        })
        // 高亮当前
        const current = editorEl.querySelector(`mark[data-match-idx="${idx}"]`)
        if (current) {
            ; (current as HTMLElement).style.backgroundColor = '#f97316'
                ; (current as HTMLElement).style.color = 'white'
        }
    }

    // 下一个匹配
    const goNext = () => {
        if (matchCount === 0) return
        const next = currentMatch >= matchCount ? 1 : currentMatch + 1
        setCurrentMatch(next)
        highlightCurrent(next - 1)
        scrollToMatch(next - 1)
    }

    // 上一个匹配
    const goPrev = () => {
        if (matchCount === 0) return
        const prev = currentMatch <= 1 ? matchCount : currentMatch - 1
        setCurrentMatch(prev)
        highlightCurrent(prev - 1)
        scrollToMatch(prev - 1)
    }

    // 替换当前
    const handleReplace = () => {
        if (matchCount === 0 || !searchTerm) return
        const editorEl = editor.view.dom
        const mark = editorEl.querySelector(`mark[data-match-idx="${currentMatch - 1}"]`) as HTMLElement
        if (mark && mark.parentNode) {
            mark.parentNode.replaceChild(document.createTextNode(replaceTerm), mark)
            mark.parentNode.normalize()
        }
        // 重新同步编辑器内容
        const newHtml = editorEl.innerHTML
        editor.commands.setContent(newHtml)
        // 重新搜索
        setTimeout(() => performSearch(searchTerm), 50)
    }

    // 全部替换
    const handleReplaceAll = () => {
        if (matchCount === 0 || !searchTerm) return
        // 直接操作 markdown 内容
        const content = editor.storage.markdown.getMarkdown()
        const regex = new RegExp(searchTerm.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'gi')
        const newContent = content.replace(regex, replaceTerm)
        editor.commands.setContent(newContent)
        clearHighlights()
        setMatchCount(0)
        setCurrentMatch(0)
    }

    // 关闭时清除高亮
    const handleClose = () => {
        clearHighlights()
        onClose()
    }

    // 搜索词变化
    useEffect(() => {
        const timer = setTimeout(() => performSearch(searchTerm), 200)
        return () => clearTimeout(timer)
    }, [searchTerm, performSearch])

    return (
        <div className="absolute top-2 right-4 z-50 bg-white border border-gray-300 rounded-lg shadow-lg p-3 flex flex-col gap-2 min-w-[360px]"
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
                        if (e.key === 'Enter' && e.shiftKey) {
                            e.preventDefault()
                            goPrev()
                        } else if (e.key === 'Enter') {
                            e.preventDefault()
                            goNext()
                        } else if (e.key === 'Escape') {
                            handleClose()
                        }
                    }}
                    placeholder="查找..."
                    className="flex-1 px-3 py-1.5 text-sm border border-gray-200 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-400 focus:border-transparent"
                />
                <span className="text-xs text-gray-400 min-w-[50px] text-center">
                    {matchCount > 0 ? `${currentMatch}/${matchCount}` : '无结果'}
                </span>
                <button onClick={goPrev} className="p-1 hover:bg-gray-100 rounded" title="上一个 (Shift+Enter)">
                    <svg className="w-4 h-4 text-gray-500" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                        <path strokeLinecap="round" strokeLinejoin="round" d="M5 15l7-7 7 7" />
                    </svg>
                </button>
                <button onClick={goNext} className="p-1 hover:bg-gray-100 rounded" title="下一个 (Enter)">
                    <svg className="w-4 h-4 text-gray-500" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                        <path strokeLinecap="round" strokeLinejoin="round" d="M19 9l-7 7-7-7" />
                    </svg>
                </button>
                <button
                    onClick={() => setShowReplace(!showReplace)}
                    className={`p-1 rounded text-xs ${showReplace ? 'bg-blue-100 text-blue-600' : 'hover:bg-gray-100 text-gray-500'}`}
                    title="替换 (⌘H)"
                >
                    <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                        <path strokeLinecap="round" strokeLinejoin="round" d="M8 7h12m0 0l-4-4m4 4l-4 4m0 6H4m0 0l4 4m-4-4l4-4" />
                    </svg>
                </button>
                <button onClick={handleClose} className="p-1 hover:bg-gray-100 rounded" title="关闭 (Esc)">
                    <svg className="w-4 h-4 text-gray-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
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
                            if (e.key === 'Enter') {
                                e.preventDefault()
                                handleReplace()
                            } else if (e.key === 'Escape') {
                                handleClose()
                            }
                        }}
                        placeholder="替换为..."
                        className="flex-1 px-3 py-1.5 text-sm border border-gray-200 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-400 focus:border-transparent"
                    />
                    <button
                        onClick={handleReplace}
                        className="px-2 py-1 text-xs bg-blue-50 text-blue-600 hover:bg-blue-100 rounded transition-colors"
                    >
                        替换
                    </button>
                    <button
                        onClick={handleReplaceAll}
                        className="px-2 py-1 text-xs bg-blue-50 text-blue-600 hover:bg-blue-100 rounded transition-colors"
                    >
                        全部替换
                    </button>
                </div>
            )}
        </div>
    )
}
