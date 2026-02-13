/**
 * 项目相关 API
 */

import { apiClient } from './client'

export const projectApi = {
    /**
     * 获取当前项目的章节列表（从本地文件系统读取）
     */
    getChapters: async () => {
        const response = await apiClient.get('/api/project/chapters')
        return response.data
    },

    /**
     * 获取单个章节的完整内容
     */
    getChapter: async (chapterId: string) => {
        const response = await apiClient.get('/api/project/chapter', {
            params: { chapter_id: chapterId }
        })
        return response.data
    },

    /**
     * 保存章节内容到本地文件
     */
    saveChapter: async (chapterId: string, content: string, forceVersion: boolean = false) => {
        const response = await apiClient.post('/api/project/chapters/save', {
            chapter_id: chapterId,
            content: content,
            force_version: forceVersion
        })
        return response.data
    },

    /**
     * 删除章节文件
     */
    deleteChapter: async (chapterId: string) => {
        const response = await apiClient.delete(`/api/project/chapters/${chapterId}`)
        return response.data
    },

    /**
     * 重命名章节
     */
    renameChapter: async (chapterId: string, title: string) => {
        const response = await apiClient.put('/api/project/chapters/rename', {
            chapter_id: chapterId,
            title: title
        })
        return response.data
    },

    /**
     * 创建新章节
     */
    createChapter: async (title: string) => {
        const response = await apiClient.post('/api/project/chapters/create', {
            title: title
        })
        return response.data
    },

    /**
     * 获取当前打开的项目信息
     */
    getCurrentProject: async () => {
        const response = await apiClient.get('/api/project/current')
        return response.data
    },

    /**
     * 关闭当前项目
     */
    closeProject: async () => {
        const response = await apiClient.post('/api/project/close')
        return response.data
    },

    /**
     * 创建新卷
     */
    createVolume: async (title: string) => {
        const response = await apiClient.post('/api/project/volumes/create', {
            title: title
        })
        return response.data
    },

    /**
     * 删除卷
     */
    deleteVolume: async (volumeId: string) => {
        const response = await apiClient.delete(`/api/project/volumes/${volumeId}`)
        return response.data
    },

    /**
     * 重命名卷
     */
    renameVolume: async (volumeId: string, title: string) => {
        const response = await apiClient.put('/api/project/volumes/rename', {
            volume_id: volumeId,
            title: title
        })
        return response.data
    },

    // ==================== 章节版本历史 ====================

    /**
     * 获取章节的版本历史列表
     */
    getChapterVersions: async (chapterId: string) => {
        const response = await apiClient.get('/api/project/chapter/versions', {
            params: { chapter_id: chapterId }
        })
        return response.data
    },

    /**
     * 获取章节某个版本的完整内容
     */
    getChapterVersionContent: async (chapterId: string, version: number) => {
        const response = await apiClient.get('/api/project/chapter/version-content', {
            params: { chapter_id: chapterId, version }
        })
        return response.data
    }
}
