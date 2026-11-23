/**
 * 空编辑器 — 启动直达编辑器的空态引导
 *
 * 没有最近作品时的落地页：编辑器外壳 + 新建/打开/管理 引导
 *
 * 它同时是**作者第一次打开应用**看到的那一屏，所以"还没有配置模型 key"那句解释与它的
 * 下一步也必须出现在这里（L0-2 b2）——那一行话原本只长在 `ChatPanel` 里，而它只在有作品时才挂载。
 */

import { FilePlus2, FolderOpen, BookOpen, Upload } from 'lucide-react'
import { useModelInventory } from '@/hooks/useModelInventory'
import { openModelKeyDialog } from '@/stores/modelKeyDialog.store'

interface EmptyEditorProps {
  onNewWork: () => void
  onImportWork: () => void
  onOpenWork: () => void
}

export function EmptyEditor({ onNewWork, onImportWork, onOpenWork }: EmptyEditorProps) {
  // 这一屏是**新作者第一次打开应用**看到的地方——而 `ChatPanel` 那句"还没有配置模型 key"
  // 只在有作品时才挂载，所以那个入口对目标人群不存在（L0-2 b2）。措辞与判据仍出自
  // `pickerFor` / `needsModelKeySetup`，这里只搬，不再写一句"为什么不能用"。
  const { picker, needsKey } = useModelInventory(null)

  return (
    <div className="flex-1 flex flex-col items-center justify-center bg-paper-page select-none">
      <div className="text-center space-y-8 px-6">
        <div className="flex flex-col items-center gap-4">
          <div className="w-16 h-16 rounded-2xl bg-brand-gradient flex items-center justify-center shadow-lg">
            <BookOpen className="w-8 h-8 text-on-brand" />
          </div>
          <div>
            <h2 className="text-2xl font-semibold text-ink-primary">开始你的创作</h2>
            <p className="mt-1.5 text-sm text-ink-secondary">
              新建一部作品，或打开已有作品继续写作
            </p>
          </div>
        </div>

        <div className="flex flex-col items-stretch gap-3 w-64">
          <button
            onClick={onNewWork}
            className="group flex items-center gap-3 px-4 py-3 rounded-xl bg-brand-gradient text-on-brand font-medium shadow-md hover:shadow-lg hover:opacity-95 transition-all duration-200"
          >
            <FilePlus2 className="w-5 h-5" />
            新建作品
            <span className="ml-auto text-xs text-on-brand/70 group-hover:translate-x-0.5 transition-transform">
              →
            </span>
          </button>
          <button
            onClick={onImportWork}
            className="flex items-center gap-3 px-4 py-3 rounded-xl bg-paper-card border border-line-1 text-ink-primary font-medium shadow-sm hover:shadow-md hover:border-brand-400 transition-all duration-200"
          >
            <Upload className="w-5 h-5 text-ink-secondary" />
            导入作品（TXT）
          </button>
          <button
            onClick={onOpenWork}
            className="flex items-center gap-3 px-4 py-3 rounded-xl bg-paper-card border border-line-1 text-ink-primary font-medium shadow-sm hover:shadow-md hover:border-brand-400 transition-all duration-200"
          >
            <FolderOpen className="w-5 h-5 text-ink-secondary" />
            入库 / 找回已有作品
          </button>
        </div>

        {/* 缺 key 时把"发生了什么 + 做什么能好"搬到这屏来（b2 的第二处入口）。
            只在缺 key 时出现：配好了还在原地挂一句"本地稿子照常能写能看"是噪声。 */}
        {needsKey && picker.notice && (
          <div className="mx-auto w-64 rounded-xl border border-warning/30 bg-warning/5 px-4 py-3 text-left">
            <p className="text-xs leading-snug text-ink-primary">{picker.notice}</p>
            <button
              onClick={openModelKeyDialog}
              className="mt-2 w-full rounded-lg bg-brand-gradient px-3 py-2 text-xs font-medium text-on-brand shadow-sm transition-opacity hover:opacity-95"
            >
              配置模型 key
            </button>
          </div>
        )}

        <p className="text-xs text-ink-secondary">
          提示：按{' '}
          <kbd className="px-1.5 py-0.5 rounded bg-paper-field text-ink-secondary text-[11px]">
            ⌘ K
          </kbd>{' '}
          打开命令面板快速切换作品
        </p>
      </div>
    </div>
  )
}
