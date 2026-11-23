/**
 * 圈子面板（创作者社区）
 *
 * 功能（M1）：
 * - Tab 筛选：全部 / 交流 / 反馈 / 建议
 * - 排序：最新 / 最热（交流帖参与热度）
 * - 发帖（选分类 + 标题 + 正文）
 * - 点赞 / 评论
 * - 反馈状态标签（待处理/已采纳/已修复）+ 管理员状态流转（反馈闭环）
 *
 * 设计：对齐官网统一设计 tokens（Apple 风格）——品牌渐变 / ink 文字层级 /
 * 细线边框 / 柔和阴影，卡片紧凑高信息密度，一屏看到更多有效内容。
 */
import { useCallback, useEffect, useState } from 'react'
import { formatDistanceToNow } from 'date-fns'
import { zhCN } from 'date-fns/locale'
import { MessageSquare, ThumbsUp, Plus, RefreshCw, Send, X } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { ScrollArea } from '@/components/ui/scroll-area'
import { useAuthStore } from '@/stores/auth.store'
import {
  addComment,
  createPost,
  getComments,
  getPosts,
  toggleLike,
  updatePostStatus,
} from '@/api/community.api'
import { authApi } from '@/api/auth.api'
import type {
  CommunityCategory,
  CommunityComment,
  CommunityPost,
  CommunitySort,
  CommunityStatus,
} from '@/types/community.types'
import { cn } from '@/lib/utils'

const CATEGORY_TABS: { value: CommunityCategory | 'all'; label: string }[] = [
  { value: 'all', label: '全部' },
  { value: 'chat', label: '交流' },
  { value: 'feedback', label: '反馈' },
  { value: 'suggestion', label: '建议' },
]

// 分类徽章样式（官网品牌色系）
const CATEGORY_BADGE: Record<CommunityCategory, { label: string; className: string }> = {
  chat: { label: '交流', className: 'bg-brand-300/10 text-brand-500' },
  feedback: { label: '反馈', className: 'bg-warning/10 text-warning' },
  suggestion: { label: '建议', className: 'bg-info/10 text-info' },
}

const STATUS_BADGE: Record<CommunityStatus, { label: string; className: string }> = {
  pending: { label: '待处理', className: 'bg-warning/10 text-warning' },
  adopted: { label: '已采纳', className: 'bg-info/10 text-info' },
  fixed: { label: '已修复', className: 'bg-success/10 text-success' },
}

function formatTime(ts: string | null): string {
  if (!ts) return ''
  try {
    return formatDistanceToNow(new Date(ts), { addSuffix: true, locale: zhCN })
  } catch {
    return ''
  }
}

function Avatar({ name, id }: { name: string; id: number }) {
  const initial = (name || `用户${id}`).trim().charAt(0).toUpperCase() || '?'
  return (
    <span className="w-6 h-6 shrink-0 rounded-full bg-brand-gradient text-on-brand text-[10px] font-semibold flex items-center justify-center select-none">
      {initial}
    </span>
  )
}

interface CommunityPanelProps {
  /** 关闭面板（浮层形态时由宿主传入） */
  onClose?: () => void
}

