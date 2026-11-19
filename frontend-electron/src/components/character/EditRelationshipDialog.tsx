/**
 * 编辑角色关系对话框
 *
 * 圣经里关系是一张表（挂在源角色条目上），没有单条增删的接口：
 * 改/删都是先读回那个角色的整份关系，改完那一条再整份写回去。
 */

import { useState } from 'react'
import { X, Trash2 } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import type { CharacterRelationship } from '@/api/character.api'
import { updateCharacterRelationship, deleteCharacterRelationship } from '@/api/character.api'
import { toast } from '@/stores/toast.store'
import { getErrorMessage } from '@/utils/errorHandler'
import { confirmDialog } from '@/components/ui/feedback'

interface EditRelationshipDialogProps {
  relationship: CharacterRelationship
  onClose: () => void
  onSuccess: () => void
}

export function EditRelationshipDialog({
  relationship,
  onClose,
  onSuccess
}: EditRelationshipDialogProps) {
  const [targetName, setTargetName] = useState(relationship.target)
  const [relationType, setRelationType] = useState(relationship.type)
  const [description, setDescription] = useState(relationship.description || '')
  const [saving, setSaving] = useState(false)
  const [deleting, setDeleting] = useState(false)

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()

    const target = targetName.trim()
    if (!target) {
      toast.warning('请填写对方是谁')
      return
    }

    if (target === relationship.source_name) {
      toast.warning('不能和自己建立关系')
      return
    }

    if (!relationType.trim()) {
      toast.warning('请填写关系词')
      return
    }

    try {
      setSaving(true)
      await updateCharacterRelationship(relationship, {
        target,
        type: relationType.trim(),
        description: description.trim()
      })
      onSuccess()
    } catch (error) {
      console.error('更新关系失败:', error)
      toast.error(getErrorMessage(error))
    } finally {
      setSaving(false)
    }
  }

  const handleDelete = async () => {
    const ok = await confirmDialog({
      title: '删除关系',
      message: `确定要删除「${relationship.source_name} → ${relationship.target}」这条关系吗？`,
      danger: true,
      confirmText: '删除',
    })
    if (!ok) return

    try {
      setDeleting(true)
      await deleteCharacterRelationship(relationship)
      onSuccess()
    } catch (error) {
      console.error('删除关系失败:', error)
      toast.error(getErrorMessage(error))
    } finally {
      setDeleting(false)
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-overlay/60 backdrop-blur-[2px]">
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
          {/* 这条关系挂在谁身上：源角色是条目本身，改不了 */}
          <div className="rounded-md border border-line-1 bg-surface-2 p-3">
            <p className="text-xs text-ink-secondary">
              这条关系写在
              <span className="font-semibold text-ink-primary"> {relationship.source_name} </span>
              的角色条目上
            </p>
          </div>

          {/* 对方 */}
          <div>
            <label className="mb-1 block text-[13px] font-medium text-ink-primary">
              对方 <span className="text-error">*</span>
            </label>
            <Input
              value={targetName}
              onChange={(e) => setTargetName(e.target.value)}
              placeholder="对方的名字"
              required
            />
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
            <p className="mt-1 text-xs text-ink-tertiary">
              图上就照这个词原样标注，不用挑分类
            </p>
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
