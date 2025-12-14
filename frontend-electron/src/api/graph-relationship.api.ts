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

/**
 * 从 KùzuDB 获取作品的关系图谱数据
 */
export const getGraphRelationships = async (workId: string) => {
    const response = await apiClient.get(`/api/works/${workId}/graph-relationships`)
    return response.data?.data || { nodes: [], edges: [], combos: [], total_nodes: 0, total_edges: 0 }
}
