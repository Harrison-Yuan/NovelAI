/**
 * 编辑角色关系对话框
 */

import { useState } from 'react'
import { X, Trash2 } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import type { CharacterRelationship } from '@/api/character-relationship.api'
import { updateCharacterRelationship, deleteCharacterRelationship } from '@/api/character-relationship.api'
import { toast } from '@/stores/toast.store'
import { confirmDialog } from '@/components/ui/feedback'

interface EditRelationshipDialogProps {
  relationship: CharacterRelationship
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

export function EditRelationshipDialog({
  relationship,
  onClose,
  onSuccess
}: EditRelationshipDialogProps) {
  const [relationshipType, setRelationshipType] = useState(relationship.relationship_type)
  const [relationshipLabel, setRelationshipLabel] = useState(relationship.relationship_label)
  const [description, setDescription] = useState(relationship.description || '')
  const [strength, setStrength] = useState(relationship.strength)
  const [isBidirectional, setIsBidirectional] = useState(relationship.is_bidirectional)
  const [saving, setSaving] = useState(false)
  const [deleting, setDeleting] = useState(false)

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()

    if (!relationshipLabel.trim()) {
      toast.warning('请输入关系标签')
      return
    }

    try {
      setSaving(true)
      await updateCharacterRelationship(relationship.id, {
        relationship_type: relationshipType,
        relationship_label: relationshipLabel.trim(),
        description: description.trim() || undefined,
        strength,
        is_bidirectional: isBidirectional
      })
      onSuccess()
    } catch (error: any) {
      console.error('更新关系失败:', error)
      toast.error(error.response?.data?.detail || '更新关系失败')
    } finally {
      setSaving(false)
    }
  }

  const handleDelete = async () => {
    const ok = await confirmDialog({
      title: '删除关系',
      message: '确定要删除这个关系吗？删除后不可恢复。',
      danger: true,
      confirmText: '删除',
    })
    if (!ok) return

    try {
      setDeleting(true)
      await deleteCharacterRelationship(relationship.id)
      onSuccess()
    } catch (error: any) {
      console.error('删除关系失败:', error)
      toast.error(error.response?.data?.detail || '删除关系失败')
    } finally {
      setDeleting(false)
    }
  }

  // 选择关系类型时自动填充示例标签
  const handleTypeChange = (type: string) => {
    setRelationshipType(type as any)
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
          <h3 className="text-[15px] font-semibold leading-none tracking-tight text-ink-primary">编辑角色关系</h3>
          <button
            onClick={onClose}
            className="rounded-md text-ink-tertiary transition-colors hover:text-ink-primary"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* 表单 */}
        <form onSubmit={handleSubmit} className="space-y-4">
          {/* 关系信息 */}
          <div className="rounded-md border border-line-1 bg-surface-2 p-3">
            <p className="text-xs text-ink-secondary">
              <span className="font-semibold text-ink-primary">{relationship.source_character_name}</span>
              {' → '}
              <span className="font-semibold text-ink-primary">{relationship.target_character_name}</span>
            </p>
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
          <div className="flex justify-between pt-2">
            <Button
              type="button"
              variant="ghost"
              onClick={handleDelete}
              disabled={deleting || saving}
              className="text-error hover:bg-error/10 hover:text-error"
            >
              <Trash2 className="mr-1 h-4 w-4" />
              {deleting ? '删除中...' : '删除关系'}
            </Button>
            <div className="flex gap-2">
              <Button
                type="button"
                variant="outline"
                onClick={onClose}
                disabled={saving || deleting}
              >
                取消
              </Button>
              <Button type="submit" disabled={saving || deleting}>
                {saving ? '保存中...' : '保存修改'}
              </Button>
            </div>
          </div>
        </form>
      </div>
    </div>
  )
}
