/**
 * OutlinePanel —— 大纲的**查看**入口（读侧）。
 *
 * ⚠️ 这一格曾经死得看不出来：它读模型那份三层树的键，而那两层都不存在 ⇒ 恒为 `undefined`
 * ⇒ 恒画"点击「新建篇章」开始规划你的故事结构"。作者真书上躺着 6 卷 9136 字的大纲，
 * 而那句空态是**劝他从头规划** —— 他真点了，那 6 卷就是一次整份覆盖。
 *
 * 现在它画的是后端 `outline_view` 那份**投影**。四种"看不见"从此长得不一样：
 * 盘上没这份文件 / 有但读不出来（逐条指名是哪一条缺哪一格）/ 读出来了但系统放不进格子 /
 * 读出来了但里面一行内容都没有。
 *
 * 2026-11-03 第 2 刀跟着本体换过一次形状：三层树（卷→篇章→情节点）撤了，
 * 换成**两条平列** —— 一条事件队列与一张卷的平表。于是这一屏不再有缩进层级，
 * 归属改成每行身上那一串《落在哪几卷》的标签（0 个也合法）。
 *
 * **这一块面板仍然只读**（2026-11-03 三次改口之后剩下的那句实话）：
 * 逐条改事件落在**大纲画布**那扇独立窗口（右上角那枚「画布」开的，`src/OutlineCanvasWindow.tsx`）。
 * 紧挨着它的「模版」开的是模板库弹窗（`pages/OutlineTemplates.tsx`）：挑中一套结构后
 * **复用同一扇画布窗口**做只读预览（`?template=<id>`，`canvas:show-template` 推给它），
 * 在窗口头部点「套用此模板」才写盘。原先那页独立的「模板详情」已整条撤掉 ——
 * 同一件事在一个地方成立就够了。本面板自己不写盘。
 * 画布这一天换了两次版面：主区视图 → 弹窗（「画布使用弹窗形式，这样方便用户操作」）→
 * 独立窗口（「我预期应该是以一个新窗口来展示大纲画布。这样才有更大更灵活的空间编辑大纲画布」）。
 * 两次都**整条撤掉旧通路**，不留两条入口指同一屏；面板自己从头到尾不切主区、不写存储。
 * 旧面板那套"新建篇章 / 双击改标题"走的是六条三层子路由，它们与本体的那三层一起撤了；
 * 留着等于摆三个点下去必然失败的按钮，所以整片摘掉。
 * 判据：`tests/test_outline_view.py::test_the_panel_promises_nothing_it_cannot_do`
 * （它现在钉的是"这块面板自己不发写请求，且把能改的地方指出去"）。
 *
 * ✅ **原来那格缺口已经结掉**（台账第 29 格）：agent 建的大纲条目在这一屏画得出「待批」，
 * 而点得动 —— 按钮在画布节点卡右上角那个位置里（同一枚 `AdoptionFlipButton`，
 * 措辞与判据共用 `lib/entryAdoption` 那个产地；那一族格名已从四格扩成五格）。
 * ⚠️ 2026-11-03 组件化那一口把那颗按钮从画布里**搬到项目侧的插槽实现**
 * （`OutlineCanvasAdoption.tsx`）：画布组件从此不认识"采纳态"这一格。
 *
 * 2026-11-26 加了**折叠**（作者："方便在可视区域看到更多信息，方便整理查看大纲数据"）：
 * 块（分组 / 线 / 事件）与条（每一张卡）两级开关，**默认收起**（作者定形）——
 * 打开这一屏先看到的是一行行标题，一屏十几场，扫完再点开要读的那几条。
 * 为什么是这两级而不是一排筛选：他要的是"我都有哪些场、它们挂在哪"——
 * 那件事靠**缩短每一行的体积**才能一屏看十几条；换成过滤，滤掉的那部分恰是他在核对的东西。
 * 两级互不牵连（收块不动条），展回来还是刚才的样子；翻面只在按钮上，点正文不会 ——
 * 这一屏要能选字抄走。
 */
import { useCallback, useEffect, useState, type ReactNode } from 'react'
import {
  AlertTriangle,
  BookOpen,
  ChevronDown,
  ChevronRight,
  LayoutTemplate,
  RefreshCw,
  Waypoints,
} from 'lucide-react'

