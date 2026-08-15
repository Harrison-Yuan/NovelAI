import fetchApi from '@/utils/fetchClient';
import type { PaginationResponse as PaginatedData, PaginationQuery as PaginationParams } from '@/types/api';

/**
 * 章节相关接口
 */

export interface ChapterInfo {
  id: string;
  novel_id: string;
  title: string;
  content: string;
  word_count: number;
  chapter_number: number;
  created_at: string;
  updated_at: string;
}

export interface CreateChapterRequest {
  novel_id: string;
  title: string;
  content: string;
  chapter_number?: number;
}

export interface UpdateChapterRequest {
  title?: string;
  content?: string;
  chapter_number?: number;
}

/**
 * 获取小说的章节列表
 * @param novel_id - 小说ID
 * @param params - 分页参数
 */
export const getChapters = async (novel_id: string, params?: PaginationParams) => {
  return fetchApi.get<PaginatedData<ChapterInfo>>(`/api/novels/${novel_id}/chapters`, { params });
};

/**
 * 获取章节详情
 * @param novel_id - 小说ID
 * @param chapter_id - 章节ID
 */
export const getChapterById = async (novel_id: string, chapter_id: string) => {
  return fetchApi.get<ChapterInfo>(`/api/novels/${novel_id}/chapters/${chapter_id}`);
};

/**
 * 创建章节
 * @param data - 章节数据
 */
export const createChapter = async (data: CreateChapterRequest) => {
  return fetchApi.post<ChapterInfo>(`/api/novels/${data.novel_id}/chapters`, data);
};

/**
 * 更新章节
 * @param novel_id - 小说ID
 * @param chapter_id - 章节ID
 * @param data - 更新数据
 */
export const updateChapter = async (
  novel_id: string, 
  chapter_id: string, 
  data: UpdateChapterRequest
) => {
  return fetchApi.put<ChapterInfo>(`/api/novels/${novel_id}/chapters/${chapter_id}`, data);
};

/**
 * 删除章节
 * @param novel_id - 小说ID
 * @param chapter_id - 章节ID
 */
export const deleteChapter = async (novel_id: string, chapter_id: string) => {
  return fetchApi.delete(`/api/novels/${novel_id}/chapters/${chapter_id}`);
};

/**
 * 获取章节内容
 * @param novel_id - 小说ID
 * @param chapter_id - 章节ID
 */
export const getChapterContent = async (novel_id: string, chapter_id: string) => {
  const response = await fetchApi.get<{ content: string }>(
    `/api/novels/${novel_id}/chapters/${chapter_id}/content`
  );
  return response.data?.content;
};

/**
 * 重新排序章节
 * @param novel_id - 小说ID
 * @param chapter_orders - 章节顺序数据
 */
export const reorderChapters = async (
  novel_id: string, 
  chapter_orders: { id: string, chapter_number: number }[]
) => {
  return fetchApi.post(`/api/novels/${novel_id}/chapters/reorder`, { 
    orders: chapter_orders 
  });
};