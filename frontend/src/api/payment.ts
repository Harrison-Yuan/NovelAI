import axios, { AxiosError } from 'axios';

// 基础的API客户端
const apiClient = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || '',
  headers: {
    'Content-Type': 'application/json',
  },
  timeout: 15000, // 设置更合理的超时时间
  withCredentials: true, // 允许跨域携带cookie
});

// 请求拦截器 - 自动添加token
apiClient.interceptors.request.use(
  (config) => {
    const token = localStorage.getItem('token');
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error) => {
    return Promise.reject(error);
  }
);

// 响应拦截器 - 统一处理错误
apiClient.interceptors.response.use(
  (response) => {
    // 检查响应是否有标准格式
    const data = response.data;
    if (data && typeof data === 'object') {
      // 如果返回了标准格式数据，直接返回数据部分
      if ('success' in data && 'data' in data) {
        if (data.success === true) {
          return data.data;
        } else {
          // 服务器返回错误
          return Promise.reject({
            message: data.message || '操作失败',
            code: data.code || response.status,
            response: response
          });
        }
      }
    }
    // 没有标准格式，直接返回
    return response.data;
  },
  async (error: AxiosError) => {
    // 处理错误响应
    if (error.response) {
      // 如果是401错误，尝试刷新token
      if (error.response.status === 401) {
        // 获取refresh token
        const refreshToken = localStorage.getItem('refresh_token');
        
        // 只有在有refresh token的情况下才尝试刷新
        if (refreshToken) {
          try {
            // 尝试刷新token
            const response = await axios.post(
              `${import.meta.env.VITE_API_BASE_URL}/api/auth/refresh`, 
              { refresh_token: refreshToken },
              { withCredentials: true }
            );
            
            if (response.data?.success && response.data?.data?.access_token) {
              // 更新本地存储的token
              const { access_token, refresh_token } = response.data.data;
              localStorage.setItem('token', access_token);
              if (refresh_token) {
                localStorage.setItem('refresh_token', refresh_token);
              }
              
              // 提示用户Token已刷新，请重试
              console.log('Token已刷新，请重试操作');
              
              // 返回特殊错误，前端可以据此决定是否自动重试
              return Promise.reject({
                message: 'Token已刷新，请重试操作',
                code: 'TOKEN_REFRESHED',
                shouldRetry: true
              });
            }
          } catch (refreshError) {
            console.error('刷新token失败:', refreshError);
            // 刷新失败，不做任何处理，继续抛出原始错误
          }
        } else {
          // 没有refresh token，可能是未登录或已退出登录
          // 只有未登录的情况才重定向到登录页
          if (!localStorage.getItem('token')) {
            // 保存当前页面，以便登录后返回
            const returnUrl = encodeURIComponent(window.location.pathname);
            window.location.href = `/auth/login?redirect=${returnUrl}`;
          }
        }
      }
      
      // 尝试从响应中获取详细错误信息
      const responseData = error.response.data as any;
      return Promise.reject({
        message: responseData?.message || '请求失败',
        code: responseData?.code || error.response.status,
        response: error.response
      });
    }
    
    // 网络错误等
    return Promise.reject({
      message: error.message || '网络错误，请检查您的网络连接',
      code: error.code || 'NETWORK_ERROR'
    });
  }
);

// 支付方式类型
export enum PaymentMethod {
  ALIPAY = 'alipay',
  WECHAT = 'wechat',
}

// 订阅计划类型
export enum SubscriptionPlan {
  FREE = 'free',
  PRO = 'pro',
  ENTERPRISE = 'enterprise',
}

// 计费周期类型
export enum BillingCycle {
  MONTHLY = 'monthly',
  YEARLY = 'yearly',
}

// 支付状态类型
export enum PaymentStatus {
  PENDING = 'pending',
  SUCCESS = 'success',
  FAILED = 'failed',
  REFUNDED = 'refunded',
  CANCELLED = 'cancelled',
}

// 支付创建请求参数
export interface CreatePaymentRequest {
  payment_method: PaymentMethod;
  amount: number;
  return_url: string;
  billing_cycle: BillingCycle;
  plan: SubscriptionPlan;
}

// 支付创建响应
export interface PaymentResponse {
  id: number;
  payment_method: PaymentMethod;
  amount: number;
  order_id: string;
  status: PaymentStatus;
  created_at: string;
  payment_url: string;
}

// 支付状态响应
export interface PaymentStatusResponse {
  order_id: string;
  status: PaymentStatus;
  transaction_id?: string;
}

// 订阅信息响应
export interface SubscriptionResponse {
  id: number;
  plan: SubscriptionPlan;
  billing_cycle: BillingCycle;
  start_date: string;
  end_date: string;
  is_active: boolean;
  auto_renew: boolean;
  created_at: string;
  updated_at?: string;
}

/**
 * 创建支付订单
 * @param data 支付创建请求参数
 * @returns 支付创建响应
 */
export const createPayment = async (data: CreatePaymentRequest): Promise<PaymentResponse> => {
  try {
    const response = await apiClient.post<PaymentResponse>('/api/payment/create', data);
    return response as unknown as PaymentResponse;
  } catch (error: any) {
    console.error('创建支付订单失败:', error);
    
    // 如果token已刷新，自动重试一次
    if (error.code === 'TOKEN_REFRESHED' && error.shouldRetry) {
      console.log('尝试使用新token重新请求...');
      try {
        const retryResponse = await apiClient.post<PaymentResponse>('/api/payment/create', data);
        return retryResponse as unknown as PaymentResponse;
      } catch (retryError) {
        console.error('重试创建支付订单失败:', retryError);
        throw retryError;
      }
    }
    
    throw error;
  }
};

/**
 * 查询支付订单状态
 * @param orderId 订单ID
 * @returns 支付状态响应
 */
export const getPaymentStatus = async (orderId: string): Promise<PaymentStatusResponse> => {
  try {
    const response = await apiClient.get<PaymentStatusResponse>(`/api/payment/status/${orderId}`);
    return response as unknown as PaymentStatusResponse;
  } catch (error: any) {
    console.error('查询支付状态失败:', error);
    
    // 如果token已刷新，自动重试一次
    if (error.code === 'TOKEN_REFRESHED' && error.shouldRetry) {
      console.log('尝试使用新token重新请求...');
      try {
        const retryResponse = await apiClient.get<PaymentStatusResponse>(`/api/payment/status/${orderId}`);
        return retryResponse as unknown as PaymentStatusResponse;
      } catch (retryError) {
        console.error('重试查询支付状态失败:', retryError);
        throw retryError;
      }
    }
    
    throw error;
  }
};

/**
 * 获取当前激活的订阅
 * @returns 订阅信息响应
 */
export const getActiveSubscription = async (): Promise<SubscriptionResponse> => {
  try {
    const response = await apiClient.get<SubscriptionResponse>('/api/payment/subscription/active');
    return response as unknown as SubscriptionResponse;
  } catch (error: any) {
    console.error('获取订阅信息失败:', error);
    
    // 如果token已刷新，自动重试一次
    if (error.code === 'TOKEN_REFRESHED' && error.shouldRetry) {
      console.log('尝试使用新token重新请求...');
      try {
        const retryResponse = await apiClient.get<SubscriptionResponse>('/api/payment/subscription/active');
        return retryResponse as unknown as SubscriptionResponse;
      } catch (retryError) {
        console.error('重试获取订阅信息失败:', retryError);
        throw retryError;
      }
    }
    
    throw error;
  }
}; 