import { create } from 'zustand'
import { persist } from 'zustand/middleware'

interface AuthState {
  token: string | null
  userId: number | null
  name: string | null
  email: string | null
  
  setAuth: (token: string, userId: number, name: string, email: string) => void
  clearAuth: () => void
  isAuthenticated: () => boolean
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set, get) => {
      // 🔴 生产模式：禁用自动测试 token
      // 如需开发模式，将下面的 false 改为 import.meta.env.DEV
      const isDev = import.meta.env.DEV
      const initialToken = isDev ? 'dev_test_token_for_development' : null
      
      if (isDev && initialToken) {
        localStorage.setItem('authToken', initialToken)
        console.log('🔧 开发模式：初始化时设置测试 token')
      }
      
      return {
        token: initialToken,
        userId: isDev ? 1 : null,
        name: isDev ? 'Test User' : null,
        email: isDev ? 'test@example.com' : null,
        
        setAuth: (token, userId, name, email) => {
          set({ token, userId, name, email })
          localStorage.setItem('authToken', token)
        },
        
        clearAuth: () => {
          set({ token: null, userId: null, name: null, email: null })
          localStorage.removeItem('authToken')
        },
        
        isAuthenticated: () => {
          const state = get()
          return !!state.token
        },
      }
    },
    {
      name: 'auth-storage',
    }
  )
)

// 开发环境：验证 token 已设置
if (import.meta.env.DEV) {
  setTimeout(() => {
    const currentToken = localStorage.getItem('authToken')
    const storeToken = useAuthStore.getState().token
    console.log('🔧 开发模式：token 验证', {
      localStorage: currentToken ? currentToken.substring(0, 20) + '...' : 'null',
      store: storeToken ? storeToken.substring(0, 20) + '...' : 'null',
    })
  }, 100)
}

