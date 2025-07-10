import axios, { AxiosError, AxiosResponse, InternalAxiosRequestConfig } from 'axios';
import type { ApiResponse, ErrorResponse, TokenResponse } from '@/types/api';

// 判断当前环境
const isProd = import.meta.env.MODE === 'production';

// 创建 axios 实例
const request = axios.create({
  // 修复API请求路径问题：环境变量VITE_API_BASE_URL已包含基础URL(http://localhost:8000)
  // 后端API路由在main.py中配置在/api路径下，所以这里需要添加/api
  baseURL: (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000') + '/api', 
  timeout: 15000, // 恢复正常的请求超时时间
  withCredentials: false, // 默认关闭，需要时再单独开启
  headers: {
    'Content-Type': 'application/json',
  },
});

// 请求拦截器
request.interceptors.request.use(
  (config: InternalAxiosRequestConfig) => {
    // 从 localStorage 获取 token
    const token = localStorage.getItem('token');
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error: AxiosError) => {
    console.error('请求拦截器错误:', error);
    return Promise.reject(error);
  }
);

// 声明axios自定义泛型类型，使其返回我们的API响应格式
declare module 'axios' {
  export interface AxiosInstance {
    get<T = any>(url: string, config?: any): Promise<ApiResponse<T>>;
    post<T = any>(url: string, data?: any, config?: any): Promise<ApiResponse<T>>;
    put<T = any>(url: string, data?: any, config?: any): Promise<ApiResponse<T>>;
    delete<T = any>(url: string, config?: any): Promise<ApiResponse<T>>;
    patch<T = any>(url: string, data?: any, config?: any): Promise<ApiResponse<T>>;
  }
}

// 响应拦截器
request.interceptors.response.use(
  (response: AxiosResponse) => {
    // 只在非生产环境下记录日志
    if (process.env.NODE_ENV !== 'production') {
      // 使用调试组以避免控制台过度污染
      console.groupCollapsed(`API响应: ${response.config.url}`);
      console.debug('响应状态:', response.status);
      console.debug('响应数据:', response.data);
      console.groupEnd();
    }
    
    // 原始响应格式: { data: { success: boolean, message: string, data: any } }
    // 转换后格式: { success: boolean, message: string, data: any }
    const apiResponse = response.data as ApiResponse<any>;
    
    // 如果请求不成功，抛出错误
    if (!apiResponse.success) {
      if (process.env.NODE_ENV !== 'production') {
        console.error('API返回非成功状态:', apiResponse);
      }
      return Promise.reject({
        success: false,
        message: apiResponse.message || '请求失败',
        code: apiResponse.code || 400,
        originalResponse: apiResponse
      } as ErrorResponse);
    }
    
    // 返回响应数据 - 这里直接返回后端的标准响应格式
    return Promise.resolve(apiResponse) as unknown as Promise<AxiosResponse<any>>;
  },
  async (error: AxiosError<ApiResponse<any>>) => {
    // 只在非生产环境下详细记录错误
    if (process.env.NODE_ENV !== 'production') {
      console.groupCollapsed(`API请求失败: ${error.config?.url || '未知URL'}`);
      console.error('请求错误:', error);
      console.groupEnd();
    }
    
    const { response } = error;
    
    if (response) {
      const { status } = response;
      const apiResponse = response.data;
      
      // 只在非生产环境下记录详细错误
      if (process.env.NODE_ENV !== 'production') {
        console.groupCollapsed(`响应错误详情: ${status}`);
        console.error('状态码:', status);
        console.error('响应数据:', apiResponse);
        console.groupEnd();
      }
      
      // 优先使用接口返回的错误信息
      if (apiResponse && apiResponse.message) {
        return Promise.reject({
          success: false,
          message: apiResponse.message,
          code: apiResponse.code || status,
          originalResponse: apiResponse
        } as ErrorResponse);
      }

      // 处理特定的错误状态码
      switch (status) {
        case 401:
          // Token 过期，尝试刷新
          if (!window.location.pathname.includes('/auth/')) {
            try {
              const refresh_token = localStorage.getItem('refresh_token');
              if (refresh_token) {
                const originalRequest = error.config!;
                // 防止循环刷新
                if (!originalRequest._retry) {
                  originalRequest._retry = true;
                                  // 使用request对象而不是直接使用axios，确保使用相同的baseURL
                const result = await request.post<ApiResponse<TokenResponse>>('/users/refresh', {
                  refresh_token,
                });
                  
                  if (result.data && result.data.success && result.data.data) {
                    const tokenData = result.data.data;
                    localStorage.setItem('token', tokenData.access_token);
                    if (tokenData.refresh_token) {
                      localStorage.setItem('refresh_token', tokenData.refresh_token);
                    }
                    originalRequest.headers.Authorization = `Bearer ${tokenData.access_token}`;
                    return request(originalRequest);
                  }
                }
              }
            } catch (refreshError) {
              console.error('刷新Token失败:', refreshError);
              // 刷新失败，清除token并跳转到登录页
              localStorage.removeItem('token');
              localStorage.removeItem('refresh_token');
              window.location.href = '/auth/login';
              return Promise.reject({
                success: false,
                message: '刷新Token失败，请重新登录',
                code: 401,
                originalError: refreshError
              } as ErrorResponse);
            }
          }
          return Promise.reject({
            success: false,
            message: '登录已过期，请重新登录',
            code: status,
          } as ErrorResponse);
        case 403:
          return Promise.reject({
            success: false,
            message: '没有权限访问该资源',
            code: status,
          } as ErrorResponse);
        case 404:
          return Promise.reject({
            success: false,
            message: '请求的资源不存在',
            code: status,
            originalError: error
          } as ErrorResponse);
        case 500:
          return Promise.reject({
            success: false,
            message: '服务器错误，请稍后再试',
            code: status,
          } as ErrorResponse);
        default:
          return Promise.reject({
            success: false,
            message: apiResponse?.message || '请求失败',
            code: status,
            originalError: error
          } as ErrorResponse);
      }
    }

    // 网络错误或请求被中断
    if (error.code === 'ECONNABORTED') {
      return Promise.reject({
        success: false,
        message: '请求超时，请检查网络连接',
        code: -1,
        originalError: error
      } as ErrorResponse);
    }

    return Promise.reject({
      success: false,
      message: '网络错误，请检查您的网络连接',
      code: -1,
      originalError: error
    } as ErrorResponse);
  }
);

// 为请求配置添加重试标记
declare module 'axios' {
  export interface InternalAxiosRequestConfig {
    _retry?: boolean;
  }
}

export default request; 