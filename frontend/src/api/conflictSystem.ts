import fetchApi from '@/utils/fetchClient';

// 矛盾体系相关接口定义
export interface ConflictSystemData {
  coreConflict: string;
  coreConflictTheme: string;
  mainPlotConflicts: Array<{
    id: string;
    title: string;
    description: string;
    stage: string;
    antagonist: string;
  }>;
  episodicConflicts: Array<{
    id: string;
    title: string;
    description: string;
    type: 'character' | 'environment' | 'obstacle';
    intensity: 'low' | 'medium' | 'high';
  }>;
  internalConflicts: Array<{
    id: string;
    aspect: string;
    description: string;
    evolution: string;
  }>;
  storyStructure: {
    act1: {
      conflictIntroduction: string;
      triggerEvent: string;
    };
    act2: {
      escalationPoints: string[];
      climaxConflict: string;
    };
    act3: {
      resolution: string;
      characterGrowth: string;
    };
  };
}

export interface ConflictSystemResponse {
  id: number;
  work_id: string;
  user_id: number;
  core_conflict: string;
  core_conflict_theme: string;
  main_plot_conflicts: any[];
  episodic_conflicts: any[];
  internal_conflicts: any[];
  story_structure: any;
  conflict_distribution: any;
  created_at: string;
  updated_at: string;
}

export interface SimplifiedConflictData {
  coreConflict?: string;
  characterConflict?: string;
  environmentConflict?: string;
  obstacleConflict?: string;
}

// 创建矛盾体系
export const createConflictSystem = async (workId: string, data: ConflictSystemData): Promise<ConflictSystemResponse> => {
  const response = await fetchApi.post(`/api/conflict-systems/create`, {
    work_id: workId,
    ...data
  });
  return response.data;
};

// 获取作品的矛盾体系
export const getWorkConflictSystem = async (workId: string): Promise<ConflictSystemResponse | null> => {
  try {
    const response = await fetchApi.get(`/conflict-systems/work/${workId}`);
    return response.data;
  } catch (error: any) {
    if (error.response?.status === 404) {
      return null;
    }
    throw error;
  }
};

// 更新矛盾体系
export const updateConflictSystem = async (systemId: number, data: Partial<ConflictSystemData>): Promise<ConflictSystemResponse> => {
  const response = await fetchApi.put(`/api/conflict-systems/${systemId}`, data);
  return response.data;
};

// 删除矛盾体系
export const deleteConflictSystem = async (systemId: number): Promise<void> => {
  await fetchApi.delete(`/conflict-systems/${systemId}`);
};

// 保存简化的矛盾体系数据
export const saveSimplifiedConflictData = async (workId: string, data: SimplifiedConflictData): Promise<void> => {
  await fetchApi.put(`/conflict-systems/work/${workId}/simple`, data);
};

// 获取简化的矛盾体系数据
export const getSimplifiedConflictData = async (workId: string): Promise<SimplifiedConflictData | null> => {
  try {
    const response = await fetchApi.get(`/conflict-systems/work/${workId}/simple`);
    return response.data;
  } catch (error: any) {
    if (error.response?.status === 404) {
      return null;
    }
    throw error;
  }
};

// 分析矛盾体系
export const analyzeConflictSystem = async (workId: string): Promise<any> => {
  const response = await fetchApi.post(`/conflict-systems/work/${workId}/analyze`);
  return response.data;
};