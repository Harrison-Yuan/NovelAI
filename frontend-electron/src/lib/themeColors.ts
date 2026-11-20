/**
 * 把 tokens 里的颜色**读给 canvas 类图库**（G6 / markmap / 内联 SVG 字符串）
 *
 * 为什么要有这一层：`bg-chart-4`、`stroke-[var(--chart-4)]` 这类写法只有走 CSS 才成立，
 * 而 `@antv/g6` 填色是 JS 拼字符串交给 canvas —— 它不认识 `var(--chart-4)`，只认 `rgb(...)`。
 *
 * ⚠️ 这一层做的事是**读回来**，不是"再抄一遍色值"。全站颜色的产地仍然只有
 * `src/index.css` 那一处（见文件头的三条封条）；这里要是出现一个 `#3B82F6`，
 * 那一处换档时这张图就跟不上 —— 关系图、泳道图、人物关系以前各自抄了一套 Tailwind 500 系，
 * 和画布的 Open Color 荧光系并存，正是"同一个产品两张皮"。
 */

/** 探针：`var()` 只有在真实属性上才会被解析成具体颜色，读自定义属性本身拿不到结果
    （`--chart-4: rgb(var(--chart-4-rgb))` 这种套一层的写法尤其如此）。 */
let probe: HTMLSpanElement | null = null
const cache = new Map<string, string>()

/* 换档（`.dark` 挂在 `<html>` 上）时整张缓存作废：不这么做，切完档再打开的图仍然是旧色，
   而这种"只有重开才好"的错最难查 —— 它看起来像图缓存没清。 */
if (typeof window !== 'undefined' && typeof MutationObserver !== 'undefined') {
  new MutationObserver(() => cache.clear()).observe(document.documentElement, {
    attributes: true,
    attributeFilter: ['class'],
  })
}

/** 读一个 token（`'--chart-4'`），解析成 `rgb(r, g, b)`；读不到给 `transparent`。 */
export function tokenColor(token: string): string {
  const hit = cache.get(token)
  if (hit) return hit
  if (typeof window === 'undefined' || !document.body) return 'transparent'
  /* 先确认这一格**真的被声明过**。不确认不行：把一个没声明的变量写进 `color`，
     CSS 会当它是"计算期无效"从而退回**继承值**（正文墨色），于是拼错 token 不会报错，
     而是安安静静画成一个别处的颜色 —— 比硬编码还难查。声明过才是真的接上了。 */
  const declared = getComputedStyle(document.documentElement).getPropertyValue(token).trim()
  if (!declared) return 'transparent'
  if (!probe) {
    probe = document.createElement('span')
    probe.style.display = 'none'
    document.body.appendChild(probe)
  }
  probe.style.color = `var(${token})`
  const value = getComputedStyle(probe).color
  // 解析不出来的（比如值本身写坏了）不进缓存，这样改对了立刻能看到效果
  if (!value || value === 'transparent') return 'transparent'
  cache.set(token, value)
  return value
}

/** 带透明度那一档：`rgb(...)` 换成 `rgba(...)`。canvas 只认这一种写法塞透明度。 */
export function tokenAlpha(token: string, alpha: number): string {
  const rgb = tokenColor(token)
    .match(/(\d+(?:\.\d+)?)[\s,]+(\d+(?:\.\d+)?)[\s,]+(\d+(?:\.\d+)?)/)
    ?.slice(1, 4)
    .map(Number)
  if (!rgb) return 'transparent'
  return `rgba(${rgb[0]}, ${rgb[1]}, ${rgb[2]}, ${alpha})`
}
