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
    id?: string  // 🔥 设为可选，因为 inferCausalityFromOrder 生成的边没有 id
    source: string
    target: string
    type: 'interact' | 'participated' | 'causality' | 'sequence'  // 🔥 新增 'sequence' 用于推断的顺序边
    relationship_type?: 'family' | 'friend' | 'enemy' | 'mentor' | 'lover' | 'causality' | 'other' | 'sequence'  // 🔥 设为可选，新增 'sequence'
    relationship_label?: string  // 🔥 设为可选
    description?: string  // 🔥 设为可选
    strength?: number  // 🔥 设为可选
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
 * @param chapterId 可选,筛选特定章节的图谱数据
 * @param chapterRange 可选,查询前N章的数据(如10表示前10章)
 * @param maxNodes 最大节点数量(默认50),chapterRange时不生效
 * @param maxEdges 最大边数量(默认100)
 * @param sortBy 排序方式: 'importance'(重要性) 或 'chapter'(章节顺序),默认'importance'
 */
export const getGraphRelationships = async (
    workId: string,
    chapterId?: string,
    chapterRange?: number,
    maxNodes: number = 50,
    maxEdges: number = 100,
    sortBy: 'importance' | 'chapter' = 'importance'
) => {
    const params: any = {}
    if (chapterId) params.chapter_id = chapterId
    if (chapterRange) params.chapter_range = chapterRange
    if (maxNodes) params.max_nodes = maxNodes
    if (maxEdges) params.max_edges = maxEdges
    if (sortBy) params.sort_by = sortBy

    const response = await apiClient.get(`/api/works/${workId}/graph-relationships`, { params })
    return response.data?.data || { nodes: [], edges: [], combos: [], total_nodes: 0, total_edges: 0 }
}
