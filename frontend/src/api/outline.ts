import fetchApi from '@/utils/fetchClient';

// 大纲生成请求接口
export interface OutlineGenerationRequest {
  work_id: string;
  title: string;
  narrative_structure: string;
  additional_requirements?: string;
}

// 矛盾体系增强大纲生成请求接口
export interface ConflictEnhancedOutlineRequest {
  work_id: string;
  narrative_structure: string;
  additional_requirements?: string;
  conflict_focus_areas?: string[];
}

// 章节大纲结构
export interface ChapterOutline {
  chapter_number: number;
  title: string;
  summary: string;
  word_count_target?: number;
  notes?: string;
  primary_conflicts?: string[];  // 矛盾体系增强字段
  conflict_development?: string; // 矛盾体系增强字段
}

// 增强章节大纲结构（用于矛盾体系增强大纲）
export interface EnhancedChapterOutline extends ChapterOutline {
  primary_conflicts: string[];
  conflict_development: string;
}

// 大纲结构
export interface OutlineStructure {
  total_chapters: number;
  target_word_count: number;
  narrative_structure: string;
  chapters: ChapterOutline[];
  conflict_integration?: boolean; // 矛盾体系增强字段
}

// 大纲响应
export interface OutlineResponse {
  id: number;
  work_id: string;
  title: string;
  structure: OutlineStructure;
  generation_prompt?: string;
  generation_context?: any;
  created_at: string;
  updated_at: string;
}

// 大纲生成响应
export interface OutlineGenerationResponse {
  outline: OutlineResponse;
  generation_time: number;
  token_usage?: {
    prompt_tokens: number;
    completion_tokens: number;
    total_tokens: number;
  };
}

// API响应格式
export interface ApiResponse<T = any> {
  success: boolean;
  message: string;
  data: T;
}

/**
 * 生成大纲
 */
export const generateOutline = async (requestData: OutlineGenerationRequest): Promise<ApiResponse<OutlineGenerationResponse>> => {
  // 为AI大纲生成设置更长的超时时间（120秒），适应AI生成任务的长时间处理
  const response = await fetchApi.post('/outlines/generate', requestData, {
    timeout: 120000 // 120秒超时，与deepseek API调用保持一致
  });
  return response.data;
};

/**
 * 生成矛盾体系增强大纲
 */
export const generateConflictEnhancedOutline = async (requestData: ConflictEnhancedOutlineRequest): Promise<ApiResponse<OutlineGenerationResponse>> => {
  const response = await fetchApi.post('/outlines/generate-conflict-enhanced', requestData, {
    timeout: 120000 // 120秒超时，与deepseek API调用保持一致
  });
  return response.data;
};

/**
 * 流式生成大纲 - 原始文本流
 */
export const generateOutlineStreamText = async (
  requestData: OutlineGenerationRequest,
  onContent: (content: string) => void,
  onComplete: () => void,
  onError: (error: string) => void
): Promise<void> => {
  try {
    // 获取token用于认证
    const token = localStorage.getItem('token');
    if (!token) {
      onError('未找到认证token，请先登录');
      return;
    }

    // 使用fetch进行流式请求
    const baseURL = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000') + '/api';
    const response = await fetch(`${baseURL}/outlines/generate-stream`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${token}`,
      },
      body: JSON.stringify(requestData),
    });

    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }

    const reader = response.body?.getReader();
    if (!reader) {
      throw new Error('无法获取响应流');
    }

    const decoder = new TextDecoder();
    let accumulatedContent = '';

    while (true) {
      const { done, value } = await reader.read();
      
      if (done) {
        onComplete();
        break;
      }
      
      const chunk = decoder.decode(value, { stream: true });
      accumulatedContent += chunk;
      onContent(accumulatedContent);
    }
  } catch (error) {
    console.error('流式生成失败:', error);
    onError(error instanceof Error ? error.message : '网络请求失败');
  }
};

/**
 * 流式生成大纲 - 章节解析版本（已废弃）
 */
export const generateOutlineStream = async (
  requestData: OutlineGenerationRequest,
  onChapter: (chapter: ChapterOutline, progress: number) => void,
  onComplete: (outlineId: number, totalChapters: number, tokenUsage: number, cost: number) => void,
  onError: (error: string) => void
): Promise<void> => {
  try {
    // 获取token用于认证
    const token = localStorage.getItem('token');
    if (!token) {
      onError('未找到认证token，请先登录');
      return;
    }

    // 使用fetch进行流式请求，因为axios不支持流式响应的实时处理
    // 但保持与项目request工具相同的baseURL和认证方式
    const baseURL = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000') + '/api';
    const response = await fetch(`${baseURL}/outlines/generate-stream`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${token}`,
      },
      body: JSON.stringify(requestData),
    });

    if (!response.ok) {
      throw new Error(`HTTP error! status: ${response.status}`);
    }

    const reader = response.body?.getReader();
    if (!reader) {
      throw new Error('无法获取响应流');
    }

    const decoder = new TextDecoder();
    let buffer = '';
    let chapterCount = 0;
    let totalChapters = 0;
    let outlineId = 0;

    while (true) {
      const { done, value } = await reader.read();
      
      if (done) break;
      
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split('\n');
      buffer = lines.pop() || '';
      
      for (const line of lines) {
        if (line.startsWith('data: ')) {
          try {
            const data = JSON.parse(line.slice(6));
            
            switch (data.type) {
              case 'start':
                console.log('开始生成大纲:', data.message);
                break;
                
              case 'chapter':
                chapterCount++;
                const progress = totalChapters > 0 ? chapterCount / totalChapters : 0;
                onChapter(data.chapter, progress);
                break;
                
              case 'progress':
                if (data.total_chapters) {
                  totalChapters = data.total_chapters;
                }
                break;
                
              case 'complete':
                outlineId = data.outline_id || 0;
                const tokenUsage = data.token_usage || 0;
                const cost = data.cost || 0;
                onComplete(outlineId, chapterCount, tokenUsage, cost);
                break;
                
              case 'error':
                onError(data.message || '生成过程中发生错误');
                return;
            }
          } catch (e) {
            console.warn('解析流数据失败:', line, e);
          }
        }
      }
    }
  } catch (error) {
    console.error('流式生成失败:', error);
    onError(error instanceof Error ? error.message : '网络请求失败');
  }
};

/**
 * 获取大纲列表
 */
export const getOutlines = async (workId: string): Promise<ApiResponse<OutlineResponse[]>> => {
  const response = await fetchApi.get(`/outlines?work_id=${workId}`);
  return response.data;
};

/**
 * 获取大纲详情
 */
export const getOutline = async (outlineId: number): Promise<ApiResponse<OutlineResponse>> => {
  const response = await fetchApi.get(`/outlines/${outlineId}`);
  return response.data;
};

/**
 * 更新大纲
 */
export const updateOutline = async (outlineId: number, data: Partial<OutlineResponse>): Promise<ApiResponse<OutlineResponse>> => {
  const response = await fetchApi.put(`/outlines/${outlineId}`, data);
  return response.data;
};

/**
 * 删除大纲
 */
export const deleteOutline = async (outlineId: number): Promise<ApiResponse<void>> => {
  const response = await fetchApi.delete(`/outlines/${outlineId}`);
  return response.data;
};