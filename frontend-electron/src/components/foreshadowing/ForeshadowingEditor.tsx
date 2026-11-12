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
import { ChevronLeft, Plus, Trash2, Lightbulb } from 'lucide-react'
import type { Foreshadowing } from './ForeshadowingPanel'
import {
  AdoptionFlipButton,
  AdoptionStateLine,
  ProposalDecision,
} from '@/components/bible/AdoptionMark'
import { chapterRef } from '@/lib/chapterRef'
import type { EntryAdoption } from '@/lib/entryAdoption'
import { useNovelStore } from '@/stores/novel.store'

interface ForeshadowingEditorProps {
  foreshadowing: Foreshadowing
  onClose?: () => void
  onFieldChange?: (foreshadowingId: string, updates: Partial<Foreshadowing>) => void
  /** 打完标回写这一条那一个字段（走 `POST /bible/entry/adoption`，与上面那条内容保存无关） */
  onAdoptionFlipped: (next: EntryAdoption) => void
  /**
   * 处置完一条改法之后**重读这一条**（走 `POST /bible/entry/proposal`）。
   * 这里不许由详情自己把 `proposed_edit` 本地置空：采纳换掉的是内容那几格，
   * 而这块编辑器带自动保存 —— 屏幕不跟着磁盘走，下一次保存就把旧稿写回盘上。
   */
  onProposalResolved: () => void
}

