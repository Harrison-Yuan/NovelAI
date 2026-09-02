/**
 * 空编辑器 — 启动直达编辑器的空态引导
 *
 * 没有最近作品时的落地页：编辑器外壳 + 新建/打开/管理 引导
 */

import { FilePlus2, FolderOpen, BookOpen, Upload } from 'lucide-react'

interface EmptyEditorProps {
  onNewWork: () => void
  onImportWork: () => void
  onOpenWork: () => void
}

export function EmptyEditor({ onNewWork, onImportWork, onOpenWork }: EmptyEditorProps) {
  return (
    <div className="flex-1 flex flex-col items-center justify-center bg-[#f5f5f5] select-none">
      <div className="text-center space-y-8 px-6">
        <div className="flex flex-col items-center gap-4">
          <div className="w-16 h-16 rounded-2xl bg-gradient-to-br from-blue-500 to-purple-500 flex items-center justify-center shadow-lg">
            <BookOpen className="w-8 h-8 text-white" />
          </div>
          <div>
            <h2 className="text-2xl font-semibold text-gray-900">开始你的创作</h2>
            <p className="mt-1.5 text-sm text-gray-500">新建一部作品，或打开已有作品继续写作</p>
          </div>
        </div>

        <div className="flex flex-col items-stretch gap-3 w-64">
          <button
            onClick={onNewWork}
            className="group flex items-center gap-3 px-4 py-3 rounded-xl bg-gradient-to-r from-blue-500 to-purple-500 text-white font-medium shadow-md hover:shadow-lg hover:opacity-95 transition-all duration-200"
          >
            <FilePlus2 className="w-5 h-5" />
            新建作品
            <span className="ml-auto text-xs text-white/70 group-hover:translate-x-0.5 transition-transform">
              →
            </span>
          </button>
          <button
            onClick={onImportWork}
            className="flex items-center gap-3 px-4 py-3 rounded-xl bg-white border border-gray-200 text-gray-700 font-medium shadow-sm hover:shadow-md hover:border-blue-300 transition-all duration-200"
          >
            <Upload className="w-5 h-5 text-gray-400" />
            导入作品（TXT）
          </button>
          <button
            onClick={onOpenWork}
            className="flex items-center gap-3 px-4 py-3 rounded-xl bg-white border border-gray-200 text-gray-700 font-medium shadow-sm hover:shadow-md hover:border-blue-300 transition-all duration-200"
          >
            <FolderOpen className="w-5 h-5 text-gray-400" />
            入库 / 找回已有作品
          </button>
        </div>

        <p className="text-xs text-gray-400">
          提示：按{' '}
          <kbd className="px-1.5 py-0.5 rounded bg-gray-200 text-gray-600 text-[11px]">⌘ K</kbd>{' '}
          打开命令面板快速切换作品
        </p>
      </div>
    </div>
  )
}
