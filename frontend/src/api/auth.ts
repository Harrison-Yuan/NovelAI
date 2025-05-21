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
  try {
    // 不使用withCredentials，避免CORS错误
    const response = await request.post<ApiResponse>('/api/users/verify-email', { email }, {
      withCredentials: false // 确保关闭withCredentials避免CORS错误
    });
    console.log('验证码发送响应:', response);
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
    const response = await request.post<TokenResponse>('/api/users/register', { 
      email, 
      password, 
      code,
      name: username 
    }, {
      withCredentials: false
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
    const response = await request.post<TokenResponse>('/api/users/login', { 
      email, 
      password 
    }, {
      withCredentials: false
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
  return request.post<ApiResponse>('/api/users/reset-password', {
    email,
    code,
    password
  });
};