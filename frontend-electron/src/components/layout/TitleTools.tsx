/**
 * 标题栏右侧的工具入口（头像左边，从左到右：**更新 → 案头 → 工具**）。
 *
 * · **更新**（按状态换图标）：检查/下载/重启安装/去下载页，状态与动作都由主进程
 *   `electron/updater.js` 产出，这里只按 `lib/updater.ts` 翻译成图标与提示；
 * · **案头**（`PanelRightOpen`）：展开/收起右侧的 AI 对话侧栏，与正文并读，形式与原来一致；
 * · **工具**（`Cog` 齿轮）：展开/收起工具工作台 —— 编辑区整块换成"纵向 tab + 详情页"。
 *
 * 更新那枚与后两枚不是一类：它不依赖"有没有打开作品"，所以**不跟着置灰**。
 * 浏览器 dev（没有 `electronAPI.updater`）下整枚不渲染；Electron dev 下渲染但置灰，
 * 提示写"开发模式：更新不可用"——留个位置，也免得开发时以为这一格丢了。
 */
import {
  AlertCircle,
  CircleArrowUp,
  CloudDownload,
  Cog,
  ExternalLink,
  Loader2,
  PanelRightOpen,
} from 'lucide-react'

import { useNovelStore } from '@/stores/novel.store'
import { useToolPanelStore } from '@/stores/toolPanel.store'
import { useUpdater } from '@/hooks/useUpdater'
import { updaterLook } from '@/lib/updater'
import { cn } from '@/lib/utils'

const buttonBase =
  'flex h-7 w-7 items-center justify-center rounded-md transition-colors text-ink-secondary'

function UpdaterButton() {
  const { state, act, available } = useUpdater()
  if (!available) return null

  const look = updaterLook(state)
  const icon =
    look.icon === 'spinner' ? (
      <Loader2 className="w-4 h-4 animate-spin" />
    ) : look.icon === 'upgrade' ? (
      <CircleArrowUp className="w-4 h-4" />
    ) : look.icon === 'external' ? (
      <ExternalLink className="w-4 h-4" />
    ) : look.icon === 'alert' ? (
      <AlertCircle className="w-4 h-4" />
    ) : (
      <CloudDownload className="w-4 h-4" />
    )

  return (
    <button
      onClick={act}
      disabled={look.disabled}
      className={cn(
        buttonBase,
        look.disabled
          ? 'opacity-30 cursor-not-allowed'
          : 'hover:bg-surface-3 hover:text-ink-primary',
        look.tone === 'brand' && 'text-brand-500',
        look.tone === 'warning' && 'text-warning'
      )}
      title={look.title}
      aria-label={look.title}
    >
      {icon}
    </button>
  )
}

export function TitleTools() {
  const currentNovel = useNovelStore((s) => s.currentNovel)
  const currentView = useNovelStore((s) => s.currentView)

  const docked = useToolPanelStore((s) => s.docked)
  const toggleDocked = useToolPanelStore((s) => s.toggleDocked)
  const workspaceOpen = useToolPanelStore((s) => s.workspaceOpen)
  const toggleWorkspace = useToolPanelStore((s) => s.toggleWorkspace)

  const enabled = !!currentNovel && currentView === 'editor'
  const aiOpen = docked === 'ai-assistant'

  return (
    <div className="flex items-center gap-0.5">
      <UpdaterButton />
      <button
        onClick={() => toggleDocked('ai-assistant')}
        disabled={!enabled}
        className={cn(
          buttonBase,
          enabled
            ? cn(
                'hover:bg-surface-3 hover:text-ink-primary',
                aiOpen && 'bg-brand-300/20 text-brand-500'
              )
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
        <Cog className="w-4 h-4" />
      </button>
    </div>
  )
}
