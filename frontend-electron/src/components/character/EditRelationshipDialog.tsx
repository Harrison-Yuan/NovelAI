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
      alert('请输入关系标签')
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
      alert(error.response?.data?.detail || '更新关系失败')
    } finally {
      setSaving(false)
    }
  }

  const handleDelete = async () => {
    if (!window.confirm('确定要删除这个关系吗？')) return

    try {
      setDeleting(true)
      await deleteCharacterRelationship(relationship.id)
      onSuccess()
    } catch (error: any) {
      console.error('删除关系失败:', error)
      alert(error.response?.data?.detail || '删除关系失败')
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
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
      <div className="bg-white rounded-lg shadow-xl w-[500px] max-h-[90vh] overflow-y-auto">
        {/* 头部 */}
        <div className="flex items-center justify-between p-4 border-b">
          <h3 className="text-lg font-semibold">编辑角色关系</h3>
          <button
            onClick={onClose}
            className="text-gray-400 hover:text-gray-600"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* 表单 */}
        <form onSubmit={handleSubmit} className="p-4 space-y-4">
          {/* 关系信息 */}
          <div className="bg-gray-50 border border-gray-200 rounded-md p-3">
            <p className="text-xs text-gray-600">
              <span className="font-semibold">{relationship.source_character_name}</span>
              {' → '}
              <span className="font-semibold">{relationship.target_character_name}</span>
            </p>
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
          <div className="flex justify-between pt-4">
            <Button
              type="button"
              variant="outline"
              onClick={handleDelete}
              disabled={deleting || saving}
              className="text-red-600 hover:text-red-700 hover:bg-red-50"
            >
              <Trash2 className="w-4 h-4 mr-1" />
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