export function CommunityPanel({ onClose }: CommunityPanelProps) {
  const [category, setCategory] = useState<CommunityCategory | 'all'>('all')
  const [sort, setSort] = useState<CommunitySort>('latest')
  const [posts, setPosts] = useState<CommunityPost[]>([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(false)

  // 发帖
  const [showComposer, setShowComposer] = useState(false)
  const [composerCategory, setComposerCategory] = useState<CommunityCategory>('chat')
  const [composerTitle, setComposerTitle] = useState('')
  const [composerContent, setComposerContent] = useState('')
  const [submitting, setSubmitting] = useState(false)

  // 评论
  const [expandedPostId, setExpandedPostId] = useState<number | null>(null)
  const [commentsMap, setCommentsMap] = useState<Record<number, CommunityComment[]>>({})
  const [commentInput, setCommentInput] = useState<Record<number, string>>({})
  const [commentsLoading, setCommentsLoading] = useState<number | null>(null)

  // 管理员
  const [isAdmin, setIsAdmin] = useState(false)
  const currentUserName = useAuthStore((s) => s.name)

  const loadPosts = useCallback(async () => {
    try {
      setLoading(true)
      const data = await getPosts({
        category: category === 'all' ? undefined : category,
        sort,
      })
      setPosts(data.posts)
      setTotal(data.total)
    } catch (e) {
      console.error('加载圈子失败:', e)
    } finally {
      setLoading(false)
    }
  }, [category, sort])

  useEffect(() => {
    loadPosts()
  }, [loadPosts])

  // 识别管理员（用于反馈状态流转）
  useEffect(() => {
    authApi
      .getCurrentUser()
      .then((u) => setIsAdmin(Boolean(u.is_admin)))
      .catch(() => setIsAdmin(false))
  }, [])

  const handleSubmitPost = async () => {
    if (!composerTitle.trim() || !composerContent.trim()) return
    setSubmitting(true)
    try {
      await createPost(composerCategory, composerTitle.trim(), composerContent.trim())
      setComposerTitle('')
      setComposerContent('')
      setShowComposer(false)
      await loadPosts()
    } catch (e) {
      console.error('发帖失败:', e)
    } finally {
      setSubmitting(false)
    }
  }

  const handleToggleLike = async (post: CommunityPost) => {
    try {
      const result = await toggleLike(post.id)
      setPosts((prev) =>
        prev.map((p) =>
          p.id === post.id ? { ...p, liked: result.liked, like_count: result.like_count } : p
        )
      )
    } catch (e) {
      console.error('点赞失败:', e)
    }
  }

  const handleToggleComments = async (postId: number) => {
    if (expandedPostId === postId) {
      setExpandedPostId(null)
      return
    }
    setExpandedPostId(postId)
    if (commentsMap[postId] === undefined) {
      setCommentsLoading(postId)
      try {
        const comments = await getComments(postId)
        setCommentsMap((prev) => ({ ...prev, [postId]: comments }))
      } catch (e) {
        console.error('加载评论失败:', e)
      } finally {
        setCommentsLoading(null)
      }
    }
  }

  const handleAddComment = async (postId: number) => {
    const content = (commentInput[postId] || '').trim()
    if (!content) return
    try {
      const comment = await addComment(postId, content)
      setCommentsMap((prev) => ({
        ...prev,
        [postId]: [...(prev[postId] || []), comment],
      }))
      setCommentInput((prev) => ({ ...prev, [postId]: '' }))
      setPosts((prev) =>
        prev.map((p) => (p.id === postId ? { ...p, comment_count: p.comment_count + 1 } : p))
      )
    } catch (e) {
      console.error('评论失败:', e)
    }
  }

  const handleStatusChange = async (post: CommunityPost, status: CommunityStatus) => {
    try {
      await updatePostStatus(post.id, status)
      setPosts((prev) => prev.map((p) => (p.id === post.id ? { ...p, status } : p)))
    } catch (e) {
      console.error('状态更新失败:', e)
    }
  }

  const canManageStatus =
    isAdmin && (category === 'feedback' || category === 'suggestion' || category === 'all')

  return (
    <div className="h-full w-full flex flex-col bg-paper-card">
      {/* 头部 */}
      <div className="px-3 pt-3 pb-2 flex items-center justify-between">
        <h3 className="text-[13px] font-semibold text-ink-primary">圈子</h3>
        <div className="flex items-center gap-1">
          <button
            onClick={() => loadPosts()}
            className="p-1.5 rounded-md hover:bg-surface-2 text-ink-tertiary transition-colors"
            title="刷新"
          >
            <RefreshCw className={cn('w-3.5 h-3.5', loading && 'animate-spin')} />
          </button>
          {onClose && (
            <button
              onClick={onClose}
              className="p-1.5 rounded-md hover:bg-surface-2 text-ink-tertiary transition-colors"
              title="关闭"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          )}
          <Button
            size="sm"
            className="h-7 px-2.5 gap-1 text-xs bg-brand-gradient hover:opacity-90 border-0 shadow-none"
            onClick={() => setShowComposer((v) => !v)}
          >
            <Plus className="w-3.5 h-3.5" />
            发帖
          </Button>
        </div>
      </div>

      {/* 分类 Tab + 排序 */}
      <div className="px-3 flex items-center gap-0.5">
        {CATEGORY_TABS.map((tab) => (
          <button
            key={tab.value}
            onClick={() => setCategory(tab.value)}
            className={cn(
              'px-2 py-1 text-xs rounded-full transition-colors',
              category === tab.value
                ? 'bg-ink-primary text-paper-card font-medium'
                : 'text-ink-secondary hover:bg-surface-2'
            )}
          >
            {tab.label}
          </button>
        ))}
        <div className="ml-auto flex items-center gap-0.5">
          {(['latest', 'hot'] as CommunitySort[]).map((s) => (
            <button
              key={s}
              onClick={() => setSort(s)}
              className={cn(
                'px-2 py-1 text-[11px] rounded-md transition-colors',
                sort === s
                  ? 'text-brand-500 bg-brand-300/20 font-medium'
                  : 'text-ink-tertiary hover:text-ink-secondary'
              )}
            >
              {s === 'latest' ? '最新' : '最热'}
            </button>
          ))}
        </div>
      </div>

      <ScrollArea className="flex-1">
        <div className="px-3 py-2.5 space-y-2">
          {/* 发帖表单 */}
          {showComposer && (
            <div className="bg-paper-card rounded-xl border border-line-1 shadow-apple p-3 space-y-2 animate-fade-in">
              <div className="flex items-center gap-1.5">
                {(['chat', 'feedback', 'suggestion'] as CommunityCategory[]).map((c) => (
                  <button
                    key={c}
                    onClick={() => setComposerCategory(c)}
                    className={cn(
                      'px-2 py-1 text-xs rounded-full border transition-colors',
                      composerCategory === c
                        ? 'border-brand-300 bg-brand-300/15 text-brand-600 font-medium'
                        : 'border-line-2 text-ink-secondary hover:bg-surface-1'
                    )}
                  >
                    {CATEGORY_BADGE[c].label}
                  </button>
                ))}
              </div>
              <Input
                placeholder={composerCategory === 'chat' ? '标题（可选）' : '问题 / 建议标题'}
                value={composerTitle}
                onChange={(e) => setComposerTitle(e.target.value)}
                className="h-8 text-xs"
              />
              <textarea
                placeholder={
                  composerCategory === 'chat'
                    ? '聊聊你的创作、思路、作品…'
                    : composerCategory === 'feedback'
                      ? '描述你遇到的问题（操作步骤、期望效果）…'
                      : '描述你希望看到的功能…'
                }
                value={composerContent}
                onChange={(e) => setComposerContent(e.target.value)}
                rows={3}
                className="w-full text-xs p-2 border border-line-1 rounded-lg resize-none focus:outline-none focus:ring-2 focus:ring-brand-400/30 bg-surface-1 text-ink-primary placeholder:text-ink-tertiary"
              />
              <div className="flex justify-end">
                <Button
                  size="sm"
                  className="h-7 px-3 text-xs bg-brand-gradient hover:opacity-90 border-0 shadow-none"
                  disabled={!composerTitle.trim() || !composerContent.trim() || submitting}
                  onClick={handleSubmitPost}
                >
                  <Send className="w-3 h-3 mr-1" />
                  发布
                </Button>
              </div>
            </div>
          )}

          {/* 帖子列表 */}
          {posts.length === 0 && !loading && (
            <div className="text-center text-ink-tertiary text-xs py-10">
              还没有帖子，来发第一篇吧
            </div>
          )}

          {posts.map((post) => (
            <PostCard
              key={post.id}
              post={post}
              expanded={expandedPostId === post.id}
              comments={commentsMap[post.id]}
              commentsLoading={commentsLoading === post.id}
              commentValue={commentInput[post.id] || ''}
              isAdmin={canManageStatus}
              currentUserName={currentUserName}
              onToggleLike={() => handleToggleLike(post)}
              onToggleComments={() => handleToggleComments(post.id)}
              onCommentChange={(v) => setCommentInput((prev) => ({ ...prev, [post.id]: v }))}
              onAddComment={() => handleAddComment(post.id)}
              onStatusChange={(s) => handleStatusChange(post, s)}
            />
          ))}

          {total > posts.length && (
            <div className="text-center text-ink-tertiary text-[11px] py-2">
              共 {total} 帖 · 显示最新 {posts.length} 条
            </div>
          )}
        </div>
      </ScrollArea>
    </div>
  )
}

// ==================== 帖子卡片（紧凑、高信息密度）====================

interface PostCardProps {
  post: CommunityPost
  expanded: boolean
  comments?: CommunityComment[]
  commentsLoading: boolean
  commentValue: string
  isAdmin: boolean
  currentUserName: string | null
  onToggleLike: () => void
  onToggleComments: () => void
  onCommentChange: (v: string) => void
  onAddComment: () => void
  onStatusChange: (s: CommunityStatus) => void
}

function PostCard({
  post,
  expanded,
  comments,
  commentsLoading,
  commentValue,
  isAdmin,
  currentUserName,
  onToggleLike,
  onToggleComments,
  onCommentChange,
  onAddComment,
  onStatusChange,
}: PostCardProps) {
  const [contentExpanded, setContentExpanded] = useState(false)
  const isFeedbackLike = post.category === 'feedback' || post.category === 'suggestion'
  const categoryBadge = CATEGORY_BADGE[post.category]
  const statusBadge = isFeedbackLike ? STATUS_BADGE[post.status] : null
  const needClamp = post.content.length > 140

  return (
    <div className="bg-paper-card rounded-xl border border-line-1 shadow-sm hover:shadow-apple hover:border-line-2 transition-all px-3 py-2.5 space-y-1.5 animate-fade-in">
      {/* 头部一行：头像 + 作者 + 分类 + 状态 + 时间 */}
      <div className="flex items-center gap-1.5 min-w-0">
        <Avatar name={post.author.name} id={post.author.id} />
        <span className="text-xs font-medium text-ink-primary truncate">
          {post.author.name || `用户${post.author.id}`}
        </span>
        <span
          className={cn(
            'px-1.5 py-0.5 rounded-md text-[10px] font-medium shrink-0',
            categoryBadge.className
          )}
        >
          {categoryBadge.label}
        </span>
        {statusBadge && (
          <span
            className={cn(
              'px-1.5 py-0.5 rounded-md text-[10px] font-medium shrink-0',
              statusBadge.className
            )}
          >
            {statusBadge.label}
          </span>
        )}
        <span className="ml-auto text-[10px] text-ink-tertiary shrink-0">
          {formatTime(post.created_at)}
        </span>
      </div>

      {/* 标题 + 内容（默认最多两行，点击展开） */}
      <div className="text-[13px] font-medium text-ink-primary leading-snug break-words">
        {post.title}
      </div>
      <button
        onClick={() => needClamp && setContentExpanded((v) => !v)}
        className={cn(
          'block w-full text-left text-xs text-ink-secondary leading-relaxed whitespace-pre-wrap break-words',
          needClamp && !contentExpanded && 'line-clamp-2',
          needClamp && 'cursor-pointer hover:text-ink-primary transition-colors'
        )}
      >
        {post.content}
      </button>

      {/* 操作栏：点赞 / 评论 / 管理员状态流转 */}
      <div className="flex items-center gap-0.5 pt-0.5">
        <button
          onClick={onToggleLike}
          className={cn(
            'flex items-center gap-1 px-1.5 py-1 rounded-md text-[11px] transition-colors',
            post.liked
              ? 'text-brand-500'
              : 'text-ink-tertiary hover:text-brand-500 hover:bg-brand-300/10'
          )}
        >
          <ThumbsUp className={cn('w-3.5 h-3.5', post.liked && 'fill-current')} />
          {post.like_count > 0 ? post.like_count : '赞'}
        </button>
        <button
          onClick={onToggleComments}
          className={cn(
            'flex items-center gap-1 px-1.5 py-1 rounded-md text-[11px] transition-colors',
            expanded
              ? 'text-brand-500'
              : 'text-ink-tertiary hover:text-brand-500 hover:bg-brand-300/10'
          )}
        >
          <MessageSquare className="w-3.5 h-3.5" />
          {post.comment_count > 0 ? post.comment_count : '评论'}
        </button>

        {isAdmin && statusBadge && (
          <div className="ml-auto flex items-center gap-0.5">
            {(['pending', 'adopted', 'fixed'] as CommunityStatus[]).map((s) => (
              <button
                key={s}
                onClick={() => onStatusChange(s)}
                className={cn(
                  'px-1.5 py-0.5 rounded-md text-[10px] transition-colors',
                  post.status === s
                    ? STATUS_BADGE[s].className + ' font-medium'
                    : 'text-ink-tertiary hover:bg-surface-2'
                )}
              >
                {STATUS_BADGE[s].label}
              </button>
            ))}
          </div>
        )}
      </div>

      {/* 评论展开区 */}
      {expanded && (
        <div className="border-t border-line-1 pt-2 space-y-1.5">
          {commentsLoading ? (
            <div className="text-[11px] text-ink-tertiary">加载中…</div>
          ) : (
            <>
              {(comments || []).map((c) => (
                <div key={c.id}>
                  <div className="flex items-center gap-1 text-[10px] text-ink-tertiary">
                    <span className="text-ink-secondary font-medium">
                      {c.author.name || `用户${c.author.id}`}
                    </span>
                    · {formatTime(c.created_at)}
                  </div>
                  <p className="text-xs text-ink-secondary mt-0.5 break-words">{c.content}</p>
                </div>
              ))}
              <div className="flex items-center gap-1.5 pt-0.5">
                <Input
                  placeholder={currentUserName ? '写下你的评论…' : '写下你的评论…'}
                  value={commentValue}
                  onChange={(e) => onCommentChange(e.target.value)}
                  className="h-7 text-xs flex-1"
                />
                <Button
                  size="sm"
                  className="h-7 px-2.5 text-xs bg-brand-500 hover:bg-brand-600 border-0 shadow-none"
                  disabled={!commentValue.trim()}
                  onClick={onAddComment}
                >
                  回复
                </Button>
              </div>
            </>
          )}
        </div>
      )}
    </div>
  )
}
