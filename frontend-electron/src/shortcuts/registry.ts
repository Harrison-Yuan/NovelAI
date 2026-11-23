/**
 * 快捷键注册表（全局单例）
 *
 * 集中管理应用内所有全局快捷键：
 * - 组件通过 registerShortcut 注册自己的快捷键，卸载时自动注销
 * - 单例 keydown 监听统一分发，杜绝多处 window.addEventListener 重复监听
 * - 输入框/编辑器内默认不触发（保留字符输入），可显式开启
 *
 * combo 语法：cmd / ctrl / mod（跨平台主键）+ shift / alt + 键名
 *   例：'cmd+shift+p'、'esc'、'?'、'cmd+/'
 */

export interface ShortcutRegistration {
  id: string
  combo: string | string[]
  handler: (e: KeyboardEvent) => void
  /** 输入框/编辑器内不触发（如 ? 需保留给文本输入） */
  skipWhenTyping?: boolean
}

interface InternalRegistration {
  id: string
  combo: string[]
  handler: (e: KeyboardEvent) => void
  skipWhenTyping: boolean
}

const registry = new Map<string, InternalRegistration>()
let listening = false

/** 当前按键焦点是否在输入类元素上 */
function isTypingTarget(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false
  const tag = target.tagName
  return tag === 'INPUT' || tag === 'TEXTAREA' || target.isContentEditable
}

/** 匹配单个 combo（'cmd+shift+p'）与键盘事件 */
function matches(combo: string, e: KeyboardEvent): boolean {
  const parts = combo
    .toLowerCase()
    .split('+')
    .map((s) => s.trim())
    .filter(Boolean)
  const wantMod = parts.includes('cmd') || parts.includes('mod') || parts.includes('ctrl')
  const wantShift = parts.includes('shift')
  const wantAlt = parts.includes('alt')
  const key = parts.filter((p) => !['cmd', 'mod', 'ctrl', 'shift', 'alt'].includes(p)).join('+')

  const hasMod = e.metaKey || e.ctrlKey
  if (hasMod !== wantMod) return false
  if (e.shiftKey !== wantShift) return false
  if (e.altKey !== wantAlt) return false

  if (key === 'esc') return e.key === 'Escape'
  if (key === '?') return e.key === '?' || (e.shiftKey && e.key === '/')
  return e.key.toLowerCase() === key
}

/** 统一分发：遍历注册表，命中且不在输入态时执行 */
function dispatch(e: KeyboardEvent): void {
  for (const reg of registry.values()) {
    const hit = reg.combo.some((c) => matches(c, e))
    if (!hit) continue
    if (reg.skipWhenTyping && isTypingTarget(e.target)) continue
    reg.handler(e)
  }
}

function ensureListening(): void {
  if (listening || typeof window === 'undefined') return
  window.addEventListener('keydown', dispatch)
  listening = true
}

/**
 * 注册快捷键，返回注销函数。
 * 同一 id 重复注册时覆盖并警告（便于发现冲突）。
 */
export function registerShortcut(reg: ShortcutRegistration): () => void {
  ensureListening()
  if (registry.has(reg.id)) {
    console.warn(`[shortcuts] 快捷键 id 重复注册，已覆盖: ${reg.id}`)
  }
  registry.set(reg.id, {
    id: reg.id,
    combo: Array.isArray(reg.combo) ? reg.combo : [reg.combo],
    handler: reg.handler,
    skipWhenTyping: !!reg.skipWhenTyping,
  })
  return () => {
    registry.delete(reg.id)
  }
}
