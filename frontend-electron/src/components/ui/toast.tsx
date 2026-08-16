import { useEffect, useState } from 'react'
import { X, CheckCircle2, AlertCircle, Info, XCircle } from 'lucide-react'
import { useToastStore } from '@/stores/toast.store'
import type { Toast, ToastType } from '@/stores/toast.store'

const ToastIcon = ({ type }: { type: ToastType }) => {
  const iconClass = 'w-5 h-5 shrink-0'
  const colorMap: Record<ToastType, string> = {
    success: 'text-[#34c759]',
    error: 'text-[#ff3b30]',
    warning: 'text-[#ff9500]',
    info: 'text-[#0a84ff]',
  }
  switch (type) {
    case 'success':
      return <CheckCircle2 className={`${iconClass} ${colorMap.success}`} />
    case 'error':
      return <XCircle className={`${iconClass} ${colorMap.error}`} />
    case 'warning':
      return <AlertCircle className={`${iconClass} ${colorMap.warning}`} />
    case 'info':
      return <Info className={`${iconClass} ${colorMap.info}`} />
  }
}

const ToastItem = ({ toast }: { toast: Toast }) => {
  const removeToast = useToastStore((state: { removeToast: (id: string) => void }) => state.removeToast)
  const [isVisible, setIsVisible] = useState(false)

  useEffect(() => {
    // 触发进入动画
    setTimeout(() => setIsVisible(true), 10)

    // 自动移除
    if (toast.duration !== 0) {
      const timer = setTimeout(() => {
        setIsVisible(false)
        setTimeout(() => removeToast(toast.id), 300) // 等待动画完成
      }, toast.duration || 3000)

      return () => clearTimeout(timer)
    }
  }, [toast.id, toast.duration, removeToast])

  return (
    <div
      className={`
        bg-surface-1 border-line-1 text-ink-primary
        border rounded-xl shadow-apple p-3.5 min-w-[280px] max-w-[420px]
        flex items-start gap-3
        transition-all duration-300 ease-in-out
        ${isVisible ? 'opacity-100 translate-y-0' : 'opacity-0 translate-y-2'}
      `}
    >
      <ToastIcon type={toast.type} />
      <div className="flex-1 text-[13px] font-medium leading-relaxed">{toast.message}</div>
      <button
        onClick={() => {
          setIsVisible(false)
          setTimeout(() => removeToast(toast.id), 300)
        }}
        className="text-ink-tertiary hover:text-ink-primary transition-colors"
      >
        <X className="w-4 h-4" />
      </button>
    </div>
  )
}

export function ToastContainer() {
  const toasts = useToastStore((state: { toasts: Toast[] }) => state.toasts)

  if (toasts.length === 0) return null

  return (
    <div className="fixed top-4 right-4 z-[9999] flex flex-col gap-2 pointer-events-none">
      {toasts.map((toast: Toast) => (
        <div key={toast.id} className="pointer-events-auto">
          <ToastItem toast={toast} />
        </div>
      ))}
    </div>
  )
}

