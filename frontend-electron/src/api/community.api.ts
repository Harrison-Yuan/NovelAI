/**
 * 圈子（创作者社区）API
 * 圈子数据在线上服务（communityClient 指向线上后端）
 */
import communityClient from './community-client'
import type {
  CommunityCategory,
  CommunityComment,
  CommunityPost,
  CommunityPostListData,
  CommunitySort,
  CommunityStatus,
} from '@/types/community.types'

interface ApiWrap<T> {
  success: boolean
  message?: string
  data?: T
}

/**
 * 发帖
 */
export async function createPost(
  category: CommunityCategory,
  title: string,
  content: string,
  extra: Record<string, any> = {}
): Promise<CommunityPost> {
  const res = await communityClient.post<ApiWrap<CommunityPost>>('/api/community/posts', {
    category,
    title,
    content,
    extra,
  })
  if (!res.data.success || !res.data.data) {
    throw new Error(res.data.message || '发帖失败')
  }
  return res.data.data
}

/**
 * 帖子列表（分类 + 排序 + 分页）
 */
export async function getPosts(
  params: { category?: CommunityCategory; sort?: CommunitySort; page?: number; size?: number } = {}
): Promise<CommunityPostListData> {
  const res = await communityClient.get<ApiWrap<CommunityPostListData>>('/api/community/posts', {
    params: {
      category: params.category,
      sort: params.sort || 'latest',
      page: params.page || 1,
      size: params.size || 20,
    },
  })
  if (!res.data.success) {
    throw new Error(res.data.message || '加载帖子失败')
  }
  return res.data.data || { posts: [], total: 0, page: 1, size: 20 }
}

/**
 * 评论列表
 */
export async function getComments(postId: number): Promise<CommunityComment[]> {
  const res = await communityClient.get<ApiWrap<CommunityComment[]>>(
    `/api/community/posts/${postId}/comments`
  )
  if (!res.data.success) {
    throw new Error(res.data.message || '加载评论失败')
  }
  return res.data.data || []
}

/**
 * 发表评论
 */
export async function addComment(postId: number, content: string): Promise<CommunityComment> {
  const res = await communityClient.post<ApiWrap<CommunityComment>>(
    `/api/community/posts/${postId}/comments`,
    { content }
  )
  if (!res.data.success || !res.data.data) {
    throw new Error(res.data.message || '评论失败')
  }
  return res.data.data
}

/**
 * 点赞/取消点赞（toggle）
 */
export async function toggleLike(
  postId: number
): Promise<{ liked: boolean; like_count: number }> {
  const res = await communityClient.post<ApiWrap<{ liked: boolean; like_count: number }>>(
    `/api/community/posts/${postId}/like`
  )
  if (!res.data.success || !res.data.data) {
    throw new Error(res.data.message || '操作失败')
  }
  return res.data.data
}

/**
 * 更新反馈状态（仅管理员）
 */
export async function updatePostStatus(
  postId: number,
  status: CommunityStatus
): Promise<{ id: number; status: CommunityStatus }> {
  const res = await communityClient.patch<ApiWrap<{ id: number; status: CommunityStatus }>>(
    `/api/community/posts/${postId}/status`,
    { status }
  )
  if (!res.data.success || !res.data.data) {
    throw new Error(res.data.message || '状态更新失败')
  }
  return res.data.data
}
