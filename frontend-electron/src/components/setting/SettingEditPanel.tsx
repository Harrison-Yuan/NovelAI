/**
 * 设定详情编辑面板
 */

import { useState, useEffect, useRef } from 'react'
import { ChevronLeft, BookOpen, Lightbulb } from 'lucide-react'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { ScrollArea } from '@/components/ui/scroll-area'
import {
  AdoptionFlipButton,
  AdoptionStateLine,
  ProposalDecision,
} from '@/components/bible/AdoptionMark'
import type { EntryAdoption, ProposalSlot } from '@/lib/entryAdoption'

export interface Setting {
  id: string
  name: string
  categoryId: string
  content?: string
  source_chapters?: number[]
  importance?: number
  // 采纳态。⚠️ 这个 `Setting` 与 `SettingPanel.tsx` 里那个同名接口是**两处各写一遍的同一形状**
  // （本口之前就存在，不在这里顺手合并）；两处都得带上这一格，少一处就是详情看不见标记。
  adoption?: EntryAdoption
  // 待采纳的改法（v1.28）：同上，两处形状都得带上这一格，少一处就是详情画不出定夺那块
  proposed_edit?: ProposalSlot
}

interface SettingEditPanelProps {
  setting: Setting
  onClose: () => void
  onFieldChange: (settingId: string, field: string, value: string) => void
  /** 打完标回写这一条那一个字段（走 `POST /bible/entry/adoption`，不是内容那条写路） */
  onAdoptionFlipped: (next: EntryAdoption) => void
  /**
   * 处置完一条改法之后**重读这一条**（走 `POST /bible/entry/proposal`）。
   * 这里不许由详情自己把 `proposed_edit` 本地置空：采纳换掉的是内容那一格，
   * 而这块面板带自动保存 —— 屏幕不跟着磁盘走，下一次保存就把旧版本写回盘上。
   */
  onProposalResolved: () => void
}

export function SettingEditPanel({
  setting,
  onClose,
  onFieldChange,
  onAdoptionFlipped,
  onProposalResolved,
}: SettingEditPanelProps) {
  const [editedSetting, setEditedSetting] = useState<Setting>(setting)
  const debounceTimers = useRef<Record<string, ReturnType<typeof setTimeout>>>({})

  // 当传入的 setting 变化时更新本地状态
  useEffect(() => {
    setEditedSetting(setting)
  }, [setting])

  // 处理字段变化（带防抖）
  const handleFieldChange = (field: keyof Setting, value: string) => {
    // 更新本地状态
    setEditedSetting((prev) => ({ ...prev, [field]: value }))

    // 清除之前的定时器
    if (debounceTimers.current[field]) {
      clearTimeout(debounceTimers.current[field])
    }

    // 设置新的定时器（500ms 后自动保存）
    debounceTimers.current[field] = setTimeout(() => {
      onFieldChange(setting.id, field, value)
    }, 500)
  }

  // 组件卸载时清除所有定时器
  useEffect(() => {
    return () => {
      Object.values(debounceTimers.current).forEach((timer) => clearTimeout(timer))
    }
  }, [])

  // 格式化章节列表
  const formatChapters = (chapters: number[] | undefined) => {
    if (!chapters || chapters.length === 0) return '暂无'
    // 只显示前10个，如果超过10个显示"等x章"
    const display = chapters.slice(0, 10).join(', ')
    if (chapters.length > 10) {
      return `${display} 等${chapters.length}章`
    }
    return display
  }

  return (
    <div className="flex-1 min-w-0 bg-paper-card flex flex-col h-full">
      {/* 头部 */}
      <div className="flex-none px-4 h-12 border-b border-line-1 flex items-center gap-1.5">
        <button
          onClick={onClose}
          className="p-1 rounded-md hover:bg-surface-2 text-ink-tertiary transition-colors shrink-0"
          title="返回列表"
        >
          <ChevronLeft className="w-4 h-4" />
        </button>
        <h2 className="text-[13px] font-semibold text-ink-primary">设定详情</h2>
        <div className="ml-auto flex items-center gap-1 shrink-0">
          <AdoptionFlipButton
            grid="worldbuilding"
            entryId={setting.id}
            adoption={setting.adoption}
            onFlipped={onAdoptionFlipped}
          />
        </div>
      </div>

      {/* 内容区域 */}
      <ScrollArea className="flex-1">
        <div className="p-4 space-y-4">
          {/* 设定名称 */}
          <div>
            <label className="block text-xs font-medium text-ink-primary mb-1.5">设定名称</label>
            <Input
              value={editedSetting.name}
              onChange={(e: React.ChangeEvent<HTMLInputElement>) =>
                handleFieldChange('name', e.target.value)
              }
              placeholder="输入设定名称..."
              className="h-8 text-[13px]"
            />
            {/* 这一条现在 agent 读不读得到：判据与措辞在 lib/entryAdoption，这里只摆出来 */}
            <div className="mt-1.5 text-[11px]">
              <AdoptionStateLine adoption={setting.adoption} />
            </div>
            {/* 这一条上挂着的改法：先说改哪几格、改成什么、为什么，然后才是那两枚按钮 */}
            <div className="mt-1.5">
              <ProposalDecision
                grid="worldbuilding"
                entryId={setting.id}
                proposal={setting.proposed_edit}
                onResolved={onProposalResolved}
              />
            </div>
          </div>

          {/* 设定内容 */}
          <div>
            <label className="block text-xs font-medium text-ink-primary mb-1.5">设定内容</label>
            <Textarea
              value={editedSetting.content || ''}
              onChange={(e: React.ChangeEvent<HTMLTextAreaElement>) =>
                handleFieldChange('content', e.target.value)
              }
              placeholder="输入设定内容..."
              rows={8}
              className="font-mono text-[13px]"
            />
          </div>

          {/* 出现章节 */}
          <div>
            <label className="block text-xs font-medium text-ink-primary mb-1.5">
              <BookOpen className="w-3.5 h-3.5 inline-block mr-1" />
              出现章节
            </label>
            <div className="text-xs text-ink-secondary bg-surface-2 rounded-md p-2">
              第 {formatChapters(editedSetting.source_chapters)} 章
            </div>
          </div>

          {/* 重要性 */}
          {editedSetting.importance && (
            <div>
              <label className="block text-xs font-medium text-ink-primary mb-1.5">重要性</label>
              <div className="text-xs text-ink-secondary">{editedSetting.importance}/10</div>
            </div>
          )}
        </div>
      </ScrollArea>

      {/* 底部提示 */}
      <div className="flex-none p-3 border-t border-line-1 bg-surface-2">
        <p className="text-xs text-ink-secondary text-center flex items-center justify-center gap-1">
          <Lightbulb className="h-3 w-3" />
          修改会自动保存
        </p>
      </div>
    </div>
  )
}