import { Button } from '@/components/ui/button'
import { PanelShell } from '@/components/panel/PanelShell'
import { OutlineTemplatesDialog } from '@/pages/OutlineTemplates'
import { outlineApi } from '@/api/world-bible.api'
import { adoptionBadge, isPendingAdoption } from '@/lib/entryAdoption'
import type { OutlineCell, OutlineRowView, OutlineView } from '@/types/outline.types'

interface OutlinePanelProps {
  projectPath: string
  /** 打开**大纲画布**那扇弹窗（由 `App` 持有那格开关；这里只负责指路，不持版面状态）。 */
  onOpenCanvas: () => void
}

/** 没起名字的那一条：一句占位，**不拿 id 顶替**（`ev_003` / `g_001` 只有代码用）。 */
const UNNAMED = '未命名'

/** 空的投影：只在"还没读到"之前占位，让下面每一处都不用写 `?.`。 */
const EMPTY: OutlineView = {
  exists: false,
  parsable: false,
  parse_error: '',
  missing_cells: [],
  events: [],
  edges: [],
  groups: [],
  threads: [],
  unknown_keys: [],
  event_count: 0,
  group_count: 0,
  thread_count: 0,
  pending_count: 0,
  proposal_count: 0,
  cell_labels: { events: [], groups: [], threads: [] },
  chapter_labels: {},
}

