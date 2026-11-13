/**
 * 矛盾详情 = 矛盾编辑器（世界圣经版，v1.33 起开着五格）
 *
 * 展示 + 编辑圣经里这一条真有的格子：
 * · **能改的五格**：名称、类型、状态、强度、描述（作者 2026-11-12 定形「先只开后端已有的五格」，
 *   清单与措辞只有一个产地 `lib/conflictFields.ts`，后端那一侧是 `ConflictUpdateRequest`）；
 * · **只能看的两格**：参与方、时间线 —— 后端没有它们的写入口，所以这里不摆输入框
 *   （摆一个填了不会存的格子，是我们对他的承诺失效），但要说一句为什么。
 *
 * 头部与设定/伏笔的详情一致（返回箭头 + 标题 + 操作），是「四面板统一规格」的一半
 * （见 `DESIGN_STANDARD.md` §10.5）。落盘手势（防抖、失焦即存、卸载清计时器）也不在这里，
 * 住 `lib/useFieldAutosave` —— 与伏笔编辑器共用那一处，不是各写一遍。
 */

import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { Button } from '@/components/ui/button'
import { Trash2, Zap, ChevronLeft } from 'lucide-react'
import {
  AdoptionFlipButton,
  AdoptionStateLine,
  ProposalDecision,
} from '@/components/bible/AdoptionMark'
import { chapterRef } from '@/lib/chapterRef'
import type { EntryAdoption } from '@/lib/entryAdoption'
import {
  CONFLICT_STATUS_OPTIONS,
  CONFLICT_TYPE_OPTIONS,
  INTENSITY_MAX,
  INTENSITY_MIN,
  CONFLICT_READ_ONLY_HINT,
  choiceOf,
  conflictTypeLabel,
} from '@/lib/conflictFields'
import { autosaveStatusClass, autosaveStatusLabel, useFieldAutosave } from '@/lib/useFieldAutosave'
import { useNovelStore } from '@/stores/novel.store'
import type { Conflict, UpdateConflictRequest } from '@/types/conflict.types'

interface ConflictDetailProps {
  conflict: Conflict
  onClose: () => void
  /**
   * 「请删掉这一条」—— 这里**不自己删**。
   *
   * 确认框、那句「候选会回来」、失败不摘本地状态，全部住在 `lib/conflictDelete`，
   * 而它的调用点只有一处（`ConflictPanel.handleDelete`）：列表行上那枚垃圾桶与这里这枚
   * 按下去必须是同一件事、同一句话。
   */
  onRequestDelete: () => void
  /** 打完标回写这一条（列表与详情共用面板那份状态） */
  onAdoptionFlipped: (next: EntryAdoption) => void
  /**
   * 处置完一条改法之后**重读这一条**（走 `POST /bible/entry/proposal`）。
   * 这里不许由详情自己把 `proposed_edit` 本地置空：采纳换掉的是内容那几格，
   * 而这块编辑器带自动保存 —— 屏幕不跟着磁盘走，下一次保存就把旧稿写回盘上。
   */
  onProposalResolved: () => void
  /**
   * 改了哪一格就落哪一格（面板那条 `PUT /api/conflicts/{id}`）。
   *
   * ⚠️ 只许送那五格里的一格。`participants` / `timeline` 送出去会被后端当陌生键丢掉，
   * 作者以为存好了而盘上没动 —— 那种"看起来成功"的失败本仓已经钉过好几轮。
   */
  onFieldChange: (updates: UpdateConflictRequest) => Promise<void>
}

const PARTICIPANT_ROLES: Record<string, string> = {
  protagonist: '主角',
  antagonist: '对手',
  mediator: '调解者',
  victim: '受害者',
}

const TIMELINE_ACTIONS: Record<string, string> = {
  introduced: '引入',
  escalated: '升级',
  resolved: '解决',
}

