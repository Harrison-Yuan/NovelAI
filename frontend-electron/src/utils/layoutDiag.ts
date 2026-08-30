/**
 * 开发期布局诊断（仅 DEV 加载，接线见 main.tsx）
 *
 * 为什么需要它：出现过一次"编辑器变窄后内容滚不动"，根因是拖动分割条期间写在
 * `<main>` 与 `.ProseMirror` 上的**临时冻结样式没有被成对清除**。两条都能单独致死：
 *   · `main{pointer-events:none}` → 滚轮命中测试跳过整个编辑区，落到非滚动祖先 → 滚不动
 *   · 锁死 `.ProseMirror` 宽度 → 正文仍按拖动前的宽度排版，窄容器下不再溢出 → 看起来"没内容可滚"
 *
 * 这类"必须成对"的隐式契约靠 code review 守不住，所以在这里做两件事：
 *   1. `startLayoutGuards()`：MutationObserver 守门，生产代码一旦以 inline style
 *      写这些属性就立刻报错（事件驱动，零轮询）
 *   2. `layoutDiag()`：卡住时在 Console 敲一次，直接给出判定结论，
 *      不用手点 DevTools 逐个比对 scrollHeight / computed style / elementFromPoint
 */

interface Guard {
  /** 被守护元素 */
  selector: string
  /** 任何代码都不该以 inline style 写这些属性 */
  forbidden: string[]
  /** 命中后的后果说明 */
  reason: string
}

const GUARDS: Guard[] = [
  {
    selector: 'main',
    forbidden: ['pointer-events', 'contain'],
    reason:
      'pointer-events:none 会让滚轮事件跳过整个编辑区、命中非滚动祖先 —— 内容存在但滚不动',
  },
  {
    selector: '.ProseMirror',
    forbidden: ['width', 'contain', 'transform', 'overflow-x'],
    reason:
      '锁死正文宽度会让它按拖动前的宽度继续排版，容器变窄后不再溢出 —— 表现为"没有内容可滚动"',
  },
]

/**
 * inline style 的三态必须分开说，否则会误导排查：
 * 元素不存在 / 元素存在但没有 style 属性（这是最常见的健康状态）/ 有内容。
 * 把后两者混成"未找到"，会让人去查一个根本不存在的问题。
 */
function inlineStyleOf(el: Element | null, name: string): string {
  if (!el) return `(未找到 ${name})`
  return el.getAttribute('style') || '(无 inline style)'
}

/** 滚动容器标识：NovelEditor 挂在真正 overflow-y-auto 的那层上 */
const SCROLL_ROOT = '[data-diag="editor-scroll"]'

// 同一处问题只报一次，避免每次 style 变更都刷屏
const reported = new Set<string>()

function checkElement(el: Element, guard: Guard): void {
  const style = (el as HTMLElement).style
  for (const prop of guard.forbidden) {
    const value = style.getPropertyValue(prop)
    if (!value) continue
    const key = `${guard.selector}|${prop}|${value}`
    if (reported.has(key)) continue
    reported.add(key)
    console.error(
      `🚨 [layoutDiag] 检测到会破坏滚动的 inline style\n` +
        `  元素: ${guard.selector}\n` +
        `  属性: ${prop}: ${value}\n` +
        `  后果: ${guard.reason}\n` +
        `  排查: DevTools 里对该元素勾选 "Break on → attribute modifications"，` +
        `再复现一次操作即可抓到写入方。`,
      el
    )
  }
}

function scanAll(): void {
  for (const guard of GUARDS) {
    document.querySelectorAll(guard.selector).forEach((el) => checkElement(el, guard))
  }
}

/** 启动 inline-style 守门。返回停止函数。 */
export function startLayoutGuards(): () => void {
  scanAll()

  const observer = new MutationObserver((records) => {
    for (const record of records) {
      const el = record.target
      if (!(el instanceof HTMLElement)) continue
      for (const guard of GUARDS) {
        if (el.matches(guard.selector)) checkElement(el, guard)
      }
    }
  })
  observer.observe(document.body, {
    subtree: true,
    attributeFilter: ['style'],
  })

  return () => observer.disconnect()
}

