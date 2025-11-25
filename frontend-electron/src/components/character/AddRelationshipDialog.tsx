/**
 * 添加角色关系对话框
 */

import { useState } from 'react'
import { X } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import type { Character } from './CharacterPanel'
import { createCharacterRelationship } from '@/api/character-relationship.api'

interface AddRelationshipDialogProps {
  workId: string
  characters: Character[]
  defaultSourceCharacterId?: string  // 默认源角色ID
  onClose: () => void
  onSuccess: () => void
}

const RELATIONSHIP_TYPES = [
  { value: 'family', label: '家人', examples: ['父子', '母女', '兄弟', '姐妹'] },
  { value: 'friend', label: '朋友', examples: ['好友', '挚友', '知己'] },
  { value: 'enemy', label: '敌人', examples: ['仇敌', '对手', '竞争者'] },
  { value: 'mentor', label: '师徒', examples: ['师父', '徒弟', '导师'] },
  { value: 'lover', label: '爱情', examples: ['恋人', '夫妻', '情侣'] },
  { value: 'other', label: '其他', examples: ['同事', '邻居', '陌生人'] }
]

export function AddRelationshipDialog({
  workId,
  characters,
  defaultSourceCharacterId,
  onClose,
  onSuccess
}: AddRelationshipDialogProps) {
  const [sourceCharacterId, setSourceCharacterId] = useState(defaultSourceCharacterId || '')
  const [targetCharacterId, setTargetCharacterId] = useState('')
  const [relationshipType, setRelationshipType] = useState('friend')
  const [relationshipLabel, setRelationshipLabel] = useState('')
  const [description, setDescription] = useState('')
  const [strength, setStrength] = useState(5)
  const [isBidirectional, setIsBidirectional] = useState(true)
  const [saving, setSaving] = useState(false)

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()

    if (!sourceCharacterId || !targetCharacterId) {
      alert('请选择角色')
      return
    }

    if (sourceCharacterId === targetCharacterId) {
      alert('不能选择相同的角色')
      return
    }

    if (!relationshipLabel.trim()) {
      alert('请输入关系标签')
      return
    }

    try {
      setSaving(true)
      await createCharacterRelationship({
        work_id: workId,
        source_character_id: sourceCharacterId,
        target_character_id: targetCharacterId,
        relationship_type: relationshipType,
        relationship_label: relationshipLabel.trim(),
        description: description.trim() || undefined,
        strength,
        is_bidirectional: isBidirectional
      })
      onSuccess()
    } catch (error: any) {
      console.error('创建关系失败:', error)
      alert(error.response?.data?.detail || '创建关系失败')
    } finally {
      setSaving(false)
    }
  }

  // 选择关系类型时自动填充示例标签
  const handleTypeChange = (type: string) => {
    setRelationshipType(type)
    const typeInfo = RELATIONSHIP_TYPES.find(t => t.value === type)
    if (typeInfo && typeInfo.examples.length > 0) {
      setRelationshipLabel(typeInfo.examples[0])
    }
  }

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
      <div className="bg-white rounded-lg shadow-xl w-[500px] max-h-[90vh] overflow-y-auto">
        {/* 头部 */}
        <div className="flex items-center justify-between p-4 border-b">
          <h3 className="text-lg font-semibold">添加角色关系</h3>
          <button
            onClick={onClose}
            className="text-gray-400 hover:text-gray-600"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* 表单 */}
        <form onSubmit={handleSubmit} className="p-4 space-y-4">
          {/* 提示信息 */}
          {defaultSourceCharacterId && (
            <div className="bg-blue-50 border border-blue-200 rounded-md p-3">
              <p className="text-xs text-blue-700">
                已选择 <span className="font-semibold">{characters.find(c => c.id === defaultSourceCharacterId)?.name}</span> 作为源角色
              </p>
            </div>
          )}
          
          {/* 源角色 */}
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">
              源角色
            </label>
            <select
              value={sourceCharacterId}
              onChange={(e) => setSourceCharacterId(e.target.value)}
              className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
              required
            >
              <option value="">请选择角色</option>
              {characters.map(char => (
                <option key={char.id} value={char.id}>
                  {char.name}
                </option>
              ))}
            </select>
          </div>

          {/* 目标角色 */}
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">
              目标角色
            </label>
            <select
              value={targetCharacterId}
              onChange={(e) => setTargetCharacterId(e.target.value)}
              className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
              required
            >
              <option value="">请选择角色</option>
              {characters.map(char => (
                <option key={char.id} value={char.id}>
                  {char.name}
                </option>
              ))}
            </select>
          </div>

          {/* 关系类型 */}
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">
              关系类型
            </label>
            <select
              value={relationshipType}
              onChange={(e) => handleTypeChange(e.target.value)}
              className="w-full px-3 py-2 border border-gray-300 rounded-md focus:outline-none focus:ring-2 focus:ring-blue-500"
            >
              {RELATIONSHIP_TYPES.map(type => (
                <option key={type.value} value={type.value}>
                  {type.label}
                </option>
              ))}
            </select>
          </div>

          {/* 关系标签 */}
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">
              关系标签 <span className="text-red-500">*</span>
            </label>
            <Input
              value={relationshipLabel}
              onChange={(e) => setRelationshipLabel(e.target.value)}
              placeholder="如：父子、师徒、好友"
              required
            />
            <div className="mt-1 flex flex-wrap gap-1">
              {RELATIONSHIP_TYPES.find(t => t.value === relationshipType)?.examples.map(example => (
                <button
                  key={example}
                  type="button"
                  onClick={() => setRelationshipLabel(example)}
                  className="text-xs px-2 py-1 bg-gray-100 hover:bg-gray-200 rounded"
                >
                  {example}
                </button>
              ))}
            </div>
          </div>

          {/* 关系描述 */}
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">
              关系描述（可选）
            </label>
            <Textarea
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="详细描述这段关系..."
              rows={3}
            />
          </div>

          {/* 关系强度 */}
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">
              关系强度: {strength}
            </label>
            <input
              type="range"
              min="1"
              max="10"
              value={strength}
              onChange={(e) => setStrength(Number(e.target.value))}
              className="w-full"
            />
            <div className="flex justify-between text-xs text-gray-500">
              <span>弱</span>
              <span>强</span>
            </div>
          </div>

          {/* 是否双向 */}
          <div className="flex items-center gap-2">
            <input
              type="checkbox"
              id="bidirectional"
              checked={isBidirectional}
              onChange={(e) => setIsBidirectional(e.target.checked)}
              className="w-4 h-4"
            />
            <label htmlFor="bidirectional" className="text-sm text-gray-700">
              双向关系（两个角色互相有这种关系）
            </label>
          </div>

          {/* 按钮 */}
          <div className="flex justify-end gap-2 pt-4">
            <Button
              type="button"
              variant="outline"
              onClick={onClose}
              disabled={saving}
            >
              取消
            </Button>
            <Button type="submit" disabled={saving}>
              {saving ? '创建中...' : '创建关系'}
            </Button>
          </div>
        </form>
      </div>
    </div>
  )
}
