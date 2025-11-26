/**
 * 矛盾详情组件（占位）
 */

import { ScrollArea } from '@/components/ui/scroll-area'
import { Button } from '@/components/ui/button'
import { Edit, Trash2, Zap } from 'lucide-react'
import type { Conflict } from '@/types/conflict.types'

interface ConflictDetailProps {
  workId: string
  conflict: Conflict
  onUpdate: () => void
  onDelete: () => void
}

export function ConflictDetail({ conflict, onUpdate, onDelete }: ConflictDetailProps) {
  const getTypeLabel = (type: string) => {
    const labels = { main: '主线矛盾', sub: '支线矛盾', micro: '微观矛盾' }
    return labels[type as keyof typeof labels] || type
  }

  const getCategoryLabel = (category: string) => {
    const labels = {
      person_vs_person: '人与人',
      person_vs_self: '人与自我',
      person_vs_society: '人与社会',
      person_vs_nature: '人与自然',
      person_vs_fate: '人与命运'
    }
    return labels[category as keyof typeof labels] || category
  }

  const getStatusLabel = (status: string) => {
    const labels = {
      brewing: '酝酿中',
      active: '活跃',
      escalating: '升级中',
      resolving: '解决中',
      resolved: '已解决'
    }
    return labels[status as keyof typeof labels] || status
  }

  return (
    <ScrollArea className="h-full">
      <div className="p-4 space-y-4">
        {/* 头部 */}
        <div className="flex items-start justify-between">
          <div className="flex-1">
            <h3 className="text-lg font-semibold mb-1">{conflict.name}</h3>
            <div className="flex items-center gap-2 text-sm text-gray-500">
              <span>{getTypeLabel(conflict.type)}</span>
              <span>•</span>
              <span>{getCategoryLabel(conflict.category)}</span>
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

        {/* 状态和强度 */}
        <div className="flex items-center gap-4 p-3 bg-gray-50 rounded-lg">
          <div>
            <div className="text-xs text-gray-500 mb-1">状态</div>
            <div className="font-medium">{getStatusLabel(conflict.status)}</div>
          </div>
          <div>
            <div className="text-xs text-gray-500 mb-1">强度</div>
            <div className="flex items-center gap-1 font-medium">
              <Zap className="w-4 h-4 text-yellow-500" />
              {conflict.intensity}/10
            </div>
          </div>
        </div>

        {/* 描述 */}
        {conflict.description && (
          <div>
            <div className="text-sm font-medium text-gray-700 mb-2">矛盾描述</div>
            <div className="text-sm text-gray-600 whitespace-pre-wrap">
              {conflict.description}
            </div>
          </div>
        )}

        {/* 根本原因 */}
        {conflict.root_cause && (
          <div>
            <div className="text-sm font-medium text-gray-700 mb-2">根本原因</div>
            <div className="text-sm text-gray-600 whitespace-pre-wrap">
              {conflict.root_cause}
            </div>
          </div>
        )}

        {/* 利害关系 */}
        {conflict.stakes && (
          <div>
            <div className="text-sm font-medium text-gray-700 mb-2">利害关系</div>
            <div className="text-sm text-gray-600 whitespace-pre-wrap">
              {conflict.stakes}
            </div>
          </div>
        )}

        {/* 参与角色 */}
        {conflict.character_names && conflict.character_names.length > 0 && (
          <div>
            <div className="text-sm font-medium text-gray-700 mb-2">参与角色</div>
            <div className="flex flex-wrap gap-2">
              {conflict.character_names.map((name, index) => (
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

        {/* 占位：关键时刻将在后续实现 */}
        <div className="text-center py-8 text-sm text-gray-400">
          更多详情功能开发中...
        </div>
      </div>
    </ScrollArea>
  )
}
