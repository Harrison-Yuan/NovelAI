/**
 * 启动骨架屏 — 打开应用时展示，替代白屏/闪 Dashboard
 */

import { BookOpen } from 'lucide-react'

export function EditorSkeleton() {
  return (
    <div className="flex-1 flex flex-col items-center justify-center bg-paper-page select-none">
      <div className="flex flex-col items-center gap-4">
        <div className="w-14 h-14 rounded-2xl bg-brand-gradient flex items-center justify-center shadow-lg">
          <BookOpen className="w-7 h-7 text-on-brand" />
        </div>
        <div className="flex items-center gap-2 text-sm text-ink-secondary">
          <span className="w-2 h-2 rounded-full bg-brand-500 animate-pulse" />
          正在打开你的作品...
        </div>
      </div>
    </div>
  )
}
