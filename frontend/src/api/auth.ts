import request from '@/utils/request';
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
  return request.post<ApiResponse>('/api/v1/users/verify-email', { email });
};

/**
 * 验证验证码
 * @param email - 用户邮箱
 * @param code - 验证码
 */
export const verifyCode = async (email: string, code: string) => {
  return request.post<ApiResponse>('/api/v1/users/verify-code', { email, code });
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
  // 注册接口会验证验证码的有效性，如果验证码无效会返回错误
  const response = await request.post<TokenResponse>('/api/auth/register', { 
    email, 
    password, 
    code,
    name: username 
  });
  
  // 登录成功，保存token
  if (response.success && response.data) {
    localStorage.setItem('token', response.data.access_token);
    if (response.data.refresh_token) {
      localStorage.setItem('refresh_token', response.data.refresh_token);
    }
  }
  
  return response;
};

/**
 * 用户登录
 * @param email - 用户邮箱
 * @param password - 密码
 */
export const login = async (email: string, password: string) => {
  const response = await request.post<TokenResponse>('/api/v1/users/login', { 
    email, 
    password 
  });
  
  // 登录成功，保存token
  if (response.success && response.data) {
    localStorage.setItem('token', response.data.access_token);
    if (response.data.refresh_token) {
      localStorage.setItem('refresh_token', response.data.refresh_token);
    }
  }
  
  return response;
};

/**
 * 获取当前登录用户信息
 * @returns 当前登录用户信息
 */
export const getCurrentUser = async (): Promise<ApiResponse<UserInfo>> => {
  try {
    return request.get<UserInfo>('/api/auth/me');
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
  
  const response = await request.post<TokenResponse>('/api/auth/refresh', { 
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
  const refreshToken = localStorage.getItem('refresh_token');
  if (refreshToken) {
    await request.post('/api/auth/logout', { refresh_token: refreshToken });
  }
  
  localStorage.removeItem('token');
  localStorage.removeItem('refresh_token');
};

/**
 * 重置密码
 * @param email - 用户邮箱
 * @param code - 验证码
 * @param password - 新密码
 * @returns 重置结果
 */
export const resetPassword = async (email: string, code: string, password: string) => {
  // 先验证验证码
  const verifyResult = await verifyCode(email, code);
  
  if (!verifyResult.success) {
    return {
      success: false,
      message: verifyResult.message || '验证码无效或已过期'
    };
  }
  
  // 调用重置密码API
  const response = await request.post<ApiResponse>('/api/v1/users/reset-password', {
    email,
    code,
    password
  });
  
  return response;
};