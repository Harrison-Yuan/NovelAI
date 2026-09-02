/**
 * 矛盾管理面板（世界圣经版）
 * 显示在编辑器右侧
 */

import { useState, useEffect } from 'react'
import { Plus, Search, Zap, Network, Clock } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { ScrollArea } from '@/components/ui/scroll-area'
import { PanelShell } from '@/components/panel/PanelShell'
import { BibleCandidates } from '@/components/bible/BibleCandidates'
import { cn } from '@/lib/utils'
import { getConflicts } from '@/api/conflict.api'
import { useNovelStore } from '@/stores/novel.store'
import type { Conflict } from '@/types/conflict.types'
import { ConflictDetail } from './ConflictDetail'
import { ConflictRelationshipGraph } from './ConflictRelationshipGraph'
import { ConflictTimeline } from './ConflictTimeline'
import { AddConflictDialog } from './AddConflictDialog'

interface ConflictPanelProps {
  workId: string
}

export function ConflictPanel({ workId: _workId }: ConflictPanelProps) {
  const { lastOpenedProjectPath } = useNovelStore()
  const [conflicts, setConflicts] = useState<Conflict[]>([])
  const [selectedConflict, setSelectedConflict] = useState<Conflict | null>(null)
  const [viewMode, setViewMode] = useState<'list' | 'graph' | 'timeline'>('list')
  const [searchQuery, setSearchQuery] = useState('')
  const [showAddDialog, setShowAddDialog] = useState(false)
  const [loading, setLoading] = useState(true)

  const projectPath = lastOpenedProjectPath || ''

  // 加载矛盾列表
  const loadConflicts = async () => {
    if (!projectPath) return
    try {
      setLoading(true)
      const result = await getConflicts(projectPath)
      setConflicts(result.items || [])
      if (result.items.length > 0 && !selectedConflict) {
        setSelectedConflict(result.items[0])
      }
    } catch (error) {
      console.error('加载矛盾列表失败:', error)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (projectPath) {
      loadConflicts()
    }
  }, [projectPath])

  // 过滤矛盾
  const filteredConflicts = conflicts.filter(conflict =>
    conflict.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
    conflict.description?.toLowerCase().includes(searchQuery.toLowerCase())
  )

  // 获取矛盾类型标签
  const getTypeLabel = (type: string) => {
    const labels: Record<string, string> = {
      internal: '内在矛盾',
      external: '外在矛盾',
      person_vs_person: '人与人的矛盾',
      person_vs_society: '人与社会的矛盾',
      person_vs_nature: '人与自然的矛盾',
      person_vs_self: '人与自我的矛盾',
    }
    return labels[type] || type
  }

  // 获取矛盾状态标签
  const getStatusLabel = (status: string) => {
    const labels: Record<string, string> = {
      planning: '计划中',
      ongoing: '进行中',
      escalating: '升级中',
      resolved: '已解决',
    }
    return labels[status] || status
  }

  // 获取矛盾状态颜色
  const getStatusColor = (status: string) => {
    const colors: Record<string, string> = {
      planning: 'text-ink-secondary',
      ongoing: 'text-brand-500',
      escalating: 'text-error',
      resolved: 'text-success',
    }
    return colors[status] || 'text-ink-secondary'
  }

  return (
    <PanelShell
      title="矛盾体系"
      icon={<Zap className="w-4 h-4" />}
      actions={
        <Button
          size="sm"
          variant="outline"
          className="h-7 text-xs gap-1 px-2"
          onClick={() => setShowAddDialog(true)}
        >
          <Plus className="w-3.5 h-3.5" />
          新建矛盾
        </Button>
      }
      tabs={
        <>
          <button
            onClick={() => setViewMode('list')}
            className={cn(
              'px-2.5 py-1 text-xs rounded-full transition-colors',
              viewMode === 'list'
                ? 'bg-brand-300/20 text-brand-500 font-medium'
                : 'text-ink-secondary hover:bg-surface-2'
            )}
          >
            列表
          </button>
          <button
            onClick={() => setViewMode('graph')}
            className={cn(
              'px-2.5 py-1 text-xs rounded-full transition-colors inline-flex items-center gap-1',
              viewMode === 'graph'
                ? 'bg-brand-300/20 text-brand-500 font-medium'
                : 'text-ink-secondary hover:bg-surface-2'
            )}
          >
            <Network className="w-3.5 h-3.5" />
            关系网
          </button>
          <button
            onClick={() => setViewMode('timeline')}
            className={cn(
              'px-2.5 py-1 text-xs rounded-full transition-colors inline-flex items-center gap-1',
              viewMode === 'timeline'
                ? 'bg-brand-300/20 text-brand-500 font-medium'
                : 'text-ink-secondary hover:bg-surface-2'
            )}
          >
            <Clock className="w-3.5 h-3.5" />
            时间线
          </button>
        </>
      }
      contentClassName={viewMode === 'list' ? 'p-0 space-y-0 h-full' : undefined}
    >
      {loading ? (
        <div className="flex items-center justify-center py-12">
          <span className="text-xs text-ink-tertiary">加载中...</span>
        </div>
      ) : viewMode === 'list' ? (
        <div className="h-full flex flex-col">
          {/* 搜索框 + L1 候选 */}
          <div className="px-4 pt-3 pb-2 shrink-0 space-y-2">
            <div className="relative">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-ink-tertiary" />
              <Input
                placeholder="搜索矛盾..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                className="pl-9 h-8 text-xs"
              />
            </div>
            <BibleCandidates kind="conflicts" onAdopted={loadConflicts} />
          </div>

          {/* 左侧：矛盾列表；右侧：矛盾详情 */}
          <div className="flex-1 flex min-h-0">
            <div className="w-48 border-r border-line-1 shrink-0">
              <ScrollArea className="h-full">
                <div className="p-2 space-y-1">
                  {filteredConflicts.length === 0 ? (
                    <div className="text-center py-8 text-xs text-ink-secondary">
                      {searchQuery ? '未找到匹配的矛盾' : '还没有创建矛盾'}
                    </div>
                  ) : (
                    filteredConflicts.map((conflict) => (
                      <button
                        key={conflict.id}
                        onClick={() => setSelectedConflict(conflict)}
                        className={`w-full text-left p-3 rounded-lg transition-colors ${
                          selectedConflict?.id === conflict.id
                            ? 'bg-brand-300/20 border border-brand-400'
                            : 'hover:bg-surface-2 border border-transparent'
                        }`}
                      >
                        <div className="flex items-start justify-between mb-1">
                          <span className="text-[13px] font-medium text-ink-primary line-clamp-1">
                            {conflict.name}
                          </span>
                          <span className="text-[11px] px-1.5 py-0.5 bg-surface-3 text-ink-secondary rounded">
                            {getTypeLabel(conflict.type)}
                          </span>
                        </div>
                        <div className="flex items-center gap-2 text-[11px]">
                          <span className={getStatusColor(conflict.status)}>
                            {getStatusLabel(conflict.status)}
                          </span>
                          <span className="flex items-center gap-1 text-ink-tertiary">
                            <Zap className="w-3 h-3" />
                            {conflict.intensity}/10
                          </span>
                        </div>
                      </button>
                    ))
                  )}
                </div>
              </ScrollArea>
            </div>

            <div className="flex-1 min-w-0">
              {selectedConflict ? (
                <ConflictDetail
                  projectPath={projectPath}
                  conflict={selectedConflict}
                  onUpdate={loadConflicts}
                  onDelete={() => {
                    loadConflicts()
                    setSelectedConflict(null)
                  }}
                />
              ) : (
                <div className="flex items-center justify-center h-full text-xs text-ink-secondary">
                  请选择一个矛盾查看详情
                </div>
              )}
            </div>
          </div>
        </div>
      ) : viewMode === 'graph' ? (
        <ConflictRelationshipGraph
          projectPath={projectPath}
          conflicts={conflicts}
          selectedConflictId={selectedConflict?.id}
          onConflictSelect={(conflictId: string) => {
            const conflict = conflicts.find(c => c.id === conflictId)
            if (conflict) setSelectedConflict(conflict)
          }}
        />
      ) : (
        <ConflictTimeline
          projectPath={projectPath}
          conflict={selectedConflict}
          onUpdate={loadConflicts}
        />
      )}

      {/* 新建矛盾对话框 */}
      {showAddDialog && (
        <AddConflictDialog
          projectPath={projectPath}
          onClose={() => setShowAddDialog(false)}
          onSuccess={() => {
            setShowAddDialog(false)
            loadConflicts()
          }}
        />
      )}
    </PanelShell>
  )
}
