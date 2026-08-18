/**
 * 键盘快捷键参考浮层
 *
 * 触发：按 ? 或 ⌘/（Shift+/）随时唤起，Esc / 点击遮罩关闭。
 * 玻璃拟态浮层：分组展示全部全局快捷键（数据源 SHORTCUTS，与注册共用）。
 */

import { useEffect, useMemo } from 'react'
import { Keyboard } from 'lucide-react'
import { SHORTCUTS, SHORTCUT_GROUPS } from '@/constants/shortcuts'

interface KeyboardShortcutsDialogProps {
  open: boolean
  onClose: () => void
}

export function KeyboardShortcutsDialog({ open, onClose }: KeyboardShortcutsDialogProps) {
  // 按 SHORTCUT_GROUPS 顺序分组，自动跟随清单
  const groups = useMemo(
    () =>
      SHORTCUT_GROUPS.map((g) => ({
        title: g,
        items: SHORTCUTS.filter((s) => s.group === g),
      })).filter((g) => g.items.length > 0),
    []
  )

  // Esc 关闭（注册表分发，此处仅内部兜底）
  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, onClose])

  if (!open) return null

  return (
    <div
      className="fixed inset-0 z-[100] flex items-center justify-center bg-black/25 backdrop-blur-sm"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose()
      }}
    >
      <div
        className="w-[460px] max-h-[70vh] overflow-y-auto rounded-2xl border border-white/60 dark:border-white/10 bg-white/85 dark:bg-[#1c1c1e]/85 backdrop-blur-xl shadow-apple"
        style={{ animation: 'shortcut-in 160ms cubic-bezier(0.16, 1, 0.3, 1)' }}
      >
        {/* 头部 */}
        <div className="flex items-center gap-2.5 px-5 pt-4 pb-3 border-b border-line-1">
          <span className="flex items-center justify-center w-8 h-8 rounded-lg bg-gradient-to-br from-purple-500 to-indigo-600 text-white">
            <Keyboard className="w-4 h-4" />
          </span>
          <div>
            <h2 className="text-sm font-semibold text-ink-primary">键盘快捷键</h2>
            <p className="text-[11px] text-ink-tertiary">按 ? 或 ⌘/ 随时唤起 · Esc 关闭</p>
          </div>
        </div>

        {/* 分组列表 */}
        <div className="px-5 py-4 space-y-5">
          {groups.map((group) => (
            <div key={group.title}>
              <div className="text-[11px] font-medium text-ink-tertiary tracking-wide mb-2">
                {group.title}
              </div>
              <div className="space-y-1">
                {group.items.map((item) => (
                  <div
                    key={item.id}
                    className="flex items-center justify-between gap-4 px-2.5 py-1.5 rounded-lg hover:bg-surface-2 transition-colors"
                  >
                    <span className="text-[13px] text-ink-primary">{item.label}</span>
                    <span className="flex items-center gap-1">
                      {item.keys.map((k, i) => (
                        <kbd
                          key={i}
                          className="min-w-[22px] h-[22px] px-1.5 inline-flex items-center justify-center rounded-md border border-line-2 bg-surface-1 text-[11px] font-medium text-ink-primary shadow-[0_1px_0_rgba(0,0,0,0.06)]"
                        >
                          {k}
                        </kbd>
                      ))}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      </div>

      <style>{`
        @keyframes shortcut-in {
          from { opacity: 0; transform: translateY(8px) scale(0.98); }
          to { opacity: 1; transform: translateY(0) scale(1); }
        }
      `}</style>
    </div>
  )
}

export default KeyboardShortcutsDialog
