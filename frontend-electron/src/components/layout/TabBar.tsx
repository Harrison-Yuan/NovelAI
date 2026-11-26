/**
 * 标题栏 — 作品级操作区
 *
 * 左：作品切换下拉 + 保存状态
 * 右：工具入口（案头 / 工作台）+ 圈子 + 头像（名字不再单独展示）
 * （业务入口全部收敛进下拉 / 命令面板 / 工具工作台，不再堆标签）
 */

import { Menu as MenuIcon } from 'lucide-react'
import { WorkSwitcher } from '@/components/layout/WorkSwitcher'
import { TitleTools } from '@/components/layout/TitleTools'
import { CommunityEntry } from '@/components/layout/CommunityEntry'
import { UserMenu } from '@/components/layout/UserMenu'
import { dragRegion, noDragRegion, showAppMenuButton, titleBarInsets } from '@/lib/titleBar'
import { useNovelStore } from '@/stores/novel.store'
import type { WorkMeta } from '@/utils/workLoader'

interface TabBarProps {
  currentTitle: string
  currentWorkId: string | null
  onSwitchWork: (work: WorkMeta) => void
  onNewWork: () => void
  onImportWork: () => void
  onOpenPalette: () => void
}

export function TabBar({
  currentTitle,
  currentWorkId,
  onSwitchWork,
  onNewWork,
  onImportWork,
  onOpenPalette,
}: TabBarProps) {
  const isSaving = useNovelStore((s) => s.isSaving)
  const isDirty = useNovelStore(
    (s) => !!s.currentChapter && s.currentChapter.id in s.dirtyChapterIds
  )
  const lastSaved = useNovelStore((s) => s.lastSaved)

  // 保存状态指示
  let status: { text: string; cls: string; dot: string } | null = null
  if (isSaving) {
    status = { text: '保存中…', cls: 'text-warning', dot: 'bg-warning animate-pulse' }
  } else if (isDirty) {
    status = { text: '未保存', cls: 'text-warning', dot: 'bg-warning' }
  } else if (lastSaved) {
    const time = lastSaved.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
    status = { text: `已保存 ${time}`, cls: 'text-success', dot: 'bg-success' }
  }

  return (
    <>
      <div
        className="h-10 bg-paper-field border-b border-line-2 flex items-center justify-between"
        style={{
          ...dragRegion,
          // mac 左让红绿灯、Windows 右让系统按钮（唯一产地见 lib/titleBar.ts）
          ...titleBarInsets,
        }}
      >
        {/* 应用菜单入口：只在 Windows 出现 —— 标题栏自绘后原生菜单栏没有位置了，
            「语言 / 关于」这些只在菜单里的东西需要一个按钮才能点到 */}
        {showAppMenuButton && (
          <button
            onClick={() => window.electronAPI?.popupMenu()}
            className="flex h-7 w-7 flex-shrink-0 items-center justify-center rounded-md text-ink-secondary hover:bg-surface-3 hover:text-ink-primary transition-colors"
            style={noDragRegion}
            title="应用菜单"
          >
            <MenuIcon className="w-4 h-4" />
          </button>
        )}
        {/* 整条都是 flex-1，若在此加 no-drag 会把中部区域全部变成不可拖动，
            no-drag 只加在真正可交互的控件上（WorkSwitcher 内部已处理） */}
        <div className="flex items-center gap-2 flex-1 min-w-0 pl-1">
          {/* 作品切换下拉 */}
          <WorkSwitcher
            currentTitle={currentTitle}
            currentWorkId={currentWorkId}
            onSwitchWork={onSwitchWork}
            onNewWork={onNewWork}
            onImportWork={onImportWork}
            onOpenPalette={onOpenPalette}
          />

          {/* 保存状态 */}
          {status && (
            <span
              className={`inline-flex items-center gap-1.5 text-xs ${status.cls} select-none`}
              title={status.text}
            >
              <span className={`w-1.5 h-1.5 rounded-full ${status.dot}`} />
              {status.text}
            </span>
          )}
        </div>

        {/* 工具入口（案头 / 工作台）+ 圈子 + 用户菜单：圈子紧挨着头像左侧，
            头像右边不再单独挂作者名（名字留在头像的 title 与下拉菜单里） */}
        <div className="px-2 flex items-center gap-1 flex-shrink-0" style={noDragRegion}>
          <TitleTools />
          <CommunityEntry />
          <UserMenu />
        </div>
      </div>
    </>
  )
}
