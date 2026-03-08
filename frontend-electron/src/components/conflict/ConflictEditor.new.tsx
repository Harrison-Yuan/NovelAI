/**
 * 矛盾编辑器（重构版 - 使用世界圣经 API）
 * 
 * 改造要点：
 * 1. 使用新的世界圣经数据格式
 * 2. 新增矛盾类型、状态、强度编辑
 * 3. 新增参与者管理
 * 4. 新增时间线管理
 */

import { useState, useEffect, useCallback, useRef } from 'react'
import { Input } from '@/components/ui/input'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Slider } from '@/components/ui/slider'
import { X, Plus, Users, Clock, Trash2 } from 'lucide-react'
import type { Conflict } from './ConflictPanel.new'

interface ConflictEditorProps {
  conflict: Conflict
  projectPath: string
  onClose?: () => void
  onSave: (conflict: Conflict) => void
  onFieldChange?: (conflictId: string, updates: Partial<Conflict>) => void
}

export function ConflictEditor({
  conflict,
  projectPath,
  onClose,
  onSave,
  onFieldChange
}: ConflictEditorProps) {
  const [editedConflict, setEditedConflict] = useState<Conflict>(conflict)
  const [savingStatus, setSavingStatus] = useState<'idle' | 'saving' | 'saved'>('idle')
  const [activeTab, setActiveTab] = useState<'info' | 'participants' | 'timeline'>('info')
  
  // 参与者表单
  const [newParticipant, setNewParticipant] = useState({
    entity: '',
    role: 'protagonist',
    stance: ''
  })
  
  // 时间线表单
  const [newEvent, setNewEvent] = useState({
    chapter: 1,
    event: '',
    action: 'introduced'
  })

  const debounceTimers = useRef<Record<string, ReturnType<typeof setTimeout>>>({})

  // 当传入的conflict变化时，更新本地状态
  useEffect(() => {
    setEditedConflict(conflict)
  }, [conflict])

  // 清理定时器
  useEffect(() => {
    return () => {
      Object.values(debounceTimers.current).forEach(timer => clearTimeout(timer))
    }
  }, [])

  // 实际保存函数
  const saveField = useCallback(async (updates: Partial<Conflict>) => {
    if (!onFieldChange || !conflict.id) return
    
    try {
      setSavingStatus('saving')
      await onFieldChange(conflict.id, updates)
      setSavingStatus('saved')
      
      setTimeout(() => setSavingStatus('idle'), 2000)
    } catch (error) {
      console.error('保存失败:', error)
      setSavingStatus('idle')
    }
  }, [conflict.id, onFieldChange])

  // 防抖保存函数
  const handleFieldChange = useCallback((field: string, value: any) => {
    setEditedConflict(prev => ({ ...prev, [field]: value }))
    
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

  // 添加参与者
  const handleAddParticipant = () => {
    if (newParticipant.entity.trim()) {
      const newParticipants = [...editedConflict.participants, newParticipant]
      setEditedConflict(prev => ({ ...prev, participants: newParticipants }))
      saveField({ participants: newParticipants })
      setNewParticipant({ entity: '', role: 'protagonist', stance: '' })
    }
  }

  // 删除参与者
  const handleRemoveParticipant = (index: number) => {
    const newParticipants = editedConflict.participants.filter((_, i) => i !== index)
    setEditedConflict(prev => ({ ...prev, participants: newParticipants }))
    saveField({ participants: newParticipants })
  }

  // 添加时间线事件
  const handleAddEvent = () => {
    if (newEvent.event.trim()) {
      const newTimeline = [...editedConflict.timeline, newEvent]
      setEditedConflict(prev => ({ ...prev, timeline: newTimeline }))
      saveField({ timeline: newTimeline })
      setNewEvent({ chapter: 1, event: '', action: 'introduced' })
    }
  }

  // 删除时间线事件
  const handleRemoveEvent = (index: number) => {
    const newTimeline = editedConflict.timeline.filter((_, i) => i !== index)
    setEditedConflict(prev => ({ ...prev, timeline: newTimeline }))
    saveField({ timeline: newTimeline })
  }

  return (
    <div className="w-[400px] bg-white border-l border-gray-200 flex flex-col h-full">
      {/* 头部 */}
      <div className="flex-none p-4 border-b border-gray-200">
        <div className="flex items-center justify-between mb-2">
          <h2 className="text-lg font-semibold">矛盾详情</h2>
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
            variant={activeTab === 'participants' ? 'default' : 'outline'}
            size="sm"
            onClick={() => setActiveTab('participants')}
            className="flex-1"
          >
            <Users className="h-3 w-3 mr-1" />
            参与者
          </Button>
          <Button
            variant={activeTab === 'timeline' ? 'default' : 'outline'}
            size="sm"
            onClick={() => setActiveTab('timeline')}
            className="flex-1"
          >
            <Clock className="h-3 w-3 mr-1" />
            时间线
          </Button>
        </div>
      </div>

      {/* 内容区域 */}
      <div className="flex-1 overflow-y-auto p-4">
        {/* 基本信息 */}
        {activeTab === 'info' && (
          <div className="space-y-4">
            {/* 名称 */}
            <div>
              <label className="text-xs text-gray-600 mb-1 block">名称</label>
              <Input
                value={editedConflict.name}
                onChange={(e) => handleFieldChange('name', e.target.value)}
                onBlur={(e) => handleFieldBlur('name', e.target.value)}
                className="text-sm"
              />
            </div>

            {/* 类型 */}
            <div>
              <label className="text-xs text-gray-600 mb-1 block">类型</label>
              <Select
                value={editedConflict.type}
                onValueChange={(value) => {
                  handleFieldChange('type', value)
                  handleFieldBlur('type', value)
                }}
              >
                <SelectTrigger className="text-sm">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="internal">内部矛盾</SelectItem>
                  <SelectItem value="external">外部矛盾</SelectItem>
                  <SelectItem value="person_vs_person">人与人</SelectItem>
                  <SelectItem value="person_vs_society">人与社会</SelectItem>
                  <SelectItem value="person_vs_nature">人与自然</SelectItem>
                  <SelectItem value="person_vs_self">人与自我</SelectItem>
                </SelectContent>
              </Select>
            </div>

            {/* 状态 */}
            <div>
              <label className="text-xs text-gray-600 mb-1 block">状态</label>
              <Select
                value={editedConflict.status}
                onValueChange={(value) => {
                  handleFieldChange('status', value)
                  handleFieldBlur('status', value)
                }}
              >
                <SelectTrigger className="text-sm">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="planning">计划中</SelectItem>
                  <SelectItem value="ongoing">进行中</SelectItem>
                  <SelectItem value="escalating">升级中</SelectItem>
                  <SelectItem value="resolved">已解决</SelectItem>
                </SelectContent>
              </Select>
            </div>

            {/* 强度 */}
            <div>
              <label className="text-xs text-gray-600 mb-1 block">
                强度: {editedConflict.intensity}
              </label>
              <Slider
                value={[editedConflict.intensity]}
                onValueChange={([value]) => handleFieldChange('intensity', value)}
                onValueCommit={([value]) => handleFieldBlur('intensity', value)}
                min={1}
                max={10}
                step={1}
                className="mt-2"
              />
            </div>

            {/* 描述 */}
            <div>
              <label className="text-xs text-gray-600 mb-1 block">描述</label>
              <Textarea
                value={editedConflict.description}
                onChange={(e) => handleFieldChange('description', e.target.value)}
                onBlur={(e) => handleFieldBlur('description', e.target.value)}
                rows={6}
                className="text-sm"
              />
            </div>
          </div>
        )}

        {/* 参与者 */}
        {activeTab === 'participants' && (
          <div className="space-y-4">
            {/* 参与者列表 */}
            <div>
              <h3 className="text-sm font-semibold mb-2">参与者列表</h3>
              {editedConflict.participants.length === 0 ? (
                <div className="text-sm text-gray-500 text-center py-4">暂无参与者</div>
              ) : (
                <div className="space-y-2">
                  {editedConflict.participants.map((participant, index) => (
                    <div key={index} className="p-3 border rounded-lg">
                      <div className="flex items-start justify-between mb-2">
                        <div className="flex-1">
                          <div className="font-medium text-sm">{participant.entity}</div>
                          <div className="text-xs text-gray-500">{participant.role}</div>
                        </div>
                        <Button
                          variant="ghost"
                          size="sm"
                          className="h-6 w-6 p-0"
                          onClick={() => handleRemoveParticipant(index)}
                        >
                          <Trash2 className="h-3 w-3" />
                        </Button>
                      </div>
                      <div className="text-xs text-gray-600">{participant.stance}</div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* 添加参与者 */}
            <div>
              <h3 className="text-sm font-semibold mb-2">添加参与者</h3>
              <div className="space-y-2">
                <Input
                  placeholder="角色/组织名称"
                  value={newParticipant.entity}
                  onChange={(e) => setNewParticipant({ ...newParticipant, entity: e.target.value })}
                  className="text-sm"
                />
                <Select
                  value={newParticipant.role}
                  onValueChange={(value) => setNewParticipant({ ...newParticipant, role: value })}
                >
                  <SelectTrigger className="text-sm">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="protagonist">主角</SelectItem>
                    <SelectItem value="antagonist">对手</SelectItem>
                    <SelectItem value="mediator">调解者</SelectItem>
                    <SelectItem value="victim">受害者</SelectItem>
                  </SelectContent>
                </Select>
                <Input
                  placeholder="立场描述"
                  value={newParticipant.stance}
                  onChange={(e) => setNewParticipant({ ...newParticipant, stance: e.target.value })}
                  className="text-sm"
                />
                <Button
                  onClick={handleAddParticipant}
                  disabled={!newParticipant.entity.trim()}
                  className="w-full"
                >
                  <Plus className="h-4 w-4 mr-1" />
                  添加参与者
                </Button>
              </div>
            </div>
          </div>
        )}

        {/* 时间线 */}
        {activeTab === 'timeline' && (
          <div className="space-y-4">
            {/* 时间线列表 */}
            <div>
              <h3 className="text-sm font-semibold mb-2">时间线</h3>
              {editedConflict.timeline.length === 0 ? (
                <div className="text-sm text-gray-500 text-center py-4">暂无事件</div>
              ) : (
                <div className="space-y-2">
                  {editedConflict.timeline.map((event, index) => (
                    <div key={index} className="p-3 border rounded-lg">
                      <div className="flex items-start justify-between mb-2">
                        <div className="flex-1">
                          <div className="flex items-center gap-2 mb-1">
                            <span className="text-xs font-medium text-blue-600">第{event.chapter}章</span>
                            <span className="text-xs px-2 py-0.5 rounded bg-gray-100 text-gray-600">
                              {event.action}
                            </span>
                          </div>
                          <div className="text-sm">{event.event}</div>
                        </div>
                        <Button
                          variant="ghost"
                          size="sm"
                          className="h-6 w-6 p-0"
                          onClick={() => handleRemoveEvent(index)}
                        >
                          <Trash2 className="h-3 w-3" />
                        </Button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* 添加事件 */}
            <div>
              <h3 className="text-sm font-semibold mb-2">添加事件</h3>
              <div className="space-y-2">
                <Input
                  type="number"
                  placeholder="章节"
                  value={newEvent.chapter}
                  onChange={(e) => setNewEvent({ ...newEvent, chapter: parseInt(e.target.value) || 1 })}
                  className="text-sm"
                />
                <Select
                  value={newEvent.action}
                  onValueChange={(value) => setNewEvent({ ...newEvent, action: value })}
                >
                  <SelectTrigger className="text-sm">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="introduced">引入</SelectItem>
                    <SelectItem value="escalated">升级</SelectItem>
                    <SelectItem value="resolved">解决</SelectItem>
                  </SelectContent>
                </Select>
                <Textarea
                  placeholder="事件描述"
                  value={newEvent.event}
                  onChange={(e) => setNewEvent({ ...newEvent, event: e.target.value })}
                  rows={3}
                  className="text-sm"
                />
                <Button
                  onClick={handleAddEvent}
                  disabled={!newEvent.event.trim()}
                  className="w-full"
                >
                  <Plus className="h-4 w-4 mr-1" />
                  添加事件
                </Button>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
