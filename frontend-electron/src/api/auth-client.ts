import axios, { AxiosInstance, AxiosError } from 'axios'
import { useAuthStore } from '@/stores/auth.store'
import { toast } from '@/stores/toast.store'
import { handleApiError } from '@/api/error-handler'

/**
 * 认证服务 API 客户端
 * 统一通过 backend 服务访问认证接口（backend 会转发到 auth-service）
 * 所有登录、注册、微信登录等认证相关接口都使用此客户端
 */

// 认证服务 API 配置
// 统一使用 backend 服务地址（backend 会转发到 auth-service）
const AUTH_API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8888'

// 创建认证服务专用的 axios 实例
export const authClient: AxiosInstance = axios.create({
  baseURL: AUTH_API_BASE_URL,
  timeout: 30000,
  headers: {
    'Content-Type': 'application/json',
  },
})

// 请求拦截器
authClient.interceptors.request.use(
  (config) => {
    // 优先从 authStore 获取 token（与 UserMenu 保持一致）
    // 如果 store 中没有，再从 localStorage 读取（兼容旧代码）
    let token: string | null = useAuthStore.getState().token
    
    // 如果 store 中没有 token，尝试从 localStorage 读取
    if (!token) {
      token = localStorage.getItem('authToken')
    }
    
    if (token) {
      config.headers.Authorization = `Bearer ${token}`
      if (import.meta.env.DEV) {
        console.log('🔑 认证 API 请求携带 token:', token.substring(0, 20) + '...')
      }
    }
    
    return config
  },
  (error) => {
    return Promise.reject(error)
  }
)

// 定义后端错误响应接口
interface ApiErrorResponse {
  success: false
  message: string
  detail?: string
  data?: unknown
}

// 响应拦截器
authClient.interceptors.response.use(
  (response) => {
    return response
  },
  async (error: AxiosError<ApiErrorResponse>) => {
    // 提取后端返回的错误信息
    const errorData = error.response?.data
    const backendMessage = errorData?.detail || errorData?.message
    
    // 处理错误响应
    console.error('❌ 认证 API 请求失败:', {
      url: error.config?.url,
      method: error.config?.method,
      status: error.response?.status,
      message: error.message,
      backendMessage,
      response: error.response?.data
    })

    // 将后端错误信息附加到 error 对象上
    if (backendMessage) {
      (error as any).backendMessage = backendMessage
    }

    if (error.response) {
      switch (error.response.status) {
        case 401:
          // 检查是否是旧格式token错误（需要重新登录获取新格式token）
          // 调试：打印完整的错误信息
          if (import.meta.env.DEV) {
            console.log('🔍 401错误详情 (auth-client):', {
              backendMessage,
              errorData,
              fullResponse: error.response?.data
            })
          }
          
          const isOldTokenFormat = backendMessage && (
            backendMessage.includes('Token格式已过期') ||
            backendMessage.includes('重新登录获取新格式') ||
            backendMessage.includes('用户ID为6位UUID') ||
            backendMessage.includes('格式已过期')
          )
          
          if (isOldTokenFormat) {
            // 旧格式token，自动清除并提示重新登录
            console.warn('🔒 检测到旧格式token，自动清除并提示重新登录', { backendMessage })
            const { useAuthStore } = await import('@/stores/auth.store')
            const clearAuth = useAuthStore.getState().clearAuth
            clearAuth()
            // 强制清除所有可能的存储
            localStorage.removeItem('authToken')
            localStorage.removeItem('auth-storage')
            localStorage.removeItem('user')
            // 等待一下确保清除完成
            await new Promise(resolve => setTimeout(resolve, 100))
            toast.error('Token格式已过期，请重新登录获取新格式的token')
          } else {
            // 其他401错误，显示错误提示但不自动清除
            console.error('🔒 未授权，显示错误提示', { backendMessage })
            toast.error(backendMessage || '登录已过期，请重新登录')
          }
          break
        case 403:
          toast.error(backendMessage || '没有权限访问该资源')
          break
        case 404:
          toast.error(backendMessage || '请求的资源不存在')
          break
        case 400:
          toast.error(backendMessage || '请求参数错误，请检查输入')
          break
        case 500:
          toast.error(backendMessage || '服务器错误，请稍后重试')
          break
        default:
          toast.error(backendMessage || error.message || '请求失败，请重试')
      }
    } else if (error.request) {
      const networkError = `网络连接失败，请检查网络连接`
      console.error('🌐 网络错误，请检查：')
      console.error('  1. 认证服务是否运行在', AUTH_API_BASE_URL)
      console.error('  2. CORS 配置是否正确')
      console.error('  3. 网络连接是否正常')
      toast.error(networkError)
    } else {
      const configError = handleApiError(error) || '请求配置错误'
      console.error('⚙️ 请求配置错误:', error.message)
      toast.error(configError)
    }
    return Promise.reject(error)
  }
)

export default authClient

