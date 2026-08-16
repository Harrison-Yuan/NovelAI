/**
 * 矛盾关系网组件（占位）
 */

import type { Conflict } from '@/types/conflict.types'

interface ConflictRelationshipGraphProps {
  projectPath: string
  conflicts: Conflict[]
  selectedConflictId?: string
  onConflictSelect: (conflictId: string) => void
}

export function ConflictRelationshipGraph({ conflicts }: ConflictRelationshipGraphProps) {
  return (
    <div className="flex-1 flex items-center justify-center p-8">
      <div className="text-center space-y-4">
        <div className="text-6xl">🕸️</div>
        <h3 className="text-[15px] font-semibold text-ink-primary">矛盾关系网</h3>
        <p className="text-[13px] text-ink-secondary">
          {conflicts.length > 0
            ? '关系网可视化功能开发中...'
            : '还没有创建矛盾'}
        </p>
      </div>
    </div>
  )
}
