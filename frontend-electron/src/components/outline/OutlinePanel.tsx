import { useState, useEffect, useRef } from 'react'
import { Plus, ChevronRight, ChevronDown, BookOpen, Circle, X, Trash2, Edit3 } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { PanelShell } from '@/components/panel/PanelShell'
import { outlineApi } from '@/api/world-bible.api'
import { confirmDialog, promptDialog } from '@/components/ui/feedback'

interface OutlinePanelProps {
  projectPath: string
  onClose: () => void
}

export function OutlinePanel({ projectPath, onClose }: OutlinePanelProps) {
  const [outline, setOutline] = useState<any>(null)
  const [loading, setLoading] = useState(true)
  const [expandedArcs, setExpandedArcs] = useState<Set<string>>(new Set())

  const [editing, setEditing] = useState<{ key: string; field: string } | null>(null)
  const [editValue, setEditValue] = useState('')
  const editInputRef = useRef<HTMLInputElement | HTMLTextAreaElement>(null)

  const loadOutline = async () => {
    try {
      setLoading(true)
      const response = await outlineApi.getOutline(projectPath)
      setOutline(response.data)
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

  const toggleArc = (id: string) => {
    setExpandedArcs((prev) => {
      const next = new Set(prev)
      next.has(id) ? next.delete(id) : next.add(id)
      return next
    })
  }

  const startEdit = (key: string, field: string, currentValue: string) => {
    setEditing({ key, field })
    setEditValue(currentValue)
  }

  const commitEdit = async () => {
    if (!editing) return
    const { key, field } = editing
    const value = editValue.trim()

    try {
      if (key.startsWith('arc_')) {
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
    // IME 组合态按 Enter 是上屏候选词，不触发提交
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault()
      commitEdit()
    } else if (e.key === 'Escape') {
      cancelEdit()
    }
  }

  const handleCreateArc = async () => {
    const title = await promptDialog({ title: '新建篇章', placeholder: '篇章标题' })
    if (!title?.trim()) return
    const order = (outline?.arcs?.length || 0) + 1
    try {
      await outlineApi.createArc(projectPath, { title: title.trim(), order })
      await loadOutline()
    } catch (error) {
      console.error('创建篇章失败:', error)
    }
  }

  const handleDeleteArc = async (arcId: string, arcTitle: string) => {
    const ok = await confirmDialog({
      title: '删除篇章',
      message: `确定删除篇章「${arcTitle}」及其所有情节点？`,
      danger: true,
    })
    if (!ok) return
    try {
      await outlineApi.deleteArc(projectPath, arcId)
      await loadOutline()
    } catch (error) {
      console.error('删除篇章失败:', error)
    }
  }

  const handleCreatePlotPoint = async (arcId: string) => {
    const title = await promptDialog({ title: '新建情节点', placeholder: '情节点标题' })
    if (!title?.trim()) return
    const arc = outline?.arcs?.find((a: any) => a.id === arcId)
    const order = (arc?.plot_points?.length || 0) + 1
    try {
      await outlineApi.createPlotPoint(projectPath, {
        title: title.trim(),
        description: '',
        arc_id: arcId,
        order,
      })
      await loadOutline()
    } catch (error) {
      console.error('创建情节点失败:', error)
    }
  }

  const handleDeletePlotPoint = async (plotPointId: string, plotTitle: string) => {
    const ok = await confirmDialog({
      title: '删除情节点',
      message: `确定删除情节点「${plotTitle}」？`,
      danger: true,
    })
    if (!ok) return
    try {
      await outlineApi.deletePlotPoint(projectPath, plotPointId)
      await loadOutline()
    } catch (error) {
      console.error('删除情节点失败:', error)
    }
  }

  const renderEditInput = () => {
    const isMultiline = editing?.field === 'description'
    const sharedClass =
      'w-full px-1 py-0.5 text-xs border border-brand-400 rounded outline-none bg-white dark:bg-[#1c1c1e]'
    if (isMultiline) {
      return (
        <textarea
          ref={editInputRef as any}
          value={editValue}
          onChange={(e) => setEditValue(e.target.value)}
          onBlur={commitEdit}
          onKeyDown={(e) => {
            if (e.key === 'Escape') cancelEdit()
          }}
          className={sharedClass + ' resize-none'}
          rows={3}
        />
      )
    }
    return (
      <input
        ref={editInputRef as any}
        value={editValue}
        onChange={(e) => setEditValue(e.target.value)}
        onBlur={commitEdit}
        onKeyDown={handleEditKeyDown}
        className={sharedClass}
      />
    )
  }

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
      <PanelShell
        title="大纲"
        icon={<BookOpen className="w-4 h-4" />}
        actions={
          <Button size="sm" variant="ghost" onClick={onClose} className="h-7 w-7 p-0">
            <X className="w-4 h-4" />
          </Button>
        }
      >
        <div className="flex items-center justify-center py-12">
          <span className="text-xs text-ink-tertiary">加载中...</span>
        </div>
      </PanelShell>
    )
  }

  const arcs = outline?.arcs || []

  return (
    <PanelShell
      title="大纲"
      icon={<BookOpen className="w-4 h-4" />}
      actions={
        <>
          <Button
            size="sm"
            variant="outline"
            className="h-7 text-xs gap-1 px-2"
            onClick={handleCreateArc}
          >
            <Plus className="w-3.5 h-3.5" />
            新建篇章
          </Button>
          <Button size="sm" variant="ghost" onClick={onClose} className="h-7 w-7 p-0">
            <X className="w-4 h-4" />
          </Button>
        </>
      }
    >
      {arcs.length === 0 ? (
        <div className="text-center py-12 text-ink-tertiary">
          <BookOpen className="h-10 w-10 mx-auto mb-3 opacity-30" />
          <p className="text-xs">点击「新建篇章」开始规划你的故事结构</p>
        </div>
      ) : (
        arcs.map((arc: any) => (
          <div key={arc.id} className="border border-line-1 rounded-lg bg-white dark:bg-[#1c1c1e]">
            {/* 篇章头部 */}
            <div className="flex items-center gap-1 px-3 py-2 hover:bg-surface-2 rounded-t-lg">
              <button onClick={() => toggleArc(arc.id)} className="p-0.5">
                {expandedArcs.has(arc.id) ? (
                  <ChevronDown className="h-4 w-4 text-ink-tertiary" />
                ) : (
                  <ChevronRight className="h-4 w-4 text-ink-tertiary" />
                )}
              </button>
              {renderTitle(arc.id, arc.title, '未命名篇章', 'font-medium text-[13px] flex-1')}
              <span className="text-[11px] text-ink-tertiary mr-1">
                {arc.plot_points?.length || 0} 情节点
              </span>
              <button
                onClick={() => handleCreatePlotPoint(arc.id)}
                className="p-1 text-ink-tertiary hover:text-brand-500"
              >
                <Plus className="h-3.5 w-3.5" />
              </button>
              <button
                onClick={() => startEdit(arc.id, 'title', arc.title || '')}
                className="p-1 text-ink-tertiary hover:text-brand-500"
              >
                <Edit3 className="h-3.5 w-3.5" />
              </button>
              <button
                onClick={() => handleDeleteArc(arc.id, arc.title)}
                className="p-1 text-ink-tertiary hover:text-error"
                title="删除篇章"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </div>

            {/* 篇章描述 */}
            {expandedArcs.has(arc.id) && arc.description && (
              <div className="px-3 pb-2">
                {renderDescription(arc.id, arc.description, 'text-[11px] text-ink-secondary')}
              </div>
            )}

            {/* 情节点列表 */}
            {expandedArcs.has(arc.id) && (
              <div className="px-3 pb-3 space-y-1">
                {arc.plot_points?.length > 0 ? (
                  arc.plot_points.map((pp: any) => (
                    <div
                      key={pp.id}
                      className="flex items-center gap-2 text-[11px] text-ink-secondary hover:bg-surface-2 px-2 py-1 rounded group"
                    >
                      <Circle className="h-2 w-2 text-line-3 flex-shrink-0" />
                      {editing?.key === pp.id && editing?.field === 'title' ? (
                        renderEditInput()
                      ) : (
                        <span
                          className="flex-1 cursor-default"
                          onDoubleClick={() => startEdit(pp.id, 'title', pp.title || '')}
                          title="双击编辑"
                        >
                          {pp.title || '未命名情节点'}
                        </span>
                      )}
                      {pp.description && (
                        <span className="text-ink-tertiary truncate max-w-[100px] hidden group-hover:inline">
                          — {pp.description}
                        </span>
                      )}
                      <button
                        onClick={() => handleDeletePlotPoint(pp.id, pp.title)}
                        className="opacity-0 group-hover:opacity-100 p-0.5 text-ink-tertiary hover:text-error"
                      >
                        <X className="h-3 w-3" />
                      </button>
                    </div>
                  ))
                ) : (
                  <p className="text-[11px] text-ink-tertiary px-2">暂无情节节点</p>
                )}
              </div>
            )}
          </div>
        ))
      )}
    </PanelShell>
  )
}
