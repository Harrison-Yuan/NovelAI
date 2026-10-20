import fetchApi from '@/utils/fetchClient';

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
// ⚠️ 没有 amount 字段（v4.2）：成交金额由服务端按 (plan, billing_cycle) 定价。
// 原先这里带着 `amount: number`，而付款页填的是 URL 上的 `?amount=` ⇒
// `/payment?plan=pro&cycle=yearly&amount=0.01` 就能按 1 分钱买年费专业版，
// 订单、回调、账目全都"正常"——这是涉钱的静默错误，不是显示问题。
export interface CreatePaymentRequest {
  payment_method: PaymentMethod;
  return_url: string;
  billing_cycle: BillingCycle;
  plan: SubscriptionPlan;
}

// 档位报价（唯一产地：后端 GET /payment/plans）
export interface PlanPricesResponse {
  prices: Record<string, Record<string, number>>;
}

/**
 * 取服务端定价表。页面上**任何**一个金额数字都必须来自这里，
 * 取不到就不显示金额——"先写个大概的数占位"就是这次事故的起点。
 */
export const getPlanPrices = async (): Promise<PlanPricesResponse> => {
  const response = await fetchApi.get<PlanPricesResponse>('/payment/plans');
  return response.data as PlanPricesResponse;
};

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