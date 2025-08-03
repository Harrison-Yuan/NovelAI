import fetchApi from '@/utils/fetchClient';
import type { TokenResponse, UserInfo, ApiResponse } from '@/types/api';

/**
 * 用户认证相关接口
 */

/**
 * 发送验证码
 * @param email - 用户邮箱
 * @param type - 验证码类型，目前后端API忽略此参数
 */
export const sendVerificationCode = async (email: string, type: 'register' | 'login' | 'resetPassword') => {
  try {
    // 不使用withCredentials，避免CORS错误
    const response = await fetchApi.post<ApiResponse>('/users/verify-email', { email }, {
      timeout: 10000,
    });
    return response;
  } catch (error) {
    console.error('验证码发送错误:', error);
    throw error;
  }
};

/**
 * 用户注册
 * @param email - 用户邮箱
 * @param password - 密码
 * @param code - 验证码
 * @param username - 用户名
 */
export const register = async (
  email: string, 
  password: string, 
  code: string,
  username: string
) => {
  try {
    // 使用统一的请求格式，确保与后端API一致
    const response = await fetchApi.post<TokenResponse>('/users/register', {
      email,
      password,
      code,
      name: username
    }, {
      timeout: 10000,
    });
    
    // 登录成功，保存token
    if (response.success && response.data) {
      localStorage.setItem('token', response.data.access_token);
      if (response.data.refresh_token) {
        localStorage.setItem('refresh_token', response.data.refresh_token);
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
    // 使用axios但不设置withCredentials，避免CORS错误
    const response = await fetchApi.post<TokenResponse>('/users/login', {
      email,
      password
    }, {
      timeout: 10000,
    });
    
    // 登录成功，保存token
    if (response.success && response.data) {
      localStorage.setItem('token', response.data.access_token);
      if (response.data.refresh_token) {
        localStorage.setItem('refresh_token', response.data.refresh_token);
      }
    }
    
    return response;
  } catch (error: any) {
    // 检查是否为用户不存在的错误
    if (error.code === 404) {
      // 用户不存在，提示去注册
      throw {
        success: false,
        message: error.message || "该邮箱尚未注册，请先注册账号",
        code: 404,
        needRegister: true // 添加一个标记表示需要注册
      };
    }
    
    // 其他错误正常抛出
    throw error;
  }
};

/**
 * 获取当前登录用户信息
 * @returns 当前登录用户信息
 */
export const getCurrentUser = async (): Promise<ApiResponse<UserInfo>> => {
  try {
    return fetchApi.get<UserInfo>('/users/me');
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
  
  const response = await fetchApi.post<TokenResponse>('/auth/refresh', { 
    refresh_token: refreshToken 
  });
  
  // 刷新成功，保存新token
  if (response.success && response.data) {
    localStorage.setItem('token', response.data.access_token);
    if (response.data.refresh_token) {
      localStorage.setItem('refresh_token', response.data.refresh_token);
    }
  }
  
  return response;
};

/**
 * 退出登录
 */
export const logout = async () => {
  try {
    // 调用登出接口，无需传递任何数据
    await fetchApi.post('/users/logout');
  } catch (error) {
    console.error('Logout error:', error);
  } finally {
    // 无论接口调用成功与否，都清除本地存储的令牌
    localStorage.removeItem('token');
    localStorage.removeItem('refresh_token');
  }
};

/**
 * 忘记密码 - 发送重置密码验证码
 * @param email - 用户邮箱
 * @returns 发送结果
 */
export const forgotPassword = async (email: string) => {
  return fetchApi.post<ApiResponse>('/users/forgot-password', {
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
  return fetchApi.post<ApiResponse>('/users/reset-password', {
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
    
    const response = await fetchApi.get<{ auth_url: string; state?: string }>('/auth/oauth/url', {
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
    const response = await fetchApi.post<TokenResponse & {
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
    const response = await fetchApi.post<any>('/auth/oauth/bind', params);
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
    const response = await fetchApi.delete<any>(`/auth/oauth/unbind/${provider}`);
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
    const response = await fetchApi.get<{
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