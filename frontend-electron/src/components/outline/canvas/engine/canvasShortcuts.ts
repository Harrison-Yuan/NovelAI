/**
 * 引擎层 · 快捷键 → 意图（**纯函数**，视图层只负责把键盘事件原样递进来）
 *
 * ⚠️ 这里的键位语义只说"两条平列"这一件事，**没有任何领域词**（没有 `volume`、没有 `chapter`）：
 *
 * · `Tab` = 在当前这一行**之后**插一行（链读起来就是"接下来"）
 * · `Enter` = 在队列**末尾**追一行
 * · `⌘Enter` = 新建一条横道
 * · `Delete` / `Backspace` = 删掉选中那条
 * · `⌘Z` / `⌘⇧Z`（或 `⌘Y`）= 撤销 / 重做
 * · `⌘F` = 按名字找一条（**打字中也拦得下来**，它不往文本里塞字符）
 * · `⌘C` / `⌘V` = 复制 / 粘贴选中的那几条（**只有没在打字时**；打字中的复制粘贴归输入框）
 * · `←`/`→`/`↑`/`↓` = 走到相邻那一条（**只有没在打字时**；打字中方向键归那段文字）
 * · `⌥` + 方向键 = 把选中的那几张**挪一点**（`⇧` 再乘十）—— 吸附对齐之后常要补那几像素
 * · `Esc` = **正在打字**时只退出编辑；**没在打字**时收起这一屏
 * · `⌘0` / `⌘1` / `⌘2` = 回到 100% / 一键整理排版 / 适应视图
 *
 * 为什么 `Tab` 不是"新建子节点"（思维导图那套习惯）：这一层的数据里**没有父子**。
 * 一条队列加一组横道，归属是行身上的标签（0/1/N 个）—— 照抄"子节点/同级"就必须先造出父子，
 * 那是把数据拍成另一种形状，而不是把视图对上它。
 *
 * 还有一条同样重要：**正在打字的时候除了 `Esc` 与那对撤销键一律不劫持**。
 * 否则 `Tab` 会把焦点从输入框里抢走，中文输入法直接废掉 —— 那种键位是障碍不是编辑器。
 */

/** 一次按键翻出来的意图。**只有那两列的角色名**。 */
export type CanvasIntent =
  | { type: 'append-after' }
  | { type: 'append-end' }
  | { type: 'new-lane' }
  | { type: 'delete' }
  | { type: 'undo' }
  | { type: 'redo' }
  | { type: 'reset-zoom' }
  | { type: 'auto-layout' }
  /** `⌘2` = 适应视图（把所有内容装进这一屏）。 */
  | { type: 'fit-view' }
  | { type: 'blur' }
  /**
   * 逐条走（`←`/`→` 沿链，`↑`/`↓` 换横道）。**只有没在打字时**才翻得出来 ——
   * 光标在某一格里的方向键属于那段文字，抢走它作者就退不回一个字。
   * 走到哪一条由 `engine/canvasFocus.ts` 从布局算，这一层只把键翻成意图。
   */
  | { type: 'focus-step'; direction: 'left' | 'right' | 'up' | 'down' }
  /** `⌥` + 方向键：把选中的那几张挪一点（世界坐标的像素）。 */
  | { type: 'nudge'; dx: number; dy: number }
  /** `⌘F` 打开搜索（读数与跳转都在视图层，这里只说"作者想按名字找一条"）。 */
  | { type: 'search' }
  /** `⌘C` 复制选中的那几条（剪贴板住在视图层；这里只翻意图）。 */
  | { type: 'copy' }
  /** `⌘V` 粘贴（同上）。 */
  | { type: 'paste' }
  /**
   * 收起这一屏。它**不**叫"关闭某个模块"：这一层只说"这屏别占着了"，
   * 收掉之后露出什么、那个开关态住在哪，全在调用方 —— 画布不知道自己被装在哪儿。
   * 调用方没接 `onRequestClose` 时组件**不**把这次 Esc 认成意图（见 `useCanvasKeys`），
   * 否则就是一个按了没反应的键，而那比这个键不存在更难查。
   */
  | { type: 'close' }

interface KeyEventLike {
  key: string
  metaKey?: boolean
  ctrlKey?: boolean
  shiftKey?: boolean
  altKey?: boolean
  /** 焦点在输入框 / contenteditable 里。这一档必须传准，否则整套键位会跟打字抢焦点。 */
  editing?: boolean
}

