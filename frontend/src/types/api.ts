/**
 * API响应基础接口
 */
export interface ApiResponse<T = any> {
  success: boolean;
  message: string;
  data?: T;
  code?: number;
}

/**
 * API错误响应接口
 */
export interface ErrorResponse {
  success: boolean;
  code?: number;
  message?: string;
  errors?: {
    [key: string]: string | string[];
  } | string[];
  originalError?: any;
  originalResponse?: any;
}

/**
 * 用户信息接口
 */
export interface UserInfo {
  id: string | number;
  email: string;
  username?: string;
  name?: string;
  avatar?: string;
  createdAt?: string;
  updatedAt?: string;
  created_at?: string;
  updated_at?: string;
}

/**
 * Token响应格式
 */
export interface TokenResponse {
  access_token: string;
  refresh_token?: string;
  token_type?: string;
  expires_in?: number;
  user?: UserInfo;
}

/**
 * 验证码请求参数
 */
export interface VerifyCodeParams {
  email: string;
  type?: 'register' | 'login' | 'resetPassword';
}

/**
 * 分页响应格式
 */
export interface PaginationResponse<T> {
  items: T[];
  total: number;
  page: number;
  size: number;
  total_pages: number;
  has_next?: boolean;
  has_prev?: boolean;
}

/**
 * 分页查询参数
 */
export interface PaginationQuery {
  page?: number;
  size?: number;
  sort_by?: string;
  order?: 'asc' | 'desc';
  search?: string;
}

/**
 * 登录请求参数
 */
export interface LoginParams {
  email: string;
  password: string;
  code?: string;
}

/**
 * 注册请求参数
 */
export interface RegisterParams extends Omit<LoginParams, 'code'> {
  username: string;
  code: string;
}

// 用户角色
export enum UserRole {
  USER = 'user',
  ADMIN = 'admin',
}

// 用户状态
export enum UserStatus {
  ACTIVE = 'active',
  INACTIVE = 'inactive',
  BANNED = 'banned',
}

// 小说相关接口
export interface NovelInfo {
  id: string;           // UUID 格式
  title: string;
  description: string;
  cover_url?: string;
  author_id: string;    // 关联到用户ID
  status: NovelStatus;
  word_count: number;
  chapter_count: number;
  created_at: string;   // ISO 8601 格式
  updated_at: string;   // ISO 8601 格式
}

// 小说状态
export enum NovelStatus {
  DRAFT = 'draft',
  PUBLISHED = 'published',
  COMPLETED = 'completed',
  ARCHIVED = 'archived',
}

/**
 * 用户信息响应接口
 */
export interface UserResponse {
  id: number | string;
  username: string;
  email: string;
  avatar?: string;
  role?: string;
  createdAt?: string;
  updatedAt?: string;
} 