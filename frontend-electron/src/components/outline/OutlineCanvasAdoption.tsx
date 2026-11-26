/**
 * 画布节点卡上那三个**本项目自己的**位置（画布组件的插槽实现）
 *
 * 上一版这些零件直接长在 `canvas/CanvasNode.tsx` 里，于是那块画布认识"采纳态"这件事 ——
 * 想开源就得先把它从项目里摘出来。现在组件只留三个空位（`renderNodeBadge` /
 * `renderNodeActions` / `renderNodeStatus`），里面画什么由这里决定。
 *
 * ⚠️ 三件规矩跟着零件一起搬到这里，一条都没少：
 * · 判断与措辞一律走 `lib/entryAdoption`（那只产地），这里只接线；
 * · 翻完那一格**按回执回写**本地那一行（`commit`），不重拉整张列表、也不自己判成败 ——
 *   写入是 `AdoptionFlipButton` 里那扇门（`bibleAdoptionApi.set`）的事，画布只负责重画；
 * · `commit` **不发内容补丁**：那一格的家不在条目级编辑通路上（后端 `outline_edit` 收到就报错）。
 *   这条线原来由画布数据层守着，现在它压根不知道有这一格 ⇒ 更不可能顺手带上。
 *
 * ⚠️ 待采纳的改法那一族（v1.28）**不跟上面这条回写**：采纳换掉的是内容那几格，
 * 只在本地把 `proposed_edit` 清掉就等于让屏幕上继续挂着作者早先那一版 —— 所以这里的
 * `onProposalResolved` 一路指回画布那扇窗口自己那条重读路（`outlineApi.getOutline`）。
 */
import { useEffect, useState } from 'react'
import { BookMarked } from 'lucide-react'

import {
  AdoptionFlipButton,
  AdoptionStateLine,
  ProposalDecision,
  ProposalRowBadge,
} from '@/components/bible/AdoptionMark'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from '@/components/ui/dialog'
import { Button } from '@/components/ui/button'
import {
  adoptionBadge,
  isPendingAdoption,
  type EntryAdoption,
  type ProposalSlot,
} from '@/lib/entryAdoption'

import type { CanvasNodeData } from './canvas/types.ts'
import type { CanvasNodeSlotContext } from './canvas/props.ts'

/**
 * `payload` 是组件的黑盒：本项目知道自己往里塞了什么（`outlineCanvasBridge.ts` 那一头放的）。
 *
 * ⚠️ 这里**不许把 `null` 折成 `undefined`**：`null` 是"没记过"（agent 读得到），
 * `undefined` 是"这一格没交"（读不到，按钮要 disable）。折起来就把一件真实的事说反了。
 */
function adoptionOf(node: CanvasNodeData): EntryAdoption {
  return node.payload?.adoption as EntryAdoption
}

/** 同一条纪律管着改法那一格：`null`=没人提过改法，`undefined`=这条读路没交出这一格。 */
function proposalOf(node: CanvasNodeData): ProposalSlot {
  return node.payload?.proposed_edit as ProposalSlot
}

/** 一章的选项：显示名来自后端（`第3章「清场夜」`），前端不自己拼。 */
export interface ChapterOption {
  id: string
  label: string
}

/** 章绑定的一等来源（与 `groupIds` / `threadIds` 同族）：那一串 id 要参与撤销重建的算式，
 *  所以它不住在 `payload` 里 —— 插槽这一头读它反而无所谓，读哪个都是同一份。 */
function chapterRefsOf(node: CanvasNodeData): string[] {
  return node.chapters ?? []
}

function chapterTextsOf(node: CanvasNodeData): string[] {
  return (node.payload?.chapter_texts as string[] | undefined) ?? []
}

/** 只有事件卡片带章绑定；分组/线在 payload 里是同一个键，但 `kind` 说得清。 */
function isEventNode(node: CanvasNodeData): boolean {
  return node.payload?.kind === 'event'
}

/**
 * 头部那两枚徽标：「待批」只给待批画，「待采纳改法」只给真挂着改法的那条画。
 *
 * 改法这一枚**只有徽标、没有按钮**（行的位置放不下"改哪一格、改成什么"），
 * 定夺那块住在底部那一行（`CanvasNodeStatus` —— 卡底与抽屉底部共用这一只插槽）。
 */
