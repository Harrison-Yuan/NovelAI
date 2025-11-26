/**
 * 情节管理面板
 * 显示在编辑器右侧
 */

import { useState, useEffect } from 'react'
import { Plus, Search, Clock } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { ScrollArea } from '@/components/ui/scroll-area'
import { getPlots } from '@/api/plot.api'
import type { Plot } from '@/types/plot.types'
import { PlotDetail } from './PlotDetail'
import { PlotTimeline } from './PlotTimeline'
import { AddPlotDialog } from './AddPlotDialog'

interface PlotPanelProps {
  workId: string
}

export function PlotPanel({ workId }: PlotPanelProps) {
  const [plots, setPlots] = useState<Plot[]>([])
  const [selectedPlot, setSelectedPlot] = useState<Plot | null>(null)
  const [viewMode, setViewMode] = useState<'list' | 'timeline'>('list')
  const [searchQuery, setSearchQuery] = useState('')
  const [showAddDialog, setShowAddDialog] = useState(false)
  const [loading, setLoading] = useState(true)

  // 加载情节列表
  const loadPlots = async () => {
    try {
      setLoading(true)
      const result = await getPlots(workId)
      setPlots(result.items || [])
      if (result.items.length > 0 && !selectedPlot) {
        setSelectedPlot(result.items[0])
      }
    } catch (error) {
      console.error('加载情节列表失败:', error)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (workId) {
      loadPlots()
    }
  }, [workId])

  // 过滤情节
  const filteredPlots = plots.filter(plot =>
    plot.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
    plot.description?.toLowerCase().includes(searchQuery.toLowerCase())
  )

  // 获取情节类型标签
  const getTypeLabel = (type: string) => {
    const labels = {
      main: '主线',
      sub: '支线',
      background: '背景'
    }
    return labels[type as keyof typeof labels] || type
  }

  // 获取情节状态标签
  const getStatusLabel = (status: string) => {
    const labels = {
      planning: '规划中',
      ongoing: '进行中',
      completed: '已完成'
    }
    return labels[status as keyof typeof labels] || status
  }

  // 获取情节状态颜色
  const getStatusColor = (status: string) => {
    const colors = {
      planning: 'text-gray-500',
      ongoing: 'text-blue-500',
      completed: 'text-green-500'
    }
    return colors[status as keyof typeof colors] || 'text-gray-500'
  }

  return (
    <div className="w-[500px] bg-white border-l border-gray-200 flex flex-col h-full">
      {/* 头部 */}
      <div className="p-4 border-b border-gray-200">
        <div className="flex items-center justify-between mb-3">
          <h2 className="text-lg font-semibold">情节体系</h2>
          <Button
            size="sm"
            onClick={() => setShowAddDialog(true)}
            className="h-8"
          >
            <Plus className="w-4 h-4 mr-1" />
            新建情节
          </Button>
        </div>

        {/* 搜索框 */}
        <div className="relative">
          <Search className="absolute left-3 top-1/2 transform -translate-y-1/2 w-4 h-4 text-gray-400" />
          <Input
            placeholder="搜索情节..."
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
          {/* 左侧：情节列表 */}
          <div className="w-48 border-r border-gray-200">
            <ScrollArea className="h-full">
              <div className="p-2 space-y-1">
                {filteredPlots.length === 0 ? (
                  <div className="text-center py-8 text-sm text-gray-500">
                    {searchQuery ? '未找到匹配的情节' : '还没有创建情节'}
                  </div>
                ) : (
                  filteredPlots.map((plot) => (
                    <button
                      key={plot.id}
                      onClick={() => setSelectedPlot(plot)}
                      className={`w-full text-left p-3 rounded-lg transition-colors ${
                        selectedPlot?.id === plot.id
                          ? 'bg-blue-50 border border-blue-200'
                          : 'hover:bg-gray-50 border border-transparent'
                      }`}
                    >
                      <div className="flex items-start justify-between mb-1">
                        <span className="font-medium text-sm line-clamp-1">
                          {plot.name}
                        </span>
                        <span className="text-xs px-1.5 py-0.5 bg-gray-100 rounded">
                          {getTypeLabel(plot.type)}
                        </span>
                      </div>
                      <div className="flex items-center gap-2 text-xs">
                        <span className={getStatusColor(plot.status)}>
                          {getStatusLabel(plot.status)}
                        </span>
                        {plot.character_names && plot.character_names.length > 0 && (
                          <span className="text-gray-500">
                            {plot.character_names.length}个角色
                          </span>
                        )}
                      </div>
                    </button>
                  ))
                )}
              </div>
            </ScrollArea>
          </div>

          {/* 右侧：情节详情 */}
          <div className="flex-1">
            {selectedPlot ? (
              <PlotDetail
                workId={workId}
                plot={selectedPlot}
                onUpdate={loadPlots}
                onDelete={() => {
                  loadPlots()
                  setSelectedPlot(null)
                }}
              />
            ) : (
              <div className="flex items-center justify-center h-full text-sm text-gray-500">
                请选择一个情节查看详情
              </div>
            )}
          </div>
        </div>
      ) : (
        <PlotTimeline
          workId={workId}
          plot={selectedPlot}
          onUpdate={loadPlots}
        />
      )}

      {/* 新建情节对话框 */}
      {showAddDialog && (
        <AddPlotDialog
          workId={workId}
          onClose={() => setShowAddDialog(false)}
          onSuccess={() => {
            setShowAddDialog(false)
            loadPlots()
          }}
        />
      )}
    </div>
  )
}