export function OutlinePanel({ projectPath, onOpenCanvas }: OutlinePanelProps) {
  const [view, setView] = useState<OutlineView>(EMPTY)
  const [loading, setLoading] = useState(true)
  const [failed, setFailed] = useState('')
  // 模板库是这一屏的弹窗（入口在头部「画布」旁边），开关跟着面板走
  const [templatesOpen, setTemplatesOpen] = useState(false)

  /**
   * 折叠（2026-11-26）：这一屏是"读 + 整理"，而一条事件有八格正文 ——
   * 八九条就把可视区填满，想看"都有哪几场"得一路滚过去。
   * 两级开关，各管自己那一格，互不牵连：
   *   · **块**（分组 / 线 / 事件）：收起来只留那行标题与条数；
   *   · **条**（一块里的每一张）：收成一行，只留标题（章标签与归属标签仍然看得见）。
   * **默认收起**是作者的定形：打开就是一行行标题，一屏十几场；要读的那一条再点开。
   * ⚠️ 所以这一格存的是"**展开**了哪些"，不是"收起了哪些" —— 存收起的话，
   * 默认值得写成"全部"（要等读完才知道有哪些键），而新读出来的条目会漏在规则外面。
   * 展开放着是作者的临时动作，换一本书就该从头来（下面那个 effect 清掉）。
   */
  const [foldedSections, setFoldedSections] = useState<Set<string>>(new Set())
  const [expandedRows, setExpandedRows] = useState<Set<string>>(new Set())
  useEffect(() => {
    // 换书（或换项目）时把"展开过哪几条"清掉：号是书内的（`e_001` 这种），
    // 两本书撞号的话，上一本展开的那条会把下一本的同号条目也撑开 —— 那是别人的上下文。
    setExpandedRows(new Set())
  }, [projectPath])

  const load = useCallback(async () => {
    if (!projectPath) {
      setLoading(false)
      return
    }
    setLoading(true)
    try {
      setView(await outlineApi.getOutline(projectPath))
      setFailed('')
    } catch (error) {
      // 失败必须**在界面上留一句**：以前这里只 console.error，头部照常显示内容，
      // 作者把"读失败"看成"这本书是空的"。这是这一口所有问题的共同形状。
      console.error('加载大纲失败:', error)
      setView(EMPTY)
      setFailed('这一次没读到大纲（后端没答上来）。这**不等于**这本书没有大纲。')
    } finally {
      setLoading(false)
    }
  }, [projectPath])

  useEffect(() => {
    load()
  }, [load])

  const nothing =
    view.event_count === 0 &&
    view.group_count === 0 &&
    view.thread_count === 0 &&
    view.edges.length === 0

  // 分组 / 线的**名字**：事件行上那一串归属写名字，不写 `g_001` 这种号
  // （号只有代码用，作者拿它做不了任何事）。
  const groupNames = new Map(view.groups.map((g) => [g.id, g.label || UNNAMED]))
  const threadNames = new Map(view.threads.map((t) => [t.id, t.label || UNNAMED]))
  // 格名 → 那句人话（悬停）：从后端那份 `cell_labels` 现算，这里不写第二份
  const cellHints = hintsOf(view.cell_labels)
  // 折叠用到的键：与 React 的 `key` 同形（`g-` / `t-` / `e-` 前缀），一处改两处都跟着变
  const groupKeys = view.groups.map((row) => `g-${row.id}`)
  const threadKeys = view.threads.map((row) => `t-${row.id}`)
  const eventKeys = view.events.map((row) => `e-${row.id}`)

  return (
    <>
      <PanelShell
        title="大纲"
        icon={<BookOpen className="w-4 h-4" />}
        actions={
          <div className="flex items-center gap-0.5">
            <Button
              size="sm"
              variant="ghost"
              onClick={onOpenCanvas}
              className="h-7 px-1.5 text-[11px] gap-1 text-brand-500 hover:text-brand-600"
              title="在画布上逐条改（场戏 + 因果边 + 分组 + 线；这里仍然只能看）"
            >
              <Waypoints className="w-3.5 h-3.5" />
              画布
            </Button>
            {/* 模板库与画布是同一类动作：离开这块只读面板去"动"大纲的结构 */}
            <Button
              size="sm"
              variant="ghost"
              onClick={() => setTemplatesOpen(true)}
              className="h-7 px-1.5 text-[11px] gap-1 text-brand-500 hover:text-brand-600"
              title="从模板库挑一套现成的大纲结构"
            >
              <LayoutTemplate className="w-3.5 h-3.5" />
              模版
            </Button>
            <Button
              size="sm"
              variant="ghost"
              onClick={load}
              className="h-7 w-7 p-0 text-ink-tertiary hover:text-ink-primary"
              title="重新读取"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              <span className="sr-only">重新读取</span>
            </Button>
          </div>
        }
      >
        {loading && <Line>加载中...</Line>}

        {failed && <Warn text={failed} />}

        {!loading && !failed && !view.exists && (
          <Line>
            这本书还没有大纲文件。要动它，按上面那枚「画布」逐条摆 ——
            或者从「模版」里挑一套现成的结构。想让 agent
            起草也可以（它建的每一条要你打标才进得了模型）。
          </Line>
        )}

        {!loading && !failed && view.exists && !view.parsable && (
          <div className="space-y-1.5">
            <Warn
              text={
                `这份大纲在盘上，但系统读不出来：${view.parse_error || '未知原因'}。` +
                '内容没被改动，也没被删 —— 是**我们**对不上它的形状。'
              }
            />
            {/* 笼统一句"读不懂"作者无从动手；逐条指名到哪一行哪一格才是能改的东西。 */}
            {view.missing_cells.map((m, i) => (
              <p key={`m${i}`} className="text-[11px] leading-relaxed pl-2 text-ink-secondary">
                <span className="text-ink-tertiary">{m.where}</span> —— {m.what}
              </p>
            ))}
          </div>
        )}

        {!loading && view.unknown_keys.length > 0 && <Unknown items={view.unknown_keys} />}

        {!loading && view.pending_count > 0 && (
          <Line>
            这屏里另有 {view.pending_count} 条**还没打标**的建议（行上画着「待批」那一枚）。
            它们不进模型的上下文 —— 不是你定的东西，系统不会替你照着写。
          </Line>
        )}

        {!loading && view.parsable && view.groups.length > 0 && (
          <Section
            title={`分组（${view.group_count} 组）`}
            folded={foldedSections.has('groups')}
            onToggleFold={() => setFoldedSections((prev) => toggleIn(prev, 'groups'))}
            allRowsExpanded={groupKeys.every((key) => expandedRows.has(key))}
            onExpandAllRows={(expand) => setExpandedRows((prev) => setAll(prev, groupKeys, expand))}
          >
            {view.groups.map((row) => (
              <Event
                key={`g-${row.id}`}
                row={row}
                heading={row.label || UNNAMED}
                groupNames={groupNames}
                threadNames={threadNames}
                cellHints={cellHints}
                folded={!expandedRows.has(`g-${row.id}`)}
                onToggleFold={() => setExpandedRows((prev) => toggleIn(prev, `g-${row.id}`))}
              />
            ))}
          </Section>
        )}

        {!loading && view.parsable && view.threads.length > 0 && (
          <Section
            title={`线（${view.thread_count} 条）`}
            folded={foldedSections.has('threads')}
            onToggleFold={() => setFoldedSections((prev) => toggleIn(prev, 'threads'))}
            allRowsExpanded={threadKeys.every((key) => expandedRows.has(key))}
            onExpandAllRows={(expand) =>
              setExpandedRows((prev) => setAll(prev, threadKeys, expand))
            }
          >
            {view.threads.map((row) => (
              <Event
                key={`t-${row.id}`}
                row={row}
                heading={row.label || UNNAMED}
                groupNames={groupNames}
                threadNames={threadNames}
                cellHints={cellHints}
                folded={!expandedRows.has(`t-${row.id}`)}
                onToggleFold={() => setExpandedRows((prev) => toggleIn(prev, `t-${row.id}`))}
              />
            ))}
          </Section>
        )}

        {!loading && view.parsable && view.events.length > 0 && (
          <Section
            title={`一场戏（${view.event_count} 场）`}
            folded={foldedSections.has('events')}
            onToggleFold={() => setFoldedSections((prev) => toggleIn(prev, 'events'))}
            allRowsExpanded={eventKeys.every((key) => expandedRows.has(key))}
            onExpandAllRows={(expand) => setExpandedRows((prev) => setAll(prev, eventKeys, expand))}
          >
            {view.events.map((row) => (
              // 标题用投影交的 `label`（作者起的卡片名；空着画"未命名"，**不拿 id 顶替**）
              <Event
                key={`e-${row.id}`}
                row={row}
                heading={row.label || UNNAMED}
                groupNames={groupNames}
                threadNames={threadNames}
                cellHints={cellHints}
                chapters={(row.chapters ?? []).map(
                  (id) => view.chapter_labels[id] ?? `${id}（已不在书里）`
                )}
                folded={!expandedRows.has(`e-${row.id}`)}
                onToggleFold={() => setExpandedRows((prev) => toggleIn(prev, `e-${row.id}`))}
              />
            ))}
          </Section>
        )}

        {!loading && view.parsable && nothing && (
          <div className="space-y-1">
            <Line>
              这份大纲读进来了，但里面一条内容都没有。按上面那枚「画布」就可以开始摆第一条。
            </Line>
            <Legend labels={view.cell_labels} />
          </div>
        )}
      </PanelShell>

      <OutlineTemplatesDialog open={templatesOpen} onOpenChange={setTemplatesOpen} />
    </>
  )
}