/**
 * 卡住时在 Console 执行 `layoutDiag()`：一次性给出定位结论。
 * 判定按"哪个环节断了"组织，而不是把一堆原始值丢给你。
 */
export function layoutDiag(): void {
  const main = document.querySelector('main')
  const scroller = document.querySelector<HTMLElement>(SCROLL_ROOT)
  const prose = document.querySelector<HTMLElement>('.ProseMirror')

  console.groupCollapsed('%c🧭 layoutDiag', 'font-weight:bold', {
    mainInlineStyle: inlineStyleOf(main, 'main'),
    mainPointerEvents: main ? getComputedStyle(main).pointerEvents : null,
    scrollerInlineStyle: inlineStyleOf(scroller, SCROLL_ROOT),
    proseInlineStyle: inlineStyleOf(prose, '.ProseMirror'),
    bodyClass: document.body.className || '(空)',
    bodyCursor: document.body.style.cursor || '(空)',
  })

  if (!scroller) {
    console.error(`未找到滚动容器 ${SCROLL_ROOT} —— 无法判定，请确认 NovelEditor 的 data-diag 还在`)
    console.groupEnd()
    return
  }

  const canScroll = scroller.scrollHeight > scroller.clientHeight
  const rect = scroller.getBoundingClientRect()
  const hit = document.elementFromPoint(
    Math.round(rect.left + rect.width / 2),
    Math.round(rect.top + rect.height / 2)
  )

  console.log(
    `滚动容器  scrollHeight=${scroller.scrollHeight} clientHeight=${scroller.clientHeight} ` +
      `scrollTop=${scroller.scrollTop} → ${canScroll ? '有内容可滚' : '无溢出（不需要滚）'}`
  )
  // className 对 SVG 元素返回的是 SVGAnimatedString，统一用属性取值
  const hitLabel = `${hit?.tagName ?? '(null)'}${hit?.getAttribute('class') ? `.${hit.getAttribute('class')}` : ''}`
  console.log(
    `滚轮命中元素  ${hitLabel}`,
    hit && prose && !prose.contains(hit) ? '← 不在正文内，命中被截走' : ''
  )

  const verdicts: string[] = []
  const pointerBlocked = !!main && getComputedStyle(main).pointerEvents === 'none'
  if (pointerBlocked) {
    verdicts.push('❌ <main> 的 pointer-events 被禁用 —— 滚轮事件根本进不到编辑区')
  }
  if (prose?.style.width) {
    verdicts.push(`❌ .ProseMirror 宽度被锁死为 ${prose.style.width} —— 正文不随容器重排`)
  }
  if (document.body.classList.contains('is-resizing')) {
    verdicts.push('❌ body 上残留 is-resizing —— 上一次拖动没有正常收尾')
  }
  if (hit && prose && !prose.contains(hit)) {
    // pointer-events 被禁时"命中被截走"必然连带发生，是同一条根因的第二个观测值，
    // 标成独立 ❌ 会让人以为要查两层覆盖元素
    verdicts.push(
      pointerBlocked
        ? 'ℹ️ 视口中心命中的不是正文 —— 是上面 pointer-events 那条的连带现象，不必单独排查'
        : '❌ 视口中心的指针目标不是正文 —— 有一层元素盖在上面接走了事件'
    )
  }
  if (!canScroll && verdicts.length === 0) {
    verdicts.push('ℹ️ 滚动容器没有溢出内容：先确认正文确实比可视区高（缩小窗口或加长章节再测）')
  }

  console[verdicts.some((v) => v.startsWith('❌')) ? 'error' : 'log'](
    verdicts.length ? verdicts.join('\n') : '✅ 未发现破坏滚动的常见原因'
  )
  console.groupEnd()
}
