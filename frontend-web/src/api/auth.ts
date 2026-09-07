import authFetchApi from '@/utils/authFetchClient';
import type { TokenResponse, UserInfo, ApiResponse } from '@/types/api';

/**
 * 用户认证相关接口（自建标准 JWT 认证）
 * 所有认证接口调用 backend (18888) 的 /api/auth/*
 */

/**
 * 用户注册（邮箱为唯一账号，无用户名，昵称可选默认取邮箱前缀）
 * @param email - 用户邮箱
 * @param password - 密码
 * @param name - 昵称（可选）
 */
export const register = async (
  email: string, 
  password: string, 
  name?: string
) => {
  try {
    const response = await authFetchApi.post<TokenResponse>('/auth/register', {
      email,
      password,
      name
    }, {
      timeout: 10000,
    });
    
    // 注册成功，保存token与用户信息
    if (response.success && response.data) {
      localStorage.setItem('token', response.data.access_token);
      if (response.data.refresh_token) {
        localStorage.setItem('refresh_token', response.data.refresh_token);
      }
      if (response.data.user) {
        localStorage.setItem('user', JSON.stringify(response.data.user));
      }
    }
    
    return response;
  } catch (error: any) {
    console.error('注册失败:', error);
    throw error;
  }
};

/**
 * 用户登录
 * @param email - 用户邮箱
 * @param password - 密码
 */
export const login = async (email: string, password: string) => {
  try {
    const response = await authFetchApi.post<TokenResponse>('/auth/login', {
      email,
      password
    }, {
      timeout: 10000,
    });
    
    // 登录成功，保存token与用户信息
    if (response.success && response.data) {
      localStorage.setItem('token', response.data.access_token);
      if (response.data.refresh_token) {
        localStorage.setItem('refresh_token', response.data.refresh_token);
      }
      if (response.data.user) {
        localStorage.setItem('user', JSON.stringify(response.data.user));
      }
    }
    
    return response;
  } catch (error: any) {
    // 检查是否为凭据错误（提示注册）
    if (error.code === 401) {
      throw {
        success: false,
        message: error.message || "邮箱或密码错误",
        code: 401,
        needRegister: true
      };
    }
    
    // 其他错误正常抛出
    throw error;
  }
};

/**
 * 获取当前登录用户信息
 */
export const getCurrentUser = async (): Promise<ApiResponse<UserInfo>> => {
  try {
    return authFetchApi.get<UserInfo>('/auth/me');
  } catch (error) {
    throw error;
  }
};

/**
 * 刷新token
 */
export const refreshToken = async () => {
  const refreshToken = localStorage.getItem('refresh_token');
  if (!refreshToken) {
    throw new Error('No refresh token found');
  }
  
  const response = await authFetchApi.post<TokenResponse>('/auth/refresh', { 
    refresh_token: refreshToken 
  });
  
  // 刷新成功，保存新token
  if (response.success && response.data) {
    localStorage.setItem('token', response.data.access_token);
    if (response.data.refresh_token) {
      localStorage.setItem('refresh_token', response.data.refresh_token);
    }
    if (response.data.user) {
      localStorage.setItem('user', JSON.stringify(response.data.user));
    }
  }
  
  return response;
};

/**
 * 退出登录（吊销 refresh token）
 */
export const logout = async () => {
  try {
    const refreshToken = localStorage.getItem('refresh_token');
    if (refreshToken) {
      await authFetchApi.post('/auth/logout', { refresh_token: refreshToken });
    }
  } catch (error) {
    console.error('Logout error:', error);
  } finally {
    // 无论接口调用成功与否，都清除本地存储的令牌
    localStorage.removeItem('token');
    localStorage.removeItem('refresh_token');
    localStorage.removeItem('user');
  }
};

/**
 * 忘记密码 - 发送重置密码验证码
 * @param email - 用户邮箱
 * @returns 发送结果
 */
export const forgotPassword = async (email: string) => {
  // 直接调用 auth-service
  return authFetchApi.post<ApiResponse>('/users/forgot-password', {
    email
  });
};

/**
 * 重置密码
 * @param email - 用户邮箱
 * @param code - 验证码
 * @param password - 新密码
 * @returns 重置结果
 */
