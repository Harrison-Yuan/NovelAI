import type { ApiResponse, ErrorResponse } from '@/types/api';

// 基础配置（自建后端 18888）
const baseURL = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:18888') + '/api';
const timeout = 15000;

// 请求配置接口
interface RequestConfig {
  method?: 'GET' | 'POST' | 'PUT' | 'DELETE' | 'PATCH';
  headers?: Record<string, string>;
  body?: any;
  timeout?: number;
  signal?: AbortSignal;
  params?: Record<string, any>;
}

// 响应接口
interface FetchResponse<T = any> extends ApiResponse<T> {}

// 构建URL参数
function buildURL(url: string, params?: Record<string, any>): string {
  if (!params) return url;
  
  const searchParams = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null) {
      searchParams.append(key, String(value));
    }
  });
  
  const paramString = searchParams.toString();
  return paramString ? `${url}?${paramString}` : url;
}

// 创建超时控制器
function createTimeoutController(timeoutMs: number): AbortController {
  const controller = new AbortController();
  setTimeout(() => controller.abort(), timeoutMs);
  return controller;
}

// 获取认证token
function getAuthToken(): string | null {
  return localStorage.getItem('token');
}

// 处理401错误
function handle401Error(): void {
  // 清除所有认证信息
  localStorage.removeItem('token');
  localStorage.removeItem('refresh_token');
  localStorage.removeItem('user');
  
  // 如果不在登录页面，触发全局401事件
  if (!window.location.pathname.includes('/auth/login')) {
    // 保存当前页面路径，登录后可以返回
    const returnUrl = window.location.pathname + window.location.search;
    
    // 触发全局401事件，让App组件处理导航
    window.dispatchEvent(new CustomEvent('auth:unauthorized', {
      detail: { returnUrl }
    }));
  }
}