// ── 小块 ──

function Line({ children }: { children: ReactNode }) {
  return <p className="text-xs text-ink-tertiary leading-relaxed">{children}</p>
}

function Warn({ text }: { text: string }) {
  return (
    <p className="flex items-start gap-1.5 text-[11px] leading-relaxed text-warning bg-warning/5 rounded p-2">
      <AlertTriangle className="w-3.5 h-3.5 shrink-0 mt-px" />
      <span>{text}</span>
    </p>
  )
}

/**
 * 一块（分组 / 线 / 事件）的抬头就是它的开关：**点标题收起这一块**，条数一直念着。
 * 块里还另给一枚「全部收起 / 全部展开」—— 一条一条点太慢，而"扫一遍都有哪些场"
 * 正是作者要的那一下（收成一行行标题之后，一屏能看十几场）。
 * 两级开关互不牵连（收块不改变条的状态），所以展回来还是他刚才的样子。
 */
function Section(props: {
  title: string
  folded: boolean
  onToggleFold: () => void
  allRowsExpanded: boolean
  onExpandAllRows: (expand: boolean) => void
  children: ReactNode
}) {
  const { title, folded, onToggleFold, allRowsExpanded, onExpandAllRows, children } = props
  return (
    <section className="mt-3">
      {/* 抬头**钉在滚动区顶部**：长列表里"全部收起 / 全部展开"要一直够得着 ——
          否则收完几十条想再展开，得先滚回最开始那一行去点它。
          `bg-paper-card` 是必须的：不垫底色，滚过去的正文会从字缝里透出来。
          钉住的边界是这一块自己（sticky 的父级就是 `<section>`），所以不会串到下一块去。 */}
      <div className="sticky top-0 z-10 -mt-1 flex items-center gap-1 bg-paper-card pt-1 pb-1">
        <h4 className="text-[11px] font-medium text-ink-tertiary">
          <button
            type="button"
            onClick={onToggleFold}
            aria-expanded={!folded}
            title={folded ? '展开这一块' : '收起这一块（只留标题与条数）'}
            className="-mx-1 flex items-center gap-0.5 rounded px-1 py-0.5 hover:bg-surface-2 hover:text-ink-primary"
          >
            {folded ? <ChevronRight className="w-3 h-3" /> : <ChevronDown className="w-3 h-3" />}
            {title}
          </button>
        </h4>
        {!folded && (
          <button
            type="button"
            onClick={() => onExpandAllRows(!allRowsExpanded)}
            title={
              allRowsExpanded ? '把这一块的每一条都收成一行，只留标题' : '把这一块的每一条都展开'
            }
            className="ml-auto rounded px-1 py-0.5 text-[11px] text-ink-tertiary hover:bg-surface-2 hover:text-ink-primary"
          >
            {allRowsExpanded ? '全部收起' : '全部展开'}
          </button>
        )}
      </div>
      {!folded && <div className="space-y-1.5">{children}</div>}
    </section>
  )
}

