/**
 * OutlinePanel —— 大纲的**查看**入口（读侧，2026-11-03 重做）。
 *
 * ⚠️ 这一格以前是死的，而且死得看不出来：它读 `outline.arcs`，而后端那一份的顶层是
 * `volumes`（`arcs` 嵌在每个卷里）—— 那个键**两层都不存在**，于是 `arcs` 恒为 `[]`，
 * 面板恒画"点击「新建篇章」开始规划你的故事结构"。作者真书上躺着 6 卷 9136 字的大纲。
 * 更糟的是那句空态是**劝他从头规划**，而他真点了，那 6 卷就是一次整份覆盖
 * （写侧那道 409 只挡"没读进来就 PUT"，挡不住作者先信了空态）。
 *
 * 现在它画的是后端 `outline_view` 那份**投影**：读得出多少画多少，画不出格子的
 * 逐格指名（下面 `Dropped` 那一块）。三种"看不见"从此长得不一样：
 * 盘上没这份文件 / 有但读不出来 / 读出来了但系统放不进任何格子。
 *
 * **编辑入口这一刀刻意没做**（不是忘了）：大纲的写形状要连本体一起定
 * （见 `docs/impact-surface.md` 的路线），而旧面板那套"新建篇章 / 双击改标题"
 * 走的是 `POST /arcs` + `PUT /arcs/{id}` —— 前者缺后端必填的 `volume_id`（422），
 * 后者的 id 在新投影里根本不交。留着它们等于摆三个点下去必然失败的按钮，
 * 所以整片摘掉，并在界面上说一句"这里还只能看"。判据
 * `test_outline_panel_sees_nothing_it_cannot_do` 钉住这条立场。
 */
import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react'
import { AlertTriangle, BookOpen, RefreshCw } from 'lucide-react'

import { Button } from '@/components/ui/button'
import { PanelShell } from '@/components/panel/PanelShell'
import { outlineApi } from '@/api/world-bible.api'
import type {
  OutlinePartView,
  OutlineRowView,
  OutlineSlot,
  OutlineView,
} from '@/types/outline.types'

interface OutlinePanelProps {
  projectPath: string
}

/** 空的投影：只在"还没读到"之前占位，让下面每一处都不用写 `?.`。 */
const EMPTY: OutlineView = {
  exists: false,
  parsable: false,
  parse_error: '',
  parts: [],
  top_rows: [],
  meta: [],
  dropped_keys: [],
  row_count: 0,
  part_count: 0,
}

