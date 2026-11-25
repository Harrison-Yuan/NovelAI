/**
 * 对话左边缘那条「我都在哪儿说过话」的导航（Trae 式）—— 会动的那一半。
 *
 * 平时只是一列极窄的刻度（作者说过的每一句 = 一道），鼠标移入才把整张表摊到
 * 右边。判据（摊平、截断、现在滚到第几项）在 `lib/chatNav.ts` 里，这一层只管
 * 画与接事件 —— 那些错法都是静默的，得能在 `test:lib` 里测得动。
 *
 * 刻度**不接点击**：3px 高的条太难点中，真正的点击目标是移入之后那张表。
 * 刻度集中成一簇、纵向居中（见 `chat-panel.css` 的 `.chat-nav-cluster`），
 * 不按像素高度铺满整根窗口 —— 它是索引，不是缩略图。
 * 整条轨是浮在消息区左边缘的一层，不占横向空间。
 */
import { useEffect, useRef, useState } from 'react'
import { cn } from '@/lib/utils'
import type { ChatNavItem } from '@/lib/chatNav'

interface ChatNavRailProps {
  items: readonly ChatNavItem[]
  /** 现在滚到第几项（`activeNavIndex` 给的；-1 表示还没有） */
  activeIndex: number
  /** 落到第 index 项那一轮的开头 */
  onJump: (index: number) => void
}

export function ChatNavRail({ items, activeIndex, onJump }: ChatNavRailProps) {
  // 展开/收起由状态管，而不是纯 CSS 的 `:hover`：点中一项之后要**立刻**收起，
  // 而那时鼠标还停在表上，`:hover` 会一直成立 —— 表就赖着不走，挡住刚跳过去的那一轮。
  const [open, setOpen] = useState(false)
  const flyoutRef = useRef<HTMLDivElement>(null)

  // 表里的当前那句不许停在视野外：几十句的会话里这张表自己就要滚，露着开头几句
  // 而刻度指着第 37 句，两边就对不上了。只在它确实不在视野里时挪 —— 作者正翻着表
  // 读别的句子时不该跟他抢滚动。（不用 `scrollIntoView`：那会连带把祖先容器一起滚。）
  useEffect(() => {
    if (!open) return
    const box = flyoutRef.current
    if (!box) return
    const row = box.querySelector<HTMLElement>(`[data-nav-index="${activeIndex}"]`)
    if (!row) return
    const top = row.offsetTop
    const bottom = top + row.offsetHeight
    if (top >= box.scrollTop && bottom <= box.scrollTop + box.clientHeight) return
    box.scrollTop = Math.max(0, bottom - box.clientHeight / 2 - row.offsetHeight / 2)
  }, [open, activeIndex])

  // 一句话都没有时不占地方（空状态那屏左边不该悬着一条空轨道）
  if (items.length === 0) return null

  return (
    <div
      className={cn('chat-nav-rail', open && 'is-open')}
      role="group"
      aria-label="对话位置导航"
      onMouseEnter={() => setOpen(true)}
      // 焦点还落在表里时不收（收了就留下一个看不见的焦点）
      onMouseLeave={(e) => {
        if (!e.currentTarget.contains(document.activeElement)) setOpen(false)
      }}
      // 键盘也要能开到这张表：Tab 进来就摊开，焦点离开整条轨才收起
      onFocus={() => setOpen(true)}
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setOpen(false)
      }}
    >
      <div className="chat-nav-track">
        {/* 刻度簇是**唯一**接鼠标的那一小块：整条轨默认让事件穿透（见 CSS），
            这样 12px 的竖带不会吃掉消息区的滚轮与点击 */}
        <div className="chat-nav-cluster">
          {items.map((item, index) => (
            <span
              key={item.key}
              aria-hidden
              className={cn(
                'chat-nav-tick',
                index === activeIndex && 'is-active',
                item.voided && 'is-voided',
                item.kind === 'unclaimed' && 'is-unclaimed'
              )}
            />
          ))}
        </div>
      </div>

      {/* 用 group 不用 list：格子本身就是 `<button>`（要点得动），
          再套 `role="listitem"` 会把"这是个按钮"那层意思盖掉 */}
      <div ref={flyoutRef} className="chat-nav-flyout" role="group" aria-label="你说过的每一句">
        {items.map((item, index) => (
          <button
            key={item.key}
            type="button"
            data-nav-index={index}
            onClick={(e) => {
              // 先摘掉焦点再收起，否则隐藏的按钮仍被聚焦
              e.currentTarget.blur()
              onJump(index)
              setOpen(false)
            }}
            className={cn(
              'flex items-center gap-2 rounded px-2 py-1.5 text-left text-[12px] transition-colors',
              index === activeIndex
                ? 'bg-surface-2 text-ink-primary'
                : 'text-ink-secondary hover:bg-surface-2 hover:text-ink-primary'
            )}
            title={item.full}
          >
            <span className="w-4 shrink-0 text-right text-[10px] tabular-nums text-ink-tertiary">
              {index + 1}
            </span>
            <span className="min-w-0 flex-1 truncate">{item.preview}</span>
            {/* 这两个标记与屏幕上那两处用同一句话：不标出来，作者照它去问会得到
                "查无此轮"，或者以为那句话根本没发出去 */}
            {item.voided && (
              <span className="shrink-0 rounded border border-line-1 px-1 text-[10px] text-ink-tertiary">
                已撤回
              </span>
            )}
            {item.kind === 'unclaimed' && (
              <span className="shrink-0 rounded border border-dashed border-line-2 px-1 text-[10px] text-ink-tertiary">
                没人接住
              </span>
            )}
          </button>
        ))}
      </div>
    </div>
  )
}
