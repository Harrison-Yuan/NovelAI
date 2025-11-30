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
      // 注意：persist 中间件会自动从 'auth-storage' 键恢复状态
      // 这里不手动读取 localStorage，让 persist 中间件处理
      
      return {
        token: null,
        userId: null,
        name: null,
        email: null,
        
        setAuth: (token, userId, name, email) => {
          if (import.meta.env.DEV) {
            console.log('🔐 setAuth called:', { token: token ? token.substring(0, 20) + '...' : null, userId, name, email })
          }
          // 先手动更新 'authToken' 键，以便其他代码（如 auth-client.ts）可以立即读取
          localStorage.setItem('authToken', token)
          // 直接更新状态，persist 中间件会自动将状态同步到 localStorage 的 'auth-storage' 键
          set({ token, userId, name, email })
          // 验证状态已更新
          if (import.meta.env.DEV) {
            setTimeout(() => {
              const currentState = get()
              const localStorageToken = localStorage.getItem('authToken')
              const persistStorage = localStorage.getItem('auth-storage')
              console.log('🔐 setAuth state after update:', {
                storeToken: currentState.token ? currentState.token.substring(0, 20) + '...' : null,
                localStorageToken: localStorageToken ? localStorageToken.substring(0, 20) + '...' : null,
                persistStorage: persistStorage ? 'exists' : null,
                userId: currentState.userId,
                name: currentState.name,
                email: currentState.email
              })
            }, 100) // 增加延迟，确保 persist 中间件完成同步
          }
        },
        
        clearAuth: () => {
          if (import.meta.env.DEV) {
            console.log('🔐 clearAuth called: 清除所有认证信息')
          }
          // 先清除所有相关的 localStorage 项，防止 persist 中间件恢复
          localStorage.removeItem('authToken')
          localStorage.removeItem('auth-storage')
          localStorage.removeItem('user')
          // 然后清除状态，persist 中间件会同步 null 值到 localStorage
          set({ token: null, userId: null, name: null, email: null })
          // 再次强制清除，确保 persist 中间件不会恢复
          setTimeout(() => {
            localStorage.removeItem('authToken')
            localStorage.removeItem('auth-storage')
            localStorage.removeItem('user')
            // 验证清除结果
            if (import.meta.env.DEV) {
              const currentState = get()
              console.log('🔐 clearAuth 清除后验证:', {
                storeToken: currentState.token,
                localStorageToken: localStorage.getItem('authToken'),
                persistStorage: localStorage.getItem('auth-storage'),
                userId: currentState.userId,
                name: currentState.name,
                email: currentState.email
              })
            }
          }, 50)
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


