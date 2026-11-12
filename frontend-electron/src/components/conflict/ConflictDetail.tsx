/**
 * 矛盾详情组件（世界圣经版）
 *
 * 展示圣经里这一条矛盾真有的字段：类型、状态、强度、描述、参与方、时间线。
 * 头部与设定/伏笔的详情一致（返回箭头 + 标题 + 操作），是「四面板统一规格」的一半
 * （见 `DESIGN_STANDARD.md` §10.5）。
 */

import { ScrollArea } from '@/components/ui/scroll-area'
import { Button } from '@/components/ui/button'
import { Trash2, Zap, ChevronLeft } from 'lucide-react'
import { deleteConflict } from '@/api/conflict.api'
import {
  AdoptionFlipButton,
  AdoptionStateLine,
  ProposalDecision,
} from '@/components/bible/AdoptionMark'
import { chapterRef } from '@/lib/chapterRef'
import type { EntryAdoption } from '@/lib/entryAdoption'
import { useNovelStore } from '@/stores/novel.store'
import type { Conflict } from '@/types/conflict.types'

interface ConflictDetailProps {
  projectPath: string
  conflict: Conflict
  onClose: () => void
  onDelete: () => void
  /** 打完标回写这一条（列表与详情共用面板那份状态） */
  onAdoptionFlipped: (next: EntryAdoption) => void
  /**
   * 处置完一条改法之后**重读这一条**（走 `POST /bible/entry/proposal`）。
   * 这里不许由详情自己把 `proposed_edit` 本地置空：采纳换掉的是内容那几格，
   * 屏幕上留着旧的这一版、盘上已经是新的那一版，作者下一次编辑就写回旧稿。
   */
  onProposalResolved: () => void
}

