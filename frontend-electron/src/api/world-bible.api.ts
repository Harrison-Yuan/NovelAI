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
  /**
   * 整份写回大纲（作者面 `PUT /api/outline`）。
   *
   * ⚠️ 这条**实测零读者**：2026-11-03 那一刀定的射程是"本体 + agent 能写、面板仍只读"，
   * 所以界面还没有按钮按它。留着它是因为**后端那条路是活的**（旧面板摘掉动作时没把它一起摘），
   * 而面板编辑那一刀接的就是这一只 —— 与那三条指向不存在路径的影子调用不是一回事。
   */
  async updateOutline(projectPath: string, data: any) {
    const response = await apiClient.put('/api/outline', data, {
      params: { project_path: projectPath }
    });
    return response.data;
  },

  // ── 三层子路由（arcs / plot-points）：2026-11-03 第 2 刀整条撤 ──
  //
  // 它们打的六条路径跟着本体的那三层（卷→篇章→情节点）一起没了，于是这六只方法
  // 从"没人用"变成"用了必 404"。撤之前量过：`outlineApi` 里除了 `getOutline`，
  // 六只在 `frontend-electron/src` 全量搜索中**零读者**（判据
  // `test_frontend_bible_routes.py::test_the_frontend_only_calls_routes_the_backend_mounts`
  // 双向对账，少一条账就要挪走 —— 所以这里不把它们记进死通路名单，而是删掉）。
  // 作者要改大纲的两条路：面板整份 PUT（上面那只），或对话里让 agent 逐条写
  // （`edit_world_bible(module='outline')`，条目级、新建一律待打标）。
};

export default {
  character: characterApi,
  conflict: conflictApi,
  foreshadowing: foreshadowingApi,
  worldbuilding: worldbuildingApi,
  outline: outlineApi,
};