export function OutlinePanel({ projectPath }: OutlinePanelProps) {
  const [view, setView] = useState<OutlineView>(EMPTY)
  const [loading, setLoading] = useState(true)
  const [failed, setFailed] = useState('')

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
      // 作者把"读失败"看成"这本书是空的"。这是本口所有问题的共同形状。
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

  /** 顶层那些行按来历分组：`volumes`（6 行）和 `volume_1_chapters`（12 行）是两种东西。 */
  const groups = useMemo(() => {
    const byKey = new Map<string, OutlineRowView[]>()
    for (const row of view.top_rows) {
      const key = row.from || '(顶层)'
      const bucket = byKey.get(key)
      if (bucket) bucket.push(row)
      else byKey.set(key, [row])
    }
    return [...byKey.entries()]
  }, [view])

  const empty = !loading && view.row_count === 0 && view.part_count === 0

  return (
    <PanelShell
      title="大纲"
      icon={<BookOpen className="w-4 h-4" />}
      actions={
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
      }
    >
      {loading && <Line>加载中...</Line>}

      {failed && <Warn text={failed} />}

      {!loading && !failed && !view.exists && (
        <Line>
          这本书还没有大纲文件。⚠️ 这里还**只能看不能改** —— 大纲的写入口要连它的形状一起定，
          还没接上；要先写出一版，直接在对话里让 agent 起草。
        </Line>
      )}

      {!loading && !failed && view.exists && !view.parsable && (
        <Warn
          text={
            `这份大纲在盘上，但系统读不出来：${view.parse_error || '未知原因'}。` +
            '内容没被改动，也没被删 —— 是**我们**对不上它的形状。'
          }
        />
      )}

      {!loading && view.meta.length > 0 && <Meta slots={view.meta} />}

      {!loading && view.parts.map((part, i) => <Part key={`p${i}`} part={part} />)}

      {!loading &&
        groups.map(([key, rows]) => (
          <section key={key} className="mt-3">
            <h4 className="text-[11px] font-medium text-ink-tertiary mb-1">
              {key}（{rows.length} 行）
            </h4>
            {rows.map((row, i) => (
              <Row key={`${key}-${i}`} row={row} />
            ))}
          </section>
        ))}

      {!loading && view.dropped_keys.length > 0 && <Dropped items={view.dropped_keys} />}

      {empty && view.exists && view.parsable && (
        <Line>
          这份大纲读进来了，但里面一行内容都没有。⚠️ 这里还**只能看不能改** （写入口没接，见上）。
        </Line>
      )}
    </PanelShell>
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

function Meta({ slots }: { slots: OutlineSlot[] }) {
  return (
    <section className="rounded-md border border-line-1 bg-white dark:bg-[#1c1c1e] p-2.5 space-y-0.5">
      <h4 className="text-[11px] font-medium text-ink-tertiary mb-1">这份大纲的自述</h4>
      {slots.map((s, i) => (
        <Slot key={i} slot={s} />
      ))}
    </section>
  )
}

function Part({ part }: { part: OutlinePartView }) {
  return (
    <section
      className="rounded-md border border-line-1 bg-white dark:bg-[#1c1c1e]"
      style={{ marginLeft: part.depth * 10 }}
    >
      <header className="px-2.5 py-1.5 flex items-baseline gap-1.5 border-b border-line-1">
        <span className="text-[13px] font-medium text-ink-primary truncate">{part.title}</span>
        {/* 区间是照抄的文本，不是引用 —— 后端明写了这一点，界面就不许把它当"第几章"来算 */}
        {part.span && <span className="text-[11px] text-ink-tertiary">{part.span}</span>}
        {/* 顶层那一层的来历要念出来：作者要知道这一组是 `volumes` 里的还是 `acts` 里的，
            不然两份并存的旧数据在界面上长得一模一样 */}
        {part.depth === 0 && part.origin && (
          <span className="text-[11px] text-ink-tertiary shrink-0">来自「{part.origin}」</span>
        )}
      </header>
      <div className="px-2.5 py-1.5 space-y-0.5">
        {part.notes.map((s, i) => (
          <Slot key={`n${i}`} slot={s} />
        ))}
        {part.rows.map((r, i) => (
          <Row key={`r${i}`} row={r} />
        ))}
        {!part.notes.length && !part.rows.length && (
          <p className="text-[11px] text-ink-tertiary">这一组里没读出内容</p>
        )}
      </div>
    </section>
  )
}

function Row({ row }: { row: OutlineRowView }) {
  return (
    <div className="py-1">
      <p className="text-[12px] text-ink-primary leading-relaxed">
        {row.heading && <span className="font-medium">{row.heading}</span>}
        {row.heading && row.text && <span className="text-ink-tertiary"> — </span>}
        {row.text}
      </p>
      {row.slots.map((s, i) => (
        <Slot key={i} slot={s} indent />
      ))}
    </div>
  )
}

function Slot({ slot, indent }: { slot: OutlineSlot; indent?: boolean }) {
  // 来源键名直接念给作者看：这些格子今天**在系统里没有一个对应的位置**，
  // 藏起来就等于把它们抹掉（那正是这一刀要治的病）。
  return (
    <p
      className={`text-[11px] leading-relaxed text-ink-secondary ${indent ? 'pl-3.5' : ''}`}
      title={`盘上这一格叫 ${slot.key}`}
    >
      <span className="text-ink-tertiary">{slot.key}：</span>
      {slot.text}
    </p>
  )
}

function Dropped({ items }: { items: OutlineView['dropped_keys'] }) {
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