/** 折叠状态只有一个改法：同一个键再来一次就翻面。 */
function toggleIn(prev: Set<string>, key: string): Set<string> {
  const next = new Set(prev)
  if (next.has(key)) next.delete(key)
  else next.add(key)
  return next
}

/** 把一整块设成同一个状态：`expanded = true` 全部展开，`false` 全部收起。 */
function setAll(prev: Set<string>, keys: readonly string[], expanded: boolean): Set<string> {
  const next = new Set(prev)
  for (const key of keys) {
    if (expanded) next.add(key)
    else next.delete(key)
  }
  return next
}

/**
 * 一行：事件队列的一行，或卷表的一行。
 *
 * 空着的格子**照原样画出来**并写"还没填" —— 滤掉它们，作者就看不出
 * "这一行有五个格子、只填了两个"，而他要的正是知道还缺哪一格。
 *
 * 收起之后只剩标题那一行（章标签、归属标签都还在）：那是"整理与扫读"用的形态，
 * 展开时一个格子都不少 —— 两种形态读的是同一份投影，没有第二份数据。
 */
function Event(props: {
  row: OutlineRowView
  heading: string
  /** 归属那一串写名字，不写 `g_001` / `t_001` 这种号。 */
  groupNames: Map<string, string>
  threadNames: Map<string, string>
  /** 格名 → 那句人话（悬停）。产地是后端随读数交的 `cell_labels`。 */
  cellHints: Map<string, string>
  /** 写进哪几章（显示名，后端随读数交；空 = 老书没标过，不是"还没写"）。 */
  chapters?: string[]
  folded: boolean
  onToggleFold: () => void
}) {
  const { row, heading, groupNames, threadNames, cellHints, chapters, folded, onToggleFold } = props
  const badge = adoptionBadge(row.adoption)
  return (
    // 面板里的子块：比面板亮一档（raised），同档就没有"浮着"这层意思
    <div className="rounded-md border border-line-1 bg-paper-raised px-2.5 py-1.5">
      <p className="flex items-baseline gap-1.5 text-[12px] leading-relaxed">
        <span className="font-medium text-ink-primary truncate">{heading}</span>
        {badge && (
          <span className="text-[10px] shrink-0 rounded bg-warning/10 text-warning px-1">
            {badge}
          </span>
        )}
        {chapters && chapters.length > 0 && (
          <span className="text-[10px] shrink-0 rounded bg-brand-500/10 text-brand-600 px-1">
            {chapters.join('、')}
          </span>
        )}
        {isPendingAdoption(row.adoption) && (
          <span className="sr-only">这一条还没被作者采纳，agent 读不到它</span>
        )}
        {row.groups.length > 0 && (
          <span className="text-[11px] text-ink-tertiary shrink-0">
            分组 {row.groups.map((id) => groupNames.get(id) ?? UNNAMED).join('、')}
          </span>
        )}
        {row.threads.length > 0 && (
          <span className="text-[11px] text-ink-tertiary shrink-0">
            线 {row.threads.map((id) => threadNames.get(id) ?? UNNAMED).join('、')}
          </span>
        )}
        {/* 收 / 展这一条：**只有这一枚按钮**翻面，点正文不会 —— 这块面板要能选字抄走 */}
        <button
          type="button"
          onClick={onToggleFold}
          aria-expanded={!folded}
          title={folded ? '展开这一条的格子' : '收起这一条（只留标题）'}
          className="ml-auto shrink-0 self-center -mr-1 p-0.5 rounded text-ink-tertiary hover:text-ink-primary"
        >
          {folded ? (
            <ChevronRight className="w-3.5 h-3.5" />
          ) : (
            <ChevronDown className="w-3.5 h-3.5" />
          )}
          <span className="sr-only">{folded ? '展开' : '收起'}</span>
        </button>
      </p>
      {!folded &&
        row.cells.map((cell, index) =>
          // 第一格是**身份格**（事件 = 卡片名、分组 = 分组名），上面已经念过一次，正文里不再重复
          index === 0 ? null : <Cell key={cell.key} cell={cell} hint={cellHints.get(cell.key)} />
        )}
    </div>
  )
}

