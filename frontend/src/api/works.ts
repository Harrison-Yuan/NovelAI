import fetchApi from '@/utils/fetchClient';
import { callStreamingAPI, createStreamingAPICall, StreamingCallbacks } from '@/utils/streamingUtils';

// 作品创建数据类型
export interface WorkCreateData {
  work_name: string;
  novel_genre: string;
  writing_style: string;
  core_selling_point?: string;
  target_audience?: string;
  protagonist_archetype?: string;
  core_theme?: string;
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
  return fetchApi.get('/works/list', { params });
}

// 创建作品
export function createWork(data: WorkCreateData) {
  // 更新路径为'/works/create'，匹配后端API路由
  return fetchApi.post('/works/create', data);
}

// 删除作品
export function deleteWork(id: string) {
  // 基本验证：确保id存在且为字符串
  if (!id || typeof id !== 'string' || id.trim() === '') {
    return Promise.reject({
      success: false, 
      message: '无效的作品ID',
      code: 400
    });
  }
  
  // 添加请求配置以确保正确处理参数
  return fetchApi.delete(`/works/${id.trim()}`, {
    // 避免请求体为空导致的潜在问题
    headers: {
      'Content-Type': 'application/json'
    }
  });
}

// 获取作品详情
export function getWork(id: string) {
  if (!id || typeof id !== 'string' || id.trim() === '') {
    return Promise.reject({
      success: false, 
      message: '无效的作品ID',
      code: 400
    });
  }
  return fetchApi.get(`/works/${id.trim()}`);
}

// 更新作品
export function updateWork(id: string, data: any) {
  if (!id || typeof id !== 'string' || id.trim() === '') {
    return Promise.reject({
      success: false, 
      message: '无效的作品ID',
      code: 400
    });
  }
  return fetchApi.put(`/works/${id.trim()}`, data);
}

// ======================== 快速配置API ========================

// 快速更新作品基础信息（只包含核心三要素）
export const updateWorkBasic = async (
  workId: string, 
  basicData: StepThemeConfig
): Promise<any> => {
  try {
    const response = await fetchApi.put(`/works/${workId}/basic`, basicData);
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
  core_selling_point?: string
  target_audience?: string
  protagonist_archetype?: string
  core_theme?: string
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
    const response = await fetchApi.put(`/works/${workId}/worldbuilding`, worldbuildingData);
    return response;
  } catch (error: any) {
    console.error('保存世界观设定失败:', error);
    throw error;
  }
};

// 获取世界观设定
export const getWorldbuilding = async (workId: string): Promise<WorldbuildingSaveResponse> => {
  try {
    const response = await fetchApi.get(`/works/${workId}/worldbuilding`);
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
    const response = await fetchApi.put(`/works/${workId}/worldbuilding-simple`, worldbuildingData);
    return response;
  } catch (error: any) {
    console.error('保存简化世界观设定失败:', error);
    throw error;
  }
};

