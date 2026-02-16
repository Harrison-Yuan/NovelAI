/**
 * 结果链接卡片组件
 * 
 * 在聊天消息中显示为可点击的结果文件链接。
 * 点击后弹出 ResultModal 展示完整 Markdown 内容。
 */

import { useState } from 'react'
import { FileText, ChevronRight } from 'lucide-react'
import type { ResultRef } from '@/types/chat.types'
import { ResultModal } from './ResultModal'
import './result-card.css'

// 类型标签映射
const TYPE_LABELS: Record<string, { text: string; icon: string }> = {
    query_result: { text: '查询结果', icon: '🔍' },
    chapter_draft: { text: '章节草稿', icon: '📝' },
    analysis: { text: '分析报告', icon: '📊' },
    outline: { text: '大纲', icon: '📋' },
    consistency_check: { text: '一致性检查', icon: '✅' },
}

interface ResultCardProps {
    result: ResultRef
}

export function ResultCard({ result }: ResultCardProps) {
    const [isModalOpen, setIsModalOpen] = useState(false)

    const wordCountStr = result.word_count >= 1000
        ? `${(result.word_count / 1000).toFixed(1)}K 字`
        : `${result.word_count} 字`

    return (
        <>
            <button
                className="result-card"
                onClick={() => setIsModalOpen(true)}
            >
                <div className="result-card__icon">
                    <FileText className="result-card__file-icon" />
                </div>
                <div className="result-card__body">
                    <div className="result-card__header">
                        <span className="result-card__title">{result.title}</span>
                        <span className="result-card__badge">{wordCountStr}</span>
                    </div>
                    <div className="result-card__preview">
                        {result.preview}
                    </div>
                </div>
                <div className="result-card__action">
                    <ChevronRight className="result-card__chevron" />
                </div>
            </button>

            {isModalOpen && (
                <ResultModal
                    resultId={result.result_id}
                    sessionId={result.session_id}
                    title={result.title}
                    onClose={() => setIsModalOpen(false)}
                />
            )}
        </>
    )
}

/**
 * 结果卡片列表 — 在聊天消息中渲染多个结果
 */
interface ResultCardListProps {
    results: ResultRef[]
}

export function ResultCardList({ results }: ResultCardListProps) {
    if (!results || results.length === 0) return null

    return (
        <div className="result-card-list">
            {results.map((result) => (
                <ResultCard key={result.result_id} result={result} />
            ))}
        </div>
    )
}
