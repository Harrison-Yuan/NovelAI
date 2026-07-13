/**
 * 矛盾管理面板（世界圣经版）
 * 显示在编辑器右侧
 */

import { useState, useEffect } from 'react'
import { Plus, Search, Zap, Network, Clock } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { ScrollArea } from '@/components/ui/scroll-area'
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
      planning: 'text-gray-500',
      ongoing: 'text-blue-500',
      escalating: 'text-red-500',
      resolved: 'text-green-500',
    }
    return colors[status] || 'text-gray-500'
  }

  return (
    <div className="w-[500px] bg-white border-l border-gray-200 flex flex-col h-full">
      {/* 头部 */}
      <div className="p-4 border-b border-gray-200">
        <div className="flex items-center justify-between mb-3">
          <h2 className="text-lg font-semibold">矛盾体系</h2>
          <Button
            size="sm"
            onClick={() => setShowAddDialog(true)}
            className="h-8"
          >
            <Plus className="w-4 h-4 mr-1" />
            新建矛盾
          </Button>
        </div>

        {/* 搜索框 */}
        <div className="relative">
          <Search className="absolute left-3 top-1/2 transform -translate-y-1/2 w-4 h-4 text-gray-400" />
          <Input
            placeholder="搜索矛盾..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="pl-9 h-9"
          />
        </div>

        {/* 视图切换 */}
        <div className="flex gap-1 mt-3">
          <Button
            size="sm"
            variant={viewMode === 'list' ? 'default' : 'ghost'}
            onClick={() => setViewMode('list')}
            className="flex-1 h-8"
          >
            列表
          </Button>
          <Button
            size="sm"
            variant={viewMode === 'graph' ? 'default' : 'ghost'}
            onClick={() => setViewMode('graph')}
            className="flex-1 h-8"
          >
            <Network className="w-4 h-4 mr-1" />
            关系网
          </Button>
          <Button
            size="sm"
            variant={viewMode === 'timeline' ? 'default' : 'ghost'}
            onClick={() => setViewMode('timeline')}
            className="flex-1 h-8"
          >
            <Clock className="w-4 h-4 mr-1" />
            时间线
          </Button>
        </div>
      </div>

      {/* 内容区 */}
      {loading ? (
        <div className="flex-1 flex items-center justify-center">
          <div className="text-sm text-gray-500">加载中...</div>
        </div>
      ) : viewMode === 'list' ? (
        <div className="flex-1 flex overflow-hidden">
          {/* 左侧：矛盾列表 */}
          <div className="w-48 border-r border-gray-200">
            <ScrollArea className="h-full">
              <div className="p-2 space-y-1">
                {filteredConflicts.length === 0 ? (
                  <div className="text-center py-8 text-sm text-gray-500">
                    {searchQuery ? '未找到匹配的矛盾' : '还没有创建矛盾'}
                  </div>
                ) : (
                  filteredConflicts.map((conflict) => (
                    <button
                      key={conflict.id}
                      onClick={() => setSelectedConflict(conflict)}
                      className={`w-full text-left p-3 rounded-lg transition-colors ${
                        selectedConflict?.id === conflict.id
                          ? 'bg-blue-50 border border-blue-200'
                          : 'hover:bg-gray-50 border border-transparent'
                      }`}
                    >
                      <div className="flex items-start justify-between mb-1">
                        <span className="font-medium text-sm line-clamp-1">
                          {conflict.name}
                        </span>
                        <span className="text-xs px-1.5 py-0.5 bg-gray-100 rounded">
                          {getTypeLabel(conflict.type)}
                        </span>
                      </div>
                      <div className="flex items-center gap-2 text-xs">
                        <span className={getStatusColor(conflict.status)}>
                          {getStatusLabel(conflict.status)}
                        </span>
                        <span className="flex items-center gap-1">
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

          {/* 右侧：矛盾详情 */}
          <div className="flex-1">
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
              <div className="flex items-center justify-center h-full text-sm text-gray-500">
                请选择一个矛盾查看详情
              </div>
            )}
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
    </div>
  )
}
