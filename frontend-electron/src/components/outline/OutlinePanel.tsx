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
 */
import { useCallback, useEffect, useState, type ReactNode } from 'react'
import { AlertTriangle, BookOpen, LayoutTemplate, RefreshCw, Waypoints } from 'lucide-react'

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
              title="在画布上逐条改（事件 + 因果边 + 分组 + 线；这里仍然只能看）"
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
          <Section title={`分组（${view.group_count} 组）`}>
            {view.groups.map((row) => (
              <Event
                key={`g-${row.id}`}
                row={row}
                heading={row.label || UNNAMED}
                groupNames={groupNames}
                threadNames={threadNames}
              />
            ))}
          </Section>
        )}

        {!loading && view.parsable && view.threads.length > 0 && (
          <Section title={`线（${view.thread_count} 条）`}>
            {view.threads.map((row) => (
              <Event
                key={`t-${row.id}`}
                row={row}
                heading={row.label || UNNAMED}
                groupNames={groupNames}
                threadNames={threadNames}
              />
            ))}
          </Section>
        )}

        {!loading && view.parsable && view.events.length > 0 && (
          <Section title={`事件（${view.event_count} 场）`}>
            {view.events.map((row) => (
              // 标题用投影交的 `label`（作者起的卡片名；空着画"未命名"，**不拿 id 顶替**）
              <Event
                key={`e-${row.id}`}
                row={row}
                heading={row.label || UNNAMED}
                groupNames={groupNames}
                threadNames={threadNames}
                chapters={(row.chapters ?? []).map(
                  (id) => view.chapter_labels[id] ?? `${id}（已不在书里）`
                )}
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

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="mt-3">
      <h4 className="text-[11px] font-medium text-ink-tertiary mb-1">{title}</h4>
      <div className="space-y-1.5">{children}</div>
    </section>
  )
}

/**
 * 一行：事件队列的一行，或卷表的一行。
 *
 * 空着的格子**照原样画出来**并写"还没填" —— 滤掉它们，作者就看不出
 * "这一行有五个格子、只填了两个"，而他要的正是知道还缺哪一格。
 */
function Event(props: {
  row: OutlineRowView
  heading: string
  /** 归属那一串写名字，不写 `g_001` / `t_001` 这种号。 */
  groupNames: Map<string, string>
  threadNames: Map<string, string>
  /** 写进哪几章（显示名，后端随读数交；空 = 老书没标过，不是"还没写"）。 */
  chapters?: string[]
}) {
  const { row, heading, groupNames, threadNames, chapters } = props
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
      </p>
      {row.cells.map((cell, index) =>
        // 第一格是**身份格**（事件 = 卡片名、分组 = 分组名），上面已经念过一次，正文里不再重复
        index === 0 ? null : <Cell key={cell.key} cell={cell} />
      )}
    </div>
  )
}

function Cell({ cell }: { cell: OutlineCell }) {
  return (
    <p className="text-[11px] leading-relaxed pl-3.5 text-ink-secondary">
      <span className="text-ink-tertiary">{cell.label}：</span>
      {cell.blank ? <span className="text-ink-tertiary italic">还没填</span> : cell.text}
    </p>
  )
}

/** 格子名只有一个产地：后端随读数交出 `cell_labels`，这里只念，不另拼一份。 */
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
                : '一条事件要定的是：'}
            {labels[kind].map((l) => l.label).join(' ／ ')}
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
