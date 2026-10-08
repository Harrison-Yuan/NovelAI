/**
 * 任务改动卡 —— 贴在每轮 AI 回答下方，把"这次 AI 干的活"收成一个可整体撤回的单位。
 *
 * 为什么要有它：系统所有写操作的记账单位是「章」，而作者心里的单位是「这次任务」。
 * 缺一层桥，"这三章路子不对全不要了"就只能一章一章手点，还得自己回忆上一版长什么样。
 *
 * 卡的两个问题各占一半：「查看改动」答"它改了什么"（§6.8 变更流视图，净改动 diff），
 * 「整体撤回」答"要不要退回去"（P0b 落点计划）。共用后端的同一个落点——
 * 作者看着 diff 决定退不退，两边看的必须是同一份稿子的两种说法。
 *
 * 五条不能省的规矩（每条都对应一处会静默出错的事故）：
 *
 * 1. **点开才查，不在挂载时查。** 判"这轮画不画卡"用本地的工具记录就够（零请求）；
 *    而 `by-task` / `flow` 那两眼要扫一遍有历史的章的版本库 —— 打开一条有几十轮历史的会话
 *    就发几十次全书扫描，不值当。何况要摊给作者看的清单，本来就该出现在展开之后。
 * 2. **会话 id 必须传准。** 轮号只在会话内有意义，传错等于退掉别人会话的同一轮。
 * 3. **退之前先把会动的章从编辑器落盘。** 编辑器 3 秒防抖，作者手上那句正在敲的话
 *    还留在缓冲区；不 flush 就会出现"磁盘退了、屏幕上还是另一份"，他一按保存又盖回去。
 * 4. **交叠的章分两步问。** 第一次点只退没有交叠的（`confirm_overlap=false`），后端把
 *    有交叠的退在 `unconfirmed` 里；界面第二步才问"要不要连你的手改一起移出正文"。
 *    一步到位直接传 true，等于用"撤回"造出一次静默覆盖作者手改。
 * 5. **作废了对话就要重读投影。** 撤回动的是三层，而"这一轮已作废"是后端从事件流
 *    折出来的 —— 不 `hydrate` 一次，这张卡会原地留着「整体撤回」，作者以为没撤成。
 *
 * `note` 非空 = 没退干净，提示必须是降级过的说法（判据在 `lib/taskChanges.ts`，可单测）。
 */
import { useState } from 'react'
import { ChevronDown, ChevronRight, History, Loader2, Undo2 } from 'lucide-react'
import {
  projectApi,
  type ChapterChange,
  type TaskChangeReport,
  type TaskRollbackResult,
  type VersionDiffResult,
} from '@/api/project.api'
import { useNovelStore } from '@/stores/novel.store'
import { useProposalStore } from '@/stores/proposal.store'
import { confirmDialog, messageDialog } from '@/components/ui/feedback'
import { DiffViewer } from '@/components/editor/DiffViewer'
import { useToast } from '@/hooks/use-toast'
import {
  flowMixedNote,
  flowRowExpandable,
  flowRowLine,
  flowSummary,
  outcomeIncomplete,
  outcomeText,
  planNeedsConfirmation,
  planText,
  turnMayTouchDrafts,
  voidText,
} from '@/lib/taskChanges'
import type { TurnView } from '@/types/transcript.types'

interface TaskChangeCardProps {
  /** 这一轮属于哪条会话。轮号只在会话内有意义，少这个坐标就会退掉别人会话的同号轮次 */
  sessionId: string
  turn: TurnView
  /** 这一轮是否真的结束了：没结束的那轮没有"任务完成时的状态"可退 */
  settled: boolean
  /** 重读那份投影。撤回改了对话层（作废），而它是后端折出来的，不重读就看不见 */
  hydrate: (sessionId: string) => Promise<boolean>
}

type TouchedChapters = TaskChangeReport['chapters']

