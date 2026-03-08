/**
 * 角色编辑面板（重构版 - 使用世界圣经 API）
 * 
 * 改造要点：
 * 1. 使用新的世界圣经数据格式
 * 2. 新增基本信息、性格标签、背景信息、当前状态
 * 3. 保留自动保存功能
 */

import { useState, useEffect, useCallback, useRef } from 'react'
import { Input } from '@/components/ui/input'
import { Button } from '@/components/ui/button'
import { Textarea } from '@/components/ui/textarea'
import { X, Plus, Tag as TagIcon } from 'lucide-react'
import type { Character } from './CharacterPanel.new'

interface CharacterEditPanelProps {
  character: Character
  characters: Character[]
  projectPath: string
  onClose?: () => void
  onSave: (character: Character) => void
  onFieldChange?: (characterId: string, updates: Partial<Character>) => void
}

export function CharacterEditPanel({
  character,
  characters,
  projectPath,
  onClose,
  onSave,
  onFieldChange
}: CharacterEditPanelProps) {
  const [editedCharacter, setEditedCharacter] = useState<Character>(character)
  const [savingStatus, setSavingStatus] = useState<'idle' | 'saving' | 'saved'>('idle')
  const [newTrait, setNewTrait] = useState('')
  const debounceTimers = useRef<Record<string, ReturnType<typeof setTimeout>>>({})

  // 当传入的character变化时，更新本地状态
  useEffect(() => {
    setEditedCharacter(character)
  }, [character])

  // 清理定时器
  useEffect(() => {
    return () => {
      Object.values(debounceTimers.current).forEach(timer => clearTimeout(timer))
    }
  }, [])

  // 实际保存函数
  const saveField = useCallback(async (updates: Partial<Character>) => {
    if (!onFieldChange || !character.id) return
    
    try {
      setSavingStatus('saving')
      await onFieldChange(character.id, updates)
      setSavingStatus('saved')
      
      // 2秒后恢复idle状态
      setTimeout(() => setSavingStatus('idle'), 2000)
    } catch (error) {
      console.error('保存失败:', error)
      setSavingStatus('idle')
    }
  }, [character.id, onFieldChange])

  // 防抖保存函数（输入时触发）
  const handleFieldChange = useCallback((field: string, value: any) => {
    setEditedCharacter(prev => {
      const updated = { ...prev }
      const keys = field.split('.')
      let current: any = updated
      for (let i = 0; i < keys.length - 1; i++) {
        current = current[keys[i]]
      }
      current[keys[keys.length - 1]] = value
      return updated
    })
    
    // 清除该字段的旧定时器
    if (debounceTimers.current[field]) {
      clearTimeout(debounceTimers.current[field])
    }
    
    // 设置新的防抖定时器（1.5秒后保存）
    debounceTimers.current[field] = setTimeout(() => {
      const updates: any = {}
      const keys = field.split('.')
      if (keys.length === 1) {
        updates[field] = value
      } else if (keys[0] === 'basic_info') {
        updates[keys[1]] = value
      } else if (keys[0] === 'personality') {
        if (keys[1] === 'description') {
          updates.personality_description = value
        }
      } else if (keys[0] === 'background') {
        updates[keys[1]] = value
      } else if (keys[0] === 'current_state') {
        updates[keys[1]] = value
      }
      saveField(updates)
    }, 1500)
  }, [saveField])

  // 失焦保存函数（立即保存）
  const handleFieldBlur = useCallback((field: string, value: any) => {
    // 清除防抖定时器
    if (debounceTimers.current[field]) {
      clearTimeout(debounceTimers.current[field])
      delete debounceTimers.current[field]
    }
    
    // 立即保存
    const updates: any = {}
    const keys = field.split('.')
    if (keys.length === 1) {
      updates[field] = value
    } else if (keys[0] === 'basic_info') {
      updates[keys[1]] = value
    } else if (keys[0] === 'personality') {
      if (keys[1] === 'description') {
        updates.personality_description = value
      }
    } else if (keys[0] === 'background') {
      updates[keys[1]] = value
    } else if (keys[0] === 'current_state') {
      updates[keys[1]] = value
    }
    saveField(updates)
  }, [saveField])

  // 添加性格特征
  const handleAddTrait = () => {
    if (newTrait.trim()) {
      const newTraits = [...editedCharacter.personality.traits, newTrait.trim()]
      setEditedCharacter(prev => ({
        ...prev,
        personality: { ...prev.personality, traits: newTraits }
      }))
      saveField({ personality_traits: newTraits })
      setNewTrait('')
    }
  }

  // 删除性格特征
  const handleRemoveTrait = (index: number) => {
    const newTraits = editedCharacter.personality.traits.filter((_, i) => i !== index)
    setEditedCharacter(prev => ({
      ...prev,
      personality: { ...prev.personality, traits: newTraits }
    }))
    saveField({ personality_traits: newTraits })
  }

  return (
    <div className="w-[300px] bg-white border-l border-gray-200 flex flex-col h-full">
      {/* 头部 */}
      <div className="flex-none p-4 border-b border-gray-200">
        <div className="flex items-center justify-between mb-2">
          <h2 className="text-lg font-semibold">角色详情</h2>
          <div className="flex items-center gap-2">
            {/* 保存状态 */}
            {savingStatus === 'saving' && (
              <span className="text-xs text-gray-500">保存中...</span>
            )}
            {savingStatus === 'saved' && (
              <span className="text-xs text-green-600">已保存</span>
            )}
            {onClose && (
              <Button
                variant="ghost"
                size="sm"
                className="h-6 w-6 p-0"
                onClick={onClose}
              >
                <X className="h-4 w-4" />
              </Button>
            )}
          </div>
        </div>

        {/* 数据来源标记 */}
        {editedCharacter.source !== 'user' && (
          <div className="text-xs text-blue-600 bg-blue-50 px-2 py-1 rounded">
            来源: {editedCharacter.source === 'l1_extracted' ? 'L1提取' : 'Agent生成'}
          </div>
        )}
      </div>

      {/* 内容区域 */}
      <div className="flex-1 overflow-y-auto p-4 space-y-6">
        {/* 基本信息 */}
        <div>
          <h3 className="text-sm font-semibold mb-3">基本信息</h3>
          
          {/* 名称 */}
          <div className="mb-3">
            <label className="text-xs text-gray-600 mb-1 block">名称</label>
            <Input
              value={editedCharacter.name}
              onChange={(e) => handleFieldChange('name', e.target.value)}
              onBlur={(e) => handleFieldBlur('name', e.target.value)}
              className="text-sm"
            />
          </div>

          {/* 别名 */}
          <div className="mb-3">
            <label className="text-xs text-gray-600 mb-1 block">别名</label>
            <Input
              value={editedCharacter.aliases.join(', ')}
              onChange={(e) => handleFieldChange('aliases', e.target.value.split(',').map(s => s.trim()))}
              onBlur={(e) => handleFieldBlur('aliases', e.target.value.split(',').map(s => s.trim()))}
              placeholder="多个别名用逗号分隔"
              className="text-sm"
            />
          </div>

          {/* 年龄 */}
          <div className="mb-3">
            <label className="text-xs text-gray-600 mb-1 block">年龄</label>
            <Input
              type="number"
              value={editedCharacter.basic_info.age || ''}
              onChange={(e) => handleFieldChange('basic_info.age', e.target.value ? parseInt(e.target.value) : undefined)}
              onBlur={(e) => handleFieldBlur('basic_info.age', e.target.value ? parseInt(e.target.value) : undefined)}
              className="text-sm"
            />
          </div>

          {/* 性别 */}
          <div className="mb-3">
            <label className="text-xs text-gray-600 mb-1 block">性别</label>
            <Input
              value={editedCharacter.basic_info.gender || ''}
              onChange={(e) => handleFieldChange('basic_info.gender', e.target.value)}
              onBlur={(e) => handleFieldBlur('basic_info.gender', e.target.value)}
              className="text-sm"
            />
          </div>

          {/* 职业 */}
          <div className="mb-3">
            <label className="text-xs text-gray-600 mb-1 block">职业</label>
            <Input
              value={editedCharacter.basic_info.occupation || ''}
              onChange={(e) => handleFieldChange('basic_info.occupation', e.target.value)}
              onBlur={(e) => handleFieldBlur('basic_info.occupation', e.target.value)}
              className="text-sm"
            />
          </div>
        </div>

        {/* 性格特征 */}
        <div>
          <h3 className="text-sm font-semibold mb-3">性格特征</h3>
          
          {/* 特征标签 */}
          <div className="mb-3">
            <div className="flex flex-wrap gap-2 mb-2">
              {editedCharacter.personality.traits.map((trait, index) => (
                <div
                  key={index}
                  className="flex items-center gap-1 bg-blue-100 text-blue-700 px-2 py-1 rounded text-xs"
                >
                  <TagIcon className="h-3 w-3" />
                  <span>{trait}</span>
                  <button
                    onClick={() => handleRemoveTrait(index)}
                    className="ml-1 hover:text-blue-900"
                  >
                    <X className="h-3 w-3" />
                  </button>
                </div>
              ))}
            </div>
            
            {/* 添加新标签 */}
            <div className="flex gap-2">
              <Input
                value={newTrait}
                onChange={(e) => setNewTrait(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter') handleAddTrait()
                }}
                placeholder="添加性格特征..."
                className="text-sm flex-1"
              />
              <Button
                size="sm"
                onClick={handleAddTrait}
                disabled={!newTrait.trim()}
              >
                <Plus className="h-4 w-4" />
              </Button>
            </div>
          </div>

          {/* 性格描述 */}
          <div className="mb-3">
            <label className="text-xs text-gray-600 mb-1 block">性格描述</label>
            <Textarea
              value={editedCharacter.personality.description}
              onChange={(e) => handleFieldChange('personality.description', e.target.value)}
              onBlur={(e) => handleFieldBlur('personality.description', e.target.value)}
              rows={4}
              className="text-sm"
            />
          </div>
        </div>

        {/* 背景信息 */}
        <div>
          <h3 className="text-sm font-semibold mb-3">背景信息</h3>
          
          {/* 出生地 */}
          <div className="mb-3">
            <label className="text-xs text-gray-600 mb-1 block">出生地</label>
            <Input
              value={editedCharacter.background.birthplace || ''}
              onChange={(e) => handleFieldChange('background.birthplace', e.target.value)}
              onBlur={(e) => handleFieldBlur('background.birthplace', e.target.value)}
              className="text-sm"
            />
          </div>

          {/* 家庭 */}
          <div className="mb-3">
            <label className="text-xs text-gray-600 mb-1 block">家庭</label>
            <Textarea
              value={editedCharacter.background.family || ''}
              onChange={(e) => handleFieldChange('background.family', e.target.value)}
              onBlur={(e) => handleFieldBlur('background.family', e.target.value)}
              rows={3}
              className="text-sm"
            />
          </div>

          {/* 教育 */}
          <div className="mb-3">
            <label className="text-xs text-gray-600 mb-1 block">教育</label>
            <Textarea
              value={editedCharacter.background.education || ''}
              onChange={(e) => handleFieldChange('background.education', e.target.value)}
              onBlur={(e) => handleFieldBlur('background.education', e.target.value)}
              rows={3}
              className="text-sm"
            />
          </div>
        </div>

        {/* 当前状态 */}
        <div>
          <h3 className="text-sm font-semibold mb-3">当前状态</h3>
          
          {/* 力量等级 */}
          <div className="mb-3">
            <label className="text-xs text-gray-600 mb-1 block">力量等级</label>
            <Input
              value={editedCharacter.current_state.power_level || ''}
              onChange={(e) => handleFieldChange('current_state.power_level', e.target.value)}
              onBlur={(e) => handleFieldBlur('current_state.power_level', e.target.value)}
              className="text-sm"
            />
          </div>

          {/* 位置 */}
          <div className="mb-3">
            <label className="text-xs text-gray-600 mb-1 block">位置</label>
            <Input
              value={editedCharacter.current_state.location || ''}
              onChange={(e) => handleFieldChange('current_state.location', e.target.value)}
              onBlur={(e) => handleFieldBlur('current_state.location', e.target.value)}
              className="text-sm"
            />
          </div>

          {/* 状态 */}
          <div className="mb-3">
            <label className="text-xs text-gray-600 mb-1 block">状态</label>
            <Input
              value={editedCharacter.current_state.status}
              onChange={(e) => handleFieldChange('current_state.status', e.target.value)}
              onBlur={(e) => handleFieldBlur('current_state.status', e.target.value)}
              className="text-sm"
            />
          </div>
        </div>
      </div>
    </div>
  )
}
