import apiClient from './client'

export interface ExtractionTaskResponse {
    success: boolean
    message: string
    data: {
        task_id: string
    }
}

/**
 * 触发单个章节的知识图谱提取
 */
export async function triggerChapterExtraction(
    workId: string,
    chapterId: string
): Promise<ExtractionTaskResponse> {
    const response = await apiClient.post<ExtractionTaskResponse>(
        `/api/works/${workId}/chapters/${chapterId}/extract`
    )
    return response.data
}

/**
 * 触发批量章节提取
 */
export async function triggerBatchExtraction(
    workId: string,
    chapterIds: string[]
): Promise<ExtractionTaskResponse> {
    const response = await apiClient.post<ExtractionTaskResponse>(
        `/api/works/${workId}/extract-batch`,
        { chapter_ids: chapterIds }
    )
    return response.data
}
