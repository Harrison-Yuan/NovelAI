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
    (set, get) => ({
      token: null,
      userId: null,
      name: null,
      email: null,
      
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
    }),
    {
      name: 'auth-storage',
    }
  )
)

// 开发环境自动设置测试 token
if (import.meta.env.DEV && !useAuthStore.getState().token) {
  console.log('🔧 开发模式：设置测试 token')
  useAuthStore.getState().setAuth(
    'dev_test_token_for_development',
    1,
    'Test User',
    'test@example.com'
  )
}

