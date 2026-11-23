/**
 * useShortcut — 组件内快捷键注册 hook
 *
 * 通过注册表挂载全局快捷键；组件卸载时自动注销。
 * handler 走 ref 保持最新闭包，注册不随依赖变化重建——组件内无需关心
 * 依赖数组，直接引用当前渲染闭包即可。
 */

import { useEffect, useRef } from 'react'
import { registerShortcut } from './registry'

export interface UseShortcutOptions {
  id: string
  combo: string | string[]
  handler: (e: KeyboardEvent) => void
  /** 输入框/编辑器内不触发（如 ? 需保留给文本输入） */
  skipWhenTyping?: boolean
}

export function useShortcut({ id, combo, handler, skipWhenTyping }: UseShortcutOptions): void {
  const handlerRef = useRef(handler)
  handlerRef.current = handler

  useEffect(() => {
    const unregister = registerShortcut({
      id,
      combo,
      skipWhenTyping,
      handler: (e) => handlerRef.current(e),
    })
    return unregister
  }, [id, combo, skipWhenTyping])
}
