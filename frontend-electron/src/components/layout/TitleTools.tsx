/**
 * 标题栏右侧的两个工具入口（头像左边，从左到右：案头 → 工具）。
 *
 * · **案头**（`PanelRightOpen`）：展开/收起右侧的 AI 对话侧栏，与正文并读，形式与原来一致；
 * · **工具**（`Wrench`）：展开/收起工具工作台 —— 编辑区整块换成"纵向 tab + 详情页"。
 *
 * 两枚图标各自独立（可以一边开着案头一边看工作台），判据见 `lib/toolPanel.ts`。
 * 没有打开任何作品、也不在编辑/大纲详情页时置灰：这时候两个入口都没有可作用的对象。
 */
import { PanelRightOpen, Wrench } from 'lucide-react'

import { useNovelStore } from '@/stores/novel.store'
import { useToolPanelStore } from '@/stores/toolPanel.store'
import { cn } from '@/lib/utils'

const buttonBase =
  'flex h-7 w-7 items-center justify-center rounded-md transition-colors text-ink-secondary'

export function TitleTools() {
  const currentNovel = useNovelStore((s) => s.currentNovel)
  const currentView = useNovelStore((s) => s.currentView)

  const docked = useToolPanelStore((s) => s.docked)
  const toggleDocked = useToolPanelStore((s) => s.toggleDocked)
  const workspaceOpen = useToolPanelStore((s) => s.workspaceOpen)
  const toggleWorkspace = useToolPanelStore((s) => s.toggleWorkspace)

  const enabled =
    !!currentNovel && (currentView === 'editor' || currentView === 'outline-detail')
  const aiOpen = docked === 'ai-assistant'

  return (
    <div className="flex items-center gap-0.5">
      <button
        onClick={() => toggleDocked('ai-assistant')}
        disabled={!enabled}
        className={cn(
          buttonBase,
          enabled
            ? cn('hover:bg-surface-3 hover:text-ink-primary', aiOpen && 'bg-brand-300/20 text-brand-500')
            : 'opacity-30 cursor-not-allowed'
        )}
        title="案头"
        aria-label="案头"
        aria-pressed={aiOpen}
      >
        <PanelRightOpen className="w-4 h-4" />
      </button>
      <button
        onClick={toggleWorkspace}
        disabled={!enabled}
        className={cn(
          buttonBase,
          enabled
            ? cn(
                'hover:bg-surface-3 hover:text-ink-primary',
                workspaceOpen && 'bg-brand-300/20 text-brand-500'
              )
            : 'opacity-30 cursor-not-allowed'
        )}
        title="工具"
        aria-label="工具"
        aria-pressed={workspaceOpen}
      >
        <Wrench className="w-4 h-4" />
      </button>
    </div>
  )
}
