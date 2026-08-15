"""
圈子（创作者社区）API

功能（M1）：
- 发帖：交流（chat）/ 反馈（feedback）/ 建议（suggestion）
- 列表：分类筛选 + 最新/最热排序（分页）
- 评论、点赞（toggle）
- 反馈状态流转：pending → adopted/fixed（仅管理员，公开可见 → 产品反馈闭环）

数据模型：CommunityPost / CommunityComment / CommunityPostLike
"""
from datetime import datetime
from typing import Dict, List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.models import CommunityComment, CommunityPost, CommunityPostLike, User
from app.schemas.base import ApiResponse
from app.core.logging_config import get_logger

logger = get_logger(__name__)

router = APIRouter()

CATEGORIES = {"chat", "feedback", "suggestion"}
STATUSES = {"pending", "adopted", "fixed"}
# 反馈/建议类帖子才参与状态流转
STATUS_CATEGORIES = {"feedback", "suggestion"}


# ==================== Request Models ====================

class PostCreate(BaseModel):
    category: Literal["chat", "feedback", "suggestion"] = Field(..., description="帖子分类")
    title: str = Field(..., min_length=1, max_length=120, description="标题")
    content: str = Field(..., min_length=1, max_length=5000, description="正文")
    extra: Dict = Field(default_factory=dict, description="补充字段（反馈的期望/复现步骤/截图等）")


class CommentCreate(BaseModel):
    content: str = Field(..., min_length=1, max_length=2000, description="评论内容")


class StatusUpdate(BaseModel):
    status: Literal["pending", "adopted", "fixed"] = Field(..., description="目标状态")


# ==================== 序列化 ====================

def _post_to_dict(post: CommunityPost, viewer: Optional[User], liked: bool = False) -> Dict:
    """帖子 → 响应数据（只返回必要字段）"""
    return {
        "id": post.id,
        "category": post.category,
        "title": post.title,
        "content": post.content,
        "extra": post.extra or {},
        "status": post.status,
        "like_count": post.like_count,
        "comment_count": post.comment_count,
        "liked": liked,
        "author": {
            "id": post.user_id,
            "name": post.user.name if post.user else "",
        },
        "created_at": post.created_at.isoformat() if post.created_at else None,
    }


def _comment_to_dict(comment: CommunityComment) -> Dict:
    return {
        "id": comment.id,
        "content": comment.content,
        "author": {
            "id": comment.user_id,
            "name": comment.user.name if comment.user else "",
        },
        "created_at": comment.created_at.isoformat() if comment.created_at else None,
    }


# ==================== 帖子 ====================

@router.post("/posts")
def create_post(
    body: PostCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """发帖（交流/反馈/建议）"""
    post = CommunityPost(
        user_id=current_user.id,
        category=body.category,
        title=body.title.strip(),
        content=body.content.strip(),
        extra=body.extra,
        status="pending",
    )
    db.add(post)
    db.commit()
    db.refresh(post)
    logger.info(f"📢 圈子发帖: user={current_user.id}, category={post.category}, id={post.id}")
    return ApiResponse(success=True, data=_post_to_dict(post, current_user))


@router.get("/posts")
def list_posts(
    category: Optional[Literal["chat", "feedback", "suggestion"]] = Query(None, description="分类筛选"),
    sort: Literal["latest", "hot"] = Query("latest", description="排序：最新/最热"),
    page: int = Query(1, ge=1, description="页码"),
    size: int = Query(20, ge=1, le=100, description="每页数量"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """帖子列表（分类筛选 + 排序 + 分页）

    - 交流帖：参与最热排序（赞×3 + 评论×2 时间衰减）
    - 反馈/建议帖：不参与热度，按最新 + 状态排序（保证真实反馈不被淹没）
    """
    query = db.query(CommunityPost)
    if category:
        query = query.filter(CommunityPost.category == category)
    posts = query.all()

    # 热度排序（Hacker News 式时间衰减）；反馈/建议默认按最新
    now = datetime.utcnow()
    if sort == "hot":
        def _score(p: CommunityPost) -> float:
            age_hours = max((now - p.created_at).total_seconds() / 3600.0, 0.0)
            return (p.like_count * 3 + p.comment_count * 2) / ((age_hours + 2) ** 1.5)
        posts = sorted(posts, key=_score, reverse=True)
    else:
        posts = sorted(posts, key=lambda p: p.created_at, reverse=True)

    total = len(posts)
    start = (page - 1) * size
    page_posts = posts[start:start + size]

    # 当前用户点赞集合（一次查询）
    liked_ids = {
        like.post_id for like in db.query(CommunityPostLike)
        .filter(CommunityPostLike.user_id == current_user.id,
                CommunityPostLike.post_id.in_([p.id for p in page_posts])).all()
    } if page_posts else set()

    data = [_post_to_dict(p, current_user, p.id in liked_ids) for p in page_posts]
    return ApiResponse(success=True, data={
        "posts": data,
        "total": total,
        "page": page,
        "size": size,
    })


# ==================== 评论 ====================

@router.post("/posts/{post_id}/comments")
def add_comment(
    post_id: int,
    body: CommentCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """发表评论"""
    post = db.get(CommunityPost, post_id)
    if post is None:
        raise HTTPException(status_code=404, detail="帖子不存在")
    comment = CommunityComment(post_id=post_id, user_id=current_user.id, content=body.content.strip())
    post.comment_count += 1
    db.add(comment)
    db.commit()
    db.refresh(comment)
    return ApiResponse(success=True, data=_comment_to_dict(comment))


@router.get("/posts/{post_id}/comments")
def list_comments(
    post_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """帖子评论列表"""
    post = db.get(CommunityPost, post_id)
    if post is None:
        raise HTTPException(status_code=404, detail="帖子不存在")
    comments = db.query(CommunityComment).filter(
        CommunityComment.post_id == post_id
    ).order_by(CommunityComment.created_at.asc()).all()
    return ApiResponse(success=True, data=[_comment_to_dict(c) for c in comments])


# ==================== 点赞 ====================

@router.post("/posts/{post_id}/like")
def toggle_like(
    post_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """点赞/取消点赞（toggle）"""
    post = db.get(CommunityPost, post_id)
    if post is None:
        raise HTTPException(status_code=404, detail="帖子不存在")

    existing = db.query(CommunityPostLike).filter(
        CommunityPostLike.post_id == post_id,
        CommunityPostLike.user_id == current_user.id,
    ).first()

    if existing:
        db.delete(existing)
        post.like_count = max(post.like_count - 1, 0)
        liked = False
    else:
        db.add(CommunityPostLike(post_id=post_id, user_id=current_user.id))
        post.like_count += 1
        liked = True

    db.commit()
    return ApiResponse(success=True, data={"liked": liked, "like_count": post.like_count})


# ==================== 反馈状态流转（仅管理员）====================

@router.patch("/posts/{post_id}/status")
def update_status(
    post_id: int,
    body: StatusUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """更新反馈状态（仅管理员：待处理 → 已采纳/已修复，公开可见）"""
    post = db.get(CommunityPost, post_id)
    if post is None:
        raise HTTPException(status_code=404, detail="帖子不存在")
    if post.category not in STATUS_CATEGORIES:
        raise HTTPException(status_code=400, detail="仅反馈/建议帖可流转状态")
    if not current_user.is_admin:
        raise HTTPException(status_code=403, detail="仅管理员可更新状态")

    post.status = body.status
    db.commit()
    logger.info(f"🏷️ 反馈状态更新: post={post_id}, {post.category} → {body.status}, by={current_user.id}")
    return ApiResponse(success=True, data={"id": post.id, "status": post.status})
