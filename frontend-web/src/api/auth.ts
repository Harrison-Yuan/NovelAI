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

// 这里原先有 `forgotPassword` / `resetPassword` 两个函数，打的是 `/users/forgot-password`
// 与 `/users/reset-password`：实测后端路由表里**没有 `/users` 这个前缀**（一条 users 路由都没挂），
// 服务端也没有任何发信能力。⇒ 这两个函数唯一的"成功"路径是把一句谎念给用户听
// （"已向您邮箱发送重置链接"）。通路整个撤掉：找回密码这条路今天不存在，就不写它。
// 要加回来需要先有：users 路由 + 令牌落库 + 一条真能发出邮件的 SMTP 配置（三者都缺）。

// ======================== 第三方登录：只剩真活着的那一条 ========================
//
// 这里原先有**两套**第三方登录通路，而其中一套后端根本不存在：
//   死的：/auth/oauth/url、/auth/oauth/login、/auth/oauth/bind、/auth/oauth/unbind/{provider}、
//         /auth/oauth/bindings  ← 实测 `app.routes` 里一条都没有
//   活的：/auth/wechat/qrcode、/auth/wechat/status/{session_id}、/auth/wechat/bind/qrcode
// 死的那套带着 `wechatLogin()` / `qqLogin()` / `handleThirdPartyCallback()` 与
// `ThirdPartyCallbackPage.tsx`（页面会把 `is_new_user` 念成"🎉 账号创建成功"）——
// 整条链走到 404 再被 catch 兜住，界面上除了转圈以外看不出它坏在哪。
// 今天保留的只有下面这三个函数 + 轮询，它们对应的端点是实测存在的；QQ 登录全仓没有入口。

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
 * ⚠️ 它与 `getWechatLoginStatus` 打的是**同一个端点**（`/auth/wechat/status/{session_id}`），
 *    差别只在注释；`WeChatLoginDialog` 两种模式下用的都是 `getWechatLoginStatus`。
 *    这条属"零读者通路"，本轮没动它（它指向的端点是活的，不构成对外谎）——
 *    登记在上线清单里，与 api 层其余零读者一起按"死码整条删"处理。
 */
export const getWechatBindStatus = async (
  sessionId: string
): Promise<ApiResponse<WechatLoginStatusData>> => {
  return authFetchApi.get<WechatLoginStatusData>(`/auth/wechat/status/${sessionId}`);
};