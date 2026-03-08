/**
 * 伏笔管理面板（全新模块 - 使用世界圣经 API）
 * 
 * 功能：
 * 1. 伏笔列表展示
 * 2. 伏笔创建/编辑/删除
 * 3. 埋下伏笔（章节、上下文）
 * 4. 提示/线索管理
 * 5. 伏笔状态管理
 * 6. 重要性标记
 */

import { useState, useEffect } from 'react'
import { Plus, Search, Lightbulb, Clock, Trash2, CheckCircle, XCircle } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { ScrollArea } from '@/components/ui/scroll-area'
import { foreshadowingApi } from '@/api/world-bible.api'
import { ForeshadowingEditor } from './ForeshadowingEditor'

// ==================== 类型定义 ====================

export interface Foreshadowing {
  id: string
  title: string
  description: string
  planted_at: number
  planted_context: string
  status: 'active' | 'resolved' | 'abandoned'
  importance: number
  hints: Array<{
    chapter: number
    content: string
  }>
  resolution?: string
  resolved_at?: number
  source: 'user' | 'l1_extracted' | 'agent'
  created_at: string
  updated_at: string
}

interface ForeshadowingPanelProps {
  projectPath: string
}

// ==================== 主组件 ====================

export function ForeshadowingPanel({ projectPath }: ForeshadowingPanelProps) {
  const [foreshadowing, setForeshadowing] = useState<Foreshadowing[]>([])
  const [selectedForeshadowing, setSelectedForeshadowing] = useState<Foreshadowing | null>(null)
  const [searchQuery, setSearchQuery] = useState('')
  const [statusFilter, setStatusFilter] = useState<string>('')
  const [loading, setLoading] = useState(true)

  // 加载伏笔列表
  const loadForeshadowing = async () => {
    try {
      setLoading(true)
      const response = await foreshadowingApi.getForeshadowing(projectPath, statusFilter || undefined)
      setForeshadowing(response.data.foreshadowing || [])
      
      if (response.data.foreshadowing.length > 0 && !selectedForeshadowing) {
        setSelectedForeshadowing(response.data.foreshadowing[0])
      }
      
      console.log('✅ 加载了', response.data.foreshadowing.length, '个伏笔')
    } catch (error) {
      console.error('❌ 加载伏笔列表失败:', error)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (projectPath) {
      loadForeshadowing()
    }
  }, [projectPath, statusFilter])

  // 过滤伏笔
  const filteredForeshadowing = foreshadowing.filter(item =>
    item.title.toLowerCase().includes(searchQuery.toLowerCase()) ||
    item.description?.toLowerCase().includes(searchQuery.toLowerCase())
  )

  // 获取状态标签
  const getStatusLabel = (status: string) => {
    const labels: Record<string, string> = {
      'active': '活跃',
      'resolved': '已解决',
      'abandoned': '已放弃'
    }
    return labels[status] || status
  }

  // 获取状态颜色
  const getStatusColor = (status: string) => {
    const colors: Record<string, string> = {
      'active': 'text-blue-500 bg-blue-100',
      'resolved': 'text-green-500 bg-green-100',
      'abandoned': 'text-gray-500 bg-gray-100'
    }
    return colors[status] || 'text-gray-500 bg-gray-100'
  }

  // 获取状态图标
  const getStatusIcon = (status: string) => {
    switch (status) {
      case 'active':
        return <Lightbulb className="h-4 w-4 text-blue-500" />
      case 'resolved':
        return <CheckCircle className="h-4 w-4 text-green-500" />
      case 'abandoned':
        return <XCircle className="h-4 w-4 text-gray-500" />
      default:
        return <Lightbulb className="h-4 w-4 text-gray-500" />
    }
  }

  // 处理创建伏笔
  const handleCreateForeshadowing = async () => {
    try {
      const response = await foreshadowingApi.createForeshadowing(projectPath, {
        title: '新伏笔',
        description: '',
        planted_at: 1,
        planted_context: '',
        importance: 5
      })

      const newForeshadowing = response.data
      setForeshadowing([...foreshadowing, newForeshadowing])
      setSelectedForeshadowing(newForeshadowing)
      
      console.log('✅ 伏笔创建成功')
    } catch (error) {
      console.error('创建伏笔失败:', error)
      alert(`创建伏笔失败: ${error}`)
    }
  }

  // 处理删除伏笔
  const handleDeleteForeshadowing = async (item: Foreshadowing) => {
    if (window.confirm(`确定要删除伏笔「${item.title}」吗？`)) {
      try {
        await foreshadowingApi.deleteForeshadowing(projectPath, item.id)

        setForeshadowing(foreshadowing.filter(f => f.id !== item.id))
        if (selectedForeshadowing?.id === item.id) {
          setSelectedForeshadowing(null)
        }

        console.log('✅ 伏笔删除成功')
      } catch (error) {
        console.error('删除伏笔失败:', error)
        alert(`删除伏笔失败: ${error}`)
      }
    }
  }

  // 处理保存伏笔
  const handleSaveForeshadowing = (updatedForeshadowing: Foreshadowing) => {
    setForeshadowing(foreshadowing.map(f =>
      f.id === updatedForeshadowing.id ? updatedForeshadowing : f
    ))
    setSelectedForeshadowing(updatedForeshadowing)
  }

  // 处理字段更新
  const handleFieldChange = async (foreshadowingId: string, updates: Partial<Foreshadowing>) => {
    try {
      await foreshadowingApi.updateForeshadowing(projectPath, foreshadowingId, updates as any)

      // 更新本地状态
      setForeshadowing(foreshadowing.map(f =>
        f.id === foreshadowingId ? { ...f, ...updates } : f
      ))

      if (selectedForeshadowing?.id === foreshadowingId) {
        setSelectedForeshadowing({ ...selectedForeshadowing, ...updates })
      }

      console.log(`✅ 伏笔已自动保存`)
    } catch (error) {
      console.error('自动保存失败:', error)
    }
  }

  // 渲染重要性条
  const renderImportanceBar = (importance: number) => {
    const filled = Math.round((importance / 10) * 10)
    return (
      <div className="flex items-center gap-1">
        {Array.from({ length: 10 }).map((_, i) => (
          <div
            key={i}
            className={`w-1 h-3 rounded ${
              i < filled ? 'bg-yellow-500' : 'bg-gray-200'
            }`}
          />
        ))}
        <span className="text-xs text-gray-500 ml-1">{importance}</span>
      </div>
    )
  }

  return (
    <>
      {/* 伏笔编辑面板 - 有选中伏笔时显示 */}
      {selectedForeshadowing && (
        <ForeshadowingEditor
          foreshadowing={selectedForeshadowing}
          projectPath={projectPath}
          onClose={() => setSelectedForeshadowing(null)}
          onSave={handleSaveForeshadowing}
          onFieldChange={handleFieldChange}
        />
      )}

      {/* 伏笔列表面板 - 始终显示 */}
      <div className="w-[300px] bg-white border-l border-gray-200 flex flex-col h-full">
        {/* 头部 */}
        <div className="flex-none p-4 border-b border-gray-200">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-lg font-semibold">伏笔管理</h2>
            <Button
              size="sm"
              onClick={handleCreateForeshadowing}
            >
              <Plus className="h-4 w-4 mr-1" />
              新建
            </Button>
          </div>

          {/* 搜索框 */}
          <div className="relative mb-3">
            <Search className="absolute left-2 top-1/2 transform -translate-y-1/2 h-4 w-4 text-gray-400" />
            <Input
              type="text"
              placeholder="搜索伏笔..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="pl-8 h-9 text-sm"
            />
          </div>

          {/* 状态筛选 */}
          <div className="flex gap-2">
            <Button
              variant={statusFilter === '' ? 'default' : 'outline'}
              size="sm"
              onClick={() => setStatusFilter('')}
              className="flex-1 text-xs"
            >
              全部
            </Button>
            <Button
              variant={statusFilter === 'active' ? 'default' : 'outline'}
              size="sm"
              onClick={() => setStatusFilter('active')}
              className="flex-1 text-xs"
            >
              活跃
            </Button>
            <Button
              variant={statusFilter === 'resolved' ? 'default' : 'outline'}
              size="sm"
              onClick={() => setStatusFilter('resolved')}
              className="flex-1 text-xs"
            >
              已解决
            </Button>
          </div>
        </div>

        {/* 伏笔列表 */}
        <ScrollArea className="flex-1">
          {loading ? (
            <div className="p-4 text-center text-sm text-gray-500">加载中...</div>
          ) : filteredForeshadowing.length === 0 ? (
            <div className="p-4 text-center text-sm text-gray-500">暂无伏笔</div>
          ) : (
            <div className="p-2">
              {filteredForeshadowing.map(item => (
                <div
                  key={item.id}
                  className={`
                    p-3 mb-2 rounded-lg cursor-pointer transition-colors
                    hover:bg-gray-50
                    ${selectedForeshadowing?.id === item.id ? 'bg-blue-50 border border-blue-200' : 'border border-gray-200'}
                  `}
                  onClick={() => setSelectedForeshadowing(item)}
                >
                  {/* 伏笔标题 */}
                  <div className="flex items-start justify-between mb-2">
                    <div className="flex items-center gap-2 flex-1">
                      {getStatusIcon(item.status)}
                      <h3 className="text-sm font-medium flex-1">{item.title}</h3>
                    </div>
                    <Button
                      variant="ghost"
                      size="sm"
                      className="h-6 w-6 p-0 opacity-0 group-hover:opacity-100"
                      onClick={(e) => {
                        e.stopPropagation()
                        handleDeleteForeshadowing(item)
                      }}
                    >
                      <Trash2 className="h-3 w-3" />
                    </Button>
                  </div>

                  {/* 状态标签 */}
                  <div className="flex items-center gap-2 mb-2">
                    <span className={`text-xs px-2 py-0.5 rounded ${getStatusColor(item.status)}`}>
                      {getStatusLabel(item.status)}
                    </span>
                    <span className="text-xs text-gray-500">
                      第{item.planted_at}章
                    </span>
                  </div>

                  {/* 重要性条 */}
                  <div className="mb-2">
                    {renderImportanceBar(item.importance)}
                  </div>

                  {/* 提示数量 */}
                  <div className="flex items-center gap-1 text-xs text-gray-500">
                    <Clock className="h-3 w-3" />
                    <span>{item.hints?.length || 0} 个提示</span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </ScrollArea>
      </div>
    </>
  )
}
