/**
 * 引擎层 · 快捷键 → 意图（**纯函数**，视图层只负责把键盘事件原样递进来）
 *
 * ⚠️ 这一族键位是按**本体**改写的，不是照思维导图的习惯抄的。作者给的两个例子
 * （`Tab 新建子章节` / `Enter 新建同级章节`）背后是**父子树**，而我们的本体是
 * **两条平列**：一条事件队列（列表位置就是叙事顺序）+ 一张卷的平表（归属是 `in_volumes` 标签）。
 * 照抄就必须给事件加一个 `parent_id` —— 那正是他那句「**不是用大纲适配可视化**」否掉的形状。
 * 于是这里给的是**语义等价**的两条：
 *
 * · `Tab` = 在当前这条**之后**插一条（读起来就是"接下来发生什么"，也就是承接）
 * · `Enter` = 在队列**末尾**追一条（作者的"先记一笔，排到后面再说"）
 * · `⌘Enter` = 新建一卷（平表加一行，它不在链上，因为卷不是叙事的一步）
 * · `Delete` = 删掉选中那条（卷会连带摘掉别处事件身上的标签，后端那条 `unlinked` 说清了是谁）
 * · `⌘Z` / `⌘⇧Z` = 撤销 / 重做
 * · `Esc` = **正在打字**时只退出编辑；**没在打字**时收起画布（弹窗那一版加的第二次改口：
 *   一次按键只认一个主人，所以容器那侧的 Esc 让给了这里）
 * · `⌘0` / `⌘1` = 回到 100% / 一键整理排版
 *
 * 还有一条同样重要：**正在打字的时候除了 `Esc` 一律不劫持**。
 * 否则 `Tab` 会把焦点从输入框里抢走，作者的中文输入法直接废掉 —— 那种键位是编辑器不是画布。
 *
 * 以及 `一次失焦 = 一条命令`（不在这里，但由这条决定上面那条能成立）：
 * 若每敲一个字都往撤销栈里塞一条，作者的 ⌘Z 会先退回到三个标点之前，那 useless 到没人会用。
 */

type CanvasIntent =
  | { type: 'append-after' }
  | { type: 'append-end' }
  | { type: 'new-volume' }
  | { type: 'delete' }
  | { type: 'undo' }
  | { type: 'redo' }
  | { type: 'reset-zoom' }
  | { type: 'auto-layout' }
  | { type: 'blur' }
  /** 收起画布（改成弹窗那一版加的）。它**不**叫"关闭大纲"：这一层只说"这屏别占着了"，
   *  收掉之后露出什么、那个开关态住在哪，全在容器那侧 —— 画布不知道自己被装在哪儿。 */
  | { type: 'close' }

interface KeyEventLike {
  key: string
  metaKey?: boolean
  ctrlKey?: boolean
  shiftKey?: boolean
  /** 焦点在输入框 / contenteditable 里。这一档必须传准，否则整套键位会跟打字抢焦点。 */
  editing?: boolean
}

interface IntentContext {
  /** 选中了哪一条；没有选区时 `append-after` 与 `delete` 无从下手。 */
  selection: string | null
}

/** ⌘（mac）与 Ctrl（别的系统）算同一个修饰键：这部桌面跑在 mac 上，但别拿去难为一个 Linux 用户。 */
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

  if (event.editing) {
    // 打字中：只让出 Esc 与那对撤销键（其余留给输入框）
    // ⚠️ 这里的 Esc **只**退编辑、不关窗：作者正在打的那半句比"有没有按错"更要紧。
    //  拦下容器那一路（Radix 在 document 上收 Esc）是 `OutlineCanvas` 那句 `stopPropagation` 的事，
    //  不在这一层判 —— 这一层只把键翻成意图。与 `hooks/useEscapeClose.ts` 那条"谁在最上面谁收 Esc"一致：
    //  正在输入的格子就是最上面那一个。
    if (event.key === 'Escape') return { type: 'blur' }
    return null
  }

  if (mod && event.key === '0') return { type: 'reset-zoom' }
  if (mod && event.key === '1') return { type: 'auto-layout' }
  if (mod && event.key === 'Enter') return { type: 'new-volume' }

  switch (event.key) {
    case 'Tab':
      return ctx.selection ? { type: 'append-after' } : null
    case 'Enter':
      return { type: 'append-end' }
    case 'Delete':
    case 'Backspace':
      return ctx.selection ? { type: 'delete' } : null
    case 'Escape':
      // 没在打字 ⇒ Esc 收起画布（弹窗形态下这是最省事的那条出路；容器把 Radix 的 Esc 让了过来）
      return { type: 'close' }
    default:
      return null
  }
}
