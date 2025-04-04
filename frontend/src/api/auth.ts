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
  return request.post<ApiResponse>('/api/users/verify-email', { email });
};

/**
 * 验证验证码
 * @param email - 用户邮箱
 * @param code - 验证码
 */
export const verifyCode = async (email: string, code: string) => {
  return request.post<ApiResponse>('/api/users/verify-code', { email, code });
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
  // 判断环境
  const isProd = import.meta.env.MODE === 'production';
  
  try {
    // 使用axios并根据环境设置withCredentials
    const response = await request.post<TokenResponse>('/api/users/login', { 
      email, 
      password 
    }, {
      withCredentials: !isProd,  // 开发环境启用，生产环境禁用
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
    return request.get<UserInfo>('/api/users/me');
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
  try {
    // 调用登出接口，无需传递任何数据
    await request.post('/api/users/logout');
  } catch (error) {
    console.error('Logout error:', error);
  } finally {
    // 无论接口调用成功与否，都清除本地存储的令牌
    localStorage.removeItem('token');
    localStorage.removeItem('refresh_token');
  }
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
  const response = await request.post<ApiResponse>('/api/users/reset-password', {
    email,
    code,
    password
  });
  
  return response;
};