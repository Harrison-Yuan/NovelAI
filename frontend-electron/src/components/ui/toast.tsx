import { useEffect, useState } from 'react'
import { X, CheckCircle2, AlertCircle, Info, XCircle } from 'lucide-react'
import { useToastStore } from '@/stores/toast.store'
import type { Toast, ToastType } from '@/stores/toast.store'

const ToastIcon = ({ type }: { type: ToastType }) => {
  const iconClass = 'w-5 h-5'
  switch (type) {
    case 'success':
      return <CheckCircle2 className={`${iconClass} text-green-500`} />
    case 'error':
      return <XCircle className={`${iconClass} text-red-500`} />
    case 'warning':
      return <AlertCircle className={`${iconClass} text-yellow-500`} />
    case 'info':
      return <Info className={`${iconClass} text-blue-500`} />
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

  const bgColorMap: Record<ToastType, string> = {
    success: 'bg-green-50 border-green-200',
    error: 'bg-red-50 border-red-200',
    warning: 'bg-yellow-50 border-yellow-200',
    info: 'bg-blue-50 border-blue-200',
  }
  const bgColor = bgColorMap[toast.type]

  const textColorMap: Record<ToastType, string> = {
    success: 'text-green-800',
    error: 'text-red-800',
    warning: 'text-yellow-800',
    info: 'text-blue-800',
  }
  const textColor = textColorMap[toast.type]

  return (
    <div
      className={`
        ${bgColor} ${textColor}
        border rounded-lg shadow-lg p-4 min-w-[300px] max-w-[500px]
        flex items-start gap-3
        transition-all duration-300 ease-in-out
        ${isVisible ? 'opacity-100 translate-y-0' : 'opacity-0 translate-y-2'}
      `}
    >
      <ToastIcon type={toast.type} />
      <div className="flex-1 text-sm font-medium">{toast.message}</div>
      <button
        onClick={() => {
          setIsVisible(false)
          setTimeout(() => removeToast(toast.id), 300)
        }}
        className="text-gray-400 hover:text-gray-600 transition-colors"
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

