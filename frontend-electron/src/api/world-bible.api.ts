/**
 * 世界圣经 API 客户端
 *
 * 调用新的世界圣经后端 API
 *
 * ⚠️ 这只文件今天只有两组有人在用：`foreshadowingApi`（伏笔面板）与 `outlineApi`（大纲面板）。
 * `characterApi` / `conflictApi` / `worldbuildingApi` 与文件末尾那个聚合导出**实测零读者**
 * —— 角色/矛盾/设定三格的面板走的是 `character.api.ts` / `conflict.api.ts` / `setting.api.ts`。
 * 其中 `characterApi` 那组还指着三条后端**根本没挂**的路径，所以它一被接上就会当场报错。
 * 账记在 `backend/tests/test_frontend_bible_routes.py`（豁免名单 + 零读者封条各钉一边）；
 * 摘不摘由作者定，**别在摘之前把它接上面板**。
 */

import { apiClient } from './client';
import type { OutlineView } from '@/types/outline.types';
import type { EntryAdoption } from '@/lib/entryAdoption';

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
  // 采纳态（`null`=没记过，agent 读得到；缺席=这条读路没交这一格）。判据见 lib/entryAdoption
  adoption?: EntryAdoption;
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
  /**
   * 取大纲：交回**读侧投影**（`OutlineView`），不是模型那份 `Outline`。
   *
   * ⚠️ 这里剥了**两层** `.data`，不是笔误：后端包了一层 `ApiResponse{success,data,message}`，
   * axios 又包了一层。今天的面板写的是 `setOutline(response.data)` 再读 `outline.arcs` ——
   * 那个键在**两层里都不存在**（模型那份的顶层是 `volumes`），所以面板恒显空态。
   * 少剥一层会以同样的方式再骗一次，故把"要剥到哪"写在这里并钉进判据。
   */
  async getOutline(projectPath: string): Promise<OutlineView> {
    const response = await apiClient.get('/api/outline', {
      params: { project_path: projectPath }
    });
    return response.data.data as OutlineView;
  },
  async updateOutline(projectPath: string, data: any) {
    const response = await apiClient.put('/api/outline', data, {
      params: { project_path: projectPath }
    });
    return response.data;
  },

  // ── Arc ──
  async createArc(projectPath: string, data: { title: string; description?: string; order: number }) {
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
