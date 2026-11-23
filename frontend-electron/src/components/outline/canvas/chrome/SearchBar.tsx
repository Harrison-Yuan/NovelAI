/**
 * 视图层 · 按内容找一条（`⌘F` 打开的那一层）
 *
 * 这一只文件里**一个判断都没有**：命中几处、停在第几处、回绕没回绕，全部是外面算好递进来的
 * （算的人在 `engine/canvasSearch.ts`）。它唯一的活是把那几句话显示出来，并把"作者想跳一处"
 * 原样递回去。
 *
 * 四处做法各有理由：
 *
 * · **只读也照常给用**：查找不改一个字节。把它跟"能不能改"绑在一起，等于让看的人只能拖滚动条；
 * · **键在这里就断了**（`stopPropagation`）：这一层挂在画布里面，而画布也听键。
 *   不拦的话，在查找框里按 `Tab` 会**凭空多出一条记录** —— 那是数据事故，不是手感问题；
 * · **回绕要说出来**：从最后一处跳回第 1 处时，那句「第 1/12 处」单独看与"从头再找一遍"一样，
 *   作者会以为自己按错了。静默回绕是这类跳转最容易的一种骗人；
 * · **没命中就照实说没命中**：把计数演成 `0/0` 之外什么都不许（"界面演空"那一族）。
 */
import { useEffect, useRef } from 'react'

import { ChevronDown, ChevronUp, Search, X } from 'lucide-react'

import { t } from '../messages.ts'
import type { CanvasMessages } from '../messages.ts'

interface SearchBarProps {
  query: string
  /** 命中总数。 */
  total: number
  /** 当前停在第几处（0 基；`-1` = 还没跳过）。 */
  at: number
  /** 上一步是不是**跨过尽头**跳过来的（`null` = 没有）。 */
  wrapped: 'forward' | 'backward' | null
  messages?: CanvasMessages
  onQuery: (text: string) => void
  onStep: (step: number) => void
  onClose: () => void
}

export function SearchBar(props: SearchBarProps) {
  const { query, total, at, wrapped, messages } = props
  const inputRef = useRef<HTMLInputElement | null>(null)

  // 打开就把光标交给输入框：作者按下 ⌘F 的那一下，本意就是开始打字
  useEffect(() => {
    inputRef.current?.focus()
    inputRef.current?.select()
  }, [])

  return (
    <div className="oc-search" role="search">
      <Search className="oc-ic-sm oc-search-icon" />
      <input
        ref={inputRef}
        className="oc-search-input"
        type="text"
        value={query}
        placeholder={t('search.placeholder', undefined, messages)}
        aria-label={t('search.placeholder', undefined, messages)}
        onChange={(event) => props.onQuery(event.target.value)}
        onKeyDown={(event) => {
          // 这一层吃掉的键**不许**再冒到画布上去（画布也听 Tab / 方向键 / Esc）
          if (event.key === 'Enter') {
            event.preventDefault()
            event.stopPropagation()
            props.onStep(event.shiftKey ? -1 : 1)
            return
          }
          if (event.key === 'Escape') {
            event.preventDefault()
            event.stopPropagation()
            props.onClose()
            return
          }
          if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
            event.preventDefault()
            event.stopPropagation()
            props.onStep(event.key === 'ArrowDown' ? 1 : -1)
          }
        }}
      />

      {/* 读数那一句：命中 0 就说没命中，没跳过就说总数，跳过了才说"第几处" */}
      <span className="oc-search-count" aria-live="polite">
        {total === 0
          ? query
            ? t('search.none', undefined, messages)
            : ''
          : at < 0
            ? t('search.total', { total }, messages)
            : t('search.count', { at: at + 1, total }, messages)}
      </span>

      <button
        type="button"
        className="oc-btn oc-btn-icon"
        disabled={total === 0}
        title={t('search.prev', undefined, messages)}
        onClick={() => props.onStep(-1)}
      >
        <ChevronUp className="oc-ic" />
      </button>
      <button
        type="button"
        className="oc-btn oc-btn-icon"
        disabled={total === 0}
        title={t('search.next', undefined, messages)}
        onClick={() => props.onStep(1)}
      >
        <ChevronDown className="oc-ic" />
      </button>
      <button
        type="button"
        className="oc-btn oc-btn-icon"
        title={t('search.close', undefined, messages)}
        onClick={props.onClose}
      >
        <X className="oc-ic" />
      </button>

      {/* 回绕那句与"怎么跳"那句都活着读屏里：前者只在跨过尽头那一瞬出现，后者是常驻说明 */}
      <span className="oc-search-note">
        {wrapped === 'forward'
          ? t('search.wrappedForward', undefined, messages)
          : wrapped === 'backward'
            ? t('search.wrappedBackward', undefined, messages)
            : total > 0 && at < 0
              ? t('search.jumpHint', undefined, messages)
              : ''}
      </span>
    </div>
  )
}