export function ConflictDetail({
  conflict,
  onClose,
  onRequestDelete,
  onAdoptionFlipped,
  onProposalResolved,
  onFieldChange,
}: ConflictDetailProps) {
  // 时间线里的 `chapter` 是身份号（`chapter_no`），念给作者要换算成 order，换算不到就念身份原样。
  // 清单从 store 现取，这里不为此新发一次请求。
  const chapters = useNovelStore((s) => s.currentNovel?.chapters)

  const { draft, status, type, commit } = useFieldAutosave<Conflict>(conflict, async (updates) => {
    await onFieldChange(updates as UpdateConflictRequest)
  })
  const saving = autosaveStatusLabel(status)

  // 这里没有 handleDelete：删除这一件事只有一处实现（`ConflictPanel.handleDelete` →
  // `lib/conflictDelete`）。这一枚按钮只负责把这个意图交回面板。

  return (
    <div className="flex-1 min-w-0 bg-paper-card flex flex-col h-full">
      {/* 详情头部：返回 + 标题 + 保存状态 + 打标 + 删除（与伏笔详情同一套） */}
      <div className="flex-none px-4 h-12 border-b border-line-1 flex items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 min-w-0">
          <button
            onClick={onClose}
            className="p-1 rounded-md hover:bg-surface-2 text-ink-tertiary transition-colors shrink-0"
            title="返回列表"
          >
            <ChevronLeft className="w-4 h-4" />
          </button>
          <h2 className="text-[13px] font-semibold text-ink-primary truncate shrink-0">矛盾详情</h2>
          {saving && <span className={autosaveStatusClass(status)}>{saving}</span>}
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
            onClick={onRequestDelete}
            className="h-7 w-7 p-0 text-ink-tertiary hover:text-error shrink-0"
            title="删除矛盾"
          >
            <Trash2 className="w-4 h-4" />
          </Button>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto p-4 space-y-4">
        {/* 名称：这一格同时是 L1 候选的合并键，所以后端会查重（建与改一个判据） */}
        <div>
          <label className="block text-xs font-medium text-ink-primary mb-1.5">名称</label>
          <Input
            value={draft.name}
            onChange={(e) => type('name', e.target.value)}
            onBlur={(e) => commit('name', e.target.value)}
          />
          {/* 这一条现在 agent 读不读得到：判据与措辞在 lib/entryAdoption，这里只摆出来 */}
          <p className="text-[11px] mt-1.5">
            <AdoptionStateLine adoption={conflict.adoption} />
          </p>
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

        {/* 类型与状态：两条 `<select>`，取值表只有一个产地 */}
        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="block text-xs font-medium text-ink-primary mb-1.5">类型</label>
            <select
              value={draft.type}
              onChange={(e) => {
                const picked = choiceOf(CONFLICT_TYPE_OPTIONS, e.target.value)
                if (picked) commit('type', picked)
              }}
              className="w-full rounded-lg border border-line-1 bg-surface-1 px-3 py-2 text-[13px] text-ink-primary focus:outline-none focus:ring-2 focus:ring-brand/40"
            >
              {CONFLICT_TYPE_OPTIONS.map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </select>
            {/* 盘上躺着认不出来的取值时原样念出来，不藏（见 `conflictTypeLabel` 那段） */}
            {!choiceOf(CONFLICT_TYPE_OPTIONS, draft.type) && (
              <p className="text-[11px] mt-1.5 text-ink-tertiary">
                现在的值是「{conflictTypeLabel(draft.type)}」，不在候选表里：换一条就把它改掉
              </p>
            )}
          </div>
          <div>
            <label className="block text-xs font-medium text-ink-primary mb-1.5">状态</label>
            <select
              value={draft.status}
              onChange={(e) => {
                const picked = choiceOf(CONFLICT_STATUS_OPTIONS, e.target.value)
                if (picked) commit('status', picked)
              }}
              className="w-full rounded-lg border border-line-1 bg-surface-1 px-3 py-2 text-[13px] text-ink-primary focus:outline-none focus:ring-2 focus:ring-brand/40"
            >
              {CONFLICT_STATUS_OPTIONS.map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </select>
            {/* 只有一列色签的位置留给列表行：这里那条 `<select>` 已经把状态说完了，
                再补一枚同义的色签就是同一件事在两块屏幕上各写一遍 */}
          </div>
        </div>

        {/* 强度：那一段界由产地给（后端 `Conflict.intensity` 写着 ge=1, le=10） */}
        <div>
          <label className="block text-xs font-medium text-ink-primary mb-1.5">
            <span className="inline-flex items-center gap-1">
              <Zap className="w-3.5 h-3.5 text-warning" />
              强度：{draft.intensity}/{INTENSITY_MAX}
            </span>
          </label>
          <input
            type="range"
            min={INTENSITY_MIN}
            max={INTENSITY_MAX}
            step={1}
            value={draft.intensity}
            onChange={(e) => type('intensity', parseInt(e.target.value) || INTENSITY_MIN)}
            onPointerUp={(e) =>
              commit('intensity', parseInt((e.target as HTMLInputElement).value) || INTENSITY_MIN)
            }
            onBlur={(e) => commit('intensity', parseInt(e.target.value) || INTENSITY_MIN)}
            className="w-full h-1.5 bg-surface-3 rounded-full appearance-none cursor-pointer accent-brand-500 mt-2"
          />
        </div>

        {/* 描述 */}
        <div>
          <label className="block text-xs font-medium text-ink-primary mb-1.5">矛盾描述</label>
          <Textarea
            value={draft.description}
            onChange={(e) => type('description', e.target.value)}
            onBlur={(e) => commit('description', e.target.value)}
            rows={4}
            placeholder="这场矛盾争的是什么、谁跟谁、卡在哪里..."
          />
        </div>

        {/* 参与方（只读） */}
        {conflict.participants && conflict.participants.length > 0 && (
          <div>
            <div className="text-xs font-semibold text-ink-secondary mb-2">参与方（只能看）</div>
            <div className="space-y-2">
              {conflict.participants.map((p, index) => (
                <div
                  key={index}
                  className="flex items-center justify-between p-2 bg-surface-2 rounded text-[13px]"
                >
                  <span className="font-medium text-ink-primary">{p.entity}</span>
                  <span className="text-ink-secondary">{PARTICIPANT_ROLES[p.role] ?? p.role}</span>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* 时间线（只读） */}
        {conflict.timeline && conflict.timeline.length > 0 && (
          <div>
            <div className="text-xs font-semibold text-ink-secondary mb-2">时间线（只能看）</div>
            <div className="space-y-1">
              {conflict.timeline.map((t, index) => (
                <div key={index} className="flex items-center gap-2 text-[13px] text-ink-secondary">
                  <span className="text-ink-tertiary">{chapterRef(t.chapter, chapters)}</span>
                  <span>{t.event}</span>
                  <span className="text-xs text-ink-tertiary">
                    （{TIMELINE_ACTIONS[t.action] ?? t.action}）
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}

        {((conflict.participants?.length ?? 0) > 0 || (conflict.timeline?.length ?? 0) > 0) && (
          <p className="text-[11px] text-ink-tertiary">{CONFLICT_READ_ONLY_HINT}</p>
        )}
      </div>
    </div>
  )
}
