/**
 * 大纲模板相关类型定义
 */

/**
 * 思维导图节点
 */
export interface MindMapNode {
  id: string
  topic: string // 节点主题/标题
  children?: MindMapNode[] // 子节点
  expanded?: boolean // 是否展开
  direction?: 'left' | 'right' // 方向（仅根节点的子节点）
  note?: string // 备注
  tags?: string[] // 标签
}

/**
 * 大纲模板
 */
export interface OutlineTemplate {
  id: string
  name: string // 模板名称
  description: string // 模板描述
  category: string // 分类（如：玄幻、都市、言情等）
  thumbnail?: string // 缩略图
  mindMap: MindMapNode // 思维导图根节点
  author?: string // 作者
  usageCount?: number // 使用次数
  createdAt?: string
  updatedAt?: string
}

/**
 * 大纲模板分类
 */
export interface OutlineCategory {
  id: string
  name: string
  icon?: string
  count?: number
}
