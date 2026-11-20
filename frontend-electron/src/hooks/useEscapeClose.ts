/**
 * Esc 关闭当前右侧容器（驻留面板与浮层共用一份实现）
 *
 * 为什么要挡一层再关：Radix 的弹窗/菜单**也在 document 上收 Esc**，而它用的是
 * `preventDefault`，不是 `stopPropagation` —— 我们这边如果只写一个裸的 window 监听，
 * 在「整体撤回」的确认框里按 Esc，会把背后的面板一起关掉。
 *
 * 判据就一句话：**谁在最上面，谁收这次 Esc。** 这里用"文档里有没有开着的 Radix 浮层"
 * 来表达它 —— 那是"上面还有东西"在当前代码里的可观测等价物。
 * （仓里还没有统一的 escape 栈；真长到三四种浮层都各收各的时候，再抽也不迟。）
 */
import { useEffect } from 'react'

/** 有这些东西开着时，Esc 归它们，不归右侧面板 */
const OVERLAY_SELECTOR = '[role="dialog"],[role="alertdialog"],[role="menu"],[role="listbox"]'

export function useEscapeClose(onClose: () => void, enabled = true): void {
  useEffect(() => {
    if (!enabled) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return
      if (document.querySelector(OVERLAY_SELECTOR)) return
      onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose, enabled])
}
