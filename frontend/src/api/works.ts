import request from '@/utils/request';

// 作品创建数据类型
export interface WorkCreateData {
  work_name: string;
  novel_genre: string;
  writing_style: string;
  basic_info_extra?: { [key: string]: any };
  worldbuilding?: {
    environment_setting?: string;
    social_structure?: string;
    rule_system?: string;
    historical_background?: string;
    structured_settings?: { [key: string]: any }; // 新增结构化数据支持
    worldbuilding_extra?: { 
      uniqueFeatures?: string[];
      mysteryElements?: any[];
      metadata?: {
        version?: string;
        lastUpdated?: string;
        totalKeywords?: number;
      };
      [key: string]: any;
    };
  };
}

// 获取作品列表
export function fetchWorks(params?: { skip?: number; limit?: number; title?: string; genre?: string }) {
  // 修改API路径为'/works/list'，符合后端API设计
  return request.get('/works/list', { params });
}

// 创建作品
export function createWork(data: WorkCreateData) {
  // 更新路径为'/works/create'，匹配后端API路由
  return request.post('/works/create', data);
}

// 删除作品
export function deleteWork(id: string) {
  // 确保id是有效的哈希ID
  if (!id || typeof id !== 'string' || id.length !== 6) {
    return Promise.reject({
      success: false, 
      message: '无效的作品ID',
      code: 400
    });
  }
  
  // 添加请求配置以确保正确处理参数
  return request.delete(`/works/${id}`, {
    // 避免请求体为空导致的潜在问题
    headers: {
      'Content-Type': 'application/json'
    }
  });
}

// 获取作品详情
export function getWork(id: string) {
  if (!id || typeof id !== 'string' || id.length !== 6) {
    return Promise.reject({
      success: false, 
      message: '无效的作品ID',
      code: 400
    });
  }
  return request.get(`/works/${id}`);
}

// 更新作品
export function updateWork(id: string, data: any) {
  if (!id || typeof id !== 'string' || id.length !== 6) {
    return Promise.reject({
      success: false, 
      message: '无效的作品ID',
      code: 400
    });
  }
  return request.put(`/works/${id}`, data);
}

// ======================== 快速配置API ========================

// 快速更新作品基础信息（只包含核心三要素）
export const updateWorkBasic = async (
  workId: string, 
  basicData: StepThemeConfig
): Promise<any> => {
  try {
    const response = await request.put(`/works/${workId}/basic`, basicData);
    console.log('快速更新作品基础信息成功:', response);
    return response;
  } catch (error: any) {
    console.error('快速更新作品基础信息失败:', error);
    throw error;
  }
};

// ======================== 配置管理API ========================

// 基础配置数据类型定义
export interface StepThemeConfig {
  work_name: string
  novel_genre: string
  writing_style: string
}

// ======================== 世界观保存API ========================

// 新的简化数据格式
export interface SimplifiedWorldbuildingData {
  social: {
    env: string[];      // 环境设定内容数组
    soc: string[];      // 社会结构内容数组  
    rules: string[];    // 规则体系内容数组
    history: string[];  // 历史背景内容数组
  };
}

// 世界观保存数据类型
export interface WorldbuildingSaveData {
  environment_setting?: string;
  social_structure?: string;
  rule_system?: string;
  historical_background?: string;
  structured_settings?: { [key: string]: any }; // 结构化数据
  simplified_data?: SimplifiedWorldbuildingData; // 新的简化数据格式
  worldbuilding_extra?: { 
    uniqueFeatures?: string[];
    mysteryElements?: any[];
    metadata?: {
      version?: string;
      lastUpdated?: string;
      totalKeywords?: number;
    };
    [key: string]: any;
  };
}

// 世界观保存响应
export interface WorldbuildingSaveResponse {
  success: boolean;
  message: string;
  data?: any;
}

// 独立保存世界观设定
export const saveWorldbuilding = async (
  workId: string, 
  worldbuildingData: WorldbuildingSaveData
): Promise<WorldbuildingSaveResponse> => {
  try {
    const response = await request.put(`/works/${workId}/worldbuilding`, worldbuildingData);
    console.log('保存世界观设定成功:', response);
    return response;
  } catch (error: any) {
    console.error('保存世界观设定失败:', error);
    throw error;
  }
};

// 获取世界观设定
export const getWorldbuilding = async (workId: string): Promise<WorldbuildingSaveResponse> => {
  try {
    const response = await request.get(`/works/${workId}/worldbuilding`);
    console.log('获取世界观设定成功:', response);
    return response;
  } catch (error: any) {
    console.error('获取世界观设定失败:', error);
    throw error;
  }
};

// ======================== 简化世界观API接口 ========================

