/**
 * 视图层 · 键盘：把一次按键交给引擎层翻译，再按翻出来的意图做事
 *
 * ⚠️ **只有翻得出意图的那些键才吞事件**（`preventDefault`）。
 * 翻不出的一律留给浏览器 —— 这是 `Tab` 能在输入框里跳格、中文输入法能选词的唯一理由。
 *
 * 四条与"一次按键只能有一个主人"有关的做法，各自挡一种真出过的错：
 *
 * · `case 'blur'` 那一段里的 `stopPropagation()`：打字中按 Esc 只该退编辑。
 *   弹窗容器那一路在 `document` 上听 Esc（React 的根容器在它下面），
 *   而那一格的提交**只发生在 `onBlur`**、组件被卸载时不会补发 ——
 *   少了这一句，一次关窗就把用户正在敲的半句吃掉。
 * · `case 'close'` / `case 'search'` 只在调用方接了那件事时才走：
 *   没接还把键吞掉，就会得到一个"按了没反应"的键 —— 那比这个键不存在还难查。
 * · **新建与删除不在这里做**：那三枚鼠标入口（工具条、卡片上的两枚就近动作、空画布那个起点）
 *   与键盘用的是**同一只**回调（props 里那 `onCreate*` / `onDelete`）。
 *   在这里另写一遍 `actions.appendSequence(...)`，"新建之后滚不滚、进不进编辑"就有两份规矩。
 * · **"在打字"认的不只是 contenteditable**：查找框是一只 `<input>`，
 *   漏了它就会发生在查找框里按 `Tab` 凭空多出一条记录 —— 那既是数据事故又是"我明明在打字"。
 */
import { useCallback } from 'react'

import type { CanvasStore, WritePatch } from '../store/canvasStore.ts'
import { intentOf } from '../engine/canvasShortcuts.ts'
import { clampScale } from '../engine/viewportMath.ts'
import type { CanvasActions } from './useCanvasActions.ts'
import type { CanvasNavigate } from './useCanvasNavigate.ts'

/** 焦点在不在一个"能打字的东西"里。`isContentEditable` 认不到 `<input>`，而查找框就是一只 input。 */
function isTypingTarget(el: HTMLElement): boolean {
  if (el.isContentEditable) return true
  const tag = el.tagName
  return tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || el.getAttribute('role') === 'textbox'
}

interface CanvasKeysArgs {
  store: CanvasStore
  actions: CanvasActions
  /** 撤销与重做也要落盘（发的是那一条命令的反向补丁），所以这条通路必须递进来。 */
  write?: WritePatch
  /** 焦点在不在某一格里。由根组件那只 ref 提供（`NodeField` 的 focus/blur 写它）。 */
  editingRef: { current: boolean }
  /** 方向键逐条走 + 到位之后滚到可见。 */
  navigate: CanvasNavigate
  /** 那几枚鼠标入口与键盘共用的**同一只**新建回调。 */
  onAddEvent: () => void
  onAddGroup: () => void
  /** 删**当前选区**（一条或一批）：键盘不该自己再判"选中了几条"（那会多出第二份规矩）。 */
  onDelete: () => void
  /** 复制 / 粘贴：剪贴板住在视图层，这里只调回调。没接 ⇒ 不吞那个键。 */
  onCopy?: () => void
  onPaste?: () => void
  /** `⌥` + 方向键：把选中的那几张挪一点。没接 ⇒ 不吞那几键。 */
  onNudge?: (dx: number, dy: number) => void
  /** 没接 ⇒ `⌘F` 不吞事件（与 `onRequestClose` 同一个理由）。 */
  onOpenSearch?: () => void
  /** 没接 ⇒ `⌘2` 不吞事件（同上：不接管一个做不到的动作）。 */
  onFitView?: () => void
  onRequestClose?: () => void
}

export function useCanvasKeys(args: CanvasKeysArgs) {
  const {
    store, actions, write, editingRef, navigate, onAddEvent, onAddGroup, onDelete, onCopy, onPaste,
    onNudge, onOpenSearch, onFitView, onRequestClose,
  } = args

  return useCallback(
    (event: React.KeyboardEvent) => {
      const target = event.target as HTMLElement
      const state = store.getState()
      // 键盘只认**主选区**（最后一个被选中的那一条）：多选时"删"不替一批数据做主
      const primary = store.primarySelection()
      const intent = intentOf(
        {
          key: event.key,
          metaKey: event.metaKey,
          ctrlKey: event.ctrlKey,
          shiftKey: event.shiftKey,
          altKey: event.altKey,
          editing: editingRef.current || isTypingTarget(target),
        },
        { selection: primary }
      )
      if (!intent) return
      // 没接那一件事 ⇒ 这次按键不该被画布拿走（拿走了就是一次静默失灵）
      if (intent.type === 'close' && !onRequestClose) return
      if (intent.type === 'search' && !onOpenSearch) return
      if (intent.type === 'fit-view' && !onFitView) return
      if (intent.type === 'copy' && !onCopy) return
      if (intent.type === 'paste' && !onPaste) return
      if (intent.type === 'nudge' && !onNudge) return
      // 翻得出意图才吞事件；翻不出（打字中的那一大片）一律留给浏览器 —— 输入法与 Tab 的命门
      event.preventDefault()
      switch (intent.type) {
        case 'append-after':
          onAddEvent()
          break
        case 'append-end':
          onAddEvent()
          break
        case 'new-lane':
          onAddGroup()
          break
        case 'delete':
          onDelete()
          break
        case 'copy':
          onCopy?.()
          break
        case 'paste':
          onPaste?.()
          break
        case 'focus-step':
          navigate.focusStep(intent.direction)
          break
        case 'nudge':
          onNudge?.(intent.dx, intent.dy)
          break
        case 'undo':
          void store.undo(write)
          break
        case 'redo':
          void store.redo(write)
          break
        case 'reset-zoom':
          store.setViewport({ ...state.view.viewport, scale: clampScale(1) })
          break
        case 'auto-layout':
          actions.clearAllPositions(state.view.positions)
          break
        case 'fit-view':
          onFitView?.()
          break
        case 'blur':
          // 打字中按 Esc：退编辑，并且**别让这次按键继续往上冒**。
          event.stopPropagation()
          ;(document.activeElement as HTMLElement | null)?.blur()
          break
        case 'close':
          onRequestClose?.()
          break
      }
    },
    [
      store, actions, write, editingRef, navigate, onAddEvent, onAddGroup, onDelete, onCopy, onPaste,
      onNudge, onOpenSearch, onFitView, onRequestClose,
    ]
  )
}
