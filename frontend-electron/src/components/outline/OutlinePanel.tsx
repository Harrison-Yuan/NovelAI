import { useState, useEffect, useRef } from 'react'
import { Plus, ChevronRight, ChevronDown, BookOpen, FileText, Circle, X, Trash2, Edit3 } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { ScrollArea } from '@/components/ui/scroll-area'
import { outlineApi } from '@/api/world-bible.api'

interface OutlinePanelProps {
  projectPath: string
  onClose: () => void
}

export function OutlinePanel({ projectPath, onClose }: OutlinePanelProps) {
  const [outline, setOutline] = useState<any>(null)
  const [loading, setLoading] = useState(true)
  const [expandedVolumes, setExpandedVolumes] = useState<Set<string>>(new Set())
  const [expandedArcs, setExpandedArcs] = useState<Set<string>>(new Set())

  // 内联编辑状态: { key: "vol_xxx" | "arc_xxx" | "plot_xxx", field: "title" | "description" }
  const [editing, setEditing] = useState<{ key: string; field: string } | null>(null)
  const [editValue, setEditValue] = useState('')
  const editInputRef = useRef<HTMLInputElement | HTMLTextAreaElement>(null)

  const loadOutline = async () => {
    try {
      setLoading(true)
      const response = await outlineApi.getOutline(projectPath)
      const data = response.data
      setOutline(data)
      if (data.volumes) {
        setExpandedVolumes(new Set(data.volumes.map((v: any) => v.id)))
      }
    } catch (error) {
      console.error('加载大纲失败:', error)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (projectPath) loadOutline()
  }, [projectPath])

  useEffect(() => {
    if (editing && editInputRef.current) {
      editInputRef.current.focus()
      if (editInputRef.current instanceof HTMLInputElement) {
        editInputRef.current.select()
      }
    }
  }, [editing])

  const toggleVolume = (id: string) => {
    setExpandedVolumes(prev => {
      const next = new Set(prev)
      next.has(id) ? next.delete(id) : next.add(id)
      return next
    })
  }

  const toggleArc = (id: string) => {
    setExpandedArcs(prev => {
      const next = new Set(prev)
      next.has(id) ? next.delete(id) : next.add(id)
      return next
    })
  }

  // ── 内联编辑 ──
  const startEdit = (key: string, field: string, currentValue: string) => {
    setEditing({ key, field })
    setEditValue(currentValue)
  }

  const commitEdit = async () => {
    if (!editing) return
    const { key, field } = editing
    const value = editValue.trim()

    try {
      if (key.startsWith('vol_')) {
        await outlineApi.updateVolume(projectPath, key, { [field]: value })
      } else if (key.startsWith('arc_')) {
        await outlineApi.updateArc(projectPath, key, { [field]: value })
      } else if (key.startsWith('plot_')) {
        const updateData: any = { [field]: value }
        await outlineApi.updatePlotPoint(projectPath, key, updateData)
      }
      await loadOutline()
    } catch (error) {
      console.error('保存失败:', error)
    }
    setEditing(null)
  }

  const cancelEdit = () => {
    setEditing(null)
  }

  const handleEditKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      commitEdit()
    } else if (e.key === 'Escape') {
      cancelEdit()
    }
  }

  // ── CRUD ──
  const handleCreateVolume = async () => {
    const title = prompt('卷标题:')
    if (!title?.trim()) return
    const order = (outline?.volumes?.length || 0) + 1
    try {
      await outlineApi.createVolume(projectPath, { title: title.trim(), order })
      await loadOutline()
    } catch (error) {
      console.error('创建卷失败:', error)
    }
  }

  const handleDeleteVolume = async (volumeId: string, volumeTitle: string) => {
    if (!confirm(`确定删除卷「${volumeTitle}」及其所有篇章?`)) return
    try {
      await outlineApi.deleteVolume(projectPath, volumeId)
      await loadOutline()
    } catch (error) {
      console.error('删除卷失败:', error)
    }
  }

  const handleCreateArc = async (volumeId: string) => {
    const title = prompt('篇章标题:')
    if (!title?.trim()) return
    const volume = outline?.volumes?.find((v: any) => v.id === volumeId)
    const order = (volume?.arcs?.length || 0) + 1
    try {
      await outlineApi.createArc(projectPath, { title: title.trim(), volume_id: volumeId, order })
      await loadOutline()
    } catch (error) {
      console.error('创建篇章失败:', error)
    }
  }

  const handleDeleteArc = async (arcId: string, arcTitle: string) => {
    if (!confirm(`确定删除篇章「${arcTitle}」及其所有情节点?`)) return
    try {
      await outlineApi.deleteArc(projectPath, arcId)
      await loadOutline()
    } catch (error) {
      console.error('删除篇章失败:', error)
    }
  }

  const handleCreatePlotPoint = async (arcId: string) => {
    const title = prompt('情节点标题:')
    if (!title?.trim()) return
    const arc = findArcById(arcId)
    const order = (arc?.plot_points?.length || 0) + 1
    try {
      await outlineApi.createPlotPoint(projectPath, {
        title: title.trim(),
        description: '',
        arc_id: arcId,
        order
      })
      await loadOutline()
    } catch (error) {
      console.error('创建情节点失败:', error)
    }
  }

  const handleDeletePlotPoint = async (plotPointId: string, plotTitle: string) => {
    if (!confirm(`确定删除情节点「${plotTitle}」?`)) return
    try {
      await outlineApi.deletePlotPoint(projectPath, plotPointId)
      await loadOutline()
    } catch (error) {
      console.error('删除情节点失败:', error)
    }
  }

  const findArcById = (arcId: string) => {
    for (const v of outline?.volumes || []) {
      for (const a of v.arcs || []) {
        if (a.id === arcId) return a
      }
    }
    return null
  }

  // ── 渲染内联编辑输入 ──
  const renderEditInput = () => {
    const isMultiline = editing?.field === 'description'
    const sharedClass = 'w-full px-1 py-0.5 text-sm border border-blue-400 rounded outline-none bg-white'
    if (isMultiline) {
      return (
        <textarea
          ref={editInputRef as any}
          value={editValue}
          onChange={e => setEditValue(e.target.value)}
          onBlur={commitEdit}
          onKeyDown={e => { if (e.key === 'Escape') cancelEdit() }}
          className={sharedClass + ' resize-none'}
          rows={3}
        />
      )
    }
    return (
      <input
        ref={editInputRef as any}
        value={editValue}
        onChange={e => setEditValue(e.target.value)}
        onBlur={commitEdit}
        onKeyDown={handleEditKeyDown}
        className={sharedClass}
      />
    )
  }

  // ── 标题渲染（可双击编辑） ──
  const renderTitle = (key: string, title: string, defaultTitle: string, className: string) => {
    if (editing?.key === key && editing?.field === 'title') {
      return renderEditInput()
    }
    return (
      <span
        className={className + ' cursor-default'}
        onDoubleClick={() => startEdit(key, 'title', title || '')}
        title="双击编辑"
      >
        {title || defaultTitle}
      </span>
    )
  }

  const renderDescription = (key: string, description: string, className: string) => {
    if (editing?.key === key && editing?.field === 'description') {
      return renderEditInput()
    }
    return (
      <p
        className={className + ' cursor-default'}
        onDoubleClick={() => startEdit(key, 'description', description || '')}
        title="双击编辑描述"
      >
        {description || ''}
      </p>
    )
  }

  if (loading) {
    return (
      <div className="w-[400px] bg-white border-l border-gray-200 flex items-center justify-center h-full">
        <div className="text-sm text-gray-500">加载中...</div>
      </div>
    )
  }

  const volumes = outline?.volumes || []

  return (
    <div className="w-[400px] bg-white border-l border-gray-200 flex flex-col h-full">
      {/* 头部 */}
      <div className="flex-none p-4 border-b border-gray-200">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-semibold">大纲管理</h2>
          <div className="flex items-center gap-2">
            <Button size="sm" variant="outline" onClick={handleCreateVolume}>
              <Plus className="h-4 w-4 mr-1" />
              新建卷
            </Button>
            <Button size="sm" variant="ghost" onClick={onClose} className="h-8 w-8 p-0">
              <X className="h-4 w-4" />
            </Button>
          </div>
        </div>
      </div>

      <ScrollArea className="flex-1 p-4">
        {volumes.length === 0 ? (
          <div className="text-center text-sm text-gray-500 py-8 space-y-3">
            <BookOpen className="h-8 w-8 text-gray-300 mx-auto" />
            <p>暂无大纲</p>
            <p className="text-xs">点击「新建卷」开始规划你的故事结构</p>
          </div>
        ) : (
          <div className="space-y-3">
            {volumes.map((volume: any) => (
              <div key={volume.id} className="border border-gray-100 rounded-lg">
                {/* 卷头部 */}
                <div className="flex items-center gap-1 p-2 bg-gray-50 rounded-t-lg group">
                  <button onClick={() => toggleVolume(volume.id)} className="p-0.5">
                    {expandedVolumes.has(volume.id) ? (
                      <ChevronDown className="h-4 w-4 text-gray-500" />
                    ) : (
                      <ChevronRight className="h-4 w-4 text-gray-500" />
                    )}
                  </button>
                  <BookOpen className="h-4 w-4 text-blue-500 ml-1" />
                  {renderTitle(volume.id, volume.title, '未命名卷', 'font-medium text-sm flex-1')}
                  <span className="text-xs text-gray-400 mr-1">{volume.arcs?.length || 0} 篇章</span>
                  <button
                    onClick={() => handleCreateArc(volume.id)}
                    className="p-0.5 text-gray-400 hover:text-green-600 opacity-0 group-hover:opacity-100 transition-opacity"
                    title="添加篇章"
                  >
                    <Plus className="h-3.5 w-3.5" />
                  </button>
                  <button
                    onClick={() => startEdit(volume.id, 'title', volume.title || '')}
                    className="p-0.5 text-gray-400 hover:text-blue-600 opacity-0 group-hover:opacity-100 transition-opacity"
                    title="重命名"
                  >
                    <Edit3 className="h-3 w-3" />
                  </button>
                  <button
                    onClick={() => handleDeleteVolume(volume.id, volume.title)}
                    className="p-0.5 text-gray-400 hover:text-red-600 opacity-0 group-hover:opacity-100 transition-opacity"
                    title="删除卷"
                  >
                    <Trash2 className="h-3 w-3" />
                  </button>
                </div>

                {/* 卷描述 */}
                {expandedVolumes.has(volume.id) && volume.description && (
                  <div className="px-4 py-1.5">
                    {renderDescription(volume.id, volume.description, 'text-xs text-gray-500')}
                  </div>
                )}

                {/* 篇章列表 */}
                {expandedVolumes.has(volume.id) && (
                  <div className="px-2 pb-2 space-y-1">
                    {volume.arcs?.length > 0 ? (
                      volume.arcs.map((arc: any) => (
                        <div key={arc.id} className="border border-gray-100 rounded">
                          <div className="flex items-center gap-1 p-2 group">
                            <button onClick={() => toggleArc(arc.id)} className="p-0.5">
                              {expandedArcs.has(arc.id) ? (
                                <ChevronDown className="h-3 w-3 text-gray-400" />
                              ) : (
                                <ChevronRight className="h-3 w-3 text-gray-400" />
                              )}
                            </button>
                            <FileText className="h-3.5 w-3.5 text-green-500" />
                            {renderTitle(arc.id, arc.title, '未命名篇章', 'text-sm flex-1')}
                            <span className="text-xs text-gray-400 mr-1">{arc.plot_points?.length || 0}</span>
                            <button
                              onClick={() => handleCreatePlotPoint(arc.id)}
                              className="p-0.5 text-gray-400 hover:text-green-600 opacity-0 group-hover:opacity-100 transition-opacity"
                              title="添加情节点"
                            >
                              <Plus className="h-3 w-3" />
                            </button>
                            <button
                              onClick={() => startEdit(arc.id, 'title', arc.title || '')}
                              className="p-0.5 text-gray-400 hover:text-blue-600 opacity-0 group-hover:opacity-100 transition-opacity"
                              title="重命名"
                            >
                              <Edit3 className="h-2.5 w-2.5" />
                            </button>
                            <button
                              onClick={() => handleDeleteArc(arc.id, arc.title)}
                              className="p-0.5 text-gray-400 hover:text-red-600 opacity-0 group-hover:opacity-100 transition-opacity"
                              title="删除篇章"
                            >
                              <Trash2 className="h-2.5 w-2.5" />
                            </button>
                          </div>

                          {/* 篇章描述 */}
                          {expandedArcs.has(arc.id) && arc.description && (
                            <div className="px-6 py-0.5">
                              {renderDescription(arc.id, arc.description, 'text-xs text-gray-500')}
                            </div>
                          )}

                          {/* 情节点 */}
                          {expandedArcs.has(arc.id) && arc.plot_points?.length > 0 && (
                            <div className="px-4 pb-2 space-y-0.5">
                              {arc.plot_points.map((point: any) => (
                                <div key={point.id} className="flex items-center gap-1.5 p-1.5 group hover:bg-gray-50 rounded">
                                  <Circle className="h-2 w-2 text-gray-400 fill-current flex-none" />
                                  {renderTitle(point.id, point.title, '未命名情节', 'text-xs text-gray-700 flex-1')}
                                  {point.chapter_range && (
                                    <span className="text-xs text-gray-400">({point.chapter_range})</span>
                                  )}
                                  <button
                                    onClick={() => startEdit(point.id, 'title', point.title || '')}
                                    className="p-0.5 text-gray-400 hover:text-blue-600 opacity-0 group-hover:opacity-100 transition-opacity"
                                    title="重命名"
                                  >
                                    <Edit3 className="h-2.5 w-2.5" />
                                  </button>
                                  <button
                                    onClick={() => handleDeletePlotPoint(point.id, point.title)}
                                    className="p-0.5 text-gray-400 hover:text-red-600 opacity-0 group-hover:opacity-100 transition-opacity"
                                    title="删除"
                                  >
                                    <Trash2 className="h-2.5 w-2.5" />
                                  </button>
                                </div>
                              ))}
                            </div>
                          )}

                          {/* 空情节点状态 */}
                          {expandedArcs.has(arc.id) && (!arc.plot_points || arc.plot_points.length === 0) && (
                            <div className="px-4 pb-2">
                              <button
                                onClick={() => handleCreatePlotPoint(arc.id)}
                                className="text-xs text-gray-400 hover:text-green-600 ml-6"
                              >
                                + 添加情节点
                              </button>
                            </div>
                          )}
                        </div>
                      ))
                    ) : (
                      <div className="py-2 text-center">
                        <button
                          onClick={() => handleCreateArc(volume.id)}
                          className="text-xs text-gray-400 hover:text-green-600"
                        >
                          + 添加篇章
                        </button>
                      </div>
                    )}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </ScrollArea>
    </div>
  )
}
