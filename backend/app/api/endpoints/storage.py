"""
文件存储API端点
处理文件上传、下载和管理
"""
import os
import json
from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, UploadFile, File, Form, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_current_user_id, get_current_user, TokenUser
from app.services.minio_service import minio_service
from app.models import User

router = APIRouter()

@router.post("/get-upload-url")
async def get_upload_url(
    filename: str = Form(...),
    folder: str = Form("general"),
    content_type: str = Form("application/octet-stream"),
    is_public: bool = Form(True),
    expires: int = Form(3600),
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    获取预签名上传 URL（类似阿里云 OSS）
    
    - **filename**: 文件名
    - **folder**: 存储文件夹，默认为general
    - **content_type**: 文件类型
    - **is_public**: 是否公开访问，默认为True
    - **expires**: URL过期时间（秒），默认3600秒
    
    返回预签名 URL，前端可直接 PUT 上传文件
    """
    user_id = current_user.id
    bucket_name = minio_service.config.public_bucket if is_public else minio_service.config.private_bucket
    
    # 构建对象路径
    import uuid
    from datetime import datetime
    
    # 生成唯一文件名：user_id/folder/timestamp_uuid_filename
    timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
    unique_id = str(uuid.uuid4())[:8]
    safe_filename = filename.replace(" ", "_")
    object_name = f"user_{user_id}/{folder}/{timestamp}_{unique_id}_{safe_filename}"
    
    try:
        from datetime import timedelta
        
        # 生成预签名上传 URL（仅用于上传，有时效性）
        upload_url = minio_service.client.presigned_put_object(
            bucket_name=bucket_name,
            object_name=object_name,
            expires=timedelta(seconds=expires)
        )
        
        # 构建永久访问 URL（公共 bucket 的文件可永久访问）
        protocol = "https" if minio_service.config.secure else "http"
        access_url = f"{protocol}://{minio_service.endpoint}/{bucket_name}/{object_name}"
        
        return {
            "success": True,
            "message": "获取上传URL成功",
            "data": {
                "upload_url": upload_url,  # 用于上传的预签名 URL（有时效，默认1小时）
                "access_url": access_url,  # 永久访问 URL（公共 bucket）
                "object_name": object_name,
                "bucket": bucket_name,
                "upload_expires_in": expires,  # 上传 URL 的有效期
                "method": "PUT"  # 使用 PUT 方法上传
            }
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取上传URL失败: {str(e)}")


@router.post("/upload")
async def upload_file(
    file: UploadFile = File(...),
    folder: str = Form("general"),
    is_public: bool = Form(True),
    tags: Optional[str] = Form(None),
    description: Optional[str] = Form(None),
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    上传文件到MinIO存储服务（传统方式，通过后端中转）
    
    - **file**: 要上传的文件
    - **folder**: 存储文件夹，默认为general
    - **is_public**: 是否公开访问，默认为True
    - **tags**: 文件标签，以逗号分隔
    - **description**: 文件描述
    
    返回文件元数据及访问链接
    """
    user_id = current_user.id
    
    # 解析tags
    tag_list = []
    if tags:
        try:
            # 尝试解析为JSON
            tag_list = json.loads(tags)
        except json.JSONDecodeError:
            # 如果不是JSON，按逗号分隔解析
            tag_list = [tag.strip() for tag in tags.split(',') if tag.strip()]
    
    try:
        result = minio_service.upload_file(
            file=file,
            folder=folder,
            is_public=is_public,
            user_id=user_id,
            tags=tag_list,
            description=description
        )
        
        return {
            "success": True,
            "message": "文件上传成功",
            "data": result
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"文件上传失败: {str(e)}")

@router.get("/files")
async def list_files(
    folder: str = Query("general"),
    is_public: bool = Query(True),
    recursive: bool = Query(True),
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    列出用户的文件
    
    - **folder**: 文件夹路径，默认为general
    - **is_public**: 是否查询公开文件，默认为True
    - **recursive**: 是否递归查询子文件夹，默认为True
    
    返回文件列表
    """
    user_id = current_user.id
    bucket_name = minio_service.config.public_bucket if is_public else minio_service.config.private_bucket
    
    try:
        files = minio_service.list_files(
            prefix=folder,
            bucket_name=bucket_name,
            user_id=user_id,  # 始终传递用户ID，用于过滤权限
            recursive=recursive
        )
        
        return {
            "success": True,
            "message": "获取文件列表成功",
            "data": {
                "items": files,
                "total": len(files)
            }
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取文件列表失败: {str(e)}")

@router.delete("/files/{file_path:path}")
async def delete_file(
    file_path: str,
    is_public: bool = Query(True),
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    删除文件
    
    - **file_path**: 文件路径
    - **is_public**: 是否是公开文件，默认为True
    
    返回删除结果
    """
    user_id = current_user.id
    bucket_name = minio_service.config.public_bucket if is_public else minio_service.config.private_bucket
    
    try:
        minio_service.delete_file(
            object_name=file_path,
            bucket_name=bucket_name,
            user_id=user_id  # 始终传递用户ID，用于验证所有权
        )
        
        return {
            "success": True,
            "message": "文件删除成功"
        }
    except Exception as e:
        # 如果是权限错误，返回403
        if isinstance(e, HTTPException) and e.status_code == 403:
            raise e
        # 其他错误返回500
        raise HTTPException(status_code=500, detail=f"文件删除失败: {str(e)}")

@router.get("/files/{file_path:path}/url")
async def get_file_url(
    file_path: str,
    is_public: bool = Query(False),
    expires: int = Query(3600),  # 默认1小时
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    获取文件访问URL
    
    - **file_path**: 文件路径
    - **is_public**: 是否是公开文件，默认为False
    - **expires**: 预签名URL的过期时间(秒)，默认3600秒
    
    返回文件访问URL
    """
    user_id = current_user.id
    bucket_name = minio_service.config.public_bucket if is_public else minio_service.config.private_bucket
    
    try:
        if is_public:
            # 构建公共URL，但仍需验证该文件是否属于当前用户
            if not minio_service._verify_file_ownership(file_path, bucket_name, user_id):
                raise HTTPException(status_code=404, detail="文件不存在")
                
            protocol = "https" if minio_service.config.secure else "http"
            url = f"{protocol}://{minio_service.endpoint}/{bucket_name}/{file_path}"
        else:
            # 获取预签名URL，验证用户所有权
            url = minio_service.get_presigned_url(
                object_name=file_path,
                bucket_name=bucket_name,
                expires=expires,
                user_id=user_id
            )
        
        return {
            "success": True,
            "message": "获取文件URL成功",
            "data": {
                "url": url,
                "expires": expires if not is_public else None
            }
        }
    except Exception as e:
        # 如果是权限错误，返回403
        if isinstance(e, HTTPException) and (e.status_code == 403 or e.status_code == 404):
            raise e
        # 其他错误返回500
        raise HTTPException(status_code=500, detail=f"获取文件URL失败: {str(e)}")

@router.put("/files/{file_path:path}/metadata")
async def update_file_metadata(
    file_path: str,
    is_public: bool = Form(False),
    tags: Optional[str] = Form(None),
    description: Optional[str] = Form(None),
    db: Session = Depends(get_db),
    current_user: TokenUser = Depends(get_current_user)
):
    """
    更新文件元数据
    
    - **file_path**: 文件路径
    - **is_public**: 是否公开文件
    - **tags**: 文件标签，JSON格式或逗号分隔
    - **description**: 文件描述
    
    返回更新结果
    """
    user_id = current_user.id
    bucket_name = minio_service.config.public_bucket if is_public else minio_service.config.private_bucket
    
    # 解析tags
    tag_list = []
    if tags:
        try:
            tag_list = json.loads(tags)
        except json.JSONDecodeError:
            tag_list = [tag.strip() for tag in tags.split(',') if tag.strip()]
    
    try:
        # 验证所有权
        if not minio_service._verify_file_ownership(file_path, bucket_name, user_id):
            raise HTTPException(status_code=404, detail="文件不存在")
            
        # 获取当前元数据
        stat = minio_service.client.stat_object(bucket_name, file_path)
        current_metadata = stat.metadata or {}
        
        # 更新元数据
        new_metadata = {
            "X-Amz-Meta-Owner-Id": str(user_id),
            "X-Amz-Meta-Is-Public": str(is_public).lower(),
            "X-Amz-Meta-Tags": json.dumps(tag_list) if tags else current_metadata.get("X-Amz-Meta-Tags", "[]"),
            "X-Amz-Meta-Description": description or current_metadata.get("X-Amz-Meta-Description", "")
        }
        
        # 复制对象并添加新的元数据
        minio_service.client.copy_object(
            bucket_name=bucket_name,
            object_name=file_path,
            source_bucket_name=bucket_name,
            source_object_name=file_path,
            metadata=new_metadata,
            metadata_directive="REPLACE"
        )
        
        return {
            "success": True,
            "message": "更新文件元数据成功"
        }
    except Exception as e:
        # 如果是权限错误，返回403或404
        if isinstance(e, HTTPException):
            raise e
        # 其他错误返回500  
        raise HTTPException(status_code=500, detail=f"更新文件元数据失败: {str(e)}")