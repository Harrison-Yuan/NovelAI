import axios, { AxiosInstance, AxiosError } from 'axios'
import { toast } from '@/stores/toast.store'
import { handleApiError } from '@/api/error-handler'
import { useAuthStore } from '@/stores/auth.store'

// API 配置
export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:18888'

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

    // 「未打开项目」→ 用本窗口当前的作品重新打开；只有只读请求才重放。
    //
    // 两处收紧都是必要的：
    // 1) 路径来自本窗口内存（lastOpenedProjectPath 已不再落盘）。它以前是 localStorage
    //    里的持久值：同一应用的窗口共享一份，A 窗口的"上次打开"会替 B 窗口决定后端
    //    当前作品；作品被移走/删除之后，它更会变成一次必然失败的 /open。
    // 2) 写请求不重放。重放一次 POST /chapters/save 等于同一份正文写两遍，
    //    和安全中间件"异常时把整个请求再跑一遍"是同一个错。
    if (error.response?.status === 400 && backendMessage === '未打开项目') {
      const config = error.config as any
      const method = (config?.method || '').toLowerCase()
      const readOnly = method === 'get' || method === 'head'

      if (config && !config._reopened) {
        config._reopened = true // 一次请求最多自愈一轮，避免"重开→仍失败→再重开"打转
        try {
          const { useNovelStore } = await import('@/stores/novel.store')
          const path = useNovelStore.getState().lastOpenedProjectPath
          if (path) {
            const reopened = await apiClient.post('/api/project/open', { project_path: path })
            if (reopened.data?.success && readOnly) {
              return apiClient.request(config)
            }
          }
        } catch (recoverError: any) {
          // 恢复失败不另报错：原始错误照样往上抛，"项目目录不存在"这类信息该让用户看见
          console.warn('⚠️ 自动重新打开作品失败:', recoverError?.message || recoverError)
        }
      }
    }

    if (error.response) {
      switch (error.response.status) {
        case 401:
          // 401 → 自动刷新 token 并重试一次；刷新失败则清除会话提示重新登录
          {
            const originalRequest = error.config

            if (originalRequest && !(originalRequest as any)._retry) {
              ;(originalRequest as any)._retry = true
              try {
                const { tokenRefreshManager } = await import('@/utils/tokenRefreshManager')
                const newToken = await tokenRefreshManager.refreshToken()
                originalRequest.headers.Authorization = `Bearer ${newToken}`
                return apiClient.request(originalRequest)
              } catch (refreshError: any) {
                console.error('❌ Token 刷新失败:', refreshError)
                // 仅 refresh token 明确失效（401/403）才清除会话；
                // 网络错误 / 5xx 保留会话，避免误杀仍有效的登录态
                if (refreshError?.status === 401 || refreshError?.status === 403) {
                  const clearAuth = useAuthStore.getState().clearAuth
                  clearAuth()
                  toast.error('登录已过期，请重新登录')
                } else {
                  console.warn(
                    '⚠️ Token 刷新失败（非令牌失效），保留会话待下次重试:',
                    refreshError?.message
                  )
                }
              }
            } else {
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