export function TaskChangeCard({ sessionId, turn, settled, hydrate }: TaskChangeCardProps) {
  const { toast } = useToast()
  const [busy, setBusy] = useState(false)
  // 「查看改动」展开区：懒加载（规矩 1 同源），null = 还没查过
  const [flowChapters, setFlowChapters] = useState<ChapterChange[] | null>(null)
  const [flowBusy, setFlowBusy] = useState(false)
  const [flowOpen, setFlowOpen] = useState(false)
  const [openChapter, setOpenChapter] = useState<number | null>(null)

  // 只在**这一轮确实用过写稿工具**时出现。宁可少画一张卡，也不能画一张
  // "看起来什么都能撤回"的卡：大纲、设定、记账文件不在这条路的射程里。
  if (!sessionId || !settled || !turnMayTouchDrafts(turn)) return null

  // 已经作废过的那一轮：卡还在（它记的是"这轮动过稿子"这件事实），但不再给按钮。
  // 再点一次并不会退坏东西（落点算出来还是同一版，`already_at_landing` 会整章跳过），
  // 可它会在事实源里多攒一条作废事件，更糟的是让作者以为"刚才那次没撤干净"——
  // 而撤回最怕的就是让作者不确定它到底成没成。
  if (turn.voided) {
    return (
      <div className="flex items-center gap-1.5 rounded-md border border-line-1 bg-surface-1 px-2.5 py-1.5 text-[11px] text-ink-tertiary">
        <History className="h-3 w-3 shrink-0" />
        这一轮的改动已撤回 · 稿子与对话都退回它动手之前
      </div>
    )
  }

  /** @param confirmOverlap 作者看过 diff 并同意连带退掉期间无法归属的改动 */
  const runRollback = async (chapters: TouchedChapters, confirmOverlap: boolean) => {
    const novel = useNovelStore.getState()
    // 不脏时 saveChapterNow 直接返回 false，不会发无谓请求（与提案链路同一条判据）
    await Promise.all(chapters.map((c) => novel.saveChapterNow(c.chapter_id).catch(() => false)))

    const result = await projectApi.rollbackTask(sessionId, [turn.turn], confirmOverlap)

    if (result.unconfirmed.length && !confirmOverlap) {
      // 后端对这些章一个字没动。现在才把"要不要连你的手改一起退"摆到台面上
      const go = await confirmDialog({
        title: '有几章期间你自己改过',
        message:
          `${result.unconfirmed.join('、')} 在 AI 之后还有无法归属到任务的改动。\n` +
          '一起退掉会把它们从正文移进版本历史（读得回来，但要自己去版本列表里捞）。\n' +
          '想逐字看清楚就先取消，去那一章的版本历史比对。',
        danger: true,
        confirmText: '一起退掉',
        cancelText: '保留这些章',
      })
      if (go) {
        await runRollback(chapters, true)
        return
      }
    }

    await syncAfterRollback(
      result,
      chapters.map((c) => c.chapter_id),
      sessionId,
      hydrate
    )
    const incomplete = outcomeIncomplete(result)
    toast({
      title: incomplete ? '这次任务没退干净' : '已撤回这次任务',
      description: outcomeText(result),
      variant: incomplete ? 'destructive' : 'default',
    })
    // 对话层单独一句：混进上面那句计数里就会说错话 —— 作者要么以为 AI 还记得
    // 这段讨论，要么以为聊天记录被删了。两种都是这次改动要消灭的那个"状态错位"。
    const voided = voidText(result)
    if (voided) toast({ title: '关于这段对话', description: voided })
  }

  const handleClick = async () => {
    if (busy) return
    setBusy(true)
    try {
      const report = await projectApi.getChangesByTask(sessionId, [turn.turn])
      const chapters = report.chapters.filter((c) => c.action !== 'none')
      if (chapters.length === 0) {
        // "没有可撤回的落盘改动"和"撤回失败"是两件不同的事实，得分开说：
        // 这一轮可能只读了稿子、只提了还没落盘的待审项，或只动了非章节文件
        await messageDialog({
          title: '这一轮没有可整体撤回的稿件改动',
          message:
            'AI 这一轮没把任何正文写进磁盘。改动还悬着的话，去那一章正文里的待审项逐处处理；' +
            '大纲、设定、记账文件不在这条撤回路径的射程内。',
        })
        return
      }

      const go = await confirmDialog({
        title: `整体撤回第 ${turn.turn} 轮的改动`,
        message: planText(report),
        danger: true,
        confirmText: planNeedsConfirmation(report) ? '继续（有章要你确认）' : '确认撤回',
      })
      if (!go) return

      await runRollback(chapters, false)
    } catch (error) {
      // 错误提示由 api 拦截器统一弹过，这里只留日志：重复弹一次会让作者以为是两件事
      console.error('整体撤回失败:', error)
    } finally {
      setBusy(false)
    }
  }

  const toggleFlow = async () => {
    const next = !flowOpen
    setFlowOpen(next)
    if (!next || flowChapters !== null || flowBusy) return
    setFlowBusy(true)
    try {
      const report = await projectApi.getChangeFlow(sessionId, [turn.turn])
      setFlowChapters(report.chapters)
    } catch {
      // 拉取失败的 toast 由 api 拦截器统一弹过；这里留空清单，展开区自己会说"没查到"
      setFlowChapters([])
    } finally {
      setFlowBusy(false)
    }
  }

  return (
    <div className="rounded-md border border-line-1 bg-surface-1">
      <div className="flex items-center justify-between gap-2 px-2.5 py-1.5">
        <span className="flex items-center gap-1.5 text-[11px] text-ink-tertiary">
          <History className="h-3 w-3 shrink-0" />
          这一轮动过稿子
        </span>
        <span className="flex items-center gap-1">
          <button
            onClick={toggleFlow}
            title="这次任务逐章改了什么（净改动对比）"
            className="flex items-center gap-0.5 rounded px-2 py-1 text-[11px] font-medium text-ink-secondary transition-colors hover:bg-surface-2"
          >
            {flowBusy ? (
              <Loader2 className="h-3 w-3 animate-spin" />
            ) : flowOpen ? (
              <ChevronDown className="h-3 w-3" />
            ) : (
              <ChevronRight className="h-3 w-3" />
            )}
            查看改动
          </button>
          <button
            onClick={handleClick}
            disabled={busy}
            title="把这一轮 AI 动过的章整体退回它动手之前（本轮新建的章会被删除）"
            className="shrink-0 flex items-center gap-1 rounded px-2 py-1 text-[11px] font-medium text-ink-secondary transition-colors hover:bg-surface-2 disabled:opacity-50"
          >
            {busy ? <Loader2 className="h-3 w-3 animate-spin" /> : <Undo2 className="h-3 w-3" />}
            整体撤回
          </button>
        </span>
      </div>

      {flowOpen && (
        <div className="border-t border-line-1 px-2.5 py-2 space-y-1">
          {flowChapters === null || flowBusy ? (
            <p className="text-[11px] text-ink-tertiary">正在算这一轮的净改动…</p>
          ) : flowChapters.length === 0 ? (
            <p className="text-[11px] text-ink-tertiary">{flowSummary([])}</p>
          ) : (
            <>
              <p className="text-[11px] text-ink-secondary">{flowSummary(flowChapters)}</p>
              {flowChapters.map((c) => {
                const expandable = flowRowExpandable(c)
                const opened = openChapter === c.chapter_no && expandable
                const note = flowMixedNote(c)
                return (
                  <div key={c.chapter_id} className="rounded border border-line-1">
                    <button
                      onClick={() => setOpenChapter(opened ? null : c.chapter_no)}
                      disabled={!expandable}
                      title={expandable ? '展开看逐行对比' : '没有可展开的对比内容'}
                      className={`w-full flex items-center justify-between gap-2 px-2 py-1 text-[11px] text-left ${
                        expandable
                          ? 'text-ink-secondary hover:bg-surface-2 rounded'
                          : 'text-ink-tertiary cursor-default'
                      }`}
                    >
                      <span className="truncate">
                        第{c.order}章《{c.title}》
                      </span>
                      <span className="shrink-0 font-mono">{flowRowLine(c)}</span>
                    </button>
                    {opened && (
                      <div className="px-2 pb-2 space-y-1">
                        {note && (
                          <p className="text-[11px] text-amber-600 dark:text-amber-400">{note}</p>
                        )}
                        {c.kind === 'new_chapter' ? (
                          <pre className="max-h-64 overflow-auto whitespace-pre-wrap rounded bg-surface-1 p-2 text-[11px] font-mono text-ink-secondary">
                            {c.content}
                          </pre>
                        ) : (
                          <DiffViewer
                            diffText={c.diff}
                            reason={(c.reason || null) as VersionDiffResult['reason']}
                            stats={c.stats}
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

/**
 * 撤回跨章，而两个 store 都只缓存"当前这一章"，所以必须逐章重拉 + 刷新列表。
 * 这一步只是让界面追上已经落盘的事实；它失败不该把一次成功的撤回报成失败。
 *
 * `hydrate` 那一句是同一件事的另一半：作废位是后端从事件流折出来的，不重读投影，
 * 这一轮在屏幕上就还是"没被撤过"的样子 —— 卡上继续挂着「整体撤回」，
 * 作者要么再点一次，要么以为刚才那次没成。
 */
async function syncAfterRollback(
  result: TaskRollbackResult,
  chapterIds: string[],
  sessionId: string,
  hydrate: (sessionId: string) => Promise<boolean>
) {
  const novel = useNovelStore.getState()
  const gone = new Set(result.deleted)
  try {
    for (const id of chapterIds) {
      if (!gone.has(id)) await novel.refreshChapter(id)
    }
    await novel.refreshChapterList()
    await useProposalStore.getState().refresh()
    await hydrate(sessionId)
  } catch (error) {
    console.error('撤回后界面同步失败（盘上已经退好了）:', error)
  }
}
