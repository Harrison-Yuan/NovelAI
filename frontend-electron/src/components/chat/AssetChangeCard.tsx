/**
 * 作者资产改动卡 —— 贴在每轮 AI 回答下方，回答「这一轮 AI 把我的大纲/设定改成什么样了」。
 *
 * 为什么单独一张卡而不是把章侧那张扩一档：章侧那张的射程是"能整体撤回的稿件改动"，
 * 而作者资产的覆盖今天**不在任何撤回路径里**（刀 3 才定形）。往那张卡上塞非章文件，
 * 就是让一个按钮承诺它管不到的东西 —— 那张卡自己的注释写的正是"宁可少画一张卡，
 * 也不能画一张看起来什么都能撤回的卡"。
 *
 * 三条规矩（与 `lib/assetChanges.ts` 同一条）：
 * 1. **画不画看本地，内容点开才查。** 出现判据读的是投影现数好的 `counts.asset_writes`
 *    （零请求）；哪几份资产、逐行差异，都等到展开那一刻才发请求。
 * 2. **界面不判射程。** 卡上只说后端给的 `label`，不拼路径、不认文件名。
 * 3. **没有撤回按钮。** 语义没定形的按钮比缺一个按钮更坏。
 *
 * 数据形状权威在后端 `app/services/world_bible/changes.py`；字段改一处两边一起动
 * （`tests/test_asset_changes.py` 有一条跨语言封条实抓字段名）。
 */
import { useState } from 'react'
import { ChevronDown, ChevronRight, FileClock, Loader2 } from 'lucide-react'
import {
  projectApi,
  type AssetChange,
  type AssetDiffResult,
} from '@/api/project.api'
import { DiffViewer } from '@/components/editor/DiffViewer'
import {
  assetReasonLine,
  assetRowExpandable,
  assetRowLine,
  assetSummaryLine,
  turnMayTouchAssets,
} from '@/lib/assetChanges'
import type { TurnView } from '@/types/transcript.types'

interface AssetChangeCardProps {
  /** 这一轮属于哪条会话：轮号只在会话内有意义，少这个坐标就看不清是谁的改动 */
  sessionId: string
  turn: TurnView
  /** 这一轮是否真的结束了：还在跑的那轮事件还没落完，列出来会是半张清单 */
  settled: boolean
}

export function AssetChangeCard({ sessionId, turn, settled }: AssetChangeCardProps) {
  const [open, setOpen] = useState(false)
  const [rows, setRows] = useState<AssetChange[] | null>(null)
  const [busy, setBusy] = useState(false)
  const [failed, setFailed] = useState(false)
  const [openModule, setOpenModule] = useState<string | null>(null)
  const [diffs, setDiffs] = useState<Record<string, AssetDiffResult>>({})

  if (!sessionId || !settled || !turnMayTouchAssets(turn)) return null

  const toggle = async () => {
    const next = !open
    setOpen(next)
    if (!next || rows !== null || busy) return
    setBusy(true)
    try {
      const report = await projectApi.getAssetChangesByTask(sessionId, [turn.turn])
      setRows(report.changes)
      setFailed(false)
    } catch {
      // 错误提示由 api 拦截器统一弹过。但清单拉不到时必须自己说一声：
      // 静默留一张空白卡，作者读到的是"这一轮什么都没改"，而那正是这一格要消灭的假话。
      setRows([])
      setFailed(true)
    } finally {
      setBusy(false)
    }
  }

  const toggleRow = async (row: AssetChange) => {
    if (!assetRowExpandable(row)) return
    if (openModule === row.module) {
      setOpenModule(null)
      return
    }
    setOpenModule(row.module)
    if (diffs[row.module]) return
    const result = await projectApi
      .getAssetChangeDiff(row.module, row.baseline ?? '')
      .catch(() => null)
    // 拉不到也要留一句话：这一格不能因为一次请求失败就变成"没有改动"
    setDiffs((prev) => ({ ...prev, [row.module]: result ?? { success: false, module: row.module } }))
  }

  return (
    <div className="rounded-md border border-line-1 bg-surface-1">
      <div className="flex items-center justify-between gap-2 px-2.5 py-1.5">
        <span className="flex items-center gap-1.5 text-[11px] text-ink-tertiary">
          <FileClock className="h-3 w-3 shrink-0" />
          这一轮改了 {turn.counts?.['asset_writes'] ?? 0} 处作者资产
        </span>
        <button
          onClick={toggle}
          title="哪几份、与动手前那一版的逐行差异"
          className="flex items-center gap-0.5 rounded px-2 py-1 text-[11px] font-medium text-ink-secondary transition-colors hover:bg-surface-2"
        >
          {busy ? (
            <Loader2 className="h-3 w-3 animate-spin" />
          ) : open ? (
            <ChevronDown className="h-3 w-3" />
          ) : (
            <ChevronRight className="h-3 w-3" />
          )}
          看改了什么
        </button>
      </div>

      {open && (
        <div className="border-t border-line-1 px-2.5 py-2 space-y-1">
          {rows === null || busy ? (
            <p className="text-[11px] text-ink-tertiary">正在数这一轮动了哪几份…</p>
          ) : failed ? (
            <p className="text-[11px] text-amber-600 dark:text-amber-400">
              清单没拉到。这不是"没有改动"——上面的计数说这一轮确实动过作者资产，
              刷新一下再看，或去那份文件自己的面板里核对内容。
            </p>
          ) : (
            <>
              <p className="text-[11px] text-ink-secondary">{assetSummaryLine(rows)}</p>
              {rows.map((row) => {
                const expandable = assetRowExpandable(row)
                const opened = openModule === row.module && expandable
                const result = diffs[row.module]
                const reasonLine = result ? assetReasonLine(result) : ''
                return (
                  <div key={row.module} className="rounded border border-line-1">
                    <button
                      onClick={() => toggleRow(row)}
                      disabled={!expandable}
                      title={
                        expandable
                          ? '展开看与动手前那一版的逐行差异'
                          : '这一份是本轮新建的，没有改前可比 · 内容在它自己的面板里'
                      }
                      className={`w-full flex items-center justify-between gap-2 px-2 py-1 text-[11px] text-left ${
                        expandable
                          ? 'text-ink-secondary hover:bg-surface-2 rounded'
                          : 'text-ink-tertiary cursor-default'
                      }`}
                    >
                      <span title={row.path} className="truncate">
                        {row.label}
                      </span>
                      <span className="shrink-0 font-mono">{assetRowLine(row)}</span>
                    </button>
                    {opened && (
                      <div className="px-2 pb-2 space-y-1">
                        {!result ? (
                          <p className="text-[11px] text-ink-tertiary">正在算这一份的净改动…</p>
                        ) : reasonLine ? (
                          <p className="text-[11px] text-ink-tertiary">{reasonLine}</p>
                        ) : (
                          <DiffViewer
                            diffText={result.diff ?? ''}
                            stats={result.stats ?? { added: 0, removed: 0 }}
                          />
                        )}
                      </div>
                    )}
                  </div>
                )
              })}
            </>
          )}
        </div>
      )}
    </div>
  )
}
