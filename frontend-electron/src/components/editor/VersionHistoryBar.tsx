/**
 * 章节版本历史切换栏
 * 
 * 嵌入 NovelEditor 底部状态栏，提供版本浏览功能。
 * - 默认折叠：显示版本数
 * - 展开后：横向版本列表，点击切换只读预览
 * - 点击「回到当前」恢复编辑
 */

import { useState, useEffect, useCallback } from 'react'
import { useNovelStore } from '@/stores/novel.store'
import { projectApi } from '@/api/project.api'

interface VersionInfo {
    version: number
    timestamp: string
    source: string
    word_count?: number
}

interface VersionHistoryBarProps {
    /** 当预览版本内容时的回调 */
    onPreviewContent?: (content: string | null) => void
}

export function VersionHistoryBar({ onPreviewContent }: VersionHistoryBarProps) {
    const { currentChapter } = useNovelStore()
    const [versions, setVersions] = useState<VersionInfo[]>([])
    const [isExpanded, setIsExpanded] = useState(false)
    const [activeVersion, setActiveVersion] = useState<number | null>(null)
    const [isLoading, setIsLoading] = useState(false)

    // 加载版本列表
    const loadVersions = useCallback(async () => {
        if (!currentChapter?.id) return
        try {
            const res = await projectApi.getChapterVersions(currentChapter.id)
            if (res.success) {
                setVersions(res.versions || [])
            }
        } catch (err) {
            console.error('[VersionHistory] 加载版本失败:', err)
            setVersions([])
        }
    }, [currentChapter?.id])

    // 章节切换时加载版本列表
    useEffect(() => {
        setActiveVersion(null)
        setIsExpanded(false)
        onPreviewContent?.(null)
        loadVersions()
    }, [currentChapter?.id, loadVersions, onPreviewContent])

    // 点击版本：加载该版本内容进行只读预览
    const handleSelectVersion = async (version: number) => {
        if (!currentChapter?.id || isLoading) return

        if (activeVersion === version) {
            // 再次点击同一版本 → 取消预览
            setActiveVersion(null)
            onPreviewContent?.(null)
            return
        }

        setIsLoading(true)
        try {
            const res = await projectApi.getChapterVersionContent(currentChapter.id, version)
            if (res.success) {
                setActiveVersion(version)
                onPreviewContent?.(res.content)
            }
        } catch (err) {
            console.error('[VersionHistory] 加载版本内容失败:', err)
        } finally {
            setIsLoading(false)
        }
    }

    // 回到当前版本
    const handleBackToCurrent = () => {
        setActiveVersion(null)
        onPreviewContent?.(null)
    }

    // 格式化时间
    const formatTime = (timestamp: string) => {
        try {
            const date = new Date(timestamp)
            const now = new Date()
            const diffMs = now.getTime() - date.getTime()
            const diffMins = Math.floor(diffMs / 60000)
            const diffHours = Math.floor(diffMs / 3600000)
            const diffDays = Math.floor(diffMs / 86400000)

            if (diffMins < 1) return '刚刚'
            if (diffMins < 60) return `${diffMins}分钟前`
            if (diffHours < 24) return `${diffHours}小时前`
            if (diffDays < 7) return `${diffDays}天前`
            return date.toLocaleDateString('zh-CN', { month: 'short', day: 'numeric' })
        } catch {
            return timestamp
        }
    }

    // 来源标签
    const sourceLabel = (source: string) => {
        const labels: Record<string, string> = {
            'pre_write_backup': '写入前',
            'manual': '手动',
            'auto': '自动',
        }
        return labels[source] || source
    }

    if (versions.length === 0) return null

    return (
        <div className="flex items-center gap-2">
            {/* 折叠状态：显示版本数量 */}
            <button
                onClick={() => setIsExpanded(!isExpanded)}
                className={`
          flex items-center gap-1 px-2 py-0.5 rounded text-xs transition-colors
          ${isExpanded
                        ? 'bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-400'
                        : 'hover:bg-gray-100 dark:hover:bg-gray-700 text-gray-500'
                    }
        `}
                title="展开/折叠版本历史"
            >
                <svg className="w-3 h-3" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                    <path strokeLinecap="round" strokeLinejoin="round" d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z" />
                </svg>
                <span>{versions.length} 个版本</span>
                <svg
                    className={`w-3 h-3 transition-transform ${isExpanded ? 'rotate-180' : ''}`}
                    fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}
                >
                    <path strokeLinecap="round" strokeLinejoin="round" d="M19 9l-7 7-7-7" />
                </svg>
            </button>

            {/* 展开状态：版本列表 */}
            {isExpanded && (
                <div className="flex items-center gap-1 overflow-x-auto max-w-[500px]">
                    {/* 当前预览中 → 显示回到当前按钮 */}
                    {activeVersion !== null && (
                        <button
                            onClick={handleBackToCurrent}
                            className="flex-shrink-0 px-2 py-0.5 rounded text-xs bg-green-100 text-green-700 hover:bg-green-200 dark:bg-green-900/30 dark:text-green-400 dark:hover:bg-green-900/50 transition-colors"
                        >
                            ✦ 当前版本
                        </button>
                    )}

                    {/* 版本按钮（从新到旧） */}
                    {[...versions].reverse().map((v) => (
                        <button
                            key={v.version}
                            onClick={() => handleSelectVersion(v.version)}
                            disabled={isLoading}
                            className={`
                flex-shrink-0 px-2 py-0.5 rounded text-xs transition-colors
                ${activeVersion === v.version
                                    ? 'bg-blue-500 text-white'
                                    : 'bg-gray-100 text-gray-600 hover:bg-gray-200 dark:bg-gray-700 dark:text-gray-400 dark:hover:bg-gray-600'
                                }
                ${isLoading ? 'opacity-50 cursor-wait' : 'cursor-pointer'}
              `}
                            title={`${sourceLabel(v.source)} · ${formatTime(v.timestamp)}${v.word_count ? ` · ${v.word_count}字` : ''}`}
                        >
                            v{v.version}
                        </button>
                    ))}
                </div>
            )}

            {/* 预览提示 */}
            {activeVersion !== null && (
                <span className="text-xs text-amber-600 dark:text-amber-400 flex items-center gap-1">
                    <svg className="w-3 h-3" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                        <path strokeLinecap="round" strokeLinejoin="round" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
                        <path strokeLinecap="round" strokeLinejoin="round" d="M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z" />
                    </svg>
                    预览 v{activeVersion}（只读）
                </span>
            )}
        </div>
    )
}
