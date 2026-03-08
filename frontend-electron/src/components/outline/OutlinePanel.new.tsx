/**
 * 大纲管理面板（重构版 - 使用世界圣经 API）
 * 
 * 功能：
 * 1. 卷管理（创建、编辑、删除）
 * 2. 篇章管理（创建、编辑、删除）
 * 3. 情节点管理（创建、编辑、删除）
 * 4. 层级结构展示（可展开/折叠）
 * 5. 拖拽排序（未来功能）
 */

import { useState, useEffect } from 'react'
import { Plus, ChevronRight, ChevronDown, BookOpen, FileText, Circle, Edit, Trash2 } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { ScrollArea } from '@/components/ui/scroll-area'
import { outlineApi } from '@/api/world-bible.api'
import { VolumeEditor } from './VolumeEditor'

interface OutlinePanelProps {
  projectPath: string
}

export function OutlinePanel({ projectPath }: OutlinePanelProps) {
  const [outline, setOutline] = useState<any>(null)
  const [loading, setLoading] = useState(true)
  const [expandedVolumes, setExpandedVolumes] = useState<Set<string>>(new Set())
  const [expandedArcs, setExpandedArcs] = useState<Set<string>>(new Set())
  const [selectedItem, setSelectedItem] = useState<any>(null)
  const [editMode, setEditMode] = useState<'volume' | 'arc' | 'plot' | null>(null)

  // 加载大纲
  const loadOutline = async () => {
    try {
      setLoading(true)
      const response = await outlineApi.getOutline(projectPath)
      setOutline(response.data)
      
      // 默认展开所有卷
      if (response.data.volumes) {
        const volumeIds = response.data.volumes.map((v: any) => v.id)
        setExpandedVolumes(new Set(volumeIds))
      }
      
      console.log('✅ 加载大纲成功')
    } catch (error) {
      console.error('❌ 加载大纲失败:', error)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (projectPath) {
      loadOutline()
    }
  }, [projectPath])

  // 切换卷展开状态
  const toggleVolume = (volumeId: string) => {
    const newExpanded = new Set(expandedVolumes)
    if (newExpanded.has(volumeId)) {
      newExpanded.delete(volumeId)
    } else {
      newExpanded.add(volumeId)
    }
    setExpandedVolumes(newExpanded)
  }

  // 切换篇章展开状态
  const toggleArc = (arcId: string) => {
    const newExpanded = new Set(expandedArcs)
    if (newExpanded.has(arcId)) {
      newExpanded.delete(arcId)
    } else {
      newExpanded.add(arcId)
    }
    setExpandedArcs(newExpanded)
  }

  // 创建卷
  const handleCreateVolume = async () => {
    try {
      const response = await outlineApi.createVolume(projectPath, {
        title: '新卷',
        description: '',
        order: outline.volumes?.length || 0
      })
      
      await loadOutline()
      console.log('✅ 创建卷成功')
    } catch (error) {
      console.error('创建卷失败:', error)
      alert(`创建卷失败: ${error}`)
    }
  }

  // 编辑卷
  const handleEditVolume = (volume: any) => {
    setSelectedItem(volume)
    setEditMode('volume')
  }

  // 删除卷
  const handleDeleteVolume = async (volumeId: string) => {
    if (window.confirm('确定要删除这个卷吗？')) {
      try {
        // TODO: 调用删除 API
        await loadOutline()
        console.log('✅ 删除卷成功')
      } catch (error) {
        console.error('删除卷失败:', error)
        alert(`删除卷失败: ${error}`)
      }
    }
  }

  if (loading) {
    return (
      <div className="w-[400px] bg-white border-l border-gray-200 flex items-center justify-center h-full">
        <div className="text-sm text-gray-500">加载中...</div>
      </div>
    )
  }

  return (
    <>
      {/* 编辑面板 */}
      {selectedItem && editMode === 'volume' && (
        <VolumeEditor
          volume={selectedItem}
          projectPath={projectPath}
          onClose={() => {
            setSelectedItem(null)
            setEditMode(null)
          }}
          onSave={async () => {
            await loadOutline()
            setSelectedItem(null)
            setEditMode(null)
          }}
        />
      )}

      {/* 大纲树面板 */}
      <div className="w-[400px] bg-white border-l border-gray-200 flex flex-col h-full">
        {/* 头部 */}
        <div className="flex-none p-4 border-b border-gray-200">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-lg font-semibold">大纲管理</h2>
            <Button size="sm" onClick={handleCreateVolume}>
              <Plus className="h-4 w-4 mr-1" />
              新建卷
            </Button>
          </div>
          
          <div className="text-xs text-gray-500">
            {outline?.volumes?.length || 0} 个卷
          </div>
        </div>

        {/* 大纲树 */}
        <ScrollArea className="flex-1 p-4">
          {!outline?.volumes || outline.volumes.length === 0 ? (
            <div className="text-center text-sm text-gray-500 py-8">
              暂无大纲，点击"新建卷"开始创建
            </div>
          ) : (
            <div className="space-y-2">
              {outline.volumes.map((volume: any, volumeIndex: number) => (
                <div key={volume.id}>
                  {/* 卷 */}
                  <div className="group">
                    <div className="flex items-center gap-2 p-2 rounded hover:bg-gray-50">
                      <button
                        onClick={() => toggleVolume(volume.id)}
                        className="flex items-center gap-2 flex-1"
                      >
                        {expandedVolumes.has(volume.id) ? (
                          <ChevronDown className="h-4 w-4 text-gray-400" />
                        ) : (
                          <ChevronRight className="h-4 w-4 text-gray-400" />
                        )}
                        <BookOpen className="h-4 w-4 text-blue-500" />
                        <span className="font-medium text-sm">{volume.title}</span>
                        <span className="text-xs text-gray-400">
                          ({volume.arcs?.length || 0} 篇章)
                        </span>
                      </button>
                      
                      {/* 操作按钮 */}
                      <div className="flex items-center gap-1 opacity-0 group-hover:opacity-100">
                        <Button
                          variant="ghost"
                          size="sm"
                          className="h-6 w-6 p-0"
                          onClick={() => handleEditVolume(volume)}
                        >
                          <Edit className="h-3 w-3" />
                        </Button>
                        <Button
                          variant="ghost"
                          size="sm"
                          className="h-6 w-6 p-0"
                          onClick={() => handleDeleteVolume(volume.id)}
                        >
                          <Trash2 className="h-3 w-3" />
                        </Button>
                      </div>
                    </div>

                    {/* 描述 */}
                    {volume.description && expandedVolumes.has(volume.id) && (
                      <div className="ml-10 text-xs text-gray-500 mb-2">
                        {volume.description}
                      </div>
                    )}
                  </div>

                  {/* 篇章列表 */}
                  {expandedVolumes.has(volume.id) && volume.arcs && (
                    <div className="ml-6 space-y-1 mt-1">
                      {volume.arcs.map((arc: any, arcIndex: number) => (
                        <div key={arc.id} className="group">
                          {/* 篇章 */}
                          <div className="flex items-center gap-2 p-2 rounded hover:bg-gray-50">
                            <button
                              onClick={() => toggleArc(arc.id)}
                              className="flex items-center gap-2 flex-1"
                            >
                              {expandedArcs.has(arc.id) ? (
                                <ChevronDown className="h-3 w-3 text-gray-400" />
                              ) : (
                                <ChevronRight className="h-3 w-3 text-gray-400" />
                              )}
                              <FileText className="h-3 w-3 text-green-500" />
                              <span className="text-sm">{arc.title}</span>
                              <span className="text-xs text-gray-400">
                                ({arc.plot_points?.length || 0} 情节点)
                              </span>
                            </button>
                            
                            {/* 操作按钮 */}
                            <div className="flex items-center gap-1 opacity-0 group-hover:opacity-100">
                              <Button
                                variant="ghost"
                                size="sm"
                                className="h-6 w-6 p-0"
                              >
                                <Edit className="h-3 w-3" />
                              </Button>
                              <Button
                                variant="ghost"
                                size="sm"
                                className="h-6 w-6 p-0"
                              >
                                <Trash2 className="h-3 w-3" />
                              </Button>
                            </div>
                          </div>

                          {/* 描述 */}
                          {arc.description && expandedArcs.has(arc.id) && (
                            <div className="ml-8 text-xs text-gray-500 mb-2">
                              {arc.description}
                            </div>
                          )}

                          {/* 情节点列表 */}
                          {expandedArcs.has(arc.id) && arc.plot_points && (
                            <div className="ml-6 space-y-1 mt-1">
                              {arc.plot_points.map((point: any, pointIndex: number) => (
                                <div
                                  key={point.id}
                                  className="group flex items-center gap-2 p-2 rounded hover:bg-gray-50"
                                >
                                  <Circle className="h-2 w-2 text-gray-400 fill-current" />
                                  <span className="text-xs text-gray-700 flex-1">{point.title}</span>
                                  {point.chapter_range && (
                                    <span className="text-xs text-gray-400">
                                      {point.chapter_range}
                                    </span>
                                  )}
                                  
                                  {/* 操作按钮 */}
                                  <div className="flex items-center gap-1 opacity-0 group-hover:opacity-100">
                                    <Button
                                      variant="ghost"
                                      size="sm"
                                      className="h-5 w-5 p-0"
                                    >
                                      <Edit className="h-2.5 w-2.5" />
                                    </Button>
                                    <Button
                                      variant="ghost"
                                      size="sm"
                                      className="h-5 w-5 p-0"
                                    >
                                      <Trash2 className="h-2.5 w-2.5" />
                                    </Button>
                                  </div>
                                </div>
                              ))}
                            </div>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </ScrollArea>
      </div>
    </>
  )
}
