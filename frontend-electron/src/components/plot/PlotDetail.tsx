/**
 * 情节详情组件（占位）
 */

import { ScrollArea } from '@/components/ui/scroll-area'
import { Button } from '@/components/ui/button'
import { Edit, Trash2 } from 'lucide-react'
import type { Plot } from '@/types/plot.types'

interface PlotDetailProps {
  workId: string
  plot: Plot
  onUpdate: () => void
  onDelete: () => void
}

export function PlotDetail({ plot, onUpdate, onDelete }: PlotDetailProps) {
  const getTypeLabel = (type: string) => {
    const labels = { main: '主线情节', sub: '支线情节', background: '背景情节' }
    return labels[type as keyof typeof labels] || type
  }

  const getStatusLabel = (status: string) => {
    const labels = {
      planning: '规划中',
      ongoing: '进行中',
      completed: '已完成'
    }
    return labels[status as keyof typeof labels] || status
  }

  return (
    <ScrollArea className="h-full">
      <div className="p-4 space-y-4">
        {/* 头部 */}
        <div className="flex items-start justify-between">
          <div className="flex-1">
            <h3 className="text-lg font-semibold mb-1">{plot.name}</h3>
            <div className="flex items-center gap-2 text-sm text-gray-500">
              <span>{getTypeLabel(plot.type)}</span>
            </div>
          </div>
          <div className="flex gap-1">
            <Button size="sm" variant="ghost" onClick={onUpdate}>
              <Edit className="w-4 h-4" />
            </Button>
            <Button size="sm" variant="ghost" onClick={onDelete}>
              <Trash2 className="w-4 h-4" />
            </Button>
          </div>
        </div>

        {/* 状态 */}
        <div className="flex items-center gap-4 p-3 bg-gray-50 rounded-lg">
          <div>
            <div className="text-xs text-gray-500 mb-1">状态</div>
            <div className="font-medium">{getStatusLabel(plot.status)}</div>
          </div>
        </div>

        {/* 描述 */}
        {plot.description && (
          <div>
            <div className="text-sm font-medium text-gray-700 mb-2">情节描述</div>
            <div className="text-sm text-gray-600 whitespace-pre-wrap">
              {plot.description}
            </div>
          </div>
        )}

        {/* 涉及角色 */}
        {plot.character_names && plot.character_names.length > 0 && (
          <div>
            <div className="text-sm font-medium text-gray-700 mb-2">涉及角色</div>
            <div className="flex flex-wrap gap-2">
              {plot.character_names.map((name, index) => (
                <span
                  key={index}
                  className="px-2 py-1 text-xs bg-blue-50 text-blue-700 rounded"
                >
                  {name}
                </span>
              ))}
            </div>
          </div>
        )}

        {/* 关联矛盾 */}
        {plot.conflict_names && plot.conflict_names.length > 0 && (
          <div>
            <div className="text-sm font-medium text-gray-700 mb-2">关联矛盾</div>
            <div className="flex flex-wrap gap-2">
              {plot.conflict_names.map((name, index) => (
                <span
                  key={index}
                  className="px-2 py-1 text-xs bg-red-50 text-red-700 rounded"
                >
                  {name}
                </span>
              ))}
            </div>
          </div>
        )}

        {/* 占位：情节事件将在后续实现 */}
        <div className="text-center py-8 text-sm text-gray-400">
          更多详情功能开发中...
        </div>
      </div>
    </ScrollArea>
  )
}
