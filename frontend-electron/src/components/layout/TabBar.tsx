/**
 * 标题栏 — 作品级操作区
 *
 * 左：作品切换下拉 + 保存状态
 * 右：用户菜单
 * （业务入口全部收敛进下拉 / 命令面板，不再堆标签）
 */

import { WorkSwitcher } from '@/components/layout/WorkSwitcher'
import { UserMenu } from '@/components/layout/UserMenu'
import { useNovelStore } from '@/stores/novel.store'
import type { WorkMeta } from '@/utils/workLoader'

interface TabBarProps {
  currentTitle: string
  currentWorkId: string | null
  onSwitchWork: (work: WorkMeta) => void
  onNewWork: () => void
  onImportWork: () => void
  onOpenWork: () => void
  onOpenPalette: () => void
}

export function TabBar({
  currentTitle,
  currentWorkId,
  onSwitchWork,
  onNewWork,
  onImportWork,
  onOpenWork,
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
    status = { text: '保存中…', cls: 'text-amber-600', dot: 'bg-amber-500 animate-pulse' }
  } else if (isDirty) {
    status = { text: '未保存', cls: 'text-orange-600', dot: 'bg-orange-500' }
  } else if (lastSaved) {
    const time = lastSaved.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
    status = { text: `已保存 ${time}`, cls: 'text-green-600', dot: 'bg-green-500' }
  }

  return (
    <>
      <div
        className="h-10 bg-[#e5e5e5] border-b border-gray-300 flex items-center justify-between"
        style={
          {
            WebkitAppRegion: 'drag',
            paddingLeft: '70px',
          } as any
        }
      >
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
            onOpenWork={onOpenWork}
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

        {/* 用户菜单 */}
        <div className="px-2 flex-shrink-0" style={{ WebkitAppRegion: 'no-drag' } as any}>
          <UserMenu />
        </div>
      </div>
    </>
  )
}
