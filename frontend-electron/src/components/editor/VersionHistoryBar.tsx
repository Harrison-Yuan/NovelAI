/**
 * 章节版本历史切换栏
 *
 * 点击「N 个版本」按钮向上弹出版本菜单浮窗
 * 可点击切换到任意历史版本或回到当前版本
 */

import { useState, useEffect, useCallback, useRef } from 'react'
import { useNovelStore } from '@/stores/novel.store'
import { projectApi } from '@/api/project.api'
import { DiffViewer } from '@/components/editor/DiffViewer'

interface VersionInfo {
  version: number
  timestamp: string
  source: string
  word_count?: number
}

interface DiffViewState {
  version: number
  fromVersion: number | null
  diffText: string
}

interface VersionHistoryBarProps {
  onPreviewContent?: (content: string | null) => void
  refreshKey?: number // 变化时刷新版本列表
}

export function VersionHistoryBar({ onPreviewContent, refreshKey }: VersionHistoryBarProps) {
  const { currentChapter } = useNovelStore()
  const [versions, setVersions] = useState<VersionInfo[]>([])
  const [isMenuOpen, setIsMenuOpen] = useState(false)
  const [activeVersion, setActiveVersion] = useState<number | null>(null)
  const [isLoading, setIsLoading] = useState(false)
  const [diffView, setDiffView] = useState<DiffViewState | null>(null)
  const menuRef = useRef<HTMLDivElement>(null)
  const btnRef = useRef<HTMLButtonElement>(null)
  const diffPanelRef = useRef<HTMLDivElement>(null)

  // 🔥 用 ref 稳定 callback 引用，避免 useEffect 循环触发
  const onPreviewRef = useRef(onPreviewContent)
  onPreviewRef.current = onPreviewContent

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

  // 章节切换时重置
  useEffect(() => {
    setActiveVersion(null)
    setIsMenuOpen(false)
    setDiffView(null)
    onPreviewRef.current?.(null)
    loadVersions()
  }, [currentChapter?.id, loadVersions])

  // 🔥 refreshKey 变化时仅刷新版本列表（不重置预览状态）
  useEffect(() => {
    if (refreshKey !== undefined && refreshKey > 0) {
      loadVersions()
    }
  }, [refreshKey, loadVersions])

  // 点击外部关闭菜单
  useEffect(() => {
    if (!isMenuOpen && !diffView) return
    const handleClickOutside = (e: MouseEvent) => {
      const target = e.target as Node
      if (
        menuRef.current &&
        !menuRef.current.contains(target) &&
        btnRef.current &&
        !btnRef.current.contains(target) &&
        diffPanelRef.current &&
        !diffPanelRef.current.contains(target)
      ) {
        setIsMenuOpen(false)
        setDiffView(null)
      }
    }
    document.addEventListener('mousedown', handleClickOutside)
    return () => document.removeEventListener('mousedown', handleClickOutside)
  }, [isMenuOpen, diffView])

  // 选择版本
  const handleSelectVersion = async (version: number) => {
    if (!currentChapter?.id || isLoading) return

    setIsLoading(true)
    try {
      const res = await projectApi.getChapterVersionContent(currentChapter.id, version)
      if (res.success) {
        setActiveVersion(version)
        setDiffView(null)
        onPreviewContent?.(res.content)
        setIsMenuOpen(false)
      }
    } catch (err) {
      console.error('[VersionHistory] 加载版本内容失败:', err)
    } finally {
      setIsLoading(false)
    }
  }

  // 查看某版本相对上一版本的差异
  const handleShowDiff = async (version: number) => {
    if (!currentChapter?.id || isLoading) return

    setIsLoading(true)
    try {
      const res = await projectApi.getChapterVersionDiff(currentChapter.id, version)
      if (res.success) {
        setDiffView({
          version,
          fromVersion: res.from_version ?? null,
          diffText: res.diff || '',
        })
      }
    } catch (err) {
      console.error('[VersionHistory] 加载版本差异失败:', err)
    } finally {
      setIsLoading(false)
    }
  }

  // 回到当前版本
  const handleBackToCurrent = () => {
    setActiveVersion(null)
    setDiffView(null)
    onPreviewContent?.(null)
    setIsMenuOpen(false)
  }

  // 格式化时间
  const formatTime = (timestamp: string) => {
    try {
      const date = new Date(Number(timestamp) * 1000)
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
      return ''
    }
  }

  // 来源标签
  const sourceLabel = (source: string) => {
    const labels: Record<string, { text: string; color: string }> = {
      pre_write_backup: { text: 'AI写入前', color: 'text-purple-500' },
      manual_save: { text: '手动保存', color: 'text-blue-500' },
      user_edit: { text: '自动保存', color: 'text-gray-400' },
      pre_rollback: { text: '回滚前', color: 'text-amber-500' },
      pre_polish: { text: '润色前', color: 'text-green-500' },
    }
    return labels[source] || { text: source || '未知', color: 'text-gray-400' }
  }

  if (versions.length === 0) return null

  return (
    <div className="relative">
      {/* 触发按钮 */}
      <button
        ref={btnRef}
        onClick={() => setIsMenuOpen(!isMenuOpen)}
        className={`
          flex items-center gap-1 px-2 py-0.5 rounded text-xs transition-colors
          ${
            activeVersion !== null
              ? 'bg-amber-100 text-amber-700 dark:bg-amber-900/30 dark:text-amber-400'
              : isMenuOpen
                ? 'bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-400'
                : 'hover:bg-gray-100 dark:hover:bg-gray-700 text-gray-500'
          }
        `}
      >
        <svg
          className="w-3 h-3"
          fill="none"
          viewBox="0 0 24 24"
          stroke="currentColor"
          strokeWidth={2}
        >
          <path
            strokeLinecap="round"
            strokeLinejoin="round"
            d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z"
          />
        </svg>
        <span>{activeVersion !== null ? `v${activeVersion}` : '当前版本'}</span>
        <svg
          className={`w-3 h-3 transition-transform ${isMenuOpen ? '' : 'rotate-180'}`}
          fill="none"
          viewBox="0 0 24 24"
          stroke="currentColor"
          strokeWidth={2}
        >
          <path strokeLinecap="round" strokeLinejoin="round" d="M5 15l7-7 7 7" />
        </svg>
      </button>

      {/* 向上弹出的版本菜单 */}
      {isMenuOpen && (
        <div
          ref={menuRef}
          className="absolute bottom-full left-0 z-50 mb-2 w-64 overflow-hidden rounded-lg border border-line-1 bg-surface-1 shadow-apple"
          style={{ maxHeight: '320px' }}
        >
          {/* 菜单头部 */}
          <div className="border-b border-line-1 bg-surface-2 px-3 py-2 text-xs font-medium text-ink-secondary">
            版本历史
          </div>

          {/* 版本列表（可滚动） */}
          <div className="overflow-y-auto" style={{ maxHeight: '268px' }}>
            {/* 当前版本 */}
            <button
              onClick={handleBackToCurrent}
              className={`
                w-full flex items-center gap-3 px-3 py-2.5 text-left text-[13px] transition-colors
                border-b border-line-1
                ${
                  activeVersion === null
                    ? 'bg-brand/10 text-brand'
                    : 'hover:bg-surface-2 text-ink-primary'
                }
              `}
            >
              <div
                className={`w-2 h-2 rounded-full flex-shrink-0 ${activeVersion === null ? 'bg-brand' : 'bg-ink-tertiary/40'}`}
              />
              <div className="flex-1 min-w-0">
                <div className="font-medium">当前版本</div>
                <div className="text-xs text-ink-tertiary">最新编辑内容</div>
              </div>
              {activeVersion === null && <span className="text-xs text-brand">✓</span>}
            </button>

            {/* 历史版本（从新到旧） */}
            {[...versions].reverse().map((v) => {
              const src = sourceLabel(v.source)
              return (
                <div
                  key={v.version}
                  className={`
                    w-full flex items-center gap-2 px-3 py-2.5 text-[13px] transition-colors
                    border-b border-line-1 last:border-0
                    ${activeVersion === v.version ? 'bg-brand/10' : 'hover:bg-surface-2'}
                  `}
                >
                  <button
                    onClick={() => handleSelectVersion(v.version)}
                    disabled={isLoading}
                    className="flex-1 min-w-0 flex items-center gap-3 text-left"
                  >
                    <div
                      className={`w-2 h-2 rounded-full flex-shrink-0 ${activeVersion === v.version ? 'bg-brand' : 'bg-ink-tertiary/40'}`}
                    />
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="font-medium text-ink-primary">v{v.version}</span>
                        <span className={`text-xs ${src.color}`}>{src.text}</span>
                      </div>
                      <div className="flex items-center gap-2 text-xs text-ink-tertiary">
                        <span>{formatTime(v.timestamp)}</span>
                        {v.word_count !== undefined && (
                          <span>{v.word_count.toLocaleString()} 字</span>
                        )}
                      </div>
                    </div>
                    {activeVersion === v.version && (
                      <span className="text-xs text-brand flex-shrink-0">预览中</span>
                    )}
                  </button>
                  <button
                    onClick={() => handleShowDiff(v.version)}
                    disabled={isLoading}
                    title="查看与上一版本的差异"
                    className="flex-shrink-0 p-1.5 rounded text-ink-tertiary hover:text-brand hover:bg-brand/10 transition-colors"
                  >
                    <svg
                      className="w-3.5 h-3.5"
                      fill="none"
                      viewBox="0 0 24 24"
                      stroke="currentColor"
                      strokeWidth={2}
                    >
                      <path
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        d="M8 7l-4 5 4 5m8-10l4 5-4 5M13 5l-2 14"
                      />
                    </svg>
                  </button>
                </div>
              )
            })}
          </div>
        </div>
      )}

      {/* 版本差异查看面板 */}
      {diffView && (
        <div ref={diffPanelRef}>
          <DiffViewer
            title={`v${diffView.version}${diffView.fromVersion ? ` vs v${diffView.fromVersion}` : '（初始版本）'}`}
            diffText={diffView.diffText}
            onClose={() => setDiffView(null)}
          />
        </div>
      )}
    </div>
  )
}