// 核心fetch函数
async function fetchClient<T = any>(
  url: string, 
  config: RequestConfig = {}
): Promise<FetchResponse<T>> {
  const {
    method = 'GET',
    headers = {},
    body,
    timeout: requestTimeout = timeout,
    signal,
    params
  } = config;

  // 构建完整URL
  const fullURL = url.startsWith('http') ? buildURL(url, params) : buildURL(`${baseURL}${url}`, params);
  
  // 设置默认headers
  const defaultHeaders: Record<string, string> = {
    'Content-Type': 'application/json',
  };
  
  // 添加认证token
  const token = getAuthToken();
  if (token) {
    defaultHeaders.Authorization = `Bearer ${token}`;
  }
  
  // 合并headers
  const finalHeaders = { ...defaultHeaders, ...headers };
  
  // 创建超时控制器
  const timeoutController = createTimeoutController(requestTimeout);
  const finalSignal = signal || timeoutController.signal;
  
  // 准备请求体
  let finalBody: string | FormData | undefined;
  if (body) {
    if (body instanceof FormData) {
      finalBody = body;
      // FormData时移除Content-Type，让浏览器自动设置
      delete finalHeaders['Content-Type'];
    } else {
      finalBody = JSON.stringify(body);
    }
  }
  
  try {
    // 发送请求
    const response = await fetch(fullURL, {
      method,
      headers: finalHeaders,
      body: finalBody,
      signal: finalSignal,
    });
    
    // // 记录调试信息（非生产环境）
    // if (process.env.NODE_ENV !== 'production') {
    //   console.debug('响应状态:', response.status);
    //   console.groupEnd();
    // }
    
    // 处理响应
    let responseData: any;
    const contentType = response.headers.get('content-type');
    
    if (contentType && contentType.includes('application/json')) {
      responseData = await response.json();
    } else {
      responseData = await response.text();
    }
    
    // 处理HTTP错误状态
    if (!response.ok) {
      // 处理401错误
      if (response.status === 401) {
        handle401Error();
        throw {
          success: false,
          message: '登录已过期，请重新登录',
          code: 401,
        } as ErrorResponse;
      }
      
      // 处理其他HTTP错误
      // 后端 FastAPI 的 HTTPException 正文形状是 `{"detail": "…"}`，而这个客户端原先只读
      // `message` ⇒ 后端每处"说人话"的 400/409（"这个套餐没有可支付的定价"、
      // "这个付款意图已经下过单了，请查订单状态"）到了界面上统统变成
      // `getDefaultErrorMessage(status)` 那句套话（"请求参数错误"/"请求失败"）。
      // 这是"错误也要说人话"这条判据在**客户端那一头**的缺口——后端写得再清楚都会被换掉。
      const errorMessage =
        responseData?.message || responseData?.detail || getDefaultErrorMessage(response.status);
      throw {
        success: false,
        message: errorMessage,
        code: responseData?.code || response.status,
        originalResponse: responseData
      } as ErrorResponse;
    }
    
    // 检查API响应格式
    if (responseData && typeof responseData === 'object' && 'success' in responseData) {
      // 标准API响应格式
      if (!responseData.success) {
        throw {
          success: false,
          message: responseData.message || '请求失败',
          code: responseData.code || 400,
          originalResponse: responseData
        } as ErrorResponse;
      }
      
      return responseData as FetchResponse<T>;
    }
    
    // 非标准格式，包装为标准格式
    return {
      success: true,
      message: 'success',
      data: responseData
    } as FetchResponse<T>;
    
  } catch (error: any) {
    // 记录错误（非生产环境）
    if (process.env.NODE_ENV !== 'production') {
      console.groupCollapsed(`API请求失败: ${fullURL}`);
      console.error('请求错误:', error);
      console.groupEnd();
    }
    
    // 如果是我们抛出的错误，直接重新抛出
    if (error.success === false) {
      throw error;
    }
    
    // 处理网络错误
    if (error.name === 'AbortError') {
      throw {
        success: false,
        message: '请求超时，请检查网络连接',
        code: -1,
        originalError: error
      } as ErrorResponse;
    }
    
    // 其他错误
    throw {
      success: false,
      message: '网络错误，请检查您的网络连接',
      code: -1,
      originalError: error
    } as ErrorResponse;
  }
}

// 获取默认错误消息
function getDefaultErrorMessage(status: number): string {
  switch (status) {
    case 400:
      return '请求参数错误';
    case 401:
      return '登录已过期，请重新登录';
    case 403:
      return '没有权限访问该资源';
    case 404:
      return '请求的资源不存在';
    case 500:
      return '服务器错误，请稍后再试';
    default:
      return '请求失败';
  }
}

// 便捷方法
const fetchApi = {
  get<T = any>(url: string, config: Omit<RequestConfig, 'method' | 'body'> = {}): Promise<FetchResponse<T>> {
    return fetchClient<T>(url, { ...config, method: 'GET' });
  },
  
  post<T = any>(url: string, data?: any, config: Omit<RequestConfig, 'method' | 'body'> = {}): Promise<FetchResponse<T>> {
    return fetchClient<T>(url, { ...config, method: 'POST', body: data });
  },
  
  put<T = any>(url: string, data?: any, config: Omit<RequestConfig, 'method' | 'body'> = {}): Promise<FetchResponse<T>> {
    return fetchClient<T>(url, { ...config, method: 'PUT', body: data });
  },
  
  delete<T = any>(url: string, config: Omit<RequestConfig, 'method' | 'body'> = {}): Promise<FetchResponse<T>> {
    return fetchClient<T>(url, { ...config, method: 'DELETE' });
  },
  
  patch<T = any>(url: string, data?: any, config: Omit<RequestConfig, 'method' | 'body'> = {}): Promise<FetchResponse<T>> {
    return fetchClient<T>(url, { ...config, method: 'PATCH', body: data });
  }
};

export default fetchApi;
export { fetchClient };
export type { RequestConfig, FetchResponse };