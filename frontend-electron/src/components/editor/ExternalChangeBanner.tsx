/**
 * 「磁盘已经被 AI 改过，而你手上还有没保存的字」那条横幅
 *
 * 为什么必须有它：AI 改章节正文是**当场落盘**的，而编辑器每 3 秒才防抖保存一次。
 * 作者正在敲字时 AI 动了同一章，屏幕上那份就不再是磁盘上那份了 —— 从前这件事零提示，
 * 于是有过这样一次实测事故：AI 一轮内改写同一章 12 次，作者屏幕上一直是第 0 版，
 * 他一按保存就把 AI 那一版整章盖回去。屏幕与磁盘的不一致必须被说出来，
 * 而说的方式只能是拦下来问作者，不能是替他选一边。
 *
 * 判据不在这里，在 `novel.store` 的 `noteExternalChapterSave`（脏才拦、干净就追平）；
 * 这一格只负责把那条事实讲给作者听，并给三个出口：
 * · 「看差异」：给他看错过了什么（用现成的 DiffViewer，比对走后端那一个 diff 原语）
 * · 「用 AI 的版本」：丢掉本地未保存的那几个字，重读磁盘
 * · 「用我这份覆盖」：一次带授权的保存（`overwriteWithLocal` 放行一次不带基线的写入）。
 *   没有第四个"先关掉再说"——那次 409 之后这一章的自动保存已经暂停，
 *   只把提示关掉，作者面对的就是"字存不上而没人告诉他为什么"。
 *
 * 与 `ProposalInlineBar` 并列挂在正文之上，且排在它前面：同一章既有未处置改动、
 * 又有这种外部写入时，**先说外部改动** —— 那条讲"你眼前这份已经不是磁盘那份"，
 * 它决定了下面那些高亮此刻能不能读作事实（屏幕上这份是旧的，高亮可能对不上号）。
 * 两条各自独立渲染，不叠成一套对不上号的组合。
 */

import { useCallback, useState } from 'react'
import { AlertTriangle, Loader2, X } from 'lucide-react'
import { projectApi, type VersionDiffResult } from '@/api/project.api'
import { useNovelStore } from '@/stores/novel.store'
import { useProposalStore } from '@/stores/proposal.store'
import { DiffViewer } from '@/components/editor/DiffViewer'
import { confirmDialog } from '@/components/ui/feedback'
import { toast } from '@/stores/toast.store'

interface DiffView {
  title: string
  diffText: string
  reason: VersionDiffResult['reason']
  stats: VersionDiffResult['stats']
}

