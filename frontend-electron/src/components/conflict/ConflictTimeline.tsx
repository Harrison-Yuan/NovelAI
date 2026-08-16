/**
 * 矛盾时间线组件（占位）
 */

import type { Conflict } from '@/types/conflict.types'

interface ConflictTimelineProps {
  projectPath: string
  conflict: Conflict | null
  onUpdate: () => void
}

export function ConflictTimeline({ conflict }: ConflictTimelineProps) {
  return (
    <div className="flex-1 flex items-center justify-center p-8">
      <div className="text-center space-y-4">
        <div className="text-6xl">⏱️</div>
        <h3 className="text-[15px] font-semibold text-ink-primary">矛盾时间线</h3>
        <p className="text-[13px] text-ink-secondary">
          {conflict
            ? '时间线可视化功能开发中...'
            : '请选择一个矛盾查看时间线'}
        </p>
      </div>
    </div>
  )
}