export const resetPassword = async (email: string, code: string, password: string) => {
  // 直接调用 auth-service
  return authFetchApi.post<ApiResponse>('/users/reset-password', {
    email,
    code,
    password
  });
};

// ======================== 第三方登录相关API ========================

/**
 * 第三方登录提供商枚举
 */
export enum ThirdPartyProvider {
  WECHAT = 'wechat',
  QQ = 'qq'
}

/**
 * 微信和QQ登录平台配置
 */
export const THIRD_PARTY_PLATFORMS = {
  wechat: {
    name: '微信',
    color: '#07C160',
    icon: 'https://res.wx.qq.com/wxdoc/dist/assets/img/apidocs/wechat_login_button.png',
    description: '微信扫码登录'
  },
  qq: {
    name: 'QQ',
    color: '#12B7F5', 
    icon: 'https://qzonestyle.gtimg.cn/qzone/openapi/images/icons/login_44.png',
    description: 'QQ扫码登录'
  }
};

/**
 * 第三方登录参数
 */
export interface ThirdPartyLoginParams {
  provider: ThirdPartyProvider;
  code?: string;
  access_token?: string;
  id_token?: string;
  state?: string;
  redirect_uri?: string;
  [key: string]: any;
}

/**
 * 第三方登录响应
 */
export interface ThirdPartyLoginResponse extends ApiResponse<TokenResponse> {
  data?: TokenResponse & {
    is_new_user?: boolean; // 是否是新用户
    user_info?: UserInfo;  // 用户信息
  };
}

/**
 * 获取第三方登录授权URL
 * @param provider - 登录提供商
 * @param redirect_uri - 回调地址（可选）
 * @returns 授权URL
 */
export const getThirdPartyAuthUrl = async (
  provider: ThirdPartyProvider,
  redirect_uri?: string
): Promise<ApiResponse<{ auth_url: string; state?: string }>> => {
  try {
    const params: any = { provider };
    if (redirect_uri) {
      params.redirect_uri = redirect_uri;
    }
    
    // 直接调用 auth-service
    const response = await authFetchApi.get<{ auth_url: string; state?: string }>('/auth/oauth/url', {
      params
    });
    
    return response;
  } catch (error) {
    console.error(`获取${provider}授权URL失败:`, error);
    throw error;
  }
};

/**
 * 第三方登录
 * @param params - 第三方登录参数
 * @returns 登录结果
 */
export const thirdPartyLogin = async (params: ThirdPartyLoginParams): Promise<ThirdPartyLoginResponse> => {
  try {
    // 直接调用 auth-service
    const response = await authFetchApi.post<TokenResponse & {
      is_new_user?: boolean;
      user_info?: UserInfo;
    }>('/auth/oauth/login', params);
    
    // 登录成功，保存token
    if (response.success && response.data) {
      localStorage.setItem('token', response.data.access_token);
      if (response.data.refresh_token) {
        localStorage.setItem('refresh_token', response.data.refresh_token);
      }
      
      // 如果是新用户，可能需要额外处理
      if (response.data.is_new_user) {
        console.log('新用户第三方登录成功');
      }
    }
    
    return response;
  } catch (error: any) {
    console.error(`${params.provider}登录失败:`, error);
    throw error;
  }
};

/**
 * 微信扫码登录
 */
export const wechatLogin = async () => {
  try {
    const redirectUri = `${window.location.origin}/auth/callback/wechat`;
    const response = await getThirdPartyAuthUrl(ThirdPartyProvider.WECHAT, redirectUri);
    
    if (response.success && response.data?.auth_url) {
      window.location.href = response.data.auth_url;
    } else {
      throw new Error('获取微信授权URL失败');
    }
  } catch (error: any) {
    throw new Error(error.message || '微信登录失败');
  }
};

/**
 * QQ扫码登录
 */
export const qqLogin = async () => {
  try {
    const redirectUri = `${window.location.origin}/auth/callback/qq`;
    const response = await getThirdPartyAuthUrl(ThirdPartyProvider.QQ, redirectUri);
    
    if (response.success && response.data?.auth_url) {
      window.location.href = response.data.auth_url;
    } else {
      throw new Error('获取QQ授权URL失败');
    }
  } catch (error: any) {
    throw new Error(error.message || 'QQ登录失败');
  }
};