// 获取简化世界观设定 - 只返回必要的4个字段
export const getSimplifiedWorldbuilding = async (workId: string): Promise<SimplifiedWorldbuildingResponse> => {
  try {
    const response = await fetchApi.get(`/works/${workId}/worldbuilding-simple`);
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
  success: boolean;
  message: string;
  data: WorkBasicConfig;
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

// ======================== 拆分后的配置API ========================

// 获取作品主题与类型配置（新版本）
export const getWorkThemeConfig = async (workId: string): Promise<any> => {
  try {
    
    // 基本验证：确保workId存在且为字符串
    if (!workId || typeof workId !== 'string' || workId.trim() === '') {
      console.error('无效的workId:', workId);
      throw new Error('作品ID不能为空');
    }
    
    const response = await fetchApi.get(`/works/theme-config`, { 
      params: { workId: workId.trim() } 
    });
    return response;
  } catch (error: any) {
    console.error('获取作品主题配置失败:', error);
    throw error;
  }
};

// 获取作品世界观配置
export const getWorkWorldConfig = async (workId: string): Promise<any> => {
  try {
    
    // 基本验证：确保workId存在且为字符串
    if (!workId || typeof workId !== 'string' || workId.trim() === '') {
      console.error('无效的workId:', workId);
      throw new Error('作品ID不能为空');
    }
    
    const response = await fetchApi.get(`/works/world-config`, { 
      params: { workId: workId.trim() } 
    });
    return response;
  } catch (error: any) {
    console.error('获取作品世界观配置失败:', error);
    throw error;
  }
};

// ======================== 角色相关API ========================

// 角色列表数据类型
export interface CharacterListItem {
  id: string;
  name: string;
}

export interface CharacterListResponse {
  success: boolean;
  message: string;
  data?: {
    characters: CharacterListItem[];
    character_count: number;
  };
}

// 角色详情数据类型
export interface CharacterDetail {
  id: string;
  name: string;
  description: string;
  character_profile: any;
}

export interface CharacterDetailResponse {
  success: boolean;
  message: string;
  data?: CharacterDetail;
}

// 获取作品角色列表（仅包含ID和名称）
export const getWorkCharacterList = async (workId: string): Promise<CharacterListResponse> => {
  try {
    
    // 基本验证：确保workId存在且为字符串
    if (!workId || typeof workId !== 'string' || workId.trim() === '') {
      console.error('无效的workId:', workId);
      throw new Error('作品ID不能为空');
    }
    
    const response = await fetchApi.get(`/works/character-list`, { 
      params: { workId: workId.trim() } 
    });
    return response;
  } catch (error: any) {
    console.error('获取作品角色列表失败:', error);
    throw error;
  }
};

// 获取单个角色详情
export const getCharacterDetail = async (workId: string, characterId: string): Promise<CharacterDetailResponse> => {
  try {
    
    // 基本验证：确保workId和characterId存在且为字符串
    if (!workId || typeof workId !== 'string' || workId.trim() === '') {
      console.error('无效的workId:', workId);
      throw new Error('作品ID不能为空');
    }
    
    if (!characterId || typeof characterId !== 'string' || characterId.trim() === '') {
      console.error('无效的characterId:', characterId);
      throw new Error('角色ID不能为空');
    }
    
    const response = await fetchApi.get(`/works/character-detail`, { 
      params: { 
        workId: workId.trim(),
        characterId: characterId.trim()
      } 
    });
    return response;
  } catch (error: any) {
    console.error('获取角色详情失败:', error);
    throw error;
  }
};

// 获取作品人物塑造配置（兼容性保留，使用角色列表接口）
export const getWorkCharacterConfig = async (workId: string): Promise<any> => {
  try {
    
    // 基本验证：确保workId存在且为字符串
    if (!workId || typeof workId !== 'string' || workId.trim() === '') {
      console.error('无效的workId:', workId);
      throw new Error('作品ID不能为空');
    }
    
    // 使用新的角色列表接口
    const response = await getWorkCharacterList(workId);
    
    // 转换为兼容格式
    const compatibleResponse = {
      success: response.success,
      message: response.message,
      data: {
        characters: response.data?.characters || [],
        character_count: response.data?.character_count || 0,
        main_characters: [], // 兼容性字段，可根据需要填充
        supporting_characters: [] // 兼容性字段，可根据需要填充
      }
    };
    
    return compatibleResponse;
  } catch (error: any) {
    console.error('获取作品人物配置失败（兼容模式）:', error);
    throw error;
  }
};

// ======================== 兼容性保留API ========================

// 基本配置接口
export interface StepBasicConfig {
  novel_genre: string;
  writing_style: string;
  core_selling_point?: string;
  target_audience?: string;
}

// 更新作品基本配置步骤（独立基本配置页面）
export const updateWorkStepBasicConfig = async (
  workId: string, 
  basicData: StepBasicConfig
): Promise<any> => {
  try {
    return await fetchApi.put(`/works/${workId}/step-basic-config`, basicData);
  } catch (error) {
    throw error;
  }
};

// 获取作品基本配置步骤（独立基本配置页面）
export const getWorkStepBasicConfig = async (workId: string): Promise<any> => {
  try {
    return await fetchApi.get(`/works/${workId}/step-basic-config`);
  } catch (error) {
    throw error;
  }
};

// 更新作品基本配置（原有接口保持兼容）
export const updateWorkBasicConfig = async (
  workId: string, 
  basicData: StepBasicConfig
): Promise<any> => {
  try {
    const response = await fetchApi.put(`/works/${workId}/basic-config`, basicData);
    return response;
  } catch (error: any) {
    console.error('更新作品基本配置失败:', error);
    throw error;
  }
};

// 获取作品基本配置（原有接口保持兼容）
export const getWorkBasicConfig = async (workId: string): Promise<any> => {
  try {
    const response = await fetchApi.get(`/works/${workId}/basic-config`);
    return response;
  } catch (error: any) {
    console.error('获取作品基本配置失败:', error);
    throw error;
  }
};

// 主题配置接口
export interface StepThemeConfigUpdate {
  work_name: string;
  protagonist_archetype?: string;
  core_theme?: string;
}

// 更新作品主题配置步骤（独立主题配置页面）
export const updateWorkStepThemeConfig = async (
  workId: string, 
  themeData: StepThemeConfigUpdate
): Promise<any> => {
  try {
    return await fetchApi.put(`/works/${workId}/step-theme-config`, themeData);
  } catch (error) {
    throw error;
  }
};

// 获取作品主题配置步骤（独立主题配置页面）
export const getWorkStepThemeConfig = async (workId: string): Promise<any> => {
  try {
    return await fetchApi.get(`/works/${workId}/step-theme-config`);
  } catch (error) {
    throw error;
  }
};

// 更新作品主题配置（原有接口保持兼容）
export const updateWorkThemeConfig = async (
  workId: string, 
  themeData: StepThemeConfigUpdate
): Promise<any> => {
  try {
    const response = await fetchApi.put(`/works/${workId}/theme-config`, themeData);
    return response;
  } catch (error: any) {
    console.error('更新作品主题配置失败:', error);
    throw error;
  }
};

// 获取作品基础配置（保留用于兼容性，内部调用新的拆分接口）
export const getWorkBasicConfigOld = async (workId: string): Promise<any> => {
  try {
    
    // 基本验证：确保workId存在且为字符串
    if (!workId || typeof workId !== 'string' || workId.trim() === '') {
      throw new Error('作品ID不能为空');
    }
    
    // 并行调用三个新接口
    const [themeResponse, worldResponse, characterResponse] = await Promise.all([
      getWorkThemeConfig(workId),
      getWorkWorldConfig(workId),
      getWorkCharacterConfig(workId)
    ]);
    
    // 组合成原有格式以保持兼容性
    const combinedResponse = {
      success: true,
      message: '获取作品基础配置成功',
      data: {
        stepTheme: themeResponse.data,
        stepWorld: worldResponse.data,
        stepCharacter: characterResponse.data
      }
    };
    
    return combinedResponse;
  } catch (error: any) {
    console.error('获取作品基础配置失败（兼容模式）:', error);
    throw error;
  }
};

// 获取作品完整配置
export const getWorkCompleteConfig = async (workId: string): Promise<any> => {
  try {
    const response = await fetchApi.get(`/works/${workId}/complete`);
    return response;
  } catch (error: any) {
    console.error('获取作品完整配置失败:', error);
    throw error;
  }
};

// 更新作品配置
export const updateWorkConfig = async (workId: string, configData: WorkConfigUpdate): Promise<WorkConfigUpdateResponse> => {
  try {
    const response = await fetchApi.put(`/works/${workId}/config`, configData);
    return response.data;
  } catch (error: any) {
    console.error('更新作品配置失败:', error);
    throw error;
  }
};

// ======================== AI生成相关API ========================

// 生成作品标题 - 流式接口
export const generateWorkTitle = async (
  workId: string,
  callbacks: StreamingCallbacks
): Promise<void> => {
  if (!workId) {
    callbacks.onError?.('作品ID不能为空');
    return;
  }

  const apiBaseUrl = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';
  const apiCall = createStreamingAPICall(`${apiBaseUrl}/api/works/${workId}/generate/work-title/stream`);
  await callStreamingAPI(apiCall, callbacks);
};

export const generateProtagonistArchetype = async (
  workId: string,
  callbacks: StreamingCallbacks
): Promise<void> => {
  if (!workId || typeof workId !== 'string' || workId.trim() === '') {
    callbacks.onError?.('作品ID不能为空');
    return;
  }

  const baseURL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';
  const apiCall = createStreamingAPICall(`${baseURL}/api/works/${workId}/generate/protagonist-archetype/stream`);
  await callStreamingAPI(apiCall, callbacks);
};

// 生成核心主题 - 流式接口
export const generateCoreTheme = async (
  workId: string,
  callbacks: StreamingCallbacks
): Promise<void> => {
  if (!workId || typeof workId !== 'string' || workId.trim() === '') {
    callbacks.onError?.('作品ID不能为空');
    return;
  }

  const baseURL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';
  const apiCall = createStreamingAPICall(`${baseURL}/api/works/${workId}/generate/core-theme/stream`);
  await callStreamingAPI(apiCall, callbacks);
};

// 生成核心冲突
export const generateCoreConflict = async (
  workId: string,
  callbacks: StreamingCallbacks
): Promise<void> => {
  if (!workId || typeof workId !== 'string' || workId.trim() === '') {
    callbacks.onError?.('作品ID不能为空');
    return;
  }

  const baseURL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';
  const apiCall = createStreamingAPICall(`${baseURL}/api/works/${workId}/generate/core-conflict/stream`);
  await callStreamingAPI(apiCall, callbacks);
};

// 生成主线冲突
export const generateMainPlotConflict = async (
  workId: string,
  callbacks: StreamingCallbacks
): Promise<void> => {
  if (!workId || typeof workId !== 'string' || workId.trim() === '') {
    callbacks.onError?.('作品ID不能为空');
    return;
  }

  const baseURL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';
  const apiCall = createStreamingAPICall(`${baseURL}/api/works/${workId}/generate/main-plot-conflict/stream`);
  await callStreamingAPI(apiCall, callbacks);
};

// 生成情景冲突
export const generateEpisodicConflict = async (
  workId: string,
  callbacks: StreamingCallbacks
): Promise<void> => {
  if (!workId || typeof workId !== 'string' || workId.trim() === '') {
    callbacks.onError?.('作品ID不能为空');
    return;
  }

  const baseURL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';
  const apiCall = createStreamingAPICall(`${baseURL}/api/works/${workId}/generate/episodic-conflict/stream`);
  await callStreamingAPI(apiCall, callbacks);
};

// 生成内在冲突
export const generateInternalConflict = async (
  workId: string,
  callbacks: StreamingCallbacks
): Promise<void> => {
  if (!workId || typeof workId !== 'string' || workId.trim() === '') {
    callbacks.onError?.('作品ID不能为空');
    return;
  }

  const baseURL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';
  const apiCall = createStreamingAPICall(`${baseURL}/api/works/${workId}/generate/internal-conflict/stream`);
  await callStreamingAPI(apiCall, callbacks);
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
  return fetchApi.get(`/works/${id}/characters`);
}

// 获取作品大纲信息 (预留接口)
export function getWorkOutlines(id: string) {
  if (!id || typeof id !== 'string' || id.trim() === '') {
    return Promise.reject({
      success: false, 
      message: '无效的作品ID',
      code: 400
    });
  }
  return fetchApi.get(`/works/${id.trim()}/outlines`);
}