export function CanvasNodeBadge({ node }: { node: CanvasNodeData }) {
  const badge = adoptionBadge(adoptionOf(node))
  const chapterTexts = chapterTextsOf(node)
  return (
    <>
      {badge && (
        <span className="shrink-0 rounded-md bg-warning/10 px-1.5 py-0.5 text-[10px] font-medium text-warning">
          {badge}
        </span>
      )}
      {isEventNode(node) && chapterTexts.length > 0 && (
        <span
          className="max-w-[12rem] shrink-0 truncate rounded-md bg-brand-500/10 px-1.5 py-0.5 text-[10px] font-medium text-brand-600"
          title={chapterTexts.join('、')}
        >
          {chapterTexts.join('、')}
        </span>
      )}
      <ProposalRowBadge grid="outline" proposal={proposalOf(node)} />
    </>
  )
}

/**
 * 「这一场写进哪几章」。
 *
 * 绑定存的是规范章身份；显示名由后端随读数交（顺序号与身份号在删过章的书里不相等，
 * 前端拼「第N章」会拼出一个这本里不存在的号）。写回走条目级 `update` 那一条通路，
 * 与其余内容格同门 —— 不另开一条章专用的写盘口。
 */
function ChapterBindButton(props: {
  node: CanvasNodeData
  chapters: ChapterOption[]
  onSetChapters: (entryId: string, chapters: string[]) => void
}) {
  const { node, chapters, onSetChapters } = props
  const bound = chapterRefsOf(node)
  const texts = chapterTextsOf(node)
  const [open, setOpen] = useState(false)
  const [picked, setPicked] = useState<string[]>(bound)

  // 每次打开都以盘上那一份为准；关着的时候不跟着画布重画改，免得把作者正在勾的勾掉。
  useEffect(() => {
    if (open) setPicked(bound)
  }, [open])

  const toggle = (id: string) => {
    setPicked((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]))
  }

  // 已经不在书里的章：它们**必须也能被勾掉**。`chapters` 只列现存的章，如果照着它渲染，
  // 那个 stale 号从 `picked` 的初值起就没有任何控件对着它 —— 点保存原样写回，这条绑定
  // 就永远清不掉（而它每轮都进 agent 的注入段）。显示名后端已经算好并标了「已不在书里」。
  const liveIds = new Set(chapters.map((chapter) => chapter.id))
  const stale = bound.filter((id) => !liveIds.has(id))
  const textOf = (id: string) => texts[bound.indexOf(id)] ?? `${id}（已不在书里）`

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <button
          type="button"
          className="oc-btn oc-btn-icon"
          onPointerDown={(event) => event.stopPropagation()}
          title={
            bound.length
              ? `这一场写进了 ${chapterTextsOf(node).join('、')}，点开改`
              : '标上这一场写进哪几章（作者与 agent 都靠它定位）'
          }
        >
          <BookMarked className="oc-ic" />
        </button>
      </DialogTrigger>
      <DialogContent className="max-w-md">
        <DialogHeader>
          <DialogTitle>这一场写进哪几章</DialogTitle>
          <DialogDescription>
            一个事件可以对应多章，一章也可以覆盖多场。章号由章节顺序现算，不在这里手填；
            还没写的章不要选。
          </DialogDescription>
        </DialogHeader>
        {chapters.length === 0 && stale.length === 0 ? (
          <p className="text-xs text-ink-tertiary">
            这本书还没有章节。先建一章，再回来把这一场标上它。
          </p>
        ) : (
          <div className="max-h-72 space-y-1 overflow-y-auto">
            {chapters.map((chapter) => (
              <label
                key={chapter.id}
                className="flex cursor-pointer items-center gap-2 rounded px-2 py-1 text-[13px] hover:bg-paper-raised"
              >
                <input
                  type="checkbox"
                  checked={picked.includes(chapter.id)}
                  onChange={() => toggle(chapter.id)}
                />
                <span className="truncate">{chapter.label}</span>
              </label>
            ))}
            {stale.map((id) => (
              <label
                key={id}
                className="flex cursor-pointer items-center gap-2 rounded px-2 py-1 text-[13px] hover:bg-paper-raised"
              >
                <input type="checkbox" checked={picked.includes(id)} onChange={() => toggle(id)} />
                <span className="truncate text-warning">{textOf(id)}</span>
              </label>
            ))}
          </div>
        )}
        {stale.length > 0 && (
          <p className="text-[11px] text-warning">
            上面标着「已不在书里」的那几章已经被删掉了。把它们勾掉再点保存，这一场就不再标它们。
          </p>
        )}
        <DialogFooter>
          <Button variant="ghost" onClick={() => setOpen(false)}>
            取消
          </Button>
          <Button
            onClick={() => {
              onSetChapters(node.id, picked)
              setOpen(false)
            }}
          >
            保存
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