export function ConflictDetail({
  projectPath,
  conflict,
  onClose,
  onDelete,
  onAdoptionFlipped,
  onProposalResolved,
}: ConflictDetailProps) {
  // 时间线里的 `chapter` 是身份号（`chapter_no`），换算成作者看到的"第几章"要靠章节清单；
  // 清单从 store 现取，这里不为此新发一次请求。
  const chapters = useNovelStore((s) => s.currentNovel?.chapters)

  const getTypeLabel = (type: string) => {
    const labels: Record<string, string> = {
      internal: '内在矛盾',
      external: '外在矛盾',
      person_vs_person: '人与人',
      person_vs_society: '人与社会',
      person_vs_nature: '人与自然',
      person_vs_self: '人与自我',
    }
    return labels[type] || type
  }

  const getStatusLabel = (status: string) => {
    const labels: Record<string, string> = {
      planning: '计划中',
      ongoing: '进行中',
      escalating: '升级中',
      resolved: '已解决',
    }
    return labels[status] || status
  }

  const handleDelete = async () => {
    try {
      await deleteConflict(projectPath, conflict.id)
      onDelete()
    } catch (error) {
      console.error('删除矛盾失败:', error)
    }
  }

  return (
    <div className="flex-1 min-w-0 bg-paper-card flex flex-col h-full">
      {/* 详情头部：返回 + 标题 + 删除（与设定/伏笔详情同一套） */}
      <div className="flex-none px-4 h-12 border-b border-line-1 flex items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 min-w-0">
          <button
            onClick={onClose}
            className="p-1 rounded-md hover:bg-surface-2 text-ink-tertiary transition-colors shrink-0"
            title="返回列表"
          >
            <ChevronLeft className="w-4 h-4" />
          </button>
          <h2 className="text-[13px] font-semibold text-ink-primary truncate">矛盾详情</h2>
        </div>
        <div className="flex items-center gap-1 shrink-0">
          <AdoptionFlipButton
            grid="conflicts"
            entryId={conflict.id}
            adoption={conflict.adoption}
            onFlipped={onAdoptionFlipped}
          />
          <Button
            size="sm"
            variant="ghost"
            onClick={handleDelete}
            className="h-7 w-7 p-0 text-ink-tertiary hover:text-error shrink-0"
            title="删除矛盾"
          >
            <Trash2 className="w-4 h-4" />
          </Button>
        </div>
      </div>

      <ScrollArea className="flex-1">
        <div className="p-4 space-y-4">
          {/* 名称与类型 */}
          <div>
            <h3 className="text-[15px] font-semibold text-ink-primary mb-1">{conflict.name}</h3>
            <div className="flex items-center gap-2 text-[13px] text-ink-secondary">
              <span>{getTypeLabel(conflict.type)}</span>
              <span className="text-ink-tertiary">·</span>
              <AdoptionStateLine adoption={conflict.adoption} />
            </div>
            {/* 这一条上挂着的改法：先说改哪几格、改成什么、为什么，然后才是那两枚按钮 */}
            <div className="mt-1.5">
              <ProposalDecision
                grid="conflicts"
                entryId={conflict.id}
                proposal={conflict.proposed_edit}
                onResolved={onProposalResolved}
              />
            </div>
          </div>

          {/* 状态和强度 */}
          <div className="flex items-center gap-4 p-3 bg-surface-2 rounded-lg">
            <div>
              <div className="text-xs text-ink-secondary mb-1">状态</div>
              <div className="font-medium text-[13px] text-ink-primary">
                {getStatusLabel(conflict.status)}
              </div>
            </div>
            <div>
              <div className="text-xs text-ink-secondary mb-1">强度</div>
              <div className="flex items-center gap-1 font-medium text-[13px] text-ink-primary">
                <Zap className="w-4 h-4 text-warning" />
                {conflict.intensity}/10
              </div>
            </div>
          </div>

          {/* 描述 */}
          {conflict.description && (
            <div>
              <div className="text-xs font-semibold text-ink-secondary mb-2">矛盾描述</div>
              <div className="text-[13px] text-ink-secondary whitespace-pre-wrap">
                {conflict.description}
              </div>
            </div>
          )}

          {/* 参与方 */}
          {conflict.participants && conflict.participants.length > 0 && (
            <div>
              <div className="text-xs font-semibold text-ink-secondary mb-2">参与方</div>
              <div className="space-y-2">
                {conflict.participants.map((p, index) => (
                  <div
                    key={index}
                    className="flex items-center justify-between p-2 bg-surface-2 rounded text-[13px]"
                  >
                    <span className="font-medium text-ink-primary">{p.entity}</span>
                    <span className="text-ink-secondary">
                      {p.role === 'protagonist'
                        ? '主角'
                        : p.role === 'antagonist'
                          ? '对手'
                          : p.role === 'mediator'
                            ? '调解者'
                            : p.role === 'victim'
                              ? '受害者'
                              : p.role}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* 时间线 */}
          {conflict.timeline && conflict.timeline.length > 0 && (
            <div>
              <div className="text-xs font-semibold text-ink-secondary mb-2">时间线</div>
              <div className="space-y-1">
                {conflict.timeline.map((t, index) => (
                  <div
                    key={index}
                    className="flex items-center gap-2 text-[13px] text-ink-secondary"
                  >
                    <span className="text-ink-tertiary">{chapterRef(t.chapter, chapters)}</span>
                    <span>{t.event}</span>
                    <span className="text-xs text-ink-tertiary">
                      (
                      {t.action === 'introduced'
                        ? '引入'
                        : t.action === 'escalated'
                          ? '升级'
                          : t.action === 'resolved'
                            ? '解决'
                            : t.action}
                      )
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* 参与方与时间线都是圣经里的真字段，没有就不摆空区块 */}
          {!conflict.participants?.length &&
            !conflict.timeline?.length &&
            !conflict.description && (
              <div className="text-center py-8 text-xs text-ink-tertiary">
                这条矛盾除了名字与状态之外还没有别的记录
              </div>
            )}
        </div>
      </ScrollArea>
    </div>
  )
}
