/**
 * 圈子（创作者社区）类型定义
 */

export type CommunityCategory = 'chat' | 'feedback' | 'suggestion'
export type CommunityStatus = 'pending' | 'adopted' | 'fixed'
export type CommunitySort = 'latest' | 'hot'

export interface CommunityAuthor {
  id: number
  name: string
}

export interface CommunityPost {
  id: number
  category: CommunityCategory
  title: string
  content: string
  extra?: Record<string, any>
  status: CommunityStatus
  like_count: number
  comment_count: number
  liked: boolean
  author: CommunityAuthor
  created_at: string | null
}

export interface CommunityComment {
  id: number
  content: string
  author: CommunityAuthor
  created_at: string | null
}

export interface CommunityPostListData {
  posts: CommunityPost[]
  total: number
  page: number
  size: number
}