/**
 * 右上角那枚「采纳 / 退回待批」（第 29 格那枚按钮）。
 *
 * ⚠️ 写入**不在这里也不在画布里**：`AdoptionFlipButton` 自己走 `bibleAdoptionApi.set`
 * 那一扇门（失败时 `client.ts` 已经按状态码把后端原文 toast 出来了），
 * 它成功后回调到这一句 `applyAdoption` ⇒ 这里只把结果重画进那一行。
 * 于是画布组件从头到尾不知道有"采纳态"这一格，也不可能把它混进条目级编辑那条通路。
 */
export function CanvasNodeActions({
  node,
  ctx,
  chapters,
  onSetChapters,
}: {
  node: CanvasNodeData
  ctx: CanvasNodeSlotContext
  /** 可选的章列表（只读预览不传 ⇒ 那一枚按钮不出现）。 */
  chapters?: ChapterOption[]
  onSetChapters?: (entryId: string, chapters: string[]) => void
}) {
  const adoption = adoptionOf(node)
  // 只读那一档：连"能不能批"这扇门都不给（`AdoptionFlipButton` 自己不认识只读，
  // 给它套一个 disabled 会留下"按不动但看起来能按"那种骗人的形状）
  if (ctx.readOnly) return null
  const applyAdoption = (next: EntryAdoption) => ctx.commit({ adoption: next })
  return (
    <>
      <AdoptionFlipButton
        grid="outline"
        entryId={node.id}
        adoption={adoption}
        onFlipped={(next) => applyAdoption(next)}
      />
      {isEventNode(node) && chapters && onSetChapters && (
        <ChapterBindButton node={node} chapters={chapters} onSetChapters={onSetChapters} />
      )}
    </>
  )
}

/**
 * 底部那一行：状态那句 +（这一条挂着改法时）那块定夺。
 *
 * 三态三句话照旧（读不到那一格时也要说出来，不许装作"没记过"）。定夺那块摆在这里而不是
 * 头部那一行，是因为头部只放得下一枚按钮。⚠️ 组件给项目的只有这三个位置，卡底与抽屉底共用
 * 这一只插槽 —— 抽屉是那块真正读得全的地方（卡有 `NODE_MAX_H` 封顶，装不下会被裁掉）。
 *
 * ⚠️ `onProposalResolved` 是**必需**的：处置成功之后要让屏幕跟着磁盘走
 * （`ProposalDecision` 只清自己那一格，被采纳换掉的内容那几格得靠重读 `GET /api/outline` 换回来）。
 */
export function CanvasNodeStatus({
  node,
  onProposalResolved,
}: {
  node: CanvasNodeData
  onProposalResolved: () => void
}) {
  return (
    <>
      <AdoptionStateLine adoption={adoptionOf(node)} />
      <ProposalDecision
        grid="outline"
        entryId={node.id}
        proposal={proposalOf(node)}
        onResolved={onProposalResolved}
      />
    </>
  )
}

/**
 * 待批的那几条（读数）。
 *
 * 判 pending 只有一个家：`isPendingAdoption`（这里不许再 `=== 'pending'` 一遍，
 * 那条封条在 `lib/entryAdoption.test.ts` 里钉着）。它只被下面那枚组件用，不外泄
 * —— 一个文件同时导出组件与工具会让 React Fast Refresh 整只文件重载。
 */
function pendingCount(rows: {
  events: CanvasNodeData[]
  groups: CanvasNodeData[]
  threads: CanvasNodeData[]
}): number {
  return [...rows.events, ...rows.groups, ...rows.threads].filter((node) =>
    isPendingAdoption(adoptionOf(node))
  ).length
}

/** 工具条右侧那句「N 条待批」。 */
export function CanvasPendingCount({
  rows,
}: {
  rows: { events: CanvasNodeData[]; groups: CanvasNodeData[]; threads: CanvasNodeData[] }
}) {
  const pending = pendingCount(rows)
  if (!pending) return null
  return (
    <span
      className="text-warning"
      title="这些是 agent 建的建议，agent 自己读不到；点节点上那枚「采纳」才进上下文"
    >
      {pending} 条待批
    </span>
  )
}