export function ForeshadowingEditor({
  foreshadowing,
  onClose,
  onFieldChange,
  onAdoptionFlipped,
  onProposalResolved,
}: ForeshadowingEditorProps) {
  // 提示行与下面那三格存的都是身份号（`chapter_no`）：念给作者听要换算成 order，
  // 换算不到就念身份原样。清单从 store 现取，不为此新发一次请求。
  const chapters = useNovelStore((s) => s.currentNovel?.chapters)
  const [editedForeshadowing, setEditedForeshadowing] = useState<Foreshadowing>(foreshadowing)
  const [savingStatus, setSavingStatus] = useState<'idle' | 'saving' | 'saved'>('idle')
  const [activeTab, setActiveTab] = useState<'info' | 'hints' | 'resolution'>('info')

  // 新提示表单
  const [newHint, setNewHint] = useState({
    chapter: 1,
    content: '',
  })

  const debounceTimers = useRef<Record<string, ReturnType<typeof setTimeout>>>({})

  // 当传入的foreshadowing变化时，更新本地状态
  useEffect(() => {
    setEditedForeshadowing(foreshadowing)
  }, [foreshadowing])

  // 清理定时器
  useEffect(() => {
    return () => {
      Object.values(debounceTimers.current).forEach((timer) => clearTimeout(timer))
    }
  }, [])

  // 实际保存函数
  const saveField = useCallback(
    async (updates: Partial<Foreshadowing>) => {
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
    },
    [foreshadowing.id, onFieldChange]
  )

  // 防抖保存函数
  const handleFieldChange = useCallback(
    (field: string, value: any) => {
      setEditedForeshadowing((prev) => ({ ...prev, [field]: value }))

      if (debounceTimers.current[field]) {
        clearTimeout(debounceTimers.current[field])
      }

      debounceTimers.current[field] = setTimeout(() => {
        saveField({ [field]: value })
      }, 1500)
    },
    [saveField]
  )

  // 失焦保存函数
  const handleFieldBlur = useCallback(
    (field: string, value: any) => {
      if (debounceTimers.current[field]) {
        clearTimeout(debounceTimers.current[field])
        delete debounceTimers.current[field]
      }
      saveField({ [field]: value })
    },
    [saveField]
  )

  // 添加提示
  const handleAddHint = () => {
    if (newHint.content.trim()) {
      const newHints = [...editedForeshadowing.hints, newHint]
      setEditedForeshadowing((prev) => ({ ...prev, hints: newHints }))
      saveField({ hints: newHints })
      setNewHint({ chapter: 1, content: '' })
    }
  }

  // 删除提示
  const handleRemoveHint = (index: number) => {
    const newHints = editedForeshadowing.hints.filter((_, i) => i !== index)
    setEditedForeshadowing((prev) => ({ ...prev, hints: newHints }))
    saveField({ hints: newHints })
  }

  return (
    <div className="flex-1 min-w-0 bg-paper-card flex flex-col h-full">
      {/* 头部 */}
      <div className="flex-none border-b border-line-1">
        <div className="h-12 px-4 flex items-center justify-between gap-2">
          <div className="flex items-center gap-1.5 min-w-0">
            {onClose && (
              <button
                onClick={onClose}
                className="p-1 rounded-md hover:bg-surface-2 text-ink-tertiary transition-colors shrink-0"
                title="返回列表"
              >
                <ChevronLeft className="w-4 h-4" />
              </button>
            )}
            <h2 className="text-[13px] font-semibold text-ink-primary truncate">伏笔详情</h2>
            {savingStatus === 'saving' && (
              <span className="text-xs text-ink-secondary shrink-0">保存中...</span>
            )}
            {savingStatus === 'saved' && (
              <span className="text-xs text-success shrink-0">已保存</span>
            )}
          </div>
          <AdoptionFlipButton
            grid="foreshadowing"
            entryId={foreshadowing.id}
            adoption={foreshadowing.adoption}
            onFlipped={onAdoptionFlipped}
          />
        </div>

        {/* 标签页 */}
        <div className="flex border-t border-line-1">
          <button
            className={`flex-1 px-4 py-2 text-xs font-medium transition-colors ${
              activeTab === 'info'
                ? 'text-brand-500 border-b-2 border-brand-500 bg-brand-300/20'
                : 'text-ink-secondary hover:text-ink-primary hover:bg-surface-2'
            }`}
            onClick={() => setActiveTab('info')}
          >
            基本信息
          </button>
          <button
            className={`flex-1 px-4 py-2 text-xs font-medium transition-colors ${
              activeTab === 'hints'
                ? 'text-brand-500 border-b-2 border-brand-500 bg-brand-300/20'
                : 'text-ink-secondary hover:text-ink-primary hover:bg-surface-2'
            }`}
            onClick={() => setActiveTab('hints')}
          >
            <Lightbulb className="h-3 w-3 mr-1 inline-block" />
            提示
          </button>
          <button
            className={`flex-1 px-4 py-2 text-xs font-medium transition-colors ${
              activeTab === 'resolution'
                ? 'text-brand-500 border-b-2 border-brand-500 bg-brand-300/20'
                : 'text-ink-secondary hover:text-ink-primary hover:bg-surface-2'
            }`}
            onClick={() => setActiveTab('resolution')}
          >
            解决
          </button>
        </div>
      </div>

      {/* 内容区域 */}
      <div className="flex-1 overflow-y-auto p-4">
        {/* 基本信息 */}
        {activeTab === 'info' && (
          <div className="space-y-4">
            {/* 标题 */}
            <div>
              <label className="block text-xs font-medium text-ink-primary mb-1.5">标题</label>
              <Input
                value={editedForeshadowing.title}
                onChange={(e) => handleFieldChange('title', e.target.value)}
                onBlur={(e) => handleFieldBlur('title', e.target.value)}
              />
              {/* 这一条现在 agent 读不读得到：判据与措辞在 lib/entryAdoption，这里只摆出来 */}
              <p className="text-[11px] mt-1.5">
                <AdoptionStateLine adoption={foreshadowing.adoption} />
              </p>
              {/* 这一条上挂着的改法：先说改哪几格、改成什么、为什么，然后才是那两枚按钮 */}
              <div className="mt-1.5">
                <ProposalDecision
                  grid="foreshadowing"
                  entryId={foreshadowing.id}
                  proposal={foreshadowing.proposed_edit}
                  onResolved={onProposalResolved}
                />
              </div>
            </div>

            {/* 描述 */}
            <div>
              <label className="block text-xs font-medium text-ink-primary mb-1.5">描述</label>
              <Textarea
                value={editedForeshadowing.description}
                onChange={(e) => handleFieldChange('description', e.target.value)}
                onBlur={(e) => handleFieldBlur('description', e.target.value)}
                rows={4}
              />
            </div>

            {/* 埋下章节 */}
            <div>
              <label className="block text-xs font-medium text-ink-primary mb-1.5">
                埋下章节（章节编号，不是第几章）
              </label>
              <Input
                type="number"
                value={editedForeshadowing.planted_at}
                onChange={(e) => handleFieldChange('planted_at', parseInt(e.target.value) || 1)}
                onBlur={(e) => handleFieldBlur('planted_at', parseInt(e.target.value) || 1)}
                placeholder="填那一章的编号"
              />
              {/* 「章节号」三个字自解释不了：删过章的书里身份号与侧栏那个"第几章"不连续 */}
              <p className="text-[11px] mt-1.5 text-ink-tertiary">
                填的是那一章的编号（永不复用，删过章就有空洞），不是侧栏显示的第几章
              </p>
            </div>

            {/* 埋下上下文 */}
            <div>
              <label className="block text-xs font-medium text-ink-primary mb-1.5">
                埋下上下文
              </label>
              <Textarea
                value={editedForeshadowing.planted_context}
                onChange={(e) => handleFieldChange('planted_context', e.target.value)}
                onBlur={(e) => handleFieldBlur('planted_context', e.target.value)}
                rows={3}
                placeholder="描述伏笔埋下时的情节背景..."
              />
            </div>

            {/* 状态 */}
            <div>
              <label className="block text-xs font-medium text-ink-primary mb-1.5">状态</label>
              <select
                value={editedForeshadowing.status}
                onChange={(e) => {
                  handleFieldChange('status', e.target.value)
                  handleFieldBlur('status', e.target.value)
                }}
                className="w-full rounded-lg border border-line-1 bg-surface-1 px-3 py-2 text-[13px] text-ink-primary focus:outline-none focus:ring-2 focus:ring-brand/40"
              >
                <option value="active">活跃</option>
                <option value="resolved">已解决</option>
                <option value="abandoned">已放弃</option>
              </select>
            </div>

            {/* 重要性 */}
            <div>
              <label className="block text-xs font-medium text-ink-primary mb-1.5">
                重要性: {editedForeshadowing.importance}
              </label>
              <input
                type="range"
                min={1}
                max={10}
                step={1}
                value={editedForeshadowing.importance}
                onChange={(e) => handleFieldChange('importance', parseInt(e.target.value))}
                onPointerUp={(e) =>
                  handleFieldBlur('importance', parseInt((e.target as HTMLInputElement).value))
                }
                onBlur={(e) => handleFieldBlur('importance', parseInt(e.target.value))}
                className="w-full h-1.5 bg-surface-3 rounded-full appearance-none cursor-pointer accent-brand-500 mt-2"
              />
            </div>
          </div>
        )}

        {/* 提示/线索 */}
        {activeTab === 'hints' && (
          <div className="space-y-4">
            {/* 提示列表 */}
            <div>
              <h3 className="text-xs font-semibold text-ink-secondary mb-2">提示列表</h3>
              {editedForeshadowing.hints.length === 0 ? (
                <div className="text-xs text-ink-secondary text-center py-4">暂无提示</div>
              ) : (
                <div className="space-y-2">
                  {editedForeshadowing.hints.map((hint, index) => (
                    // 浮在面板上的子块走 raised 那一档：与面板同档（card）就糊成一片，层次读不出来
                    <div
                      key={index}
                      className="p-3 border border-line-1 rounded-lg bg-paper-raised"
                    >
                      <div className="flex items-start justify-between mb-2">
                        <div className="flex-1">
                          <div className="text-xs font-medium text-brand-500 mb-1">
                            {chapterRef(hint.chapter, chapters)}
                          </div>
                          <div className="text-[13px] text-ink-primary">{hint.content}</div>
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
              <h3 className="text-xs font-semibold text-ink-secondary mb-2">添加提示</h3>
              <div className="space-y-2">
                <Input
                  type="number"
                  placeholder="章节编号（不是第几章）"
                  value={newHint.chapter}
                  onChange={(e) =>
                    setNewHint({ ...newHint, chapter: parseInt(e.target.value) || 1 })
                  }
                />
                <Textarea
                  placeholder="提示内容"
                  value={newHint.content}
                  onChange={(e) => setNewHint({ ...newHint, content: e.target.value })}
                  rows={3}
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
              <label className="block text-xs font-medium text-ink-primary mb-1.5">
                解决章节（章节编号，不是第几章）
              </label>
              <Input
                type="number"
                value={editedForeshadowing.resolved_at || ''}
                onChange={(e) =>
                  handleFieldChange(
                    'resolved_at',
                    e.target.value ? parseInt(e.target.value) : undefined
                  )
                }
                onBlur={(e) =>
                  handleFieldBlur(
                    'resolved_at',
                    e.target.value ? parseInt(e.target.value) : undefined
                  )
                }
                placeholder="伏笔解决那一章的编号"
              />
            </div>

            {/* 解决方式 */}
            <div>
              <label className="block text-xs font-medium text-ink-primary mb-1.5">解决方式</label>
              <Textarea
                value={editedForeshadowing.resolution || ''}
                onChange={(e) => handleFieldChange('resolution', e.target.value)}
                onBlur={(e) => handleFieldBlur('resolution', e.target.value)}
                rows={8}
                placeholder="描述伏笔如何解决..."
              />
            </div>

            {/* 提示 */}
            {editedForeshadowing.status === 'active' && (
              <div className="p-3 bg-brand-300/20 border border-brand-300 rounded-lg">
                <div className="text-xs text-brand-600">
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