export function ExternalChangeBanner() {
  const chapterId = useNovelStore((s) => s.currentChapter?.id ?? null)
  // 横幅只在这条记号存在时出现：它由 `noteExternalChapterSave` 在"脏 + 磁盘被 AI 改过"
  // 那一格里拉起，值里带的是分叉基线（AI 落盘前那一版）
  const external = useNovelStore((s) => (chapterId ? s.externalChapterSaves[chapterId] : undefined))
  const settledLocal = useNovelStore((s) => s.discardLocalAndReload)
  const overwriteWithLocal = useNovelStore((s) => s.overwriteWithLocal)

  // 处数取的是"这一章还没处置的几处"，与顶栏那个数同源（都数摊平后的 hunk 数）。
  // 两处各数一套迟早各说一套，而这两个数是并排出现在同一屏上的。
  const proposals = useProposalStore((s) => s.proposals)
  const proposalChapter = useProposalStore((s) => s.chapterId)
  const pendingHere =
    proposalChapter === chapterId ? proposals.reduce((n, p) => n + p.hunks.length, 0) : 0

  const [diff, setDiff] = useState<DiffView | null>(null)
  const [busy, setBusy] = useState(false)

  // 这里**没有**"关掉横幅"这一个动作。三个出口必须真的把那次分叉解决掉：
  // 关掉提示而状态没动，作者下一按保存又是一次 409，而他已经看不见为什么存不上。
  // 那个 ✕ 只关下面的差异面板。

  /**
   * 看差异：磁盘现在那份 vs AI 落盘前那一版（= 屏幕上这份最后落盘的样子）。
   *
   * 两边的正文都从后端取，比对也只在后端那一处做（`/chapter/diff-vs-content`）——
   * 前端不自己实现第二套 diff，两套算法迟早算出两种结果。
   *
   * ⚠️ 基线取的是**分叉那一刻**记录的版本号，不是"最新一版"：AI 每改写一次都先把它要
   * 覆盖掉的那一版落成快照，所以一轮里改 12 次之后，最新一版只是第 11 次改动之前那份，
   * 拿它比就只能看见最后一次 —— 少报 11 次，而这正是作者以为自己在核对的那件事。
   */
  const showDiff = useCallback(async () => {
    if (!chapterId || !external || external.baselineVersion === null || busy) return
    setBusy(true)
    try {
      const res = await projectApi.getChapter(chapterId)
      if (!res.success || !res.chapter) {
        toast.error('读不到磁盘上那一份，先别保存')
        return
      }
      const base = external.baselineVersion
      const d = await projectApi.diffChapterVersionAgainstContent(
        chapterId,
        base,
        res.chapter.content || ''
      )
      if (!d.success) return
      setDiff({
        title: `磁盘现在这份 vs v${base}（AI 落盘前那一版）`,
        diffText: d.diff,
        reason: d.reason,
        stats: d.stats,
      })
    } catch (error) {
      console.error('[banner] 取磁盘差异失败:', error)
      toast.error('没能算出差异：你写的字还在编辑器里，什么都没动')
    } finally {
      setBusy(false)
    }
  }, [chapterId, external, busy])

  /**
   * 用 AI 的版本：丢掉本地没保存的那几个字。
   *
   * 这是这一格里唯一会**丢作者东西**的动作，所以问一次。丢掉的范围说清是"没保存的那部分"，
   * 已经存进磁盘的字不在里面 —— 不写这一句，作者会以为整章白写了。
   */
  const useAiVersion = useCallback(async () => {
    if (!chapterId || busy) return
    const ok = await confirmDialog({
      title: '用 AI 的版本',
      message:
        '编辑器里**还没保存的那几个字**会被丢掉，屏幕上换成磁盘上现在这一份（AI 改过的那版）。\n\n' +
        '已经保存过的内容不会丢。想留着本地这份就选「保留我的」。',
      confirmText: '丢掉并追平',
    })
    if (!ok) return
    setBusy(true)
    try {
      if (!(await settledLocal(chapterId))) {
        toast.error('没能从磁盘读回这一章：你写的字还在编辑器里，横幅也还留着')
      }
    } finally {
      setBusy(false)
    }
  }, [chapterId, busy, settledLocal])

  /**
   * 用我这份覆盖：作者亲口选"屏幕上这份赢"。
   *
   * ⚠️ 这里**不能**只是把横幅撤下。横幅是那次 409 之后拉起来的，而那次拒绝之后
   * 这一章的自动保存已经被暂停（`saveBlocked`）——只关横幅不解决问题，作者会看到
   * "提示没了、字也存不上"，那比留着横幅更让人找不到北。
   * 所以这个出口是**一次带授权的保存**：`overwriteWithLocal` 放行一次不带基线的写入，
   * 写成功后脏标记清掉、横幅撤下、暂停解除；写失败（磁盘真的写不进）横幅留在原地。
   *
   * 问一次是必须的：这一步会换掉 AI 那一版。说清"AI 那一版进了版本历史、退得回来"，
   * 作者才敢按 —— 不说，他会在两个出口之间反复权衡，而那正是最该省下的成本。
   */
  const keepMine = useCallback(async () => {
    if (!chapterId || busy) return
    const ok = await confirmDialog({
      title: '用你屏幕上这一份覆盖',
      message:
        '磁盘上现在是 AI 改过的那一版。按下去会把你屏幕上这一份写进去，' +
        'AI 那一版从正文里被换掉。\n\n' +
        '它不会消失——覆盖前会先存进这一章的版本历史，随时能退回去。',
      confirmText: '覆盖',
    })
    if (!ok) return
    setBusy(true)
    try {
      if (!(await overwriteWithLocal(chapterId))) {
        toast.error('还是没写进去：你这份仍在编辑器里，这条提示也还留着')
      }
    } finally {
      setBusy(false)
    }
  }, [chapterId, busy, overwriteWithLocal])

  if (!chapterId || !external) return null

  return (
    <>
      <div className="flex items-center gap-2 border-b border-warning/30 bg-warning/10 px-6 py-1.5 text-[11px] text-ink-secondary">
        <span className="flex items-center gap-1.5">
          <AlertTriangle className="h-3.5 w-3.5 flex-shrink-0 text-warning" />
          <span>
            AI 改了本章{pendingHere > 0 ? ` ${pendingHere} 处` : '正文'}，你还有没保存的内容
          </span>
        </span>

        <span
          className="flex-shrink-0 text-ink-tertiary"
          title={
            '屏幕上这一份已经不是磁盘上那一份了：AI 的改动当场落盘，而你这几秒到几分钟敲的字还没保存。' +
            '现在就保存会把你眼前这份整章写回去、换掉 AI 那一版 —— 所以这里先问一句。'
          }
        >
          屏幕 ≠ 磁盘
        </span>

        <span className="flex-1" />

        {/* 分叉基线取不到（这一章还一版都没有，或取版本清单时失败了）就不摆这个入口：
            摆一个点开是空的按钮，比不摆更容易被读成"没有差异" */}
        <button
          onClick={() => void showDiff()}
          disabled={busy || external.baselineVersion === null}
          className="rounded border border-line-1 px-2 py-0.5 text-[11px] transition-colors hover:bg-surface-3 disabled:opacity-40"
          title={
            external.baselineVersion === null
              ? '这一章还没有可比的历史版本，算不出差异'
              : '看 AI 把磁盘改成了什么样（对照 AI 落盘前的那一版）'
          }
        >
          看差异
        </button>
        <button
          onClick={() => void useAiVersion()}
          disabled={busy}
          className="rounded border border-line-1 px-2 py-0.5 text-[11px] transition-colors hover:bg-surface-3 disabled:opacity-40"
          title="丢掉本地没保存的那几个字，屏幕上换成磁盘上现在这一份"
        >
          用 AI 的版本
        </button>
        <button
          onClick={() => void keepMine()}
          disabled={busy}
          className="rounded bg-primary px-2 py-0.5 font-medium text-primary-foreground transition-opacity hover:bg-primary/90 disabled:opacity-40"
          title="把你屏幕上这一份写进磁盘：AI 那一版会被换掉（它先落进版本历史，随时退得回来）"
        >
          用我这份覆盖
        </button>
        <button
          onClick={() => setDiff(null)}
          className="flex items-center rounded p-0.5 text-ink-tertiary transition-colors hover:bg-surface-3 hover:text-ink-primary"
          title="关掉下面那块差异"
          aria-label="关掉差异"
        >
          {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <X className="h-3.5 w-3.5" />}
        </button>
      </div>

      {/* 差异面板挂在正文区下沿、状态栏之上 —— 与版本历史栏那一块同一个位置与同一个
          DiffViewer：`bottom-full` 是那面板自己的定位方式，锚点必须落在下沿才朝上弹出，
          摆在横幅那一行只会把它顶出屏幕。 */}
      {diff && (
        <div className="pointer-events-none absolute inset-x-0 bottom-12 z-40">
          <div className="pointer-events-auto relative ml-6 h-0">
            <DiffViewer
              title={diff.title}
              diffText={diff.diffText}
              reason={diff.reason}
              stats={diff.stats}
              onClose={() => setDiff(null)}
            />
          </div>
        </div>
      )}
    </>
  )
}

export default ExternalChangeBanner
