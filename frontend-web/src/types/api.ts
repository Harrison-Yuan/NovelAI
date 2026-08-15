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

// ======================== 作品配置状态管理类型 ========================

export interface StepConfigStatus {
  genre: boolean           // 类型主题配置
  worldbuilding: boolean   // 世界观构建配置
  characters: boolean      // 角色配置
  conflicts: boolean       // 矛盾体系配置
  outline: boolean         // 大纲配置
  chapters: boolean        // 章节配置
  draft: boolean          // 初稿配置
  logic: boolean          // 逻辑检查配置
  style: boolean          // 文学性配置
}

export interface WorkStepStatus {
  current_step: number                      // 当前步骤 (0-3)
  step_configs: StepConfigStatus           // 各配置项状态
  steps_completed: boolean[]               // 各步骤完成状态 [step0, step1, step2, step3]
}

// ======================== 占位数据结构 (为未来扩展预留) ========================

export interface CharacterBasic {
  id?: number
  name?: string
  description?: string
  // 预留：未来可扩展为完整的角色模型
}

export interface OutlineBasic {
  id?: number
  title?: string
  content?: string
  // 预留：未来可扩展为完整的大纲模型
}

export interface ChapterBasic {
  id?: number
  title?: string
  summary?: string
  // 预留：未来可扩展为完整的章节模型
}

// ======================== 完整配置响应类型 ========================

export interface WorkCompleteConfig {
  // 核心信息 (已实现)
  basic_info: Work
  
  // 扩展信息 (未来实现，当前为占位)
  characters: CharacterBasic[]
  outlines: OutlineBasic[]
  chapters: ChapterBasic[]
  
  // 步骤状态管理
  step_status: WorkStepStatus
  
  // 元数据
  config_version: string        // 配置数据版本，用于未来升级兼容
  last_updated: string         // 最后更新时间
}

export interface WorkCompleteConfigResponse extends ApiResponse {
  data?: WorkCompleteConfig
}

// ======================== 配置更新类型 ========================

export interface WorkConfigUpdate {
  basic_info?: Partial<WorkCreate>     // 基础信息更新
  step_status?: WorkStepStatus         // 步骤状态更新
  // 预留：未来可添加其他模块的更新
}

export interface WorkConfigUpdateResponse extends ApiResponse {
  data?: {
    work_id: string
    updated_at: string
  } | any
} 