import axios, { AxiosInstance, AxiosError } from 'axios'
import { toast } from '@/stores/toast.store'
import { handleApiError } from '@/api/error-handler'
import { useAuthStore } from '@/stores/auth.store'

// API 配置
const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8888'

// 创建 axios 实例
export const apiClient: AxiosInstance = axios.create({
  baseURL: API_BASE_URL,
  timeout: 30000,
  headers: {
    'Content-Type': 'application/json',
  },
})

// 请求拦截器
apiClient.interceptors.request.use(
  (config) => {
    // 优先从 authStore 获取 token（确保使用最新的 token）
    // 如果 store 中没有，再从 localStorage 读取（兼容旧代码）
    let token: string | null = useAuthStore.getState().token

    // 如果 store 中没有 token，尝试从 localStorage 读取
    if (!token) {
      token = localStorage.getItem('authToken')
    }

    if (token) {
      // 确保 token 格式正确（去除可能的空格）
      token = token.trim()
      config.headers.Authorization = `Bearer ${token}`
      if (import.meta.env.DEV) {
        console.log('🔑 API 请求携带 token:', {
          url: config.url,
          method: config.method,
          tokenPreview: token.substring(0, 20) + '...',
          tokenLength: token.length,
          headerValue: `Bearer ${token.substring(0, 20)}...`
        })
      }
    } else {
      if (import.meta.env.DEV) {
        console.warn('⚠️ API 请求未携带 token:', {
          url: config.url,
          method: config.method,
          storeToken: useAuthStore.getState().token,
          localStorageToken: localStorage.getItem('authToken')
        })
      }
    }

    // 如果是 FormData，删除 Content-Type 头，让 axios 自动处理 multipart/form-data
    if (config.data instanceof FormData) {
      delete config.headers['Content-Type']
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
apiClient.interceptors.response.use(
  (response) => {
    return response
  },
  async (error: AxiosError<ApiErrorResponse>) => {
    // 提取后端返回的错误信息
    const errorData = error.response?.data
    const backendMessage = errorData?.detail || errorData?.message

    // 处理错误响应
    console.error('❌ API 请求失败:', {
      url: error.config?.url,
      method: error.config?.method,
      status: error.response?.status,
      message: error.message,
      backendMessage,
      response: error.response?.data,
      requestHeaders: error.config?.headers,
      // 检查 Authorization 头是否正确设置
      hasAuthHeader: !!error.config?.headers?.Authorization,
      authHeaderPreview: error.config?.headers?.Authorization
        ? (typeof error.config.headers.Authorization === 'string'
          ? error.config.headers.Authorization.substring(0, 30) + '...'
          : String(error.config.headers.Authorization))
        : 'missing'
    })

    // 将后端错误信息附加到 error 对象上，方便前端组件使用
    if (backendMessage) {
      (error as any).backendMessage = backendMessage
    }

    // 处理"未打开项目"错误 - 自动重新打开项目
    if (error.response?.status === 400 && backendMessage === '未打开项目') {
      console.warn('⚠️ 检测到"未打开项目"错误，尝试自动恢复...')

      try {
        const { useNovelStore } = await import('@/stores/novel.store')
        const { lastOpenedProjectPath } = useNovelStore.getState()

        if (lastOpenedProjectPath) {
          console.log('🔄 自动重新打开项目:', lastOpenedProjectPath)

          // 重新打开项目
          const reopenResponse = await apiClient.post('/api/project/open', {
            project_path: lastOpenedProjectPath
          })

          if (reopenResponse.data.success) {
            console.log('✅ 项目已自动重新打开')

            // 重试原始请求
            if (error.config) {
              console.log('🔄 重试原始请求...')
              return apiClient.request(error.config)
            }
          }
        } else {
          console.warn('⚠️ 没有保存的项目路径，无法自动恢复')
        }
      } catch (retryError) {
        console.error('❌ 自动恢复失败:', retryError)
      }
    }

    if (error.response) {
      switch (error.response.status) {
        case 401:
          // 检查是否是旧格式token错误（需要重新登录获取新格式token）
          if (import.meta.env.DEV) {
            console.log('🔍 401错误详情:', {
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
            localStorage.removeItem('authToken')
            localStorage.removeItem('auth-storage')
            localStorage.removeItem('user')
            await new Promise(resolve => setTimeout(resolve, 100))
            toast.error('Token格式已过期，请重新登录获取新格式的token')
          } else {
            // 🔥 新增：尝试自动刷新 Token
            const originalRequest = error.config

            // 如果请求已经重试过，不再重试
            if (originalRequest && !(originalRequest as any)._retry) {
              (originalRequest as any)._retry = true

              try {
                console.log('🔄 尝试自动刷新 Token...')

                // 动态导入 tokenRefreshManager
                const { tokenRefreshManager } = await import('@/utils/tokenRefreshManager')

                // 刷新 Token
                const newToken = await tokenRefreshManager.refreshToken()

                console.log('✅ Token 刷新成功，重试原请求')

                // 更新原请求的 Token
                originalRequest.headers.Authorization = `Bearer ${newToken}`

                // 重试原请求
                return apiClient.request(originalRequest)
              } catch (refreshError) {
                // 刷新失败，清除认证信息并提示登录
                console.error('❌ Token 刷新失败:', refreshError)

                const { useAuthStore } = await import('@/stores/auth.store')
                const clearAuth = useAuthStore.getState().clearAuth
                clearAuth()

                toast.error('登录已过期，请重新登录')

                // 可选：跳转到登录页
                // window.location.href = '/login'
              }
            } else {
              // 已经重试过，显示错误提示
              console.error('🔒 Token 刷新后仍然未授权', { backendMessage })
              toast.error(backendMessage || '登录已过期，请重新登录')
            }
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
      console.error('  1. 后端服务是否运行在', API_BASE_URL)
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

export default apiClient

