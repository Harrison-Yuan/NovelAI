/**
 * 「新建矛盾」那张表单（v1.33）
 *
 * 为什么是一张表单、而不是像伏笔那样点一下「新建」就先建一条「新伏笔」再进去改：
 * 矛盾这一格的名字**是 L1 候选的合并键**，后端因此要查重（建与改引同一个判据）。
 * 先建一条占位名再改，第二次点「新建」就会当场撞在自己的占位名上 ——
 * 「新矛盾」只能存在一条，第二下什么都不知道地失败。所以这里让作者先把名字填出来，
 * 一次就建成他要的那一条。
 *
 * 表单摆的就是后端 `ConflictCreateRequest` 那**四格**（`CONFLICT_CREATE_FIELDS`）。
 * 不摆「状态」：那条由后端定 `planning`（刚建出来的矛盾还没开始发生是事实），
 * 界面上摆一条填了不会被吃的格子，等于让作者猜哪句话是真的。
 */

import { useState } from 'react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Textarea } from '@/components/ui/textarea'
import { ChevronLeft, Zap } from 'lucide-react'
import {
  CONFLICT_TYPE_OPTIONS,
  INTENSITY_MAX,
  INTENSITY_MIN,
  canSubmitConflictDraft,
  choiceOf,
  emptyConflictDraft,
} from '@/lib/conflictFields'
import type { CreateConflictRequest } from '@/types/conflict.types'

interface ConflictCreateFormProps {
  /** 取消：什么都不发（一条空条目不该因为作者开了这扇门就落在盘上） */
  onClose: () => void
  /**
   * 交回面板去发那条 `POST /api/conflicts`。
   * 建成 ⇒ 面板负责切到详情并刷新候选区；没建成（同名、后端那句拒绝）⇒ 返回 false，
   * 表单**留在原地**让作者改名字 —— 后端原话由响应拦截器 toast 出来，这里不再叠一句。
   */
  onCreate: (draft: CreateConflictRequest) => Promise<boolean>
}

export function ConflictCreateForm({ onClose, onCreate }: ConflictCreateFormProps) {
  const [draft, setDraft] = useState<CreateConflictRequest>(emptyConflictDraft())
  const [busy, setBusy] = useState(false)

  const submit = async () => {
    if (!canSubmitConflictDraft(draft) || busy) return
    setBusy(true)
    try {
      // 送出去之前先剪首尾（与后端 `_author_name` 同一取向）：省一次往返，
      // 也免得作者看见盘上那条名字跟自己打的不完全一样。
      // ⚠️ 没建成**不清空草稿**：同名被拒时作者要改的就是那个名字，
      // 一把抹掉等于让他把整条重新填一遍，而他并不知道是哪一格出的错。
      await onCreate({ ...draft, name: draft.name.trim() })
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="flex-1 min-w-0 bg-paper-card flex flex-col h-full">
      <div className="flex-none px-4 h-12 border-b border-line-1 flex items-center gap-1.5">
        <button
          onClick={onClose}
          className="p-1 rounded-md hover:bg-surface-2 text-ink-tertiary transition-colors shrink-0"
          title="返回列表"
        >
          <ChevronLeft className="w-4 h-4" />
        </button>
        <h2 className="text-[13px] font-semibold text-ink-primary truncate">新建矛盾</h2>
      </div>

      <div className="flex-1 overflow-y-auto p-4 space-y-4">
        <div>
          <label className="block text-xs font-medium text-ink-primary mb-1.5">名称 *</label>
          <Input
            value={draft.name}
            onChange={(e) => setDraft({ ...draft, name: e.target.value })}
            placeholder="这场矛盾叫什么（与已有条目同名会被拒）"
          />
          <p className="text-[11px] mt-1.5 text-ink-tertiary">
            名字同时是 L1 候选的归并键，重名会被拒下：换一个，或者去改已有那一条
          </p>
        </div>

        <div>
          <label className="block text-xs font-medium text-ink-primary mb-1.5">类型</label>
          <select
            value={draft.type}
            onChange={(e) => {
              const picked = choiceOf(CONFLICT_TYPE_OPTIONS, e.target.value)
              if (picked) setDraft({ ...draft, type: picked })
            }}
            className="w-full rounded-lg border border-line-1 bg-surface-1 px-3 py-2 text-[13px] text-ink-primary focus:outline-none focus:ring-2 focus:ring-brand/40"
          >
            {CONFLICT_TYPE_OPTIONS.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
        </div>

        <div>
          <label className="block text-xs font-medium text-ink-primary mb-1.5">
            <span className="inline-flex items-center gap-1">
              <Zap className="w-3.5 h-3.5 text-warning" />
              强度：{draft.intensity ?? INTENSITY_MIN}/{INTENSITY_MAX}
            </span>
          </label>
          <input
            type="range"
            min={INTENSITY_MIN}
            max={INTENSITY_MAX}
            step={1}
            value={draft.intensity ?? INTENSITY_MIN}
            onChange={(e) =>
              setDraft({ ...draft, intensity: parseInt(e.target.value) || INTENSITY_MIN })
            }
            className="w-full h-1.5 bg-surface-3 rounded-full appearance-none cursor-pointer accent-brand-500 mt-2"
          />
        </div>

        <div>
          <label className="block text-xs font-medium text-ink-primary mb-1.5">矛盾描述</label>
          <Textarea
            value={draft.description}
            onChange={(e) => setDraft({ ...draft, description: e.target.value })}
            rows={4}
            placeholder="这场矛盾争的是什么、谁跟谁、卡在哪里..."
          />
        </div>

        <div className="flex items-center gap-2 pt-1">
          <Button
            size="sm"
            onClick={submit}
            disabled={!canSubmitConflictDraft(draft) || busy}
            className="h-8 text-xs px-3"
          >
            {busy ? '创建中...' : '创建'}
          </Button>
          <Button size="sm" variant="outline" onClick={onClose} className="h-8 text-xs px-3">
            取消
          </Button>
          {/* 表单摆几格由产地说了算（`CONFLICT_CREATE_FIELDS`），这里只把这句话说到 */}
          <span className="text-[11px] text-ink-tertiary">
            状态先记「计划中」，建好之后在详情里改
          </span>
        </div>
      </div>
    </div>
  )
}
