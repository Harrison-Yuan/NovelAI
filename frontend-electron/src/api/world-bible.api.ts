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
import type { OutlineEntryPatch, OutlineEntryReceipt, OutlineView } from '@/types/outline.types';
import type { EntryAdoption, ProposalSlot } from '@/lib/entryAdoption';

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
  // 待采纳的改法（v1.28）：判据与措辞只住 lib/entryAdoption。
  // ⚠️ 这一格后端交的是 `Foreshadowing.dict()`：键名对得上，那份形状却是 `ProposedEdit` 本体
  // （`patch`/`note`/`by`…），不是 `models.proposal_to_api` 那份带 `cells` 的作者面读数
  // ⇒ `pendingProposal` 认不出改法，行上那枚徽标与编辑器里那块定夺都什么都不画；
  // 后端把这条读路换成 `proposal_to_api` 之后，这一格自己就亮了（前端不另判一遍形状）。
  proposed_edit?: ProposalSlot;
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
   * ⚠️ 这条**实测零读者**：画布用的是下面那只条目级的 `patchEntry` —— 整份 PUT 要求
   * 前端把投影倒推回模型形状，那等于让"大纲的形状"在浏览器里有第二个家（判据
   * `test_the_canvas_never_rebuilds_the_whole_document` 钉住画布不许走这条路）。
   * 留着它是因为后端那条路是活的（旧面板摘掉动作时没把它一起摘），不是给它找读者。
   */
  async updateOutline(projectPath: string, data: any) {
    const response = await apiClient.put('/api/outline', data, {
      params: { project_path: projectPath }
    });
    return response.data;
  },

  /**
   * 动**某一条**大纲条目（画布每一次动作走这里）。
   *
   * 后端：`POST /api/outline/entry`（判据住 `services/world_bible/outline_edit.py`）。
   * ⚠️ 两处不是笔误：
   * · `project_path` 是 **query**、动作在 **body** —— 与同族的 `GET/PUT /api/outline` 一致，
   *   而打标那条（`/bible/entry/adoption`）走的是"当前打开的书"。两种认法各自有产地，
   *   在这里统一掉只会让其中一侧的判据失去意义；
   * · 回执里那几格（`entry_id` / `index` / `shifted`）**以它为准**：新建那条的编号是后端起的，
   *   挪完之后每一条的位置是后端算的。前端自己排号或自己算位置，早晚与盘上差一格。
   */
  async patchEntry(projectPath: string, patch: OutlineEntryPatch): Promise<OutlineEntryReceipt> {
    const response = await apiClient.post('/api/outline/entry', patch, {
      params: { project_path: projectPath }
    });
    const data = response.data?.data;
    if (!data || typeof data.entry_id !== 'string') {
      // 认回执而不假定"送什么回来什么"：回执对不上就抛，让 Store 去回滚那一次动作
      throw new Error('后端回执与这次改的那一条对不上，画布上先按没写成显示');
    }
    return data as OutlineEntryReceipt;
  },

  // ── 三层子路由（arcs / plot-points）：2026-11-03 第 2 刀整条撤 ──
  //
  // 它们打的六条路径跟着本体的那三层（卷→篇章→情节点）一起没了，于是这六只方法
  // 从"没人用"变成"用了必 404"。撤之前量过：`outlineApi` 里除了 `getOutline`，
  // 六只在 `frontend-electron/src` 全量搜索中**零读者**（判据
  // `test_frontend_bible_routes.py::test_the_frontend_only_calls_routes_the_backend_mounts`
  // 双向对账，少一条账就要挪走 —— 所以这里不把它们记进死通路名单，而是删掉）。
  // 作者要改大纲的三条路：画布逐条改（上面那只 `patchEntry`）、整份 PUT（`updateOutline`），
  // 或对话里让 agent 逐条写（`edit_world_bible(module='outline')`，只补空格、新建一律待打标）。
};

export default {
  character: characterApi,
  conflict: conflictApi,
  foreshadowing: foreshadowingApi,
  worldbuilding: worldbuildingApi,
  outline: outlineApi,
};