// 简化世界观数据类型 - 用户需要的数据结构
export interface SimplifiedWorldbuildingData {
  env: string[];      // 环境设定内容数组
  soc: string[];      // 社会结构内容数组
  rules: string[];    // 规则体系内容数组
  history: string[];  // 历史背景内容数组
}

// 简化世界观响应
export interface SimplifiedWorldbuildingResponse {
  success: boolean;
  message: string;
  data?: SimplifiedWorldbuildingData;
}

// 保存简化世界观设定 - 只包含必要的4个字段
export const saveSimplifiedWorldbuilding = async (
  workId: string, 
  worldbuildingData: SimplifiedWorldbuildingData
): Promise<SimplifiedWorldbuildingResponse> => {
  try {
    console.log('发送简化世界观数据:', worldbuildingData);
    const response = await request.put(`/works/${workId}/worldbuilding-simple`, worldbuildingData);
    console.log('保存简化世界观设定成功:', response);
    return response;
  } catch (error: any) {
    console.error('保存简化世界观设定失败:', error);
    throw error;
  }
};

// 获取简化世界观设定 - 只返回必要的4个字段
export const getSimplifiedWorldbuilding = async (workId: string): Promise<SimplifiedWorldbuildingResponse> => {
  try {
    const response = await request.get(`/works/${workId}/worldbuilding-simple`);
    console.log('获取简化世界观设定成功:', response);
    return response;
  } catch (error: any) {
    console.error('获取简化世界观设定失败:', error);
    throw error;
  }
};

export interface StepWorldConfig {
  env: string[]
  soc: string[]
  rules: string[]
  history: string[]
}

export interface WorkBasicConfig {
  stepTheme: StepThemeConfig
  stepWorld: StepWorldConfig
}

export interface WorkBasicConfigResponse {
  response: Record<string, any>
  // success: boolean
  // message: string
  // data: WorkBasicConfig
}

// 完整配置数据类型定义
export interface StepConfigStatus {
  genre: boolean
  worldbuilding: boolean
  characters: boolean
  conflicts: boolean
  outline: boolean
  chapters: boolean
  draft: boolean
  logic: boolean
  style: boolean
}

export interface WorkStepStatus {
  current_step: number
  step_configs: StepConfigStatus
  steps_completed: boolean[]
}

export interface CharacterBasic {
  id?: number
  name?: string
  description?: string
}

export interface OutlineBasic {
  id?: number
  title?: string
  content?: string
}

export interface ChapterBasic {
  id?: number
  title?: string
  summary?: string
}

export interface WorkCompleteConfig {
  basic_info: any
  characters: CharacterBasic[]
  outlines: OutlineBasic[]
  chapters: ChapterBasic[]
  step_status: WorkStepStatus
  config_version: string
  last_updated: string
}

export interface WorkConfigUpdate {
  basic_info?: Partial<WorkCreateData>
  step_status?: WorkStepStatus
}

export interface WorkCompleteConfigResponse {
  success: boolean
  message: string
  data: WorkCompleteConfig
}

export interface WorkConfigUpdateResponse {
  success: boolean
  message: string
  data: any
}

// 获取作品基础配置
export const getWorkBasicConfig = async (workId: string): Promise<any> => {
  try {
    const response = await request.get(`/works/${workId}/basic-config`);
    console.log('获取作品基础配置成功:', response);
    return response;
  } catch (error: any) {
    console.error('获取作品基础配置失败:', error);
    throw error;
  }
};

// 获取作品完整配置
export const getWorkCompleteConfig = async (workId: string): Promise<any> => {
  try {
    const response = await request.get(`/works/${workId}/complete`);
    console.log('获取作品完整配置成功:', response);
    return response;
  } catch (error: any) {
    console.error('获取作品完整配置失败:', error);
    throw error;
  }
};

// 更新作品配置
export const updateWorkConfig = async (workId: string, configData: WorkConfigUpdate): Promise<WorkConfigUpdateResponse> => {
  try {
    const response = await request.put(`/works/${workId}/config`, configData);
    console.log('更新作品配置成功:', response.data);
    return response.data;
  } catch (error: any) {
    console.error('更新作品配置失败:', error);
    throw error;
  }
};

// ======================== 未来扩展预留API ========================

// 获取作品角色信息 (预留接口)
export function getWorkCharacters(id: string) {
  if (!id || typeof id !== 'string' || id.length !== 6) {
    return Promise.reject({
      success: false, 
      message: '无效的作品ID',
      code: 400
    });
  }
  return request.get(`/works/${id}/characters`);
}

// 获取作品大纲信息 (预留接口)
export function getWorkOutlines(id: string) {
  if (!id || typeof id !== 'string' || id.length !== 6) {
    return Promise.reject({
      success: false, 
      message: '无效的作品ID',
      code: 400
    });
  }
  return request.get(`/works/${id}/outlines`);
}