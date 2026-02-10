import { Slider } from 'antd'
import { Calendar } from 'lucide-react'
import './TimelineSlider.css'

interface Chapter {
    chapter_id: string
    title: string
    node_count: number
}

interface TimelineSliderProps {
    chapters: Chapter[]
    selectedChapter: string
    onChapterChange: (chapterId: string) => void
    loading?: boolean
}

export function TimelineSlider({
    chapters,
    selectedChapter,
    onChapterChange,
    loading = false
}: TimelineSliderProps) {
    if (chapters.length === 0) {
        return null
    }

    const selectedIndex = chapters.findIndex(c => c.chapter_id === selectedChapter)
    const currentChapter = chapters[selectedIndex] || chapters[0]

    const marks: Record<number, string> = {}
    chapters.forEach((chapter, index) => {
        // 只在关键位置显示标记
        if (index === 0 || index === chapters.length - 1 || index % 5 === 0) {
            marks[index] = chapter.title.replace('第', '').replace('章', '')
        }
    })

    return (
        <div className="timeline-slider-container">
            <div className="timeline-header">
                <div className="timeline-title">
                    <Calendar className="timeline-icon" size={16} />
                    <span>时间轴</span>
                </div>
                <div className="timeline-info">
                    <span className="current-chapter">{currentChapter.title}</span>
                    <span className="node-count">
                        {currentChapter.node_count} 个节点
                    </span>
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

            {loading && (
                <div className="timeline-loading">
                    <span className="loading-spinner">⏳</span>
                    <span>加载中...</span>
                </div>
            )}
        </div>
    )
}
