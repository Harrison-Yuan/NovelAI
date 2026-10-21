/**
 * 章节版本历史切换栏
 *
 * 状态栏上的「当前版本」入口 → 向上弹出版本菜单：
 * - 切换到任意历史版本预览，或回到当前版本
 * - 每一版可看"相对上一版的差异"
 * - 可看"当前正文 vs 某一版"（未成版的改动也是改动，别只比对已成版的）
 * - **退回这一版**：回撤的出口。退回前系统先把当前稿存一版，所以这一步可逆
 * - **定稿**：把现在这一版钉住，从此不参与任何淘汰（列表可按「定稿 / 全部」分层看）
 * - 给某一版写标记与说明：一版只有"时间 + 来源 + 字数"，三天后挑不出要的那版
 * - 没有差异时按后端 reason 说清是哪一种事实，绝不统一显示成"初始版本"
 */

import { useState, useEffect, useCallback, useRef } from 'react'
import { useNovelStore } from '@/stores/novel.store'
import { projectApi, type VersionDiffResult } from '@/api/project.api'
import { DiffViewer } from '@/components/editor/DiffViewer'
import { confirmDialog } from '@/components/ui/feedback'
import { toast } from '@/stores/toast.store'

interface VersionInfo {
  version: number
  timestamp: string
  source: string
  word_count?: number
  /** 作者写的标记（tag 的路子）与说明（commit message 的路子）；系统不代填 */
  label?: string
  note?: string
  /** 保护位（定稿）。与 label 各存各的：改名字不会解除保护 */
  pinned?: boolean
}

// 与后端 ChapterVersionManager.MAX_LABEL_CHARS / MAX_NOTE_CHARS / PINNED_MAX 同值
const MAX_LABEL_CHARS = 20
const MAX_NOTE_CHARS = 200
const PINNED_MAX = 30

interface DiffViewState {
  /** 面板标题：说清"谁 vs 谁"。标题写 v3 vs v2 而内容写"初始版本"就是自相矛盾 */
  title: string
  diffText: string
  reason: VersionDiffResult['reason']
  stats: VersionDiffResult['stats']
}

interface VersionHistoryBarProps {
  onPreviewContent?: (content: string | null) => void
  refreshKey?: number // 变化时刷新版本列表
  /** 取编辑器当前正文（含尚未成版的改动），用于"正文 vs 某版"的差异 */
  getCurrentContent?: () => string | null
}

/** 差异面板的标题：说清"谁 vs 谁" */
function diffTitle(res: VersionDiffResult): string {
  const mine = `v${res.version}`
  return res.from_version !== null ? `${mine} vs v${res.from_version}` : `${mine}（无上一版）`
}

/** 失败原因：后端的 detail 是给作者看的人话（版本不存在、说明超长），优先用它。
 *  结构化 detail（如 pinned_limit）带 message 字段，读它而不是读整个对象 */
