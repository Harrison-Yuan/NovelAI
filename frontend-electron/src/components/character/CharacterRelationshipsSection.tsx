/**
 * 角色关系表（**非图形**）—— 关系图谱界面删掉之后，作者手填关系的唯一入口。
 *
 * 为什么留一个表而不是全部交给 agent：`Character.relationships` 是关系数据的**事实源**，
 * 而一份注入/一个查询工具都必须有真的生产者（本仓那条"一段注入必须有一个真的生产者"）。
 * 图谱（G6 大图 / ReactFlow 关系网）撤了之后，如果连录入入口也撤，作者就从"录入者"
 * 退化成"审批者"，agent 写错的某一条关系也没有地方删。
 *
 * 保留的三样能力与旧图谱一一对应，只是换成表格：
 * · 增：目标可以是**还没建档**的名字（旧 AddRelationshipDialog 明确支持这种 ghost）；
 * · 改：同一条按 (目标, 类型) 定位；
 * · 删。
 * 不保留的：力导向布局、导出图片、按章切片 —— 那些是"看"的功能，
 * 现在由 agent 的 `read_relationships` 承担（它能双向查、能查势力名册）。
 */

import { useCallback, useEffect, useState } from 'react'
import { Plus, Trash2, Check, X, UserRound } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import {
  getCharacter,
  saveCharacterRelationships,
  type CharacterRelationshipItem,
} from '@/api/character.api'

interface Props {
  characterId: string
  /** 本作品已建档的角色名（只用来给输入框做提示，不限制输入：关系目标可以还没建档） */
  knownNames: string[]
  /** 这本书的主角名（没标过主角就是 undefined）：给下面那条"与主角的关系"快捷行用 */
  protagonistName?: string
  /** 正在编辑的这一位本身就是主角 ⇒ 快捷行不画（自己不能当自己的关系对象） */
  selfIsProtagonist?: boolean
  /**
   * 这张表刚把一条 `pending` 的角色翻成已采纳（「手改即表态」，后端
   * `models.adopt_on_author_edit`）⇒ 请重读那一条。
   * 不接这一格，盘上已经是 approved、详情头部那枚徽标还挂着「待批」。
   */
  onAdoptionFlipped?: () => void
}

