/**
 * 右键菜单组件
 */

import React, { useEffect, useRef } from 'react'

interface ContextMenuItem {
  label: string
  onClick: () => void
  danger?: boolean
  icon?: React.ReactNode
}

interface ContextMenuProps {
  x: number
  y: number
  items: ContextMenuItem[]
  onClose: () => void
}

export function ContextMenu({ x, y, items, onClose }: ContextMenuProps) {
  const menuRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) {
        onClose()
      }
    }

    const handleEscape = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        onClose()
      }
    }

    document.addEventListener('mousedown', handleClickOutside)
    document.addEventListener('keydown', handleEscape)

    return () => {
      document.removeEventListener('mousedown', handleClickOutside)
      document.removeEventListener('keydown', handleEscape)
    }
  }, [onClose])

  return (
    <div
      ref={menuRef}
      className="fixed bg-surface-1 rounded-lg shadow-apple border border-line-1 py-1 z-50 min-w-[150px] animate-in fade-in-80 zoom-in-95"
      style={{ left: x, top: y }}
    >
      {items.map((item, index) => (
        <button
          key={index}
          className={`w-full px-3 py-1.5 text-left text-[13px] hover:bg-surface-2 flex items-center gap-2 transition-colors ${
            item.danger ? 'text-error' : 'text-ink-primary'
          }`}
          onClick={() => {
            item.onClick()
            onClose()
          }}
        >
          {item.icon && <span className="w-4 h-4">{item.icon}</span>}
          {item.label}
        </button>
      ))}
    </div>
  )
}
