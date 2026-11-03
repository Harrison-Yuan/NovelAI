/**
 * 从 contenteditable 里读回来的文本（单独一只文件：视图层那只组件只导出组件）
 *
 * ⚠️ 用 `innerText` 而不是 `textContent`：作者按的是换行，浏览器把它落成 `<br>` / 分块，
 * 而 `textContent` 会把那两处**粘成一行** —— 那样一来作者分行写的「递」会在下一次
 * `GET /api/outline` 里变成一句，而他屏幕上看到的还是两行。
 * 这正是本仓那一族"写进去的和读回来的不是同一件东西"，只是这次丢的是换行。
 *
 * 末尾那个浏览器自己补的空行是脏的（每次重绘都会多一行），去掉。
 */
export function readEditable(el: HTMLElement | null): string {
  if (!el) return ''
  const raw = el.innerText ?? ''
  return raw.replace(/\n+$/, '')
}
