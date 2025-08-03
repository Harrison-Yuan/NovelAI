import fetchApi from '@/utils/fetchClient';

// 大纲生成请求接口
export interface OutlineGenerationRequest {
  work_id: string;
  title: string;
  narrative_structure: string;
  additional_requirements?: string;
}

// 大纲结构接口
export interface ChapterOutline {
  chapter_number: number;
  title: string;
  summary: string;
  word_count_target: number;
  notes?: string;
}

export interface OutlineStructure {
  total_chapters: number;
  target_word_count: number;
  narrative_structure: string;
  chapters: ChapterOutline[];
}

// 大纲接口
export interface Outline {
  id: number;
  work_id: string;
  title: string;
  structure: OutlineStructure;
  generation_prompt?: string;
  generation_context?: any;
  created_at: string;
  updated_at: string;
}

// 大纲生成响应接口
export interface OutlineGenerationResponse {
  outline: Outline;
  generation_time: number;
  token_usage?: {
    prompt_tokens: number;
    completion_tokens: number;
    total_tokens: number;
  };
}

// 大纲列表响应接口
export interface OutlineListResponse {
  items: Outline[];
  total: number;
  skip: number;
  limit: number;
}

/**
 * 生成大纲
 */
export const generateOutline = async (data: OutlineGenerationRequest) => {
  return fetchApi.post('/outlines/generate', data);
};

/**
 * 流式生成大纲
 */
export const generateOutlineStream = async (
  data: OutlineGenerationRequest,
  onChapter: (chapter: ChapterOutline, progress: number) => void,
  onComplete: (outlineId: number, totalChapters: number, tokenUsage: number, cost: number) => void,
  onError: (error: string) => void
) => {
  try {
    // 修复：使用完整的API路径，因为fetch不会自动使用request.ts中的baseURL
    // 后端路由配置：/api/outlines/generate-stream
    const apiBaseUrl = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';
    const response = await fetch(`${apiBaseUrl}/api/outlines/generate-stream`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Authorization': `Bearer ${localStorage.getItem('token') || ''}`,
      },
      body: JSON.stringify(data),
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

    while (true) {
      const { done, value } = await reader.read();
      
      if (done) break;
      
      buffer += decoder.decode(value, { stream: true });
      
      // 处理可能的多个事件
      const lines = buffer.split('\n');
      buffer = lines.pop() || ''; // 保留最后一个可能不完整的行
      
      for (const line of lines) {
        if (line.trim().startsWith('data: ')) {
          try {
            const eventData = JSON.parse(line.slice(6));
            
            switch (eventData.type) {
              case 'chapter':
                // 后端返回的章节数据在 data 字段中
                onChapter(eventData.data, eventData.progress);
                break;
              case 'complete':
                // 后端返回的完成数据在 data 字段中
                const completeData = eventData.data;
                onComplete(
                  completeData.outline_id,
                  completeData.total_chapters,
                  completeData.token_usage || 0,
                  completeData.cost || 0
                );
                return;
              case 'error':
                onError(eventData.message);
                return;
            }
          } catch (e) {
            console.warn('解析事件数据失败:', line, e);
          }
        }
      }
    }
  } catch (error) {
    onError(error instanceof Error ? error.message : '生成失败');
  }
};

/**
 * 创建大纲
 */
export const createOutline = async (data: {
  work_id: string;
  title: string;
  structure: OutlineStructure;
  generation_prompt?: string;
  generation_context?: any;
}) => {
  return fetchApi.post('/outlines/create', data);
};

/**
 * 获取作品的所有大纲
 */
export const getWorkOutlines = async (workId: string, params?: {
  skip?: number;
  limit?: number;
}) => {
  return fetchApi.get(`/outlines/work/${workId}`, { params });
};

/**
 * 获取大纲详情
 */
export const getOutline = async (outlineId: number) => {
  return fetchApi.get(`/outlines/${outlineId}`);
};

/**
 * 更新大纲
 */
export const updateOutline = async (outlineId: number, data: {
  title?: string;
  structure?: OutlineStructure;
  generation_prompt?: string;
  generation_context?: any;
}) => {
  return fetchApi.put(`/outlines/${outlineId}`, data);
};

/**
 * 删除大纲
 */
export const deleteOutline = async (outlineId: number) => {
  return fetchApi.delete(`/outlines/${outlineId}`);
};