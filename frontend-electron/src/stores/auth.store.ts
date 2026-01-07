import { create } from 'zustand'
import { persist } from 'zustand/middleware'

interface AuthState {
  token: string | null
  refreshToken: string | null
  userId: string | number | null  // 支持 Casdoor 的 string ID 和原有的 number ID
  name: string | null
  email: string | null

  setAuth: (token: string, userId: string | number, name: string, email: string, refreshToken?: string) => void
  setToken: (token: string, refreshToken?: string) => void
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
        refreshToken: null,
        userId: null,
        name: null,
        email: null,

        setAuth: (token, userId, name, email, refreshToken) => {
          if (import.meta.env.DEV) {
            console.log('🔐 setAuth called:', { token: token ? token.substring(0, 20) + '...' : null, userId, name, email, hasRefreshToken: !!refreshToken })
          }
          // 保存 access_token
          localStorage.setItem('authToken', token)
          // 保存 refresh_token（如果提供）
          if (refreshToken) {
            localStorage.setItem('refresh_token', refreshToken)
          }
          // 更新状态
          set({ token, userId, name, email, refreshToken: refreshToken || null })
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

        setToken: (token, refreshToken) => {
          if (import.meta.env.DEV) {
            console.log('🔐 setToken called:', { token: token ? token.substring(0, 20) + '...' : null, hasRefreshToken: !!refreshToken })
          }
          localStorage.setItem('authToken', token)
          if (refreshToken) {
            localStorage.setItem('refreshToken', refreshToken)
          }
          set({ token, refreshToken: refreshToken || get().refreshToken })
        },

        clearAuth: () => {
          if (import.meta.env.DEV) {
            console.log('🔐 clearAuth called: 清除所有认证信息')
          }
          // 清除所有认证相关的 localStorage 项
          localStorage.removeItem('authToken')
          localStorage.removeItem('refresh_token')
          localStorage.removeItem('auth-storage')
          localStorage.removeItem('user')
          // 清除状态
          set({ token: null, refreshToken: null, userId: null, name: null, email: null })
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