/**
 * 处理第三方登录回调
 * 在回调页面中使用，处理授权码并完成登录
 * @param provider - 登录提供商
 * @param code - 授权码
 * @param state - 状态参数
 * @returns 登录结果
 */
export const handleThirdPartyCallback = async (
  provider: ThirdPartyProvider,
  code: string,
  state?: string
): Promise<ThirdPartyLoginResponse> => {
  return thirdPartyLogin({
    provider,
    code,
    state,
    redirect_uri: window.location.origin + `/auth/callback/${provider}`
  });
};

/**
 * 绑定第三方账号
 * 已登录用户绑定第三方账号
 * @param params - 第三方登录参数
 * @returns 绑定结果
 */
export const bindThirdPartyAccount = async (params: ThirdPartyLoginParams): Promise<ApiResponse> => {
  try {
    // 直接调用 auth-service
    const response = await authFetchApi.post<any>('/auth/oauth/bind', params);
    return response;
  } catch (error: any) {
    console.error(`绑定${params.provider}账号失败:`, error);
    throw error;
  }
};

/**
 * 解绑第三方账号
 * @param provider - 登录提供商
 * @returns 解绑结果
 */
export const unbindThirdPartyAccount = async (provider: ThirdPartyProvider): Promise<ApiResponse> => {
  try {
    // 直接调用 auth-service
    const response = await authFetchApi.delete<any>(`/auth/oauth/unbind/${provider}`);
    return response;
  } catch (error: any) {
    console.error(`解绑${provider}账号失败:`, error);
    throw error;
  }
};

/**
 * 获取用户已绑定的第三方账号列表
 * @returns 已绑定的账号列表
 */
export const getBindThirdPartyAccounts = async (): Promise<ApiResponse<{
  bindings: Array<{
    provider: ThirdPartyProvider;
    provider_user_id: string;
    provider_username?: string;
    bound_at: string;
  }>;
}>> => {
  try {
    // 直接调用 auth-service
    const response = await authFetchApi.get<{
      bindings: Array<{
        provider: ThirdPartyProvider;
        provider_user_id: string;
        provider_username?: string;
        bound_at: string;
      }>;
    }>('/auth/oauth/bindings');
    return response;
  } catch (error: any) {
    console.error('获取绑定账号列表失败:', error);
    throw error;
  }
};

// ======================== 微信扫码登录（自建后端）=======================

/**
 * 微信扫码登录 - 创建二维码会话
 * 返回微信授权二维码 URL（后端已生成会话，前端轮询状态完成登录）
 */
export interface WechatQRCodeData {
  session_id: string;
  appid: string;
  redirect_uri: string;
  qr_code_url: string;
  expires_in: number;
}

export const createWechatQRCode = async (): Promise<ApiResponse<WechatQRCodeData>> => {
  return authFetchApi.post<WechatQRCodeData>('/auth/wechat/qrcode');
};

/**
 * 微信扫码登录 - 轮询登录状态
 * status: pending（待扫码）/ success（登录成功，携带 token）/ expired（已过期）
 */
export interface WechatLoginStatusData {
  status: 'pending' | 'success' | 'expired';
  access_token?: string;
  refresh_token?: string;
  token_type?: string;
  expires_in?: number;
  user?: UserInfo;
}

export const getWechatLoginStatus = async (
  sessionId: string
): Promise<ApiResponse<WechatLoginStatusData>> => {
  return authFetchApi.get<WechatLoginStatusData>(`/auth/wechat/status/${sessionId}`);
};

/**
 * 微信扫码绑定 - 创建绑定会话（已登录用户绑定微信到当前账号）
 */
export const createWechatBindQRCode = async (): Promise<ApiResponse<WechatQRCodeData>> => {
  return authFetchApi.post<WechatQRCodeData>('/auth/wechat/bind/qrcode');
};

/**
 * 微信扫码绑定 - 轮询绑定状态
 * status: pending（待扫码）/ success（绑定成功）/ expired（已过期）
 */
export const getWechatBindStatus = async (
  sessionId: string
): Promise<ApiResponse<WechatLoginStatusData>> => {
  return authFetchApi.get<WechatLoginStatusData>(`/auth/wechat/status/${sessionId}`);
};