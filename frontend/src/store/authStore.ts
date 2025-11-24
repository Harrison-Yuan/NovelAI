import { atom } from 'jotai';
import { atomWithStorage } from 'jotai/utils';
import type { UserInfo } from '@/types/api';
import { 
  login as loginApi, 
  register as registerApi, 
  getCurrentUser, 
  logout as logoutApi,
  sendVerificationCode,
  resetPassword
} from '@/api/auth';

// 存储用户信息的atom
export const userAtom = atomWithStorage<UserInfo | null>('user', null);

// 加载状态
export const loadingAtom = atom(false);

// 错误信息
export const errorAtom = atom<string | null>(null);

// 认证状态
export const isAuthenticatedAtom = atom(
  (get) => !!get(userAtom)
);

// 初始化认证
export const initAuth = atom(
  null,
  async (get, set) => {
    const token = localStorage.getItem('token');
    if (token) {
      // 检查是否是无效的测试 token
      if (token.startsWith('dev_test_token') || token.length < 50) {
        console.warn('检测到无效的测试 token，已自动清除');
        localStorage.removeItem('token');
        localStorage.removeItem('refresh_token');
        set(userAtom, null);
        return;
      }
      
      try {
        set(loadingAtom, true);
        const response = await getCurrentUser();
        if (response && response.success && response.data) {
          set(userAtom, response.data);
        }
      } catch (err) {
        console.error('Failed to get current user:', err);
        localStorage.removeItem('token');
        localStorage.removeItem('refresh_token');
        set(userAtom, null);
      } finally {
        set(loadingAtom, false);
      }
    }
  }
);

// 登录
export const login = atom(
  null,
  async (get, set, { email, password }: { email: string; password: string }) => {
    try {
      set(errorAtom, null);
      set(loadingAtom, true);
      
      const response = await loginApi(email, password);
      
      if (response.success) {
        const userResponse = await getCurrentUser();
        if (userResponse.data) {
          set(userAtom, userResponse.data);
        }
      } else {
        throw new Error(response.message || '登录失败');
      }
    } catch (err: any) {
      // 设置错误信息
      const errorMessage = err.message || '登录失败';
      set(errorAtom, errorMessage);
      
      // 检查是否是用户不存在的错误，需要注册
      if (err.needRegister || err.code === 404) {
        throw {
          ...err,
          message: errorMessage,
          needRegister: true
        };
      }
      
      throw new Error(errorMessage);
    } finally {
      set(loadingAtom, false);
    }
  }
);

// 注册
export const register = atom(
  null,
  async (get, set, { 
    username, 
    email, 
    password, 
    code 
  }: { 
    username: string; 
    email: string; 
    password: string;
    code: string;
  }) => {
    try {
      set(errorAtom, null);
      set(loadingAtom, true);
      
      const response = await registerApi(email, password, code, username);
      
      if (response.success) {
        const userResponse = await getCurrentUser();
        if (userResponse.data) {
          set(userAtom, userResponse.data);
        }
        return true;
      } else {
        throw new Error(response.message || '注册失败');
      }
    } catch (err: any) {
      const errorMessage = err.message || '注册失败';
      set(errorAtom, errorMessage);
      throw new Error(errorMessage);
    } finally {
      set(loadingAtom, false);
    }
  }
);

// 登出
export const logout = atom(
  null,
  async (get, set) => {
    try {
      set(errorAtom, null);
      set(loadingAtom, true);
      
      await logoutApi();
      set(userAtom, null);
    } catch (err: any) {
      const errorMessage = err.message || '登出失败';
      set(errorAtom, errorMessage);
      throw new Error(errorMessage);
    } finally {
      set(loadingAtom, false);
    }
  }
);

// 发送验证码
export const sendCode = atom(
  null,
  async (get, set, { 
    email, 
    type 
  }: { 
    email: string; 
    type: 'register' | 'login' | 'resetPassword'
  }) => {
    try {
      set(loadingAtom, true);
      console.log('准备发送验证码:', email, type);
      const response = await sendVerificationCode(email, type);
      console.log('验证码发送结果:', response);
      return response;
    } catch (err: any) {
      console.error('发送验证码出错:', err);
      throw new Error(err.message || '发送验证码失败');
    } finally {
      set(loadingAtom, false);
    }
  }
);

// 重置密码
export const resetPass = atom(
  null,
  async (get, set, { 
    email, 
    code, 
    password 
  }: { 
    email: string; 
    code: string;
    password: string;
  }) => {
    try {
      const response = await resetPassword(email, code, password);
      return response;
    } catch (err: any) {
      throw new Error(err.message || '重置密码失败');
    }
  }
);