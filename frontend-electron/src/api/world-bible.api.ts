/**
 * 世界圣经 API 客户端
 * 
 * 提供世界圣经的所有 API 调用方法
 */

import { apiClient } from './client';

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
  status: 'active' | 'resolved' | 'abandoned';
  importance: number;
  hints: Array<{
    chapter: number;
    content: string;
  }>;
  resolution?: string;
  resolved_at?: number;
}

export interface Worldbuilding {
  power_systems: Array<{
    id: string;
    name: string;
    type: string;
    levels: Array<{
      name: string;
      description: string;
    }>;
  }>;
  locations: Array<{
    id: string;
    name: string;
    type: string;
    description: string;
  }>;
  organizations: Array<{
    id: string;
    name: string;
    type: string;
    description: string;
    leader?: string;
  }>;
  concepts: Array<{
    id: string;
    name: string;
    category: string;
    description: string;
  }>;
}

export const worldBibleApi = {
  // ==================== 元数据 ====================
  
  /**
   * 获取世界圣经元数据
   */
  async getMeta(projectPath: string) {
    const response = await apiClient.get(`/world-bible/${projectPath}/meta`);
    return response.data;
  },

  // ==================== 大纲 ====================
  
  /**
   * 获取大纲
   */
  async getOutline(projectPath: string) {
    const response = await apiClient.get(`/world-bible/${projectPath}/outline`);
    return response.data;
  },

  /**
   * 更新大纲
   */
  async updateOutline(projectPath: string, outlineData: any) {
    const response = await apiClient.put(`/world-bible/${projectPath}/outline`, outlineData);
    return response.data;
  },

  // ==================== 角色 ====================
  
  /**
   * 获取角色列表
   */
  async getCharacters(projectPath: string, source?: 'user' | 'l1_extracted' | 'agent') {
    const params = source ? { source } : {};
    const response = await apiClient.get(`/world-bible/${projectPath}/characters`, { params });
    return response.data;
  },

  /**
   * 获取角色详情
   */
  async getCharacter(projectPath: string, characterId: string) {
    const response = await apiClient.get(`/world-bible/${projectPath}/characters/${characterId}`);
    return response.data;
  },

  /**
   * 创建角色
   */
  async createCharacter(projectPath: string, characterData: {
    name: string;
    aliases?: string[];
    age?: number;
    gender?: string;
    occupation?: string;
    personality_traits?: string[];
    personality_description?: string;
  }) {
    const response = await apiClient.post(`/world-bible/${projectPath}/characters`, characterData);
    return response.data;
  },

  /**
   * 更新角色
   */
  async updateCharacter(projectPath: string, characterId: string, characterData: {
    name?: string;
    aliases?: string[];
    age?: number;
    gender?: string;
    occupation?: string;
    personality_traits?: string[];
    personality_description?: string;
  }) {
    const response = await apiClient.put(`/world-bible/${projectPath}/characters/${characterId}`, characterData);
    return response.data;
  },

  /**
   * 删除角色
   */
  async deleteCharacter(projectPath: string, characterId: string) {
    const response = await apiClient.delete(`/world-bible/${projectPath}/characters/${characterId}`);
    return response.data;
  },

  // ==================== 矛盾 ====================
  
  /**
   * 获取矛盾列表
   */
  async getConflicts(projectPath: string, statusFilter?: 'ongoing' | 'resolved') {
    const params = statusFilter ? { status_filter: statusFilter } : {};
    const response = await apiClient.get(`/world-bible/${projectPath}/conflicts`, { params });
    return response.data;
  },

  // ==================== 伏笔 ====================
  
  /**
   * 获取伏笔列表
   */
  async getForeshadowing(projectPath: string, statusFilter?: 'active' | 'resolved') {
    const params = statusFilter ? { status_filter: statusFilter } : {};
    const response = await apiClient.get(`/world-bible/${projectPath}/foreshadowing`, { params });
    return response.data;
  },

  // ==================== 设定 ====================
  
  /**
   * 获取世界设定
   */
  async getWorldbuilding(projectPath: string) {
    const response = await apiClient.get(`/world-bible/${projectPath}/worldbuilding`);
    return response.data;
  },

  // ==================== 同步 ====================
  
  /**
   * 从 L1 同步数据
   */
  async syncFromL1(projectPath: string, chapterId: string, l1Data: any) {
    const response = await apiClient.post(`/world-bible/${projectPath}/sync`, {
      chapter_id: chapterId,
      l1_data: l1Data
    });
    return response.data;
  },

  /**
   * 批量同步
   */
  async syncBatch(projectPath: string, chapters: Array<{ chapter_id: string; l1_data: any }>) {
    const response = await apiClient.post(`/world-bible/${projectPath}/sync-batch`, {
      chapters
    });
    return response.data;
  },

  // ==================== 上下文 ====================
  
  /**
   * 获取 Agent 上下文
   */
  async getContext(projectPath: string, maxChars: number = 8000) {
    const response = await apiClient.get(`/world-bible/${projectPath}/context`, {
      params: { max_chars: maxChars }
    });
    return response.data;
  },
};

export default worldBibleApi;