function Cell({ cell, hint }: { cell: OutlineCell; hint?: string }) {
  return (
    <p className="text-[11px] leading-relaxed pl-3.5 text-ink-secondary">
      {/* 这块面板是只读的（改在画布），所以那句人话**挂悬停**而不常驻：
          一行一格都压上灰字，这一屏就没人能扫读完（九格 × 几百行）。
          真正下笔的那一屏（画布抽屉）里它是常驻的一行小字。 */}
      <span className="text-ink-tertiary" title={hint || undefined}>
        {cell.label}：
      </span>
      {cell.blank ? <span className="text-ink-tertiary italic">还没填</span> : cell.text}
    </p>
  )
}

/**
 * 格名 → 那句人话（「这一段读者在等什么」）。
 *
 * ⚠️ 只从后端随读数交的那份 `cell_labels` **现算**：面板不许自己写一句解释，
 * 也不许后端在每一行数据里重复带一遍（那是静态说明，每行再走一遍就是成片复读）。
 * 身份格那两栏（`name` / `label`）在两列里各有说法，取先见到的那一份 —— 它们都不进正文。
 */
function hintsOf(labels: OutlineView['cell_labels']): Map<string, string> {
  const found = new Map<string, string>()
  for (const face of [labels.events, labels.groups, labels.threads]) {
    for (const cell of face) {
      if (cell.hint && !found.has(cell.key)) found.set(cell.key, cell.hint)
    }
  }
  return found
}

/** 格子名与那句人话只有一个产地：后端随读数交出 `cell_labels`，这里只念，不另拼一份。 */
function Legend({ labels }: { labels: OutlineView['cell_labels'] }) {
  return (
    <div className="space-y-0.5">
      {(['groups', 'threads', 'events'] as const).map((kind) =>
        labels[kind].length ? (
          <p key={kind} className="text-[11px] text-ink-tertiary leading-relaxed">
            {kind === 'groups'
              ? '一个分组要定的是：'
              : kind === 'threads'
                ? '一条线要定的是：'
                : '一场戏要定的是：'}
            {labels[kind].map((l, i) => (
              <span key={l.key} title={l.hint || undefined}>
                {i > 0 && ' ／ '}
                {l.label}
              </span>
            ))}
          </p>
        ) : null
      )}
    </div>
  )
}

function Unknown({ items }: { items: OutlineView['unknown_keys'] }) {
  return (
    <Warn
      text={
        `另有 ${items.length} 处内容，系统里没有格子能放它们：` +
        items.map((d) => `${d.key}（${d.shape}）`).join('、') +
        '。它们确实写在盘上、一个字都没被改，这里只是念不出来 —— 要看原文就 read_file 那份大纲。'
      }
    />
  )
}
