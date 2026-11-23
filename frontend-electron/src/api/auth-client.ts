import axios, { AxiosInstance, AxiosError } from 'axios'
import { useAuthStore } from '@/stores/auth.store'
import { toast } from '@/stores/toast.store'
import { handleApiError } from '@/api/error-handler'
import { API_BASE_URL } from '@/api/client'

/**
 * 认证服务 API 客户端
 * 统一通过 backend 的 `/api/auth/*` 完成登录/注册/微信扫码。
 * 微信扫码依赖服务端配置（`AINOVEL_WECHAT_APP_ID` / `APP_SECRET` 与公网回调域名），
 * 本地后端没配时接口会明确返回"微信登录未配置"，而不是网络错误。
 * 所有登录、注册、微信登录等认证相关接口都使用此客户端
 */

// 认证接口默认跟业务接口同一个后端（`VITE_API_BASE_URL`，默认 18888）。
// 这里原来兜底是 `http://localhost:8887` —— 那个独立认证服务早已并入 backend，
// 没有 .env 的机器上每次登录都会变成 "Network Error"（该端口没人监听）。
// 需要把认证打到远端服务时，再用 VITE_AUTH_API_BASE_URL 单独覆盖。
const AUTH_API_BASE_URL = import.meta.env.VITE_AUTH_API_BASE_URL || API_BASE_URL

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
    }
    // 这里原来每次请求都 console 一份 token 前缀：往控制台刷凭证，
    // 换不来 Network 面板里没有的信息（同 client.ts，已收掉）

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
          // 认证接口（登录/注册等）的 401 即凭据错误，直接提示，无需刷新
          console.error('🔒 未授权，显示错误提示', { backendMessage })
          toast.error(backendMessage || '登录已过期，请重新登录')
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

