import { useEffect, useRef, useState } from 'react'
import { Slider } from 'antd'
import { Calendar, ChevronDown } from 'lucide-react'
import { useVirtualizer } from '@tanstack/react-virtual'
import { cn } from '@/lib/utils'
import type { ChapterWithGraph } from '@/api/graph-relationship.api'
import './TimelineSlider.css'

interface TimelineSliderProps {
    chapters: ChapterWithGraph[]
    /** '' = 全书投影（不向后端传 chapter_id） */
    selectedChapter: string
    onChapterChange: (chapterId: string) => void
    loading?: boolean
}

// Slider 标记数量上限（超出章节数自适应稀疏，避免标记拥挤）
const MAX_MARKS = 11
// 章节列表行高（px）
const ROW_HEIGHT = 28
// 章节列表可视行数上限（超出即虚拟滚动，只渲染可视行）
const MAX_VISIBLE_ROWS = 20

export function TimelineSlider({
    chapters,
    selectedChapter,
    onChapterChange,
    loading = false
}: TimelineSliderProps) {
    const [listOpen, setListOpen] = useState(false)
    const listRef = useRef<HTMLDivElement>(null)

    const selectedIndex = chapters.findIndex(c => c.chapter_id === selectedChapter)
    const isWholeBook = selectedChapter === ''
    const currentChapter = isWholeBook ? undefined : chapters[selectedIndex]
    // 全书 = 所有事件节点之和；单章 = 该章事件数（后端的 node_count 只数事件）
    const eventCount = currentChapter
        ? currentChapter.node_count
        : chapters.reduce((sum, chapter) => sum + chapter.node_count, 0)

    // 章节多时稀疏化标记：首、尾 + 每 step 一章，总量 ≤ MAX_MARKS
    const marks: Record<number, string> = {}
    if (chapters.length > 0) {
        const step = Math.max(1, Math.ceil((chapters.length - 1) / (MAX_MARKS - 1)))
        chapters.forEach((chapter, index) => {
            if (index === 0 || index === chapters.length - 1 || index % step === 0) {
                marks[index] = chapter.title.replace('第', '').replace('章', '')
            }
        })
    }

    // 虚拟滚动：可视区最多 MAX_VISIBLE_ROWS 行，超出只渲染可视行
    const virtualizer = useVirtualizer({
        count: chapters.length,
        getScrollElement: () => listRef.current,
        estimateSize: () => ROW_HEIGHT,
        overscan: 5,
    })

    // 展开列表时自动滚动到当前章节
    useEffect(() => {
        if (listOpen && selectedIndex >= 0) {
            virtualizer.scrollToIndex(selectedIndex, { align: 'center' })
        }
    }, [listOpen, selectedIndex, virtualizer])

    if (chapters.length === 0) {
        return null
    }

    return (
        <div className="timeline-slider-container">
            {/* 头部：展开/收起 + 范围（全书 / 某章） */}
            <div className="timeline-header">
                <button
                    className="timeline-toggle"
                    onClick={() => setListOpen((v) => !v)}
                    disabled={loading}
                >
                    <Calendar className="timeline-icon" size={15} />
                    <span>时间轴</span>
                    <span className="timeline-count">{chapters.length} 章</span>
                    <ChevronDown
                        className={cn('timeline-chevron transition-transform', listOpen && 'rotate-180')}
                        size={14}
                    />
                </button>
                <div className="timeline-info">
                    <button
                        className={cn('timeline-scope', isWholeBook && 'is-active')}
                        onClick={() => onChapterChange('')}
                        disabled={loading}
                        title="不筛选章节，读整本书的投影"
                    >
                        全书
                    </button>
                    <span className="current-chapter">
                        {currentChapter ? currentChapter.title : '（无章节可筛）'}
                    </span>
                    <span className="node-count">{eventCount} 个事件</span>
                </div>
            </div>

            <div className="timeline-slider">
                <Slider
                    min={0}
                    max={chapters.length - 1}
                    value={selectedIndex >= 0 ? selectedIndex : 0}
                    marks={marks}
                    step={1}
                    tooltip={{
                        formatter: (value: number | undefined) => {
                            const chapter = chapters[value || 0]
                            return chapter ? chapter.title : ''
                        }
                    }}
                    onChange={(value: number) => {
                        if (!loading) {
                            onChapterChange(chapters[value].chapter_id)
                        }
                    }}
                    disabled={loading}
                />
            </div>

            {/* 章节列表（虚拟滚动）：可视区最多 MAX_VISIBLE_ROWS 行，超出虚拟化 */}
            {listOpen && (
                <div
                    ref={listRef}
                    className="timeline-chapter-list"
                    style={{ maxHeight: MAX_VISIBLE_ROWS * ROW_HEIGHT }}
                >
                    <div style={{ height: virtualizer.getTotalSize(), position: 'relative' }}>
                        {virtualizer.getVirtualItems().map((vi) => {
                            const chapter = chapters[vi.index]
                            const isActive = chapter.chapter_id === selectedChapter
                            return (
                                <button
                                    key={chapter.chapter_id}
                                    className={cn(
                                        'timeline-chapter-row',
                                        isActive && 'is-active'
                                    )}
                                    style={{
                                        position: 'absolute',
                                        top: 0,
                                        left: 0,
                                        width: '100%',
                                        height: vi.size,
                                        transform: `translateY(${vi.start}px)`,
                                    }}
                                    onClick={() => {
                                        onChapterChange(chapter.chapter_id)
                                        setListOpen(false)
                                    }}
                                >
                                    <span className="timeline-row-index">{vi.index + 1}</span>
                                    <span className="timeline-row-title">{chapter.title}</span>
                                    <span className="timeline-row-count">{chapter.node_count} 事件</span>
                                </button>
                            )
                        })}
                    </div>
                </div>
            )}

            {loading && (
                <div className="timeline-loading">
                    <span className="loading-spinner">⏳</span>
                    <span>加载中...</span>
                </div>
            )}
        </div>
    )
}
