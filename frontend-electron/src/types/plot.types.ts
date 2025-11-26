/**
 * 情节体系类型定义
 */

// 情节类型
export type PlotType = 'main' | 'sub' | 'background'

// 情节状态
export type PlotStatus = 
  | 'planning'    // 规划中
  | 'ongoing'     // 进行中
  | 'completed'   // 已完成

// 情节事件类型
export type PlotEventType = 
  | 'introduction'  // 引入
  | 'development'   // 发展
  | 'climax'        // 高潮
  | 'resolution'    // 解决

// 情节事件
export interface PlotEvent {
  id: string
  plot_id: string
  chapter_id: string
  chapter_title?: string
  
  // 事件信息
  event_description: string
  event_type: PlotEventType
  is_turning_point: boolean
  
  // 关联矛盾
  related_conflicts?: string[]  // conflict_ids
  conflict_actions?: Array<{
    conflict_id: string
    action: 'escalate' | 'resolve' | 'introduce'
  }>
  
  // 内容定位
  content_blocks?: Array<{
    start_pos: number
    end_pos: number
    type: string
    summary: string
  }>
  
  created_at: string
}

// 情节线
export interface Plot {
  id: string
  work_id: string
  user_id: number
  
  // 基本信息
  name: string
  type: PlotType
  description?: string
  
  // 情节状态
  status: PlotStatus
  
  // 时间线
  start_chapter_id?: string
  end_chapter_id?: string
  
  // 涉及元素
  characters: string[]  // character_ids
  locations?: string[]  // location_ids
  
  // 关联矛盾
  drives_conflicts?: string[]    // 推动的矛盾ID列表
  resolves_conflicts?: string[]  // 解决的矛盾ID列表
  
  // 元数据
  created_at: string
  updated_at: string
  
  // 扩展字段（前端使用）
  events?: PlotEvent[]
  character_names?: string[]  // 角色名称
  conflict_names?: string[]   // 关联矛盾名称
}

// 创建情节请求
export interface CreatePlotRequest {
  name: string
  type: PlotType
  description?: string
  status?: PlotStatus
  start_chapter_id?: string
  characters?: string[]
  locations?: string[]
  drives_conflicts?: string[]
  resolves_conflicts?: string[]
}

// 更新情节请求
export interface UpdatePlotRequest {
  name?: string
  type?: PlotType
  description?: string
  status?: PlotStatus
  start_chapter_id?: string
  end_chapter_id?: string
  characters?: string[]
  locations?: string[]
  drives_conflicts?: string[]
  resolves_conflicts?: string[]
}

// 情节列表响应
export interface PlotListResponse {
  items: Plot[]
  total: number
}

// 情节-矛盾关联
export interface PlotConflictAssociation {
  id: string
  plot_id: string
  conflict_id: string
  association_type: 'drives' | 'resolves' | 'affected_by'
  strength: number
  description?: string
  start_chapter_id?: string
  end_chapter_id?: string
  created_at: string
}

// 创建情节事件请求
export interface CreatePlotEventRequest {
  plot_id: string
  chapter_id: string
  event_description: string
  event_type: PlotEventType
  is_turning_point?: boolean
  related_conflicts?: string[]
  conflict_actions?: Array<{
    conflict_id: string
    action: 'escalate' | 'resolve' | 'introduce'
  }>
}

// 更新情节事件请求
export interface UpdatePlotEventRequest {
  event_description?: string
  event_type?: PlotEventType
  is_turning_point?: boolean
  related_conflicts?: string[]
  conflict_actions?: Array<{
    conflict_id: string
    action: 'escalate' | 'resolve' | 'introduce'
  }>
}
