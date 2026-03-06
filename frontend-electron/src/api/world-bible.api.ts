/**
 * 世界圣经 API 客户端
 * 
 * 调用新的世界圣经后端 API
 */

import { apiClient } from './client';

// ==================== 类型定义 ====================

export interface Character {
  id: string;
  name: string;
  aliases: string[];
  basic_info: {
    age?: number;
    gender?: string;
    occupation?: string;
  };
  personality: {
    traits: string[];
    description: string;
  };
  background: {
    birthplace?: string;
    family?: string;
    education?: string;
  };
  current_state: {
    power_level?: string;
    location?: string;
    status: string;
    last_appearance?: number;
  };
  source: 'user' | 'l1_extracted' | 'agent';
  created_at: string;
  updated_at: string;
}

export interface Conflict {
  id: string;
  name: string;
  type: string;
  description: string;
  status: string;
  intensity: number;
  participants: Array<{
    entity: string;
    role: string;
    stance: string;
  }>;
  timeline: Array<{
    chapter: number;
    event: string;
    action: string;
  }>;
}

export interface Foreshadowing {
  id: string;
  title: string;
  description: string;
  planted_at: number;
  planted_context: string;
  status: 'active' | 'resolved' | 'abandoned';
  importance: number;
  hints: Array<{
    chapter: number;
    content: string;
  }>;
  resolution?: string;
  resolved_at?: number;
}

// ==================== 角色 API ====================

export const characterApi = {
  /**
   * 获取角色列表
   */
  async getCharacters(projectPath: string, source?: string) {
    const params: any = { project_path: projectPath };
    if (source) params.source = source;
    
    const response = await apiClient.get('/characters', { params });
    return response.data;
  },

  /**
   * 获取角色详情
   */
  async getCharacter(projectPath: string, characterId: string) {
    const response = await apiClient.get(`/characters/${characterId}`, {
      params: { project_path: projectPath }
    });
    return response.data;
  },

  /**
   * 创建角色
   */
  async createCharacter(projectPath: string, data: {
    name: string;
    aliases?: string[];
    age?: number;
    gender?: string;
    occupation?: string;
    personality_traits?: string[];
    personality_description?: string;
    birthplace?: string;
    family?: string;
    education?: string;
  }) {
    const response = await apiClient.post('/characters', data, {
      params: { project_path: projectPath }
    });
    return response.data;
  },

  /**
   * 更新角色
   */
  async updateCharacter(projectPath: string, characterId: string, data: {
    name?: string;
    aliases?: string[];
    age?: number;
    gender?: string;
    occupation?: string;
    personality_traits?: string[];
    personality_description?: string;
    birthplace?: string;
    family?: string;
    education?: string;
    power_level?: string;
    location?: string;
    status?: string;
  }) {
    const response = await apiClient.put(`/characters/${characterId}`, data, {
      params: { project_path: projectPath }
    });
    return response.data;
  },

  /**
   * 删除角色
   */
  async deleteCharacter(projectPath: string, characterId: string) {
    const response = await apiClient.delete(`/characters/${characterId}`, {
      params: { project_path: projectPath }
    });
    return response.data;
  },
};

// ==================== 矛盾 API ====================

export const conflictApi = {
  /**
   * 获取矛盾列表
   */
  async getConflicts(projectPath: string, statusFilter?: string) {
    const params: any = { project_path: projectPath };
    if (statusFilter) params.status_filter = statusFilter;
    
    const response = await apiClient.get('/conflicts', { params });
    return response.data;
  },

  /**
   * 创建矛盾
   */
  async createConflict(projectPath: string, data: {
    name: string;
    type: string;
    description: string;
    intensity?: number;
  }) {
    const response = await apiClient.post('/conflicts', data, {
      params: { project_path: projectPath }
    });
    return response.data;
  },

  /**
   * 更新矛盾
   */
  async updateConflict(projectPath: string, conflictId: string, data: any) {
    const response = await apiClient.put(`/conflicts/${conflictId}`, data, {
      params: { project_path: projectPath }
    });
    return response.data;
  },

  /**
   * 删除矛盾
   */
  async deleteConflict(projectPath: string, conflictId: string) {
    const response = await apiClient.delete(`/conflicts/${conflictId}`, {
      params: { project_path: projectPath }
    });
    return response.data;
  },
};

// ==================== 伏笔 API ====================

export const foreshadowingApi = {
  /**
   * 获取伏笔列表
   */
  async getForeshadowing(projectPath: string, statusFilter?: string) {
    const params: any = { project_path: projectPath };
    if (statusFilter) params.status_filter = statusFilter;
    
    const response = await apiClient.get('/foreshadowing', { params });
    return response.data;
  },

  /**
   * 创建伏笔
   */
  async createForeshadowing(projectPath: string, data: {
    title: string;
    description: string;
    planted_at: number;
    planted_context?: string;
    importance?: number;
  }) {
    const response = await apiClient.post('/foreshadowing', data, {
      params: { project_path: projectPath }
    });
    return response.data;
  },

  /**
   * 更新伏笔
   */
  async updateForeshadowing(projectPath: string, foreshadowingId: string, data: any) {
    const response = await apiClient.put(`/foreshadowing/${foreshadowingId}`, data, {
      params: { project_path: projectPath }
    });
    return response.data;
  },

  /**
   * 删除伏笔
   */
  async deleteForeshadowing(projectPath: string, foreshadowingId: string) {
    const response = await apiClient.delete(`/foreshadowing/${foreshadowingId}`, {
      params: { project_path: projectPath }
    });
    return response.data;
  },
};

// ==================== 世界设定 API ====================

export const worldbuildingApi = {
  /**
   * 获取世界设定
   */
  async getWorldbuilding(projectPath: string) {
    const response = await apiClient.get('/worldbuilding', {
      params: { project_path: projectPath }
    });
    return response.data;
  },

  /**
   * 更新世界设定
   */
  async updateWorldbuilding(projectPath: string, data: any) {
    const response = await apiClient.put('/worldbuilding', data, {
      params: { project_path: projectPath }
    });
    return response.data;
  },

  /**
   * 获取力量体系列表
   */
  async getPowerSystems(projectPath: string) {
    const response = await apiClient.get('/worldbuilding/power-systems', {
      params: { project_path: projectPath }
    });
    return response.data;
  },

  /**
   * 获取地点列表
   */
  async getLocations(projectPath: string) {
    const response = await apiClient.get('/worldbuilding/locations', {
      params: { project_path: projectPath }
    });
    return response.data;
  },
};

// ==================== 大纲 API ====================

export const outlineApi = {
  /**
   * 获取大纲
   */
  async getOutline(projectPath: string) {
    const response = await apiClient.get('/outline', {
      params: { project_path: projectPath }
    });
    return response.data;
  },

  /**
   * 更新大纲
   */
  async updateOutline(projectPath: string, data: any) {
    const response = await apiClient.put('/outline', data, {
      params: { project_path: projectPath }
    });
    return response.data;
  },

  /**
   * 获取卷列表
   */
  async getVolumes(projectPath: string) {
    const response = await apiClient.get('/outline/volumes', {
      params: { project_path: projectPath }
    });
    return response.data;
  },

  /**
   * 创建卷
   */
  async createVolume(projectPath: string, data: {
    title: string;
    description?: string;
    order: number;
  }) {
    const response = await apiClient.post('/outline/volumes', data, {
      params: { project_path: projectPath }
    });
    return response.data;
  },
};

export default {
  character: characterApi,
  conflict: conflictApi,
  foreshadowing: foreshadowingApi,
  worldbuilding: worldbuildingApi,
  outline: outlineApi,
};
