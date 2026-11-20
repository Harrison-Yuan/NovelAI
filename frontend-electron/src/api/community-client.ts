import axios, { AxiosInstance, AxiosError } from 'axios'
import { toast } from '@/stores/toast.store'
import { handleApiError } from '@/api/error-handler'
import { useAuthStore } from '@/stores/auth.store'

/**
 * 圈子（社区）API 客户端
 * 圈子为线上服务：请求线上后端（社区数据在云端），与本地作品数据隔离。
 */
const COMMUNITY_API_BASE_URL =
  import.meta.env.VITE_COMMUNITY_API_BASE_URL || 'https://auth.cosvast.com'

export const communityClient: AxiosInstance = axios.create({
  baseURL: COMMUNITY_API_BASE_URL,
  timeout: 30000,
  headers: {
    'Content-Type': 'application/json',
  },
})

// 请求拦截器：注入登录 token
communityClient.interceptors.request.use(
  (config) => {
    let token: string | null = useAuthStore.getState().token
    if (!token) {
      token = localStorage.getItem('authToken')
    }
    if (token) {
      config.headers.Authorization = `Bearer ${token.trim()}`
    }
    return config
  },
  (error) => {
    return Promise.reject(error)
  }
)

interface ApiErrorResponse {
  success: false
  message: string
  detail?: string
  data?: unknown
}

// 响应拦截器：错误提示 + 401 刷新重试
communityClient.interceptors.response.use(
  (response) => {
    return response
  },
  async (error: AxiosError<ApiErrorResponse>) => {
    const errorData = error.response?.data
    const backendMessage = errorData?.detail || errorData?.message
    if (backendMessage) {
      ;(error as any).backendMessage = backendMessage
    }

    if (error.response?.status === 401) {
      const originalRequest = error.config
      if (originalRequest && !(originalRequest as any)._retry) {
        ;(originalRequest as any)._retry = true
        try {
          const { tokenRefreshManager } = await import('@/utils/tokenRefreshManager')
          // force：401 说明手上这枚不被服务端认了，主进程的缓存救不了，必须真轮换
          const newToken = await tokenRefreshManager.refreshToken(true)
          originalRequest.headers.Authorization = `Bearer ${newToken}`
          return communityClient.request(originalRequest)
        } catch (refreshError: any) {
          if (refreshError?.status === 401 || refreshError?.status === 403) {
            useAuthStore.getState().clearAuth()
            toast.error('登录已过期，请重新登录')
          } else {
            console.warn('⚠️ Token 刷新失败（非令牌失效），保留会话待下次重试')
          }
        }
      } else {
        toast.error(backendMessage || '登录已过期，请重新登录')
      }
    } else if (error.response) {
      switch (error.response.status) {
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
      console.error('🌐 圈子接口网络错误，请检查线上服务是否可用:', COMMUNITY_API_BASE_URL)
      toast.error('网络连接失败，请检查网络连接')
    } else {
      const configError = handleApiError(error) || '请求配置错误'
      toast.error(configError)
    }
    return Promise.reject(error)
  }
)

export default communityClient
