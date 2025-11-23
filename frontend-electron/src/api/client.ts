import axios, { AxiosInstance, AxiosError } from 'axios'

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
    // 从 localStorage 获取 token
    const token = localStorage.getItem('authToken')
    if (token) {
      config.headers.Authorization = `Bearer ${token}`
      console.log('🔑 API 请求携带 token:', token.substring(0, 20) + '...')
    } else {
      console.warn('⚠️ API 请求未携带 token')
    }
    return config
  },
  (error) => {
    return Promise.reject(error)
  }
)

// 响应拦截器
apiClient.interceptors.response.use(
  (response) => {
    return response
  },
  (error: AxiosError) => {
    // 处理错误响应
    console.error('❌ API 请求失败:', {
      url: error.config?.url,
      method: error.config?.method,
      status: error.response?.status,
      message: error.message,
      response: error.response?.data
    })

    if (error.response) {
      switch (error.response.status) {
        case 401:
          // 未授权，清除 token 并跳转登录
          console.error('🔒 未授权，清除 token')
          localStorage.removeItem('authToken')
          window.location.href = '/login'
          break
        case 403:
          console.error('🚫 没有权限访问该资源')
          break
        case 404:
          console.error('🔍 请求的资源不存在')
          break
        case 500:
          console.error('💥 服务器错误')
          break
        default:
          console.error('⚠️ 请求失败:', error.message)
      }
    } else if (error.request) {
      console.error('🌐 网络错误，请检查：')
      console.error('  1. 后端服务是否运行在', API_BASE_URL)
      console.error('  2. CORS 配置是否正确')
      console.error('  3. 网络连接是否正常')
    } else {
      console.error('⚙️ 请求配置错误:', error.message)
    }
    return Promise.reject(error)
  }
)

export default apiClient

