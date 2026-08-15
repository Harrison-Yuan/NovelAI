import fetchApi from '@/utils/fetchClient';

// 支付API的基础URL（不包含/api前缀，因为fetchApi会自动添加）
const paymentBaseURL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';

// 支付专用的fetch客户端，处理特殊的响应格式
async function paymentFetch<T = any>(url: string, options: any = {}): Promise<T> {
  try {
    // 使用fetchApi但处理支付API的特殊响应格式
    const response = await fetchApi.post(url, options.body, {
      timeout: options.timeout || 15000,
      headers: options.headers,
    });
    
    // 支付API可能返回特殊格式，需要适配
    if (response.success && response.data) {
      return response.data as T;
    }
    
    // 如果是标准格式但不成功
    if (!response.success) {
      throw {
        message: response.message || '操作失败',
        code: response.code || 400,
        response: response
      };
    }
    
    return response as T;
  } catch (error: any) {
    // 处理401错误
    if (error.code === 401) {
      // 清除所有认证信息
      localStorage.removeItem('token');
      localStorage.removeItem('refresh_token');
      localStorage.removeItem('user');
      
      // 如果不在登录页面，直接跳转到登录页
      if (!window.location.pathname.includes('/auth/login')) {
        // 保存当前页面路径，登录后可以返回
        const returnUrl = encodeURIComponent(window.location.pathname + window.location.search);
        window.location.href = `/auth/login?redirect=${returnUrl}`;
      }
      
      throw {
        message: '登录已过期，请重新登录',
        code: 401,
        response: error.response
      };
    }
    
    throw error;
  }
}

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
    const response = await fetchApi.post<PaymentResponse>('/payment/create', data);
    return response.data as PaymentResponse;
  } catch (error: any) {
    console.error('创建支付订单失败:', error);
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
    const response = await fetchApi.get<PaymentStatusResponse>(`/payment/status/${orderId}`);
    return response.data as PaymentStatusResponse;
  } catch (error: any) {
    console.error('查询支付状态失败:', error);
    throw error;
  }
};

/**
 * 获取当前激活的订阅
 * @returns 订阅信息响应
 */
export const getActiveSubscription = async (): Promise<SubscriptionResponse> => {
  try {
    const response = await fetchApi.get<SubscriptionResponse>('/payment/subscription/active');
    return response.data as SubscriptionResponse;
  } catch (error: any) {
    console.error('获取订阅信息失败:', error);
    
    // 如果token已刷新，自动重试一次
    if (error.code === 'TOKEN_REFRESHED' && error.shouldRetry) {
      console.log('尝试使用新token重新请求...');
      try {
        const retryResponse = await fetchApi.get<SubscriptionResponse>('/payment/subscription/active');
        return retryResponse.data as SubscriptionResponse;
      } catch (retryError) {
        console.error('重试获取订阅信息失败:', retryError);
        throw retryError;
      }
    }
    
    throw error;
  }
};