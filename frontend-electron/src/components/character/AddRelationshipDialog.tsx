/**
 * 添加角色关系对话框
 *
 * 关系写在"源角色"这个圣经条目上（有向：本条目 → 对方）。
 * 后端只有"整份覆盖某个角色的关系"，所以这里走 addCharacterRelationship：
 * 先读回这个角色的整份关系，加上这一条再写回去。
 */

import { useState } from 'react'
import { X } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import type { Character } from './CharacterPanel'
import { addCharacterRelationship } from '@/api/character.api'
import { toast } from '@/stores/toast.store'
import { getErrorMessage } from '@/utils/errorHandler'

interface AddRelationshipDialogProps {
  characters: Character[]
  defaultSourceCharacterId?: string  // 默认源角色ID
  onClose: () => void
  onSuccess: () => void
}

// 关系词就是一个中文词，直接写"姐姐"、"师徒"、"敌对"，图上照这个字面标注
const RELATION_EXAMPLES = ['姐姐', '师父', '挚友', '恋人', '仇敌', '下属', '同门']

export function AddRelationshipDialog({
  characters,
  defaultSourceCharacterId,
  onClose,
  onSuccess
}: AddRelationshipDialogProps) {
  const [sourceCharacterId, setSourceCharacterId] = useState(defaultSourceCharacterId || '')
  const [targetName, setTargetName] = useState('')
  const [relationType, setRelationType] = useState('')
  const [description, setDescription] = useState('')
  const [saving, setSaving] = useState(false)

  const sourceCharacter = characters.find(c => c.id === sourceCharacterId)

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()

    if (!sourceCharacterId) {
      toast.warning('请选择角色')
      return
    }

    const target = targetName.trim()
    if (!target) {
      toast.warning('请填写对方是谁')
      return
    }

    if (target === sourceCharacter?.name) {
      toast.warning('不能和自己建立关系')
      return
    }

    if (!relationType.trim()) {
      toast.warning('请填写关系词')
      return
    }

    try {
      setSaving(true)
      await addCharacterRelationship(sourceCharacterId, {
        target,
        type: relationType.trim(),
        description: description.trim()
      })
      onSuccess()
    } catch (error) {
      console.error('创建关系失败:', error)
      toast.error(getErrorMessage(error))
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-overlay/60 backdrop-blur-[2px]">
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
          {defaultSourceCharacterId && sourceCharacter && (
            <div className="rounded-md border border-line-1 bg-surface-2 p-3">
              <p className="text-xs text-ink-secondary">
                已选择 <span className="font-semibold text-ink-primary">{sourceCharacter.name}</span> 作为源角色
              </p>
            </div>
          )}

          {/* 源角色 */}
          <div>
            <label className="mb-1 block text-[13px] font-medium text-ink-primary">
              源角色 <span className="text-error">*</span>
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

          {/* 对方：可以只是一个名字，不必先建角色条目 */}
          <div>
            <label className="mb-1 block text-[13px] font-medium text-ink-primary">
              对方 <span className="text-error">*</span>
            </label>
            <Input
              value={targetName}
              onChange={(e) => setTargetName(e.target.value)}
              list="relationship-target-names"
              placeholder="对方的名字，已有角色可直接选"
              required
            />
            <datalist id="relationship-target-names">
              {characters
                .filter(char => char.id !== sourceCharacterId)
                .map(char => (
                  <option key={char.id} value={char.name} />
                ))}
            </datalist>
            <p className="mt-1 text-xs text-ink-tertiary">
              对方还没建档也能写："陆沉的姐姐是白砚"里白砚只是个名字，同样是设定事实
            </p>
          </div>

          {/* 关系词 */}
          <div>
            <label className="mb-1 block text-[13px] font-medium text-ink-primary">
              关系词 <span className="text-error">*</span>
            </label>
            <Input
              value={relationType}
              onChange={(e) => setRelationType(e.target.value)}
              placeholder="如：姐姐、师徒、敌对"
              required
            />
            <div className="mt-1 flex flex-wrap gap-1">
              {RELATION_EXAMPLES.map(example => (
                <button
                  key={example}
                  type="button"
                  onClick={() => setRelationType(example)}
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
              {saving ? '保存中...' : '添加关系'}
            </Button>
          </div>
        </form>
      </div>
    </div>
  )
}
