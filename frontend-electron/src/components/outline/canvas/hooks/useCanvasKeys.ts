/**
 * 视图层 · 键盘：把一次按键交给引擎层翻译，再按翻出来的意图做事
 *
 * ⚠️ **只有翻得出意图的那些键才吞事件**（`preventDefault`）。
 * 翻不出的一律留给浏览器 —— 这是 `Tab` 能在输入框里跳格、中文输入法能选词的唯一理由。
 *
 * 两条与"一次按键只能有一个主人"有关的做法，各自挡一种真出过的错：
 *
 * · `case 'blur'` 那一段里的 `stopPropagation()`：打字中按 Esc 只该退编辑。
 *   弹窗容器那一路在 `document` 上听 Esc（React 的根容器在它下面），
 *   而那一格的提交**只发生在 `onBlur`**、组件被卸载时不会补发 ——
 *   少了这一句，一次关窗就把用户正在敲的半句吃掉。
 * · `case 'close'` 只在调用方接了 `onRequestClose` 时才走：
 *   没接还把 Esc 吞掉，就会得到一个"按了没反应"的键 —— 那比这个键不存在还难查。
 */
import { useCallback } from 'react'

import type { CanvasStore, WritePatch } from '../store/canvasStore.ts'
import { intentOf } from '../engine/canvasShortcuts.ts'
import { clampScale } from '../engine/viewportMath.ts'
import type { CanvasActions } from './useCanvasActions.ts'

interface CanvasKeysArgs {
  store: CanvasStore
  actions: CanvasActions
  /** 撤销与重做也要落盘（发的是那一条命令的反向补丁），所以这条通路必须递进来。 */
  write?: WritePatch
  /** 焦点在不在某一格里。由根组件那只 ref 提供（`NodeField` 的 focus/blur 写它）。 */
  editingRef: { current: boolean }
  onRequestClose?: () => void
}

export function useCanvasKeys(args: CanvasKeysArgs) {
  const { store, actions, write, editingRef, onRequestClose } = args

  return useCallback(
    (event: React.KeyboardEvent) => {
      const target = event.target as HTMLElement
      const state = store.getState()
      const intent = intentOf(
        {
          key: event.key,
          metaKey: event.metaKey,
          ctrlKey: event.ctrlKey,
          shiftKey: event.shiftKey,
          editing: editingRef.current || target.isContentEditable === true,
        },
        { selection: state.selection }
      )
      if (!intent) return
      // 没接"收屏"这一件事 ⇒ 这次 Esc 不该被画布拿走（拿走了就是一次静默失灵）
      if (intent.type === 'close' && !onRequestClose) return
      // 翻得出意图才吞事件；翻不出（打字中的那一大片）一律留给浏览器 —— 输入法与 Tab 的命门
      event.preventDefault()
      switch (intent.type) {
        case 'append-after':
          actions.appendSequence(state, state.selection)
          break
        case 'append-end':
          actions.appendSequence(state, null)
          break
        case 'new-lane':
          actions.addLane()
          break
        case 'delete':
          actions.removeSelected(state)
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
    [store, actions, write, editingRef, onRequestClose]
  )
}
