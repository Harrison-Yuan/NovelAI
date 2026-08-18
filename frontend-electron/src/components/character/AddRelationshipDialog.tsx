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
import { toast } from '@/stores/toast.store'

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
      toast.warning('请选择角色')
      return
    }

    if (sourceCharacterId === targetCharacterId) {
      toast.warning('不能选择相同的角色')
      return
    }

    if (!relationshipLabel.trim()) {
      toast.warning('请输入关系标签')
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
      toast.error(error.response?.data?.detail || '创建关系失败')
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
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-[2px]">
      <div className="max-h-[90vh] w-[500px] overflow-y-auto rounded-xl border border-line-1 bg-surface-1 p-5 shadow-apple">
        {/* 头部 */}
        <div className="mb-4 flex items-center justify-between">
          <h3 className="text-[15px] font-semibold leading-none tracking-tight text-ink-primary">添加角色关系</h3>
          <button
            onClick={onClose}
            className="rounded-md text-ink-tertiary transition-colors hover:text-ink-primary"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* 表单 */}
        <form onSubmit={handleSubmit} className="space-y-4">
          {/* 提示信息 */}
          {defaultSourceCharacterId && (
            <div className="rounded-md border border-line-1 bg-surface-2 p-3">
              <p className="text-xs text-ink-secondary">
                已选择 <span className="font-semibold text-ink-primary">{characters.find(c => c.id === defaultSourceCharacterId)?.name}</span> 作为源角色
              </p>
            </div>
          )}
          
          {/* 源角色 */}
          <div>
            <label className="mb-1 block text-[13px] font-medium text-ink-primary">
              源角色
            </label>
            <select
              value={sourceCharacterId}
              onChange={(e) => setSourceCharacterId(e.target.value)}
              className="w-full rounded-lg border border-line-1 bg-surface-1 px-3 py-2 text-[13px] text-ink-primary focus:outline-none focus:ring-2 focus:ring-brand/40"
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
            <label className="mb-1 block text-[13px] font-medium text-ink-primary">
              目标角色
            </label>
            <select
              value={targetCharacterId}
              onChange={(e) => setTargetCharacterId(e.target.value)}
              className="w-full rounded-lg border border-line-1 bg-surface-1 px-3 py-2 text-[13px] text-ink-primary focus:outline-none focus:ring-2 focus:ring-brand/40"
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
            <label className="mb-1 block text-[13px] font-medium text-ink-primary">
              关系类型
            </label>
            <select
              value={relationshipType}
              onChange={(e) => handleTypeChange(e.target.value)}
              className="w-full rounded-lg border border-line-1 bg-surface-1 px-3 py-2 text-[13px] text-ink-primary focus:outline-none focus:ring-2 focus:ring-brand/40"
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
            <label className="mb-1 block text-[13px] font-medium text-ink-primary">
              关系标签 <span className="text-error">*</span>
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
                  className="rounded bg-surface-2 px-2 py-1 text-xs text-ink-secondary transition-colors hover:bg-surface-3 hover:text-ink-primary"
                >
                  {example}
                </button>
              ))}
            </div>
          </div>

          {/* 关系描述 */}
          <div>
            <label className="mb-1 block text-[13px] font-medium text-ink-primary">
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
            <label className="mb-1 block text-[13px] font-medium text-ink-primary">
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
            <div className="flex justify-between text-xs text-ink-tertiary">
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
              className="h-4 w-4"
            />
            <label htmlFor="bidirectional" className="text-[13px] text-ink-primary">
              双向关系（两个角色互相有这种关系）
            </label>
          </div>

          {/* 按钮 */}
          <div className="flex justify-end gap-2 pt-2">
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