interface IntentContext {
  /** 选中了哪一条；没有选区时 `append-after` 与 `delete` 无从下手。 */
  selection: string | null
}

/** ⌘（mac）与 Ctrl（别的系统）算同一个修饰键：不拿一个操作系统为难另一个的用户。 */
function withMod(event: KeyEventLike): boolean {
  return !!event.metaKey || !!event.ctrlKey
}

/**
 * 把一次按键翻成一个意图；翻不出意图时返回 `null`（**不许**顺手吞掉事件）。
 *
 * 返回 null 的那些档（打字中的除 Esc/撤销之外的全部）会把事件留给浏览器，
 * 这是"输入框里的 Tab / 中文输入法 / 选词"能正常工作的唯一理由。
 */
export function intentOf(event: KeyEventLike, ctx: IntentContext): CanvasIntent | null {
  const mod = withMod(event)

  if (mod && event.key.toLowerCase() === 'z') return event.shiftKey ? { type: 'redo' } : { type: 'undo' }
  if (mod && event.key.toLowerCase() === 'y') return { type: 'redo' }
  // ⌘F 与那对撤销键同一档：**打字中也拦下来**（它不往文本里塞字符，拦下来不会丢一个字），
  // 而作者大概率正是打到一半想去找另一条。
  if (mod && event.key.toLowerCase() === 'f') return { type: 'search' }

  if (event.editing) {
    // 打字中：只让出 Esc 与那对撤销键（其余留给输入框）
    // ⚠️ 这里的 Esc **只**退编辑、不收起这一屏：正在打的半句比"有没有按错"更要紧。
    //  拦住往上冒的那一路（弹窗容器在 document 上收 Esc）是 `useCanvasKeys` 里 `blur` 那一段
    //  那句 `stopPropagation` 的事，不在这一层判 —— 这一层只把键翻成意图。
    //  规矩只有一条：谁在最上面，谁收这次 Esc。正在输入的格子就是最上面那一个。
    if (event.key === 'Escape') return { type: 'blur' }
    return null
  }

  // 复制/粘贴放在"打字中"那道闸之后：输入框里的 ⌘C/⌘V 属于那段文字
  if (mod && event.key.toLowerCase() === 'c') return ctx.selection ? { type: 'copy' } : null
  if (mod && event.key.toLowerCase() === 'v') return { type: 'paste' }

  if (mod && event.key === '0') return { type: 'reset-zoom' }
  if (mod && event.key === '1') return { type: 'auto-layout' }
  if (mod && event.key === '2') return { type: 'fit-view' }
  if (mod && event.key === 'Enter') return { type: 'new-lane' }

  // ⌥ + 方向键 = 微调（⇧ 让一步大十倍）。没选中东西时不翻出意图，那几键留给别人。
  if (event.altKey && !mod) {
    const step = event.shiftKey ? 10 : 1
    const delta: Record<string, { dx: number; dy: number }> = {
      ArrowLeft: { dx: -step, dy: 0 },
      ArrowRight: { dx: step, dy: 0 },
      ArrowUp: { dx: 0, dy: -step },
      ArrowDown: { dx: 0, dy: step },
    }
    const byKey = delta[event.key]
    // 按着 ⌥ 的方向键**不再**当成"走到相邻那一条"：那是另一个动作，混着用同一组键会互相抢
    if (byKey) return ctx.selection ? { type: 'nudge', ...byKey } : null
  }

  switch (event.key) {
    case 'Tab':
      return ctx.selection ? { type: 'append-after' } : null
    case 'Enter':
      return { type: 'append-end' }
    case 'Delete':
    case 'Backspace':
      return ctx.selection ? { type: 'delete' } : null
    case 'ArrowLeft':
      return { type: 'focus-step', direction: 'left' }
    case 'ArrowRight':
      return { type: 'focus-step', direction: 'right' }
    case 'ArrowUp':
      return { type: 'focus-step', direction: 'up' }
    case 'ArrowDown':
      return { type: 'focus-step', direction: 'down' }
    case 'Escape':
      // 没在打字 ⇒ Esc 收起这一屏（装在弹窗里时这是最省事的那条出路）
      return { type: 'close' }
    default:
      return null
  }
}
