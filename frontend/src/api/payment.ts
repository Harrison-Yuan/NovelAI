import axios from 'axios';

// 基础的API客户端
const apiClient = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || '',
  headers: {
    'Content-Type': 'application/json',
  },
  withCredentials: true, // 允许跨域携带cookie
});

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
    if (!response.data) {
      throw new Error('创建支付订单失败: 没有响应数据');
    }
    return response.data;
  } catch (error) {
    console.error('创建支付订单失败:', error);
    throw error;
  }
};

/**
 * 查询支付状态
 * @param orderId 订单ID
 * @returns 支付状态响应
 */
export const getPaymentStatus = async (orderId: string): Promise<PaymentStatusResponse> => {
  try {
    const response = await apiClient.get<PaymentStatusResponse>(`/api/payment/status/${orderId}`);
    if (!response.data) {
      throw new Error('查询支付状态失败: 没有响应数据');
    }
    return response.data;
  } catch (error) {
    console.error('查询支付状态失败:', error);
    throw error;
  }
};

/**
 * 获取用户当前活跃订阅
 * @returns 订阅信息响应
 */
export const getActiveSubscription = async (): Promise<SubscriptionResponse> => {
  try {
    const response = await apiClient.get<SubscriptionResponse>('/api/payment/subscription');
    if (!response.data) {
      throw new Error('获取订阅信息失败: 没有响应数据');
    }
    return response.data;
  } catch (error) {
    console.error('获取订阅信息失败:', error);
    throw error;
  }
}; 