import { AxiosError } from 'axios'

/**
 * 统一的错误处理工具
 * 所有 API 错误都通过这个工具处理
 */

export interface ApiErrorInfo {
  message: string
  code?: string | number
  status?: number
  detail?: string
  isNetworkError: boolean
  isValidationError: boolean
}

/**
 * 获取错误信息
 */
export function getErrorMessage(error: any): ApiErrorInfo {
  // 处理 AxiosError
  if (error instanceof AxiosError) {
    const status = error.response?.status
    const data = error.response?.data as any

    // API 返回的错误（有响应体）
    if (error.response) {
      return {
        message: data?.message || data?.detail || '请求失败',
        code: data?.code,
        status,
        detail: data?.detail,
        isNetworkError: false,
        isValidationError: status === 422 || status === 400,
      }
    }

    // 网络错误（没有响应体）
    if (error.request) {
      return {
        message: '网络连接失败，请检查网络',
        status,
        isNetworkError: true,
        isValidationError: false,
      }
    }
  }

  // 处理普通 Error
  if (error instanceof Error) {
    return {
      message: error.message || '未知错误',
      isNetworkError: false,
      isValidationError: false,
    }
  }

  // 处理字符串错误
  if (typeof error === 'string') {
    return {
      message: error,
      isNetworkError: false,
      isValidationError: false,
    }
  }

  // 其他情况
  return {
    message: '发生未知错误',
    isNetworkError: false,
    isValidationError: false,
  }
}

/**
 * 处理 API 错误
 * 返回用户友好的错误信息
 */
export function handleApiError(error: any): string {
  const errorInfo = getErrorMessage(error)
  
  // 网络错误
  if (errorInfo.isNetworkError) {
    return '网络连接失败，请检查网络后重试'
  }

  // 验证错误
  if (errorInfo.isValidationError) {
    return errorInfo.message || '输入信息有误，请检查后重试'
  }

  // 其他错误
  return errorInfo.message || '操作失败，请重试'
}

/**
 * 是否是认证错误
 */
export function isAuthError(error: any): boolean {
  const errorInfo = getErrorMessage(error)
  return errorInfo.status === 401 || errorInfo.status === 403
}

/**
 * 是否是网络错误
 */
export function isNetworkError(error: any): boolean {
  const errorInfo = getErrorMessage(error)
  return errorInfo.isNetworkError
}

/**
 * 是否是验证错误
 */
export function isValidationError(error: any): boolean {
  const errorInfo = getErrorMessage(error)
  return errorInfo.isValidationError
}

export default {
  getErrorMessage,
  handleApiError,
  isAuthError,
  isNetworkError,
  isValidationError,
}
