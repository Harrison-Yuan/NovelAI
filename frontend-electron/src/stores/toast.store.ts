import { create } from 'zustand'

export type ToastType = 'success' | 'error' | 'info' | 'warning'

export interface Toast {
  id: string
  message: string
  type: ToastType
  duration?: number
}

interface ToastState {
  toasts: Toast[]
  addToast: (message: string, type?: Toast['type'], duration?: number) => void
  removeToast: (id: string) => void
  clearToasts: () => void
}

export const useToastStore = create<ToastState>((set) => ({
  toasts: [],
  
  addToast: (message, type = 'info', duration = 3000) => {
    const id = `toast-${Date.now()}-${Math.random().toString(36).substr(2, 9)}`
    const toast: Toast = { id, message, type, duration }
    set((state) => ({ toasts: [...state.toasts, toast] }))
    return id
  },
  
  removeToast: (id) => {
    set((state) => ({ toasts: state.toasts.filter((t) => t.id !== id) }))
  },
  
  clearToasts: () => {
    set({ toasts: [] })
  },
}))

// 便捷方法
export const toast = {
  success: (message: string, duration?: number) => 
    useToastStore.getState().addToast(message, 'success', duration),
  error: (message: string, duration?: number) => 
    useToastStore.getState().addToast(message, 'error', duration || 5000), // 错误提示显示更久
  warning: (message: string, duration?: number) => 
    useToastStore.getState().addToast(message, 'warning', duration),
  info: (message: string, duration?: number) => 
    useToastStore.getState().addToast(message, 'info', duration),
}

