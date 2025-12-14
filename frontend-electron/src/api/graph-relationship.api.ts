/**
 * KùzuDB 关系图谱 API
 */

import { apiClient } from './client'

export interface GraphNode {
    id: string
    name: string
    type: 'person' | 'location' | 'event'  // ✅ 移除 person_state
    comboId?: string  // 所属 Combo ID（用于 Person 节点）
    // Person 特有字段
    gender?: string
    // ✅ PersonState 信息（O-E-C-S）- 作为 Person 节点的附加信息
    state?: {
        level: string
        personality: string
        abilities: string
        changes: string
        chapter_id: string
    }
    // Location 特有字段
    location_type?: string
    // Event 特有字段
    summary?: string
    chapter_id?: string
    importance?: number
    location_text?: string  // 新增：普通地点文本
    // 通用字段
    description?: string
}

export interface GraphEdge {
    id: string
    source: string
    target: string
    type: 'interact' | 'located_at' | 'participated' | 'causality' | 'has_state'  // ✅ 新增类型
    relationship_type: 'family' | 'friend' | 'enemy' | 'mentor' | 'lover' | 'causality' | 'other'  // ✅ 新增 causality
    relationship_label: string
    description: string
    strength: number
}

export interface GraphCombo {
    id: string
    label: string
}

export interface Chapter {
    chapter_id: string
    title: string
    node_count: number
}

/**
 * 获取有图谱数据的章节列表
 */
export const getChaptersWithGraph = async (workId: string) => {
    const response = await apiClient.get(`/api/works/${workId}/chapters-with-graph`)
    return response.data?.data || { chapters: [], total: 0 }
}

/**
 * 从 KùzuDB 获取作品的关系图谱数据
 * @param workId 作品 ID
 * @param chapterId 可选，筛选特定章节的图谱数据
 */
export const getGraphRelationships = async (workId: string, chapterId?: string) => {
    const params = chapterId ? { chapter_id: chapterId } : {}
    const response = await apiClient.get(`/api/works/${workId}/graph-relationships`, { params })
    return response.data?.data || { nodes: [], edges: [], combos: [], total_nodes: 0, total_edges: 0 }
}
