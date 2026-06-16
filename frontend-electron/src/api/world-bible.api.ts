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
    
    const response = await apiClient.get('/api/characters', { params });
    return response.data;
  },

  /**
   * 获取角色详情
   */
  async getCharacter(projectPath: string, characterId: string) {
    const response = await apiClient.get(`/api/characters/${characterId}`, {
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
    const response = await apiClient.post('/api/characters', data, {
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
    const response = await apiClient.put(`/api/characters/${characterId}`, data, {
      params: { project_path: projectPath }
    });
    return response.data;
  },

  /**
   * 删除角色
   */
  async deleteCharacter(projectPath: string, characterId: string) {
    const response = await apiClient.delete(`/api/characters/${characterId}`, {
      params: { project_path: projectPath }
    });
    return response.data;
  },
};

// ==================== 矛盾 API ====================

export const conflictApi = {
  async getConflicts(projectPath: string, statusFilter?: string) {
    const params: any = { project_path: projectPath };
    if (statusFilter) params.status_filter = statusFilter;
    const response = await apiClient.get('/api/conflicts', { params });
    return response.data;
  },
  async createConflict(projectPath: string, data: {
    name: string;
    type: string;
    description: string;
    intensity?: number;
  }) {
    const response = await apiClient.post('/api/conflicts', data, {
      params: { project_path: projectPath }
    });
    return response.data;
  },
  async updateConflict(projectPath: string, conflictId: string, data: any) {
    const response = await apiClient.put(`/api/conflicts/${conflictId}`, data, {
      params: { project_path: projectPath }
    });
    return response.data;
  },
  async deleteConflict(projectPath: string, conflictId: string) {
    const response = await apiClient.delete(`/api/conflicts/${conflictId}`, {
      params: { project_path: projectPath }
    });
    return response.data;
  },
};

// ==================== 伏笔 API ====================

export const foreshadowingApi = {
  async getForeshadowing(projectPath: string, statusFilter?: string) {
    const params: any = { project_path: projectPath };
    if (statusFilter) params.status_filter = statusFilter;
    const response = await apiClient.get('/api/foreshadowing', { params });
    return response.data;
  },
  async createForeshadowing(projectPath: string, data: {
    title: string;
    description: string;
    planted_at: number;
    planted_context?: string;
    importance?: number;
  }) {
    const response = await apiClient.post('/api/foreshadowing', data, {
      params: { project_path: projectPath }
    });
    return response.data;
  },
  async updateForeshadowing(projectPath: string, foreshadowingId: string, data: any) {
    const response = await apiClient.put(`/api/foreshadowing/${foreshadowingId}`, data, {
      params: { project_path: projectPath }
    });
    return response.data;
  },
  async deleteForeshadowing(projectPath: string, foreshadowingId: string) {
    const response = await apiClient.delete(`/api/foreshadowing/${foreshadowingId}`, {
      params: { project_path: projectPath }
    });
    return response.data;
  },
};

// ==================== 世界设定 API ====================

export const worldbuildingApi = {
  async getWorldbuilding(projectPath: string) {
    const response = await apiClient.get('/api/worldbuilding', {
      params: { project_path: projectPath }
    });
    return response.data;
  },
  async updateWorldbuilding(projectPath: string, data: any) {
    const response = await apiClient.put('/api/worldbuilding', data, {
      params: { project_path: projectPath }
    });
    return response.data;
  },
  async getPowerSystems(projectPath: string) {
    const response = await apiClient.get('/api/worldbuilding/power-systems', {
      params: { project_path: projectPath }
    });
    return response.data;
  },
  async getLocations(projectPath: string) {
    const response = await apiClient.get('/api/worldbuilding/locations', {
      params: { project_path: projectPath }
    });
    return response.data;
  },
};

// ==================== 大纲 API ====================

export const outlineApi = {
  async getOutline(projectPath: string) {
    const response = await apiClient.get('/api/outline', {
      params: { project_path: projectPath }
    });
    return response.data;
  },
  async updateOutline(projectPath: string, data: any) {
    const response = await apiClient.put('/api/outline', data, {
      params: { project_path: projectPath }
    });
    return response.data;
  },

  // ── Volume ──
  async getVolumes(projectPath: string) {
    const response = await apiClient.get('/api/outline/volumes', {
      params: { project_path: projectPath }
    });
    return response.data;
  },
  async createVolume(projectPath: string, data: { title: string; description?: string; order: number }) {
    const response = await apiClient.post('/api/outline/volumes', data, {
      params: { project_path: projectPath }
    });
    return response.data;
  },
  async updateVolume(projectPath: string, volumeId: string, data: { title?: string; description?: string; order?: number }) {
    const response = await apiClient.put(`/api/outline/volumes/${volumeId}`, data, {
      params: { project_path: projectPath }
    });
    return response.data;
  },
  async deleteVolume(projectPath: string, volumeId: string) {
    const response = await apiClient.delete(`/api/outline/volumes/${volumeId}`, {
      params: { project_path: projectPath }
    });
    return response.data;
  },

  // ── Arc ──
  async createArc(projectPath: string, data: { title: string; description?: string; volume_id: string; order: number }) {
    const response = await apiClient.post('/api/outline/arcs', data, {
      params: { project_path: projectPath }
    });
    return response.data;
  },
  async updateArc(projectPath: string, arcId: string, data: { title?: string; description?: string; order?: number }) {
    const response = await apiClient.put(`/api/outline/arcs/${arcId}`, data, {
      params: { project_path: projectPath }
    });
    return response.data;
  },
  async deleteArc(projectPath: string, arcId: string) {
    const response = await apiClient.delete(`/api/outline/arcs/${arcId}`, {
      params: { project_path: projectPath }
    });
    return response.data;
  },

  // ── PlotPoint ──
  async createPlotPoint(projectPath: string, data: { title: string; description: string; arc_id: string; chapter_range?: string; order: number }) {
    const response = await apiClient.post('/api/outline/plot-points', data, {
      params: { project_path: projectPath }
    });
    return response.data;
  },
  async updatePlotPoint(projectPath: string, plotPointId: string, data: { title?: string; description?: string; chapter_range?: string; order?: number }) {
    const response = await apiClient.put(`/api/outline/plot-points/${plotPointId}`, data, {
      params: { project_path: projectPath }
    });
    return response.data;
  },
  async deletePlotPoint(projectPath: string, plotPointId: string) {
    const response = await apiClient.delete(`/api/outline/plot-points/${plotPointId}`, {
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
