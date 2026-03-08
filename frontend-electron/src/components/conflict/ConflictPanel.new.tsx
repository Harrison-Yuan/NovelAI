/**
 * 矛盾管理面板（重构版 - 使用世界圣经 API）
 * 
 * 改造要点：
 * 1. 使用新的世界圣经 API
 * 2. 新增矛盾类型、状态、强度管理
 * 3. 新增参与者管理
 * 4. 新增时间线管理
 */

import { useState, useEffect } from 'react'
import { Plus, Search, Zap, Users, Clock, Trash2 } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { ScrollArea } from '@/components/ui/scroll-area'
import { conflictApi } from '@/api/world-bible.api'
import { ConflictEditor } from './ConflictEditor.new'

// ==================== 类型定义 ====================

export interface Conflict {
  id: string
  name: string
  type: string
  description: string
  status: string
  intensity: number
  participants: Array<{
    entity: string
    role: string
    stance: string
  }>
  timeline: Array<{
    chapter: number
    event: string
    action: string
  }>
  source: 'user' | 'l1_extracted' | 'agent'
  created_at: string
  updated_at: string
}

interface ConflictPanelProps {
  projectPath: string
}

// ==================== 主组件 ====================

export function ConflictPanel({ projectPath }: ConflictPanelProps) {
  const [conflicts, setConflicts] = useState<Conflict[]>([])
  const [selectedConflict, setSelectedConflict] = useState<Conflict | null>(null)
  const [searchQuery, setSearchQuery] = useState('')
  const [statusFilter, setStatusFilter] = useState<string>('')
  const [loading, setLoading] = useState(true)

  // 加载矛盾列表
  const loadConflicts = async () => {
    try {
      setLoading(true)
      const response = await conflictApi.getConflicts(projectPath, statusFilter || undefined)
      setConflicts(response.data.conflicts || [])
      
      if (response.data.conflicts.length > 0 && !selectedConflict) {
        setSelectedConflict(response.data.conflicts[0])
      }
      
      console.log('✅ 加载了', response.data.conflicts.length, '个矛盾')
    } catch (error) {
      console.error('❌ 加载矛盾列表失败:', error)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (projectPath) {
      loadConflicts()
    }
  }, [projectPath, statusFilter])

  // 过滤矛盾
  const filteredConflicts = conflicts.filter(conflict =>
    conflict.name.toLowerCase().includes(searchQuery.toLowerCase()) ||
    conflict.description?.toLowerCase().includes(searchQuery.toLowerCase())
  )

  // 获取矛盾类型标签
  const getTypeLabel = (type: string) => {
    const labels: Record<string, string> = {
      'internal': '内部矛盾',
      'external': '外部矛盾',
      'person_vs_person': '人与人',
      'person_vs_society': '人与社会',
      'person_vs_nature': '人与自然',
      'person_vs_self': '人与自我'
    }
    return labels[type] || type
  }

  // 获取矛盾状态标签
  const getStatusLabel = (status: string) => {
    const labels: Record<string, string> = {
      'planning': '计划中',
      'ongoing': '进行中',
      'escalating': '升级中',
      'resolved': '已解决'
    }
    return labels[status] || status
  }

  // 获取矛盾状态颜色
  const getStatusColor = (status: string) => {
    const colors: Record<string, string> = {
      'planning': 'text-gray-500 bg-gray-100',
      'ongoing': 'text-blue-500 bg-blue-100',
      'escalating': 'text-red-500 bg-red-100',
      'resolved': 'text-green-500 bg-green-100'
    }
    return colors[status] || 'text-gray-500 bg-gray-100'
  }

  // 处理创建矛盾
  const handleCreateConflict = async () => {
    try {
      const response = await conflictApi.createConflict(projectPath, {
        name: '新矛盾',
        type: 'internal',
        description: '',
        intensity: 5
      })

      const newConflict = response.data
      setConflicts([...conflicts, newConflict])
      setSelectedConflict(newConflict)
      
      console.log('✅ 矛盾创建成功')
    } catch (error) {
      console.error('创建矛盾失败:', error)
      alert(`创建矛盾失败: ${error}`)
    }
  }

  // 处理删除矛盾
  const handleDeleteConflict = async (conflict: Conflict) => {
    if (window.confirm(`确定要删除矛盾「${conflict.name}」吗？`)) {
      try {
        await conflictApi.deleteConflict(projectPath, conflict.id)

        setConflicts(conflicts.filter(c => c.id !== conflict.id))
        if (selectedConflict?.id === conflict.id) {
          setSelectedConflict(null)
        }

        console.log('✅ 矛盾删除成功')
      } catch (error) {
        console.error('删除矛盾失败:', error)
        alert(`删除矛盾失败: ${error}`)
      }
    }
  }

  // 处理保存矛盾
  const handleSaveConflict = (updatedConflict: Conflict) => {
    setConflicts(conflicts.map(c =>
      c.id === updatedConflict.id ? updatedConflict : c
    ))
    setSelectedConflict(updatedConflict)
  }

  // 处理字段更新
  const handleFieldChange = async (conflictId: string, updates: Partial<Conflict>) => {
    try {
      await conflictApi.updateConflict(projectPath, conflictId, updates as any)

      // 更新本地状态
      setConflicts(conflicts.map(c =>
        c.id === conflictId ? { ...c, ...updates } : c
      ))

      if (selectedConflict?.id === conflictId) {
        setSelectedConflict({ ...selectedConflict, ...updates })
      }

      console.log(`✅ 矛盾已自动保存`)
    } catch (error) {
      console.error('自动保存失败:', error)
    }
  }

  // 渲染强度条
  const renderIntensityBar = (intensity: number) => {
    const filled = Math.round((intensity / 10) * 10)
    return (
      <div className="flex items-center gap-1">
        {Array.from({ length: 10 }).map((_, i) => (
          <div
            key={i}
            className={`w-1 h-3 rounded ${
              i < filled ? 'bg-red-500' : 'bg-gray-200'
            }`}
          />
        ))}
        <span className="text-xs text-gray-500 ml-1">{intensity}</span>
      </div>
    )
  }

  return (
    <>
      {/* 矛盾编辑面板 - 有选中矛盾时显示 */}
      {selectedConflict && (
        <ConflictEditor
          conflict={selectedConflict}
          projectPath={projectPath}
          onClose={() => setSelectedConflict(null)}
          onSave={handleSaveConflict}
          onFieldChange={handleFieldChange}
        />
      )}

      {/* 矛盾列表面板 - 始终显示 */}
      <div className="w-[300px] bg-white border-l border-gray-200 flex flex-col h-full">
        {/* 头部 */}
        <div className="flex-none p-4 border-b border-gray-200">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-lg font-semibold">矛盾体系</h2>
            <Button
              size="sm"
              onClick={handleCreateConflict}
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
              placeholder="搜索矛盾..."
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
              variant={statusFilter === 'ongoing' ? 'default' : 'outline'}
              size="sm"
              onClick={() => setStatusFilter('ongoing')}
              className="flex-1 text-xs"
            >
              进行中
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

        {/* 矛盾列表 */}
        <ScrollArea className="flex-1">
          {loading ? (
            <div className="p-4 text-center text-sm text-gray-500">加载中...</div>
          ) : filteredConflicts.length === 0 ? (
            <div className="p-4 text-center text-sm text-gray-500">暂无矛盾</div>
          ) : (
            <div className="p-2">
              {filteredConflicts.map(conflict => (
                <div
                  key={conflict.id}
                  className={`
                    p-3 mb-2 rounded-lg cursor-pointer transition-colors
                    hover:bg-gray-50
                    ${selectedConflict?.id === conflict.id ? 'bg-blue-50 border border-blue-200' : 'border border-gray-200'}
                  `}
                  onClick={() => setSelectedConflict(conflict)}
                >
                  {/* 矛盾名称 */}
                  <div className="flex items-start justify-between mb-2">
                    <h3 className="text-sm font-medium flex-1">{conflict.name}</h3>
                    <Button
                      variant="ghost"
                      size="sm"
                      className="h-6 w-6 p-0 opacity-0 group-hover:opacity-100"
                      onClick={(e) => {
                        e.stopPropagation()
                        handleDeleteConflict(conflict)
                      }}
                    >
                      <Trash2 className="h-3 w-3" />
                    </Button>
                  </div>

                  {/* 矛盾类型和状态 */}
                  <div className="flex items-center gap-2 mb-2">
                    <span className="text-xs px-2 py-0.5 rounded bg-gray-100 text-gray-600">
                      {getTypeLabel(conflict.type)}
                    </span>
                    <span className={`text-xs px-2 py-0.5 rounded ${getStatusColor(conflict.status)}`}>
                      {getStatusLabel(conflict.status)}
                    </span>
                  </div>

                  {/* 强度条 */}
                  <div className="mb-2">
                    {renderIntensityBar(conflict.intensity)}
                  </div>

                  {/* 参与者和时间线 */}
                  <div className="flex items-center gap-3 text-xs text-gray-500">
                    <div className="flex items-center gap-1">
                      <Users className="h-3 w-3" />
                      <span>{conflict.participants?.length || 0}</span>
                    </div>
                    <div className="flex items-center gap-1">
                      <Clock className="h-3 w-3" />
                      <span>{conflict.timeline?.length || 0}</span>
                    </div>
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
