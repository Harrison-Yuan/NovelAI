/**
 * 错误处理工具函数
 * 用于提取和显示后端返回的错误信息
 */

import { AxiosError } from 'axios'
import { toast } from '@/stores/toast.store'

interface ApiErrorResponse {
  success: false
  message?: string
  detail?: string
  data?: unknown
}

/**
 * 从 Axios 错误中提取后端返回的错误信息
 * @param error Axios 错误对象
 * @returns 用户友好的错误信息
 */
export function getErrorMessage(error: unknown): string {
  // 如果是 Axios 错误
  if (error && typeof error === 'object' && 'isAxiosError' in error) {
    const axiosError = error as AxiosError<ApiErrorResponse>
    
    // 1. 优先使用后端返回的 detail
    const detail = axiosError.response?.data?.detail
    if (detail) {
      return detail
    }
    
    // 2. 使用后端返回的 message
    const message = axiosError.response?.data?.message
    if (message) {
      return message
    }
    
    // 3. 使用附加的 backendMessage（由拦截器添加）
    const backendMessage = (axiosError as any).backendMessage
    if (backendMessage) {
      return backendMessage
    }
    
    // 4. 根据 HTTP 状态码返回默认消息
    if (axiosError.response) {
      switch (axiosError.response.status) {
        case 400:
          return '请求参数错误'
        case 401:
          return '未授权，请重新登录'
        case 403:
          return '没有权限访问该资源'
        case 404:
          return '请求的资源不存在'
        case 500:
          return '服务器内部错误'
        default:
          return `请求失败 (${axiosError.response.status})`
      }
    }
    
    // 5. 网络错误
    if (axiosError.request) {
      return '网络连接失败，请检查网络'
    }
    
    // 6. 请求配置错误
    return axiosError.message || '请求配置错误'
  }
  
  // 如果是普通 Error 对象
  if (error instanceof Error) {
    return error.message
  }
  
  // 如果是字符串
  if (typeof error === 'string') {
    return error
  }
  
  // 未知错误
  return '未知错误，请重试'
}

/**
 * 显示错误消息（使用统一 Toast）
 * @param error 错误对象
 * @param defaultMessage 默认消息（可选）
 */
export function showError(error: unknown, defaultMessage?: string) {
  const message = getErrorMessage(error)
  toast.error(defaultMessage ? `${defaultMessage}: ${message}` : message)
}

/**
 * 显示错误消息（使用 console.error）
 * @param error 错误对象
 * @param context 上下文信息（可选）
 */
export function logError(error: unknown, context?: string) {
  const message = getErrorMessage(error)
  if (context) {
    console.error(`${context}:`, message, error)
  } else {
    console.error(message, error)
  }
}