export function CharacterRelationshipsSection({
  characterId,
  knownNames,
  protagonistName,
  selfIsProtagonist,
  onAdoptionFlipped,
}: Props) {
  const [items, setItems] = useState<CharacterRelationshipItem[]>([])
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [editingIndex, setEditingIndex] = useState<number | null>(null)
  const [draft, setDraft] = useState<CharacterRelationshipItem>({
    target: '',
    type: '',
    description: '',
  })
  /** 「与主角的关系」快捷行的那一个词（师父 / 生父 / 宿敌…） */
  const [protagonistType, setProtagonistType] = useState('')

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const detail = await getCharacter(characterId)
      setItems(detail.relationships || [])
    } catch (e) {
      setError(e instanceof Error ? e.message : '读取关系失败')
    } finally {
      setLoading(false)
    }
  }, [characterId])

  useEffect(() => {
    void load()
  }, [load])

  /** 一次动作 = 一次整份覆盖。不做"读回来再改再写"的两跳：
   *  那中间作者可能已经改了别处，写回去会把那次改动抹掉（本仓那条"第二份真相"）。 */
  const persist = async (next: CharacterRelationshipItem[]) => {
    setSaving(true)
    setError('')
    try {
      const result = await saveCharacterRelationships(characterId, next)
      setItems(next)
      setEditingIndex(null)
      setDraft({ target: '', type: '', description: '' })
      if (result.flipped) onAdoptionFlipped?.()
    } catch (e) {
      setError(e instanceof Error ? e.message : '保存失败')
    } finally {
      setSaving(false)
    }
  }

  const submit = () => {
    const target = draft.target.trim()
    const type = draft.type.trim()
    if (!target) {
      setError('「对方是谁」不能为空')
      return
    }
    if (!type) {
      setError('「关系类型」不能为空（如 师父 / 姐姐 / 宿敌 / 隶属）')
      return
    }
    const row: CharacterRelationshipItem = {
      target,
      type,
      description: draft.description.trim(),
    }
    if (editingIndex === null) {
      void persist([...items, row])
    } else {
      void persist(items.map((it, i) => (i === editingIndex ? row : it)))
    }
  }

  if (loading) {
    return <div className="text-xs text-ink-tertiary text-center py-8">加载中...</div>
  }

  /**
   * 「与主角」那条快捷行：只替作者省掉"对方是谁"这一格。
   * 主角没标过就没有这一行 —— 与其猜一个人当主角，不如让作者先去标。
   */
  const addProtagonistRelation = () => {
    const type = protagonistType.trim()
    if (!protagonistName || !type) return
    if (items.some((item) => item.target === protagonistName && item.type === type)) {
      setError(`已经记过「${protagonistName} · ${type}」这一条了`)
      return
    }
    setProtagonistType('')
    void persist([...items, { target: protagonistName, type, description: '' }])
  }

  return (
    <div className="space-y-3">
      <p className="text-xs text-ink-secondary">
        这里填的是<b>「这一个人怎么看待别人」</b>。对方可以还没建档——先写名字，之后建档会接上。
        反向的关系（别人怎么看待他/她）由对方的条目负责，这里不重复填。
      </p>

      {/* 与主角的关系：以前这是表单里那个六选一，现在只省掉"对方是谁"这一格 */}
      {protagonistName && !selfIsProtagonist && (
        <div className="rounded-lg border border-line-1 p-2.5 space-y-1.5">
          <div className="text-xs font-medium text-ink-primary">
            与主角 <span className="text-brand-500">{protagonistName}</span> 的关系
          </div>
          <div className="flex gap-2">
            <Input
              className="h-8 text-xs"
              placeholder="师父 / 生父 / 宿敌 / 未婚妻…"
              value={protagonistType}
              onChange={(e: React.ChangeEvent<HTMLInputElement>) => {
                setProtagonistType(e.target.value)
                setError('')
              }}
              onKeyDown={(e: React.KeyboardEvent<HTMLInputElement>) => {
                if (e.key === 'Enter' && !e.nativeEvent.isComposing) addProtagonistRelation()
              }}
            />
            <Button
              size="sm"
              className="h-8 px-2 text-xs shrink-0"
              disabled={saving || !protagonistType.trim()}
              onClick={addProtagonistRelation}
            >
              <Plus className="w-3.5 h-3.5 mr-1" />
              记下
            </Button>
          </div>
        </div>
      )}

      {items.length === 0 ? (
        <div className="text-xs text-ink-tertiary text-center py-6 rounded-lg bg-surface-2">
          还没有关系记录
        </div>
      ) : (
        <div className="space-y-1">
          {items.map((item, index) => (
            <div
              key={`${item.target}-${item.type}-${index}`}
              className="flex items-start gap-2 px-3 py-2 rounded-lg bg-surface-2"
            >
              <UserRound className="w-3.5 h-3.5 mt-0.5 text-ink-tertiary shrink-0" />
              <div className="flex-1 min-w-0">
                <div className="text-xs text-ink-primary">
                  <span className="font-medium">{item.target}</span>
                  <span className="text-ink-secondary"> · {item.type}</span>
                </div>
                {item.description && (
                  <div className="text-[11px] text-ink-secondary mt-0.5 break-words">
                    {item.description}
                  </div>
                )}
              </div>
              <button
                className="text-ink-tertiary hover:text-ink-primary shrink-0"
                title="改这一条"
                onClick={() => {
                  setEditingIndex(index)
                  setDraft({ ...item })
                  setError('')
                }}
              >
                <Check className="w-3.5 h-3.5" />
              </button>
              <button
                className="text-ink-tertiary hover:text-danger shrink-0"
                title="删掉这一条"
                disabled={saving}
                onClick={() => void persist(items.filter((_, i) => i !== index))}
              >
                <Trash2 className="w-3.5 h-3.5" />
              </button>
            </div>
          ))}
        </div>
      )}

      <div className="rounded-lg border border-line-1 p-3 space-y-2">
        <div className="text-xs font-medium text-ink-primary">
          {editingIndex === null ? '添加一条关系' : '修改这一条'}
        </div>
        <div className="flex gap-2">
          <Input
            className="h-8 text-xs"
            placeholder="对方（可以是还没建档的名字）"
            list="character-relationship-known-names"
            value={draft.target}
            onChange={(e: React.ChangeEvent<HTMLInputElement>) =>
              setDraft({ ...draft, target: e.target.value })
            }
          />
          <datalist id="character-relationship-known-names">
            {knownNames.map((name) => (
              <option key={name} value={name} />
            ))}
          </datalist>
          <Input
            className="h-8 text-xs"
            placeholder="关系（师父 / 姐姐 / 宿敌 / 隶属…）"
            value={draft.type}
            onChange={(e: React.ChangeEvent<HTMLInputElement>) =>
              setDraft({ ...draft, type: e.target.value })
            }
          />
        </div>
        <Input
          className="h-8 text-xs"
          placeholder="说明（可选）"
          value={draft.description || ''}
          onChange={(e: React.ChangeEvent<HTMLInputElement>) =>
            setDraft({ ...draft, description: e.target.value })
          }
        />
        <div className="flex items-center gap-2">
          <Button size="sm" className="h-7 px-2 text-xs" disabled={saving} onClick={submit}>
            <Plus className="w-3.5 h-3.5 mr-1" />
            {editingIndex === null ? '添加' : '保存'}
          </Button>
          {editingIndex !== null && (
            <Button
              size="sm"
              variant="outline"
              className="h-7 px-2 text-xs"
              onClick={() => {
                setEditingIndex(null)
                setDraft({ target: '', type: '', description: '' })
                setError('')
              }}
            >
              <X className="w-3.5 h-3.5 mr-1" />
              取消
            </Button>
          )}
          {saving && <span className="text-[11px] text-ink-tertiary">保存中...</span>}
        </div>
        {error && <div className="text-[11px] text-danger">{error}</div>}
      </div>
    </div>
  )
}
