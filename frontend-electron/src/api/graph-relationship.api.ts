/**
 * 关系图谱 API —— 后端 L1 只读投影的读端
 *
 * 对应 backend/app/api/endpoints/graph_relationships.py：图不是存出来的，
 * 每次请求由后端从 l1_index 现算（app/services/graph/projection.py），
 * 所以这里没有"重建图谱"、也没有"前 N 章"这种区间参数——投影不认，
 * 传了只会被当成无关参数。章节一律用规范标识（chapter_00035）寻址，
 * 前端只透传、不解析、不自己编号。
 *
 * 返回的是 G6 直接可用的 nodes/edges：
 *   实体节点（person/organization/location/item/concept）来自 L1 的实体与 State，
 *   事件节点来自 L1 的 Event，边只有三类——参与、关系、因果。
 */

import { apiClient } from './client'

/** 实体类型：L1 实体标签映射而来，认不出的后端兜底成 person */
export type GraphEntityKind = 'person' | 'organization' | 'location' | 'item' | 'concept'

/** 状态变更（L1 的 State 节点）：同一属性只给最新那次，最多 6 条 */
export interface GraphStateChange {
  attribute: string
  value: string
  old_value: string
  chapter_id: string
  /** 展示用章节标题，后端按当前作品现算，前端不要再自己拼"第 N 章" */
  chapter_label: string
}

/** 人物 / 组织 / 地点 / 物品 / 概念 */
export interface GraphEntityNode {
  id: string
  name: string
  type: GraphEntityKind
  description: string
  /** 在多少不同章节里出现过 */
  chapter_count: number
  states: GraphStateChange[]
}

/** 事件：某一章里发生的一件事，name 是 summary 的截断 */
export interface GraphEventNode {
  id: string
  name: string
  type: 'event'
  summary: string
  /** Setup / Climax / Resolution */
  event_type: string
  importance: number
  chapter_id: string
  chapter_label: string
}

export type GraphNode = GraphEntityNode | GraphEventNode

/** 边只有三型：人物→事件、实体↔实体、事件→事件 */
export interface GraphEdge {
  id: string
  source: string
  target: string
  type: 'participated' | 'interact' | 'causality'
  /** interact：中文关系名（师徒/冲突…）或用户在圣经里手填的词；causality 固定 'causality' */
  relationship_type?: string
  /** 画在边上的文案 */
  relationship_label?: string
  /** causality 才有：物理因果 / 心理动机 */
  causality_kind?: 'physical' | 'psychological'
  description?: string
  /** [1-10]，由情感强度换算，没标注时给中间值 */
  strength?: number
  /** interact 才有：l1=提取出来的，user=圣经里手填的设定 */
  origin?: 'l1' | 'user'
}

export interface GraphData {
  nodes: GraphNode[]
  edges: GraphEdge[]
  total_nodes: number
  total_edges: number
}

/** 有事件节点的章节（时间轴用） */
export interface ChapterWithGraph {
  chapter_id: string
  title: string
  node_count: number
}

export interface GraphQuery {
  /** 只看某一章（规范标识）；不传 = 全书投影 */
  chapterId?: string
  /** 不限定章节时的节点上限，后端范围 10-500 */
  maxNodes?: number
  /** 边数量上限，后端范围 10-1000 */
  maxEdges?: number
  /** 不限定章节时的取点方式，后端范围 importance / chapter */
  sortBy?: 'importance' | 'chapter'
}

const EMPTY_GRAPH: GraphData = { nodes: [], edges: [], total_nodes: 0, total_edges: 0 }

/**
 * 取图谱数据
 */
export const getGraphRelationships = async (
  workId: string,
  query: GraphQuery = {}
): Promise<GraphData> => {
  const params: Record<string, string | number> = {}
  if (query.chapterId) params.chapter_id = query.chapterId
  if (query.maxNodes) params.max_nodes = query.maxNodes
  if (query.maxEdges) params.max_edges = query.maxEdges
  if (query.sortBy) params.sort_by = query.sortBy

  const response = await apiClient.get(`/api/works/${workId}/graph-relationships`, { params })
  return response.data?.data || EMPTY_GRAPH
}

/**
 * 取"有图谱数据的章节"列表（时间轴）
 */
export const getChaptersWithGraph = async (
  workId: string
): Promise<{ chapters: ChapterWithGraph[]; total: number }> => {
  const response = await apiClient.get(`/api/works/${workId}/chapters-with-graph`)
  const data = response.data?.data
  return { chapters: data?.chapters || [], total: data?.total || 0 }
}

/** 判断是否事件节点 */
export const isEventNode = (node: GraphNode): node is GraphEventNode => node.type === 'event'
