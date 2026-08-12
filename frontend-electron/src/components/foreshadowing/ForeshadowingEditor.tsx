/**
 * 伏笔编辑器（全新模块 - 使用世界圣经 API）
 * 
 * 功能：
 * 1. 基本信息编辑（标题、描述、埋下章节、上下文）
 * 2. 状态管理（活跃/已解决/已放弃）
 * 3. 重要性设置（1-10）
 * 4. 提示/线索管理
 * 5. 解决方式记录
 */

import { useState, useEffect, useCallback, useRef } from 'react'
import { Input } from '@/components/ui/input'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Slider } from '@/components/ui/slider'
import { X, Plus, Trash2, Lightbulb } from 'lucide-react'
import type { Foreshadowing } from './ForeshadowingPanel'

interface ForeshadowingEditorProps {
  foreshadowing: Foreshadowing
  projectPath: string
  onClose?: () => void
  onSave: (foreshadowing: Foreshadowing) => void
  onFieldChange?: (foreshadowingId: string, updates: Partial<Foreshadowing>) => void
}

export function ForeshadowingEditor({
  foreshadowing,
  projectPath,
  onClose,
  onSave,
  onFieldChange
}: ForeshadowingEditorProps) {
  const [editedForeshadowing, setEditedForeshadowing] = useState<Foreshadowing>(foreshadowing)
  const [savingStatus, setSavingStatus] = useState<'idle' | 'saving' | 'saved'>('idle')
  const [activeTab, setActiveTab] = useState<'info' | 'hints' | 'resolution'>('info')
  
  // 新提示表单
  const [newHint, setNewHint] = useState({
    chapter: 1,
    content: ''
  })

  const debounceTimers = useRef<Record<string, ReturnType<typeof setTimeout>>>({})

  // 当传入的foreshadowing变化时，更新本地状态
  useEffect(() => {
    setEditedForeshadowing(foreshadowing)
  }, [foreshadowing])

  // 清理定时器
  useEffect(() => {
    return () => {
      Object.values(debounceTimers.current).forEach(timer => clearTimeout(timer))
    }
  }, [])

  // 实际保存函数
  const saveField = useCallback(async (updates: Partial<Foreshadowing>) => {
    if (!onFieldChange || !foreshadowing.id) return
    
    try {
      setSavingStatus('saving')
      await onFieldChange(foreshadowing.id, updates)
      setSavingStatus('saved')
      
      setTimeout(() => setSavingStatus('idle'), 2000)
    } catch (error) {
      console.error('保存失败:', error)
      setSavingStatus('idle')
    }
  }, [foreshadowing.id, onFieldChange])

  // 防抖保存函数
  const handleFieldChange = useCallback((field: string, value: any) => {
    setEditedForeshadowing(prev => ({ ...prev, [field]: value }))
    
    if (debounceTimers.current[field]) {
      clearTimeout(debounceTimers.current[field])
    }
    
    debounceTimers.current[field] = setTimeout(() => {
      saveField({ [field]: value })
    }, 1500)
  }, [saveField])

  // 失焦保存函数
  const handleFieldBlur = useCallback((field: string, value: any) => {
    if (debounceTimers.current[field]) {
      clearTimeout(debounceTimers.current[field])
      delete debounceTimers.current[field]
    }
    saveField({ [field]: value })
  }, [saveField])

  // 添加提示
  const handleAddHint = () => {
    if (newHint.content.trim()) {
      const newHints = [...editedForeshadowing.hints, newHint]
      setEditedForeshadowing(prev => ({ ...prev, hints: newHints }))
      saveField({ hints: newHints })
      setNewHint({ chapter: 1, content: '' })
    }
  }

  // 删除提示
  const handleRemoveHint = (index: number) => {
    const newHints = editedForeshadowing.hints.filter((_, i) => i !== index)
    setEditedForeshadowing(prev => ({ ...prev, hints: newHints }))
    saveField({ hints: newHints })
  }

  return (
    <div className="w-full min-w-0 bg-white border-l border-gray-200 flex flex-col h-full">
      {/* 头部 */}
      <div className="flex-none p-4 border-b border-gray-200">
        <div className="flex items-center justify-between mb-2">
          <h2 className="text-lg font-semibold">伏笔详情</h2>
          <div className="flex items-center gap-2">
            {savingStatus === 'saving' && (
              <span className="text-xs text-gray-500">保存中...</span>
            )}
            {savingStatus === 'saved' && (
              <span className="text-xs text-green-600">已保存</span>
            )}
            {onClose && (
              <Button variant="ghost" size="sm" className="h-6 w-6 p-0" onClick={onClose}>
                <X className="h-4 w-4" />
              </Button>
            )}
          </div>
        </div>

        {/* 标签页 */}
        <div className="flex gap-2">
          <Button
            variant={activeTab === 'info' ? 'default' : 'outline'}
            size="sm"
            onClick={() => setActiveTab('info')}
            className="flex-1"
          >
            基本信息
          </Button>
          <Button
            variant={activeTab === 'hints' ? 'default' : 'outline'}
            size="sm"
            onClick={() => setActiveTab('hints')}
            className="flex-1"
          >
            <Lightbulb className="h-3 w-3 mr-1" />
            提示
          </Button>
          <Button
            variant={activeTab === 'resolution' ? 'default' : 'outline'}
            size="sm"
            onClick={() => setActiveTab('resolution')}
            className="flex-1"
          >
            解决
          </Button>
        </div>
      </div>

      {/* 内容区域 */}
      <div className="flex-1 overflow-y-auto p-4">
        {/* 基本信息 */}
        {activeTab === 'info' && (
          <div className="space-y-4">
            {/* 标题 */}
            <div>
              <label className="text-xs text-gray-600 mb-1 block">标题</label>
              <Input
                value={editedForeshadowing.title}
                onChange={(e) => handleFieldChange('title', e.target.value)}
                onBlur={(e) => handleFieldBlur('title', e.target.value)}
                className="text-sm"
              />
            </div>

            {/* 描述 */}
            <div>
              <label className="text-xs text-gray-600 mb-1 block">描述</label>
              <Textarea
                value={editedForeshadowing.description}
                onChange={(e) => handleFieldChange('description', e.target.value)}
                onBlur={(e) => handleFieldBlur('description', e.target.value)}
                rows={4}
                className="text-sm"
              />
            </div>

            {/* 埋下章节 */}
            <div>
              <label className="text-xs text-gray-600 mb-1 block">埋下章节</label>
              <Input
                type="number"
                value={editedForeshadowing.planted_at}
                onChange={(e) => handleFieldChange('planted_at', parseInt(e.target.value) || 1)}
                onBlur={(e) => handleFieldBlur('planted_at', parseInt(e.target.value) || 1)}
                className="text-sm"
              />
            </div>

            {/* 埋下上下文 */}
            <div>
              <label className="text-xs text-gray-600 mb-1 block">埋下上下文</label>
              <Textarea
                value={editedForeshadowing.planted_context}
                onChange={(e) => handleFieldChange('planted_context', e.target.value)}
                onBlur={(e) => handleFieldBlur('planted_context', e.target.value)}
                rows={3}
                placeholder="描述伏笔埋下时的情节背景..."
                className="text-sm"
              />
            </div>

            {/* 状态 */}
            <div>
              <label className="text-xs text-gray-600 mb-1 block">状态</label>
              <Select
                value={editedForeshadowing.status}
                onValueChange={(value) => {
                  handleFieldChange('status', value)
                  handleFieldBlur('status', value)
                }}
              >
                <SelectTrigger className="text-sm">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="active">活跃</SelectItem>
                  <SelectItem value="resolved">已解决</SelectItem>
                  <SelectItem value="abandoned">已放弃</SelectItem>
                </SelectContent>
              </Select>
            </div>

            {/* 重要性 */}
            <div>
              <label className="text-xs text-gray-600 mb-1 block">
                重要性: {editedForeshadowing.importance}
              </label>
              <Slider
                value={[editedForeshadowing.importance]}
                onValueChange={([value]) => handleFieldChange('importance', value)}
                onValueCommit={([value]) => handleFieldBlur('importance', value)}
                min={1}
                max={10}
                step={1}
                className="mt-2"
              />
            </div>
          </div>
        )}

        {/* 提示/线索 */}
        {activeTab === 'hints' && (
          <div className="space-y-4">
            {/* 提示列表 */}
            <div>
              <h3 className="text-sm font-semibold mb-2">提示列表</h3>
              {editedForeshadowing.hints.length === 0 ? (
                <div className="text-sm text-gray-500 text-center py-4">暂无提示</div>
              ) : (
                <div className="space-y-2">
                  {editedForeshadowing.hints.map((hint, index) => (
                    <div key={index} className="p-3 border rounded-lg">
                      <div className="flex items-start justify-between mb-2">
                        <div className="flex-1">
                          <div className="text-xs font-medium text-blue-600 mb-1">
                            第{hint.chapter}章
                          </div>
                          <div className="text-sm">{hint.content}</div>
                        </div>
                        <Button
                          variant="ghost"
                          size="sm"
                          className="h-6 w-6 p-0"
                          onClick={() => handleRemoveHint(index)}
                        >
                          <Trash2 className="h-3 w-3" />
                        </Button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* 添加提示 */}
            <div>
              <h3 className="text-sm font-semibold mb-2">添加提示</h3>
              <div className="space-y-2">
                <Input
                  type="number"
                  placeholder="章节"
                  value={newHint.chapter}
                  onChange={(e) => setNewHint({ ...newHint, chapter: parseInt(e.target.value) || 1 })}
                  className="text-sm"
                />
                <Textarea
                  placeholder="提示内容"
                  value={newHint.content}
                  onChange={(e) => setNewHint({ ...newHint, content: e.target.value })}
                  rows={3}
                  className="text-sm"
                />
                <Button
                  onClick={handleAddHint}
                  disabled={!newHint.content.trim()}
                  className="w-full"
                >
                  <Plus className="h-4 w-4 mr-1" />
                  添加提示
                </Button>
              </div>
            </div>
          </div>
        )}

        {/* 解决方式 */}
        {activeTab === 'resolution' && (
          <div className="space-y-4">
            {/* 解决章节 */}
            <div>
              <label className="text-xs text-gray-600 mb-1 block">解决章节</label>
              <Input
                type="number"
                value={editedForeshadowing.resolved_at || ''}
                onChange={(e) => handleFieldChange('resolved_at', e.target.value ? parseInt(e.target.value) : undefined)}
                onBlur={(e) => handleFieldBlur('resolved_at', e.target.value ? parseInt(e.target.value) : undefined)}
                placeholder="伏笔解决的章节"
                className="text-sm"
              />
            </div>

            {/* 解决方式 */}
            <div>
              <label className="text-xs text-gray-600 mb-1 block">解决方式</label>
              <Textarea
                value={editedForeshadowing.resolution || ''}
                onChange={(e) => handleFieldChange('resolution', e.target.value)}
                onBlur={(e) => handleFieldBlur('resolution', e.target.value)}
                rows={8}
                placeholder="描述伏笔如何解决..."
                className="text-sm"
              />
            </div>

            {/* 提示 */}
            {editedForeshadowing.status === 'active' && (
              <div className="p-3 bg-blue-50 border border-blue-200 rounded-lg">
                <div className="text-xs text-blue-700">
                  💡 提示：填写解决方式后，建议将状态改为"已解决"
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  )
}