function errorText(err: unknown): string {
  const detail = (err as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail
  if (typeof detail === 'string') return detail
  const message = (detail as { message?: string } | undefined)?.message
  return message || '操作失败，请重试'
}

export function VersionHistoryBar({
  onPreviewContent,
  refreshKey,
  getCurrentContent,
}: VersionHistoryBarProps) {
  const { currentChapter } = useNovelStore()
  const [versions, setVersions] = useState<VersionInfo[]>([])
  const [isMenuOpen, setIsMenuOpen] = useState(false)
  const [activeVersion, setActiveVersion] = useState<number | null>(null)
  const [isLoading, setIsLoading] = useState(false)
  const [diffView, setDiffView] = useState<DiffViewState | null>(null)
  /** 正在标注的那一版（null = 没有编辑框摊开） */
  const [editing, setEditing] = useState<{ version: number; label: string; note: string } | null>(
    null
  )
  const [isSavingMeta, setIsSavingMeta] = useState(false)
  /** 定稿的命名框（null = 没摊开）。留空 = 不写标记，列表里显示派生的「定稿 #N」 */
  const [finalizing, setFinalizing] = useState(false)
  const [finalLabel, setFinalLabel] = useState('')
  const [isFinalizing, setIsFinalizing] = useState(false)
  /** 列表分层：true = 只看定稿 */
  const [onlyPinned, setOnlyPinned] = useState(false)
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
    setEditing(null)
    setFinalizing(false)
    setFinalLabel('')
    setOnlyPinned(false)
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
        // 摊开的标注框、定稿框跟着菜单一起收：下次打开不该莫名带着上次没提交的半截字
        setEditing(null)
        setFinalizing(false)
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
          title: diffTitle(res),
          diffText: res.diff,
          reason: res.reason,
          stats: res.stats,
        })
      }
    } catch (err) {
      console.error('[VersionHistory] 加载版本差异失败:', err)
    } finally {
      setIsLoading(false)
    }
  }

  // 当前正文 vs 某一版（预览中那一版，否则最新一版）
  const handleDiffVsCurrent = async () => {
    const base = activeVersion ?? versions[versions.length - 1]?.version
    if (!currentChapter?.id || isLoading || base === undefined) return

    const content = getCurrentContent?.()
    if (content === null || content === undefined) return

    setIsLoading(true)
    try {
      const res = await projectApi.diffChapterVersionAgainstContent(
        currentChapter.id,
        base,
        content
      )
      if (res.success) {
        setDiffView({
          title: `当前正文 vs v${base}`,
          diffText: res.diff,
          reason: res.reason,
          stats: res.stats,
        })
      }
    } catch (err) {
      console.error('[VersionHistory] 加载正文差异失败:', err)
    } finally {
      setIsLoading(false)
    }
  }

  // 回到当前版本
  const handleBackToCurrent = () => {
    setActiveVersion(null)
    setDiffView(null)
    setEditing(null)
    onPreviewContent?.(null)
    setIsMenuOpen(false)
  }

  /**
   * 把编辑器里未落盘的改动冲干净。
   *
   * 后端读的永远是**磁盘上那份**：不 flush，作者正在敲的那几句话既进不了快照、
   * 又会在随后的重读里被抹掉。返回 false = 没冲干净，调用方必须收手，
   * 不能带着未落盘的改动去退回或定稿（那是要落盘的动作，不是预览）。
   */
  const flushDraft = useCallback(async (chapterId: string) => {
    const store = useNovelStore.getState()
    if (!store.dirtyChapterIds[chapterId]) return true
    await store.saveChapterNow(chapterId)
    return !useNovelStore.getState().dirtyChapterIds[chapterId]
  }, [])

  /**
   * 退回某一版。
   *
   * 发请求前必须先把编辑器里未落盘的改动冲出去：后端存的"当前稿"是**磁盘上那份**，
   * 而编辑器 3 秒才防抖落盘一次。冲不干净就直接收手，不带着未落盘的改动往下走。
   */
  const handleRollback = async (version: number) => {
    const chapterId = currentChapter?.id
    if (!chapterId || isLoading) return

    const target = versions.find((v) => v.version === version)
    const ok = await confirmDialog({
      title: `退回 v${version}`,
      message:
        `编辑器里的正文会被 v${version}` +
        `${target ? `（${sourceLabel(target.source).text} · ${formatTime(target.timestamp)}）` : ''}替换。\n\n` +
        '当前这稿不会丢：退回前系统会先把现在这份存成一版，退错了可以在这里再退回去。',
      confirmText: '退回这一版',
    })
    if (!ok) return

    setIsLoading(true)
    try {
      if (!(await flushDraft(chapterId))) {
        toast.error('未保存的改动没能落盘，先按 ⌘S 保存再退回')
        return
      }

      const res = await projectApi.rollbackChapter(chapterId, version)
      if (res.success) {
        setActiveVersion(null)
        setDiffView(null)
        setEditing(null)
        setIsMenuOpen(false)
        // 传 null = 退出预览并从磁盘重读：退回后的正文由此进编辑器
        onPreviewContent?.(null)
        await loadVersions()
        toast.success(
          res.saved_current_version
            ? `已退回 v${version}，退回前那稿存为 v${res.saved_current_version}`
            : `已退回 v${version}`
        )
      }
    } catch (err) {
      console.error('[VersionHistory] 退回失败:', err)
      toast.error(errorText(err))
    } finally {
      setIsLoading(false)
    }
  }

  const handleSaveAnnotation = async () => {
    if (!currentChapter?.id || !editing || isSavingMeta) return

    setIsSavingMeta(true)
    try {
      const res = await projectApi.annotateChapterVersion(
        currentChapter.id,
        editing.version,
        { label: editing.label, note: editing.note }
      )
      if (res.success) {
        // 用后端回来的值回写：它才是 strip 之后真正存下来的那份
        setVersions((prev) =>
          prev.map((v) =>
            v.version === editing.version ? { ...v, label: res.label, note: res.note } : v
          )
        )
        setEditing(null)
      }
    } catch (err) {
      console.error('[VersionHistory] 标注版本失败:', err)
      toast.error(errorText(err))
    } finally {
      setIsSavingMeta(false)
    }
  }

  /**
   * 定稿：把现在这一版钉住。
   *
   * 与"保存"的区别只在淘汰：保存下来的快照照样会随时间衰减、被后来的改动挤出名额，
   * 钉住的那一版则完全不参与淘汰。所以这一步是给"上个月那版才是对的"留一张长期票。
   * 必须先 flush —— 后端钉的是磁盘上那份，带着未落盘的改动定稿，定的就不是作者
   * 眼前这一版。名额满了后端会 409（它不会替作者丢一个旧的定稿）。
   */
  const handleFinalize = async () => {
    const chapterId = currentChapter?.id
    if (!chapterId || isFinalizing) return

    setIsFinalizing(true)
    try {
      if (!(await flushDraft(chapterId))) {
        toast.error('未保存的改动没能落盘，先按 ⌘S 保存再定稿')
        return
      }
      const res = await projectApi.finalizeChapter(chapterId, finalLabel.trim())
      if (res.success) {
        setFinalizing(false)
        setFinalLabel('')
        await loadVersions()
        toast.success(
          res.reused
            ? `已定稿 v${res.version}（与刚保存的那版相同，没有重复留档）`
            : `已定稿 v${res.version}，这一版不会被淘汰`
        )
      }
    } catch (err) {
      console.error('[VersionHistory] 定稿失败:', err)
      toast.error(errorText(err))
      // 走到这里之前已经先落过盘（可能因此多了一版），失败也要让列表回到真相上
      await loadVersions()
    } finally {
      setIsFinalizing(false)
    }
  }

  /** 解钉：取消保护是一个"会让某一版重新可能消失"的动作，必须二次确认 */
  const handleUnpin = async (version: number) => {
    if (!currentChapter?.id || isLoading) return
    const ok = await confirmDialog({
      title: `取消 v${version} 的定稿`,
      message:
        '取消之后这一版重新参与淘汰：作者继续改稿、AI 继续改写，它迟早会从历史里消失。\n\n' +
        '（只是取消保护，那一版的正文和作者写的标记都不动。）',
      confirmText: '取消定稿',
    })
    if (!ok) return

    setIsLoading(true)
    try {
      const res = await projectApi.annotateChapterVersion(currentChapter.id, version, {
        pinned: false,
      })
      if (res.success) {
        await loadVersions()
        toast.success(`已取消 v${version} 的定稿`)
      }
    } catch (err) {
      console.error('[VersionHistory] 取消定稿失败:', err)
      toast.error(errorText(err))
    } finally {
      setIsLoading(false)
    }
  }

  /** 事后认领：在历史列表里把某一版直接钉住（与「定稿」同一件事，只是对象是旧版） */
  const handlePin = async (version: number) => {
    if (!currentChapter?.id || isLoading) return

    setIsLoading(true)
    try {
      const res = await projectApi.annotateChapterVersion(currentChapter.id, version, {
        pinned: true,
      })
      if (res.success) {
        await loadVersions()
        toast.success(`v${version} 已定稿，这一版不会被淘汰`)
      }
    } catch (err) {
      console.error('[VersionHistory] 定稿失败:', err)
      toast.error(errorText(err))
      // 失败很可能是这一版刚刚被淘汰（定稿那次写入自己就会触发衰减）：
      // 不刷新的话，列表会一直摆着一行点不动的旧数据
      await loadVersions()
    } finally {
      setIsLoading(false)
    }
  }

  // 格式化时间
  const formatTime = (timestamp: string) => {
    try {
      const date = new Date(Number(timestamp) * 1000)
      const now = new Date()
      const diffMs = now.getTime() - date.getTime()
      const diffMins = Math.floor(diffMs / 60000)
      const diffHours = Math.floor(diffMs / 3600000)
      const diffDays = Math.floor(diffMs / 86000000)

      if (diffMins < 1) return '刚刚'
      if (diffMins < 60) return `${diffMins}分钟前`
      if (diffHours < 24) return `${diffHours}小时前`
      if (diffDays < 7) return `${diffDays}天前`
      return date.toLocaleDateString('zh-CN', { month: 'short', day: 'numeric' })
    } catch {
      return ''
    }
  }

  // 来源标签。取值产地是后端的 `chapter_version_manager.VERSION_SOURCES`，
  // 两侧必须逐个对上（判据：test_release_gate.py::test_the_chapter_version_source_labels_reconcile_both_ways）
  // ⇒ 新增一档要同批改那一份元组与此处；只改一边都红。
  const sourceLabel = (source: string) => {
    const labels: Record<string, { text: string; color: string }> = {
      pre_write_backup: { text: 'AI写入前', color: 'text-purple-500' },
      pre_edit_backup: { text: 'AI编辑前', color: 'text-purple-500' },
      pre_accept: { text: '采纳AI前', color: 'text-purple-500' },
      created: { text: '新建时', color: 'text-indigo-500' },
      manual_save: { text: '手动保存', color: 'text-blue-500' },
      user_edit: { text: '自动保存', color: 'text-gray-400' },
      rename: { text: '改名前', color: 'text-cyan-600' },
      pre_rollback: { text: '退回前', color: 'text-amber-500' },
      finalized: { text: '定稿', color: 'text-emerald-600' },
    }
    // 兜底不是装饰：登记过但标签漏了的一档，印出英文代码名至少不撒谎；
    // 判据红的时候指的就是这一格该补。
    return labels[source] || { text: source || '未知', color: 'text-gray-400' }
  }

  const latestVersion = versions.length ? versions[versions.length - 1].version : null
  const hasVersions = versions.length > 0
  /** 钉住的版本按版本号升序 —— 「定稿 #N」的 N 由这里推导，不落盘（派生值不存第二份事实） */
  const pinnedVersions = versions.filter((v) => v.pinned)
  const finalizedCount = pinnedVersions.length
  const finalNameOf = (version: number) => {
    const idx = pinnedVersions.findIndex((v) => v.version === version)
    return idx < 0 ? '' : `定稿 #${idx + 1}`
  }
  /** 最后一个定稿之后又改了几版 —— 提醒"你手上的稿子已经不是定稿那一版了"，弱提示不是拦路 */
  const lastPinned = finalizedCount ? pinnedVersions[finalizedCount - 1].version : null
  const editsAfterFinal =
    lastPinned === null ? 0 : versions.filter((v) => v.version > lastPinned).length
  // 最后一个定稿被解掉时自动退回"全部版本"，不许出现一片空白
  const shownVersions = onlyPinned && pinnedVersions.length ? pinnedVersions : versions

  return (
    <div className="relative">
      {/* 触发按钮 —— 没有版本时也留在原地：入口消失等于功能消失 */}
      <button
        ref={btnRef}
        onClick={() => setIsMenuOpen(!isMenuOpen)}
        title={hasVersions ? '版本历史：预览、退回、定稿' : '还没有历史版本：每次保存与 AI 改写前会自动留一版'}
        className={`
          flex items-center gap-1 px-2 py-0.5 rounded text-xs transition-colors
          ${
            activeVersion !== null
              ? 'bg-amber-100 text-amber-700 dark:bg-amber-900/30 dark:text-amber-400'
              : isMenuOpen
                ? 'bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-400'
                : 'hover:bg-gray-100 dark:hover:bg-gray-700 text-gray-500'
          }
          ${!hasVersions && activeVersion === null ? 'opacity-60' : ''}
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
        <span>
          {activeVersion !== null
            ? `预览 v${activeVersion}`
            : hasVersions
              ? `当前版本 v${latestVersion} · ${versions.length} 版`
              : '无历史版本'}
        </span>
        {/* 定稿数常亮在入口上：作者随时知道"我这一章留了几个不会丢的版本"。
            后面那截是弱提示 —— 定稿之后又改了几版，说明手上这稿已经不是定稿那一版 */}
        {activeVersion === null && finalizedCount > 0 && (
          <span
            title={
              editsAfterFinal > 0
                ? `已定稿 ${finalizedCount} 版，${editsAfterFinal} 版是定稿之后又改的`
                : `已定稿 ${finalizedCount} 版`
            }
            className="flex items-center gap-0.5 text-emerald-600 dark:text-emerald-400"
          >
            <svg className="w-3 h-3" fill="currentColor" viewBox="0 0 24 24">
              <path d="M6 4a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v17l-6-3.6L6 21V4z" />
            </svg>
            {finalizedCount}
            {editsAfterFinal > 0 && (
              <span className="text-amber-600 dark:text-amber-400">· 又改 {editsAfterFinal} 版</span>
            )}
          </span>
        )}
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
          className="absolute bottom-full left-0 z-50 mb-2 w-80 overflow-hidden rounded-lg border border-line-1 bg-surface-1 shadow-apple"
          style={{ maxHeight: '440px' }}
        >
          {/* 菜单头部 */}
          <div className="flex items-center justify-between border-b border-line-1 bg-surface-2 px-3 py-2">
            <span className="text-xs font-medium text-ink-secondary">版本历史</span>
            <div className="flex items-center gap-1">
              {hasVersions && (
                <button
                  onClick={handleDiffVsCurrent}
                  disabled={isLoading || !getCurrentContent}
                  title={
                    getCurrentContent
                      ? `当前正文与 v${activeVersion ?? latestVersion} 的差异`
                      : '当前不可用'
                  }
                  className="rounded px-1.5 py-0.5 text-[11px] text-ink-tertiary transition-colors hover:bg-brand/10 hover:text-brand disabled:opacity-40"
                >
                  正文 vs v{activeVersion ?? latestVersion}
                </button>
              )}
              {/* 定稿入口：与"保存"的差别只在"这一版不许丢"，所以放在历史面板里而不是保存按钮旁。
                  预览某一版时按下去，钉住的却是"手上那份"—— 屏幕上看的和点头的对不上，
                  所以预览态直接禁用，退出预览再定。 */}
              <button
                onClick={() => {
                  setFinalizing(!finalizing)
                  setEditing(null)
                }}
                disabled={isFinalizing || activeVersion !== null}
                title={
                  activeVersion !== null
                    ? '正在预览历史版本，先回到当前版本再定稿'
                    : '把现在这一版钉住：不参与淘汰，随时退得回来'
                }
                className={`
                  rounded px-1.5 py-0.5 text-[11px] transition-colors disabled:opacity-40
                  ${
                    finalizing
                      ? 'bg-emerald-500/15 text-emerald-600 dark:text-emerald-400'
                      : 'text-ink-tertiary hover:bg-emerald-500/15 hover:text-emerald-600'
                  }
                `}
              >
                定稿
              </button>
            </div>
          </div>

          {/* 定稿命名：可空。留空时列表显示按钉住顺序推导的「定稿 #N」，后端不落这个派生值 */}
          {finalizing && (
            <div className="space-y-1.5 border-b border-line-1 bg-surface-2 px-3 py-2">
              <div className="text-[11px] text-ink-tertiary">
                钉住编辑器里现在这一版（未保存的改动会先落盘），它不再随时间被淘汰。
                {finalizedCount >= PINNED_MAX && ` 本章 ${PINNED_MAX} 个定稿名额已用满。`}
              </div>
              <div className="flex items-center gap-1.5">
                <input
                  value={finalLabel}
                  maxLength={MAX_LABEL_CHARS}
                  autoFocus
                  placeholder={`给这一版起个名（${MAX_LABEL_CHARS} 字内，可留空）`}
                  onChange={(e) => setFinalLabel(e.target.value)}
                  onKeyDown={(e) => {
                    // IME 组合态按 Enter 是上屏候选词，不该当成"定稿"
                    if (e.key === 'Enter' && !e.nativeEvent.isComposing) {
                      e.preventDefault()
                      void handleFinalize()
                    } else if (e.key === 'Escape') {
                      setFinalizing(false)
                    }
                  }}
                  className="flex-1 rounded border border-line-1 bg-surface-1 px-2 py-1 text-xs text-ink-primary focus:outline-none focus:ring-1 focus:ring-brand"
                />
                <button
                  onClick={() => void handleFinalize()}
                  disabled={isFinalizing}
                  className="flex-shrink-0 rounded bg-emerald-600 px-2 py-1 text-[11px] text-white transition-opacity disabled:opacity-50"
                >
                  {isFinalizing ? '定稿中…' : '定稿'}
                </button>
              </div>
            </div>
          )}

          {/* 分层：定稿是"作者点名要留的那些"，混在几十版流水里等于没有 */}
          {finalizedCount > 0 && (
            <div className="flex items-center gap-1 border-b border-line-1 px-3 py-1.5">
              {[
                { key: false, text: `全部版本 ${versions.length}` },
                { key: true, text: `定稿 ${finalizedCount}` },
              ].map((tab) => (
                <button
                  key={String(tab.key)}
                  onClick={() => setOnlyPinned(tab.key)}
                  className={`
                    rounded px-1.5 py-0.5 text-[11px] transition-colors
                    ${
                      onlyPinned === tab.key
                        ? 'bg-brand/10 text-brand'
                        : 'text-ink-tertiary hover:bg-surface-2'
                    }
                  `}
                >
                  {tab.text}
                </button>
              ))}
              {editsAfterFinal > 0 && !onlyPinned && (
                <span className="ml-auto text-[11px] text-ink-tertiary">
                  定稿后又改了 {editsAfterFinal} 版
                </span>
              )}
            </div>
          )}

          {/* 版本列表（可滚动） */}
          <div className="overflow-y-auto" style={{ maxHeight: '300px' }}>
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
                {/* 弱提示：定稿之后又改了几版，说明手上这稿已经不是点头那一版。
                    只说事实、不拦路 —— 继续改是常态，不是错误 */}
                <div className="text-xs text-ink-tertiary">
                  {editsAfterFinal > 0
                    ? `最新编辑内容 · ${finalNameOf(lastPinned ?? 0)} 之后又改了 ${editsAfterFinal} 版`
                    : '最新编辑内容'}
                </div>
              </div>
              {activeVersion === null && <span className="text-xs text-brand">✓</span>}
            </button>

            {!hasVersions && (
              <div className="px-3 py-4 text-xs text-ink-tertiary">
                还没有历史版本。手动保存（⌘S）、自动保存与每次 AI 改写之前，
                都会先存一份当时的全文。
              </div>
            )}

            {/* 历史版本（从新到旧；只看定稿时过滤掉其余那些） */}
            {[...shownVersions].reverse().map((v) => {
              const src = sourceLabel(v.source)
              const active = activeVersion === v.version
              return (
                <div key={v.version} className="border-b border-line-1 last:border-0">
                  <div
                    className={`
                      flex items-center gap-2 px-3 py-2.5 text-[13px] transition-colors
                      ${active ? 'bg-brand/10' : 'hover:bg-surface-2'}
                    `}
                  >
                    <button
                      onClick={() => handleSelectVersion(v.version)}
                      disabled={isLoading}
                      className="flex-1 min-w-0 flex items-center gap-2 text-left"
                    >
                      <div
                        className={`w-2 h-2 rounded-full flex-shrink-0 ${active ? 'bg-brand' : 'bg-ink-tertiary/40'}`}
                      />
                      <div className="flex-1 min-w-0">
                        <div className="flex items-center gap-2">
                          <span className="font-medium text-ink-primary flex-shrink-0">
                            v{v.version}
                          </span>
                          {/* 定稿序号是派生值：作者给过 label 就显示 label，没给就显示「定稿 #N」 */}
                          {v.pinned && (
                            <span
                              className="flex flex-shrink-0 items-center gap-0.5 rounded bg-emerald-500/15 px-1 text-[11px] text-emerald-600 dark:text-emerald-400"
                              title="这一版已定稿，不参与淘汰"
                            >
                              <svg className="h-2.5 w-2.5" fill="currentColor" viewBox="0 0 24 24">
                                <path d="M6 4a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v17l-6-3.6L6 21V4z" />
                              </svg>
                              {v.label || finalNameOf(v.version)}
                            </span>
                          )}
                          <span className={`text-xs flex-shrink-0 ${src.color}`}>{src.text}</span>
                          {!v.pinned && v.label && (
                            <span
                              className="truncate rounded bg-amber-500/15 px-1.5 text-[11px] text-amber-700 dark:text-amber-400"
                              title={`标记：${v.label}`}
                            >
                              {v.label}
                            </span>
                          )}
                        </div>
                        <div className="flex items-center gap-2 text-xs text-ink-tertiary">
                          <span>{formatTime(v.timestamp)}</span>
                          {v.word_count !== undefined && (
                            <span>{v.word_count.toLocaleString()} 字</span>
                          )}
                        </div>
                        {v.note && (
                          <div className="truncate text-xs text-ink-secondary" title={v.note}>
                            {v.note}
                          </div>
                        )}
                      </div>
                      {active && (
                        <span className="text-xs text-brand flex-shrink-0">预览中</span>
                      )}
                    </button>

                    {/* 动作都是图标钮：菜单只有 320px，带文字的按钮会把版本信息挤没 */}
                    <div className="flex flex-shrink-0 items-center gap-0.5">
                      {/* 钉住 / 解钉。解钉是"让这一版重新可能消失"，所以要二次确认 */}
                      <button
                        onClick={() => (v.pinned ? handleUnpin(v.version) : handlePin(v.version))}
                        disabled={isLoading}
                        title={
                          v.pinned
                            ? `取消 v${v.version} 的定稿（取消后它会被正常淘汰）`
                            : `把 v${v.version} 定稿：这一版不再被淘汰`
                        }
                        aria-label={v.pinned ? `取消定稿 v${v.version}` : `定稿 v${v.version}`}
                        className={`
                          flex items-center rounded px-1.5 py-1 transition-colors
                          ${
                            v.pinned
                              ? 'text-emerald-600 hover:bg-red-500/10 hover:text-red-500 dark:text-emerald-400'
                              : 'text-ink-tertiary hover:bg-emerald-500/15 hover:text-emerald-600'
                          }
                        `}
                      >
                        <svg className="w-3.5 h-3.5" fill="currentColor" viewBox="0 0 24 24">
                          <path d="M6 4a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v17l-6-3.6L6 21V4z" />
                        </svg>
                      </button>
                      <button
                        onClick={() => handleShowDiff(v.version)}
                        disabled={isLoading}
                        title={`查看 v${v.version} 相对 v${v.version - 1} 的差异`}
                        aria-label={`查看 v${v.version} 的差异`}
                        className="flex items-center rounded px-1.5 py-1 text-ink-tertiary transition-colors hover:bg-brand/10 hover:text-brand"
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
                      <button
                        onClick={() => handleRollback(v.version)}
                        disabled={isLoading}
                        title={`退回 v${v.version}（当前稿会先存一版，不会丢）`}
                        aria-label={`退回 v${v.version}`}
                        className="flex items-center rounded px-1.5 py-1 text-ink-tertiary transition-colors hover:bg-amber-500/15 hover:text-amber-600"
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
                            d="M3 12a9 9 0 1 0 3-6.7L3 8m0-5v5h5"
                          />
                        </svg>
                      </button>
                      <button
                        onClick={() =>
                          setEditing(
                            editing?.version === v.version
                              ? null
                              : { version: v.version, label: v.label || '', note: v.note || '' }
                          )
                        }
                        disabled={isLoading}
                        title={v.label || v.note ? '编辑标记与说明' : '给这一版写标记与说明'}
                        aria-label={`标注 v${v.version}`}
                        className={`
                          flex items-center rounded px-1.5 py-1 transition-colors
                          hover:bg-brand/10 hover:text-brand
                          ${editing?.version === v.version ? 'bg-brand/10 text-brand' : 'text-ink-tertiary'}
                        `}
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
                            d="M20.6 13.4L13.4 20.6a2 2 0 0 1-2.8 0l-6.2-6.2a2 2 0 0 1-.6-1.4V5a2 2 0 0 1 2-2h7.4a2 2 0 0 1 1.4.6l6 6a2 2 0 0 1 0 2.8z"
                          />
                          <path strokeLinecap="round" strokeLinejoin="round" d="M8 8h.01" />
                        </svg>
                      </button>
                    </div>
                  </div>

                  {/* 标注编辑：标记是"tag"（定稿/投稿版），说明是"这一版改了什么" */}
                  {editing?.version === v.version && (
                    <div className="space-y-1.5 border-t border-line-1 bg-surface-2 px-3 py-2">
                      <input
                        value={editing.label}
                        maxLength={MAX_LABEL_CHARS}
                        autoFocus
                        placeholder={`标记（${MAX_LABEL_CHARS} 字内，如「定稿」）`}
                        onChange={(e) => setEditing({ ...editing, label: e.target.value })}
                        className="w-full rounded border border-line-1 bg-surface-1 px-2 py-1 text-xs text-ink-primary focus:outline-none focus:ring-1 focus:ring-brand"
                      />
                      <input
                        value={editing.note}
                        maxLength={MAX_NOTE_CHARS}
                        placeholder={`这一版改了什么（${MAX_NOTE_CHARS} 字内）`}
                        onChange={(e) => setEditing({ ...editing, note: e.target.value })}
                        onKeyDown={(e) => {
                          // IME 组合态按 Enter 是上屏候选词，不该当成"保存"
                          if (e.key === 'Enter' && !e.nativeEvent.isComposing) {
                            e.preventDefault()
                            void handleSaveAnnotation()
                          } else if (e.key === 'Escape') {
                            setEditing(null)
                          }
                        }}
                        className="w-full rounded border border-line-1 bg-surface-1 px-2 py-1 text-xs text-ink-primary focus:outline-none focus:ring-1 focus:ring-brand"
                      />
                      <div className="flex items-center justify-end gap-2">
                        <button
                          onClick={() => setEditing(null)}
                          className="rounded px-2 py-0.5 text-[11px] text-ink-tertiary transition-colors hover:bg-surface-1"
                        >
                          取消
                        </button>
                        <button
                          onClick={handleSaveAnnotation}
                          disabled={isSavingMeta}
                          className="rounded bg-brand px-2 py-0.5 text-[11px] text-white transition-opacity disabled:opacity-50"
                        >
                          {isSavingMeta ? '保存中…' : '保存'}
                        </button>
                      </div>
                    </div>
                  )}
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
            title={diffView.title}
            diffText={diffView.diffText}
            reason={diffView.reason}
            stats={diffView.stats}
            onClose={() => setDiffView(null)}
          />
        </div>
      )}
    </div>
  )
}
