"""
MinIO存储服务
用于处理文件上传、下载和管理
"""
import os
import io
import uuid
import json
from datetime import timedelta
from typing import Dict, List, Optional, Tuple, Union, BinaryIO
from minio import Minio
from minio.error import S3Error
from fastapi import UploadFile, HTTPException, status
from pydantic import BaseModel
from dotenv import load_dotenv

from app.core.logging_config import get_logger

logger = get_logger(__name__)

# 加载环境变量
# 只加载 .env 文件（统一配置）
root_env_path = os.path.join(os.path.dirname(__file__), "../../.env")
if os.path.exists(root_env_path):
    load_dotenv(root_env_path)
    logger.debug(f"Loaded environment from {root_env_path}")

class MinioConfig(BaseModel):
    """MinIO配置模型"""
    # 首先尝试读取AINOVEL_前缀的环境变量，然后是无前缀的环境变量
    endpoint: str = os.getenv("AINOVEL_MINIO_ENDPOINT", os.getenv("MINIO_ENDPOINT", "img.cosvast.cn"))
    port: int = int(os.getenv("AINOVEL_MINIO_PORT", os.getenv("MINIO_PORT", "9000")))
    access_key: str = os.getenv("AINOVEL_MINIO_ACCESS_KEY", os.getenv("MINIO_ACCESS_KEY", "harrison"))
    secret_key: str = os.getenv("AINOVEL_MINIO_SECRET_KEY", os.getenv("MINIO_SECRET_KEY", ""))
    secure: bool = os.getenv("AINOVEL_MINIO_SECURE", os.getenv("MINIO_SECURE", "True")).lower() == "true"
    public_bucket: str = os.getenv("AINOVEL_MINIO_PUBLIC_BUCKET", os.getenv("MINIO_PUBLIC_BUCKET", "ainovel-public"))
    private_bucket: str = os.getenv("AINOVEL_MINIO_PRIVATE_BUCKET", os.getenv("MINIO_PRIVATE_BUCKET", "ainovel-private"))

class FilePermissionError(HTTPException):
    """文件权限错误"""
    def __init__(self, detail: str = "您无权访问此文件"):
        super().__init__(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=detail
        )

class FileMetadata(BaseModel):
    """文件元数据"""
    filename: str
    content_type: Optional[str] = None
    size: int
    owner_id: int
    is_public: bool
    tags: Optional[List[str]] = None
    description: Optional[str] = None
    
class MinioService:
    """MinIO服务类，用于处理对象存储操作"""
    
    def __init__(self):
        """初始化MinIO配置（客户端延迟创建，未配置时不阻塞应用启动）"""
        self.config = MinioConfig()
        self.endpoint = f"{self.config.endpoint}:{self.config.port}" if self.config.port != 443 else self.config.endpoint
        self._client: Optional[Minio] = None
        # 延迟初始化存储桶，不在启动时检查
        self._buckets_initialized = False

    @property
    def client(self) -> Minio:
        """按需创建 MinIO 客户端（未配置凭证时抛出明确错误，而非启动时崩溃）"""
        if self._client is None:
            if not self.config.secret_key:
                raise RuntimeError(
                    "MinIO 未配置（AINOVEL_MINIO_SECRET_KEY 为空），存储服务不可用。"
                    "当前部署若无需文件存储，可忽略此错误"
                )
            self._client = Minio(
                endpoint=self.endpoint,
                access_key=self.config.access_key,
                secret_key=self.config.secret_key,
                secure=self.config.secure
            )
        return self._client
    
    def _ensure_buckets_exist(self):
        """确保存储桶存在，如不存在则创建"""
        if self._buckets_initialized:
            return
            
        try:
            if not self.client.bucket_exists(self.config.public_bucket):
                self.client.make_bucket(self.config.public_bucket)
                # 设置公共读取策略
                policy = {
                    "Version": "2012-10-17",
                    "Statement": [
                        {
                            "Effect": "Allow",
                            "Principal": {"AWS": "*"},
                            "Action": ["s3:GetObject"],
                            "Resource": [f"arn:aws:s3:::{self.config.public_bucket}/*"]
                        }
                    ]
                }
                self.client.set_bucket_policy(self.config.public_bucket, json.dumps(policy))
                logger.info(f"创建公共存储桶: {self.config.public_bucket}")
            
            if not self.client.bucket_exists(self.config.private_bucket):
                self.client.make_bucket(self.config.private_bucket)
                logger.info(f"创建私有存储桶: {self.config.private_bucket}")
                
            self._buckets_initialized = True
        
        except S3Error as e:
            logger.error(f"MinIO存储桶创建失败: {str(e)}")
            raise HTTPException(status_code=500, detail=f"存储服务初始化失败: {str(e)}")
            
    def _get_user_path_prefix(self, user_id: int, folder: str = "") -> str:
        """
        获取用户文件路径前缀
        
        Args:
            user_id: 用户ID
            folder: 文件夹路径
            
        Returns:
            用户文件路径前缀
        """
        if not folder:
            return f"user_{user_id}/"
        elif folder.endswith("/"):
            return f"user_{user_id}/{folder}"
        else:
            return f"user_{user_id}/{folder}/"
    
    def _create_metadata(self, 
                        filename: str, 
                        content_type: str, 
                        size: int, 
                        user_id: int, 
                        is_public: bool,
                        tags: Optional[List[str]] = None,
                        description: Optional[str] = None) -> Dict:
        """
        创建文件元数据
        
        Args:
            filename: 文件名
            content_type: 内容类型
            size: 文件大小
            user_id: 用户ID
            is_public: 是否公开
            tags: 标签列表
            description: 文件描述
            
        Returns:
            文件元数据字典
        """
        return {
            "filename": filename,
            "content_type": content_type,
            "size": size,
            "owner_id": user_id,
            "is_public": is_public,
            "tags": tags or [],
            "description": description or ""
        }
    
    def _verify_file_ownership(self, object_name: str, bucket_name: str, user_id: int) -> bool:
        """
        验证文件所有权
        
        Args:
            object_name: 对象名称
            bucket_name: 存储桶名称
            user_id: 用户ID
            
        Returns:
            是否拥有所有权
        """
        # 检查文件是否存在
        try:
            # 获取文件元数据
            stat = self.client.stat_object(bucket_name, object_name)
            
            # 检查元数据中的所有者
            metadata = stat.metadata
            if metadata and "X-Amz-Meta-Owner-Id" in metadata:
                owner_id = int(metadata["X-Amz-Meta-Owner-Id"])
                return owner_id == user_id
                
            # 检查文件路径是否包含用户ID前缀
            user_prefix = f"user_{user_id}/"
            return object_name.startswith(user_prefix)
            
        except S3Error:
            # 文件不存在
            return False
    
    def upload_file(self, 
                    file: Union[UploadFile, BinaryIO, bytes], 
                    folder: str = "general", 
                    filename: Optional[str] = None,
                    content_type: Optional[str] = None,
                    is_public: bool = True,
                    user_id: int = None,
                    tags: Optional[List[str]] = None,
                    description: Optional[str] = None) -> Dict:
        """
        上传文件到MinIO
        
        Args:
            file: 要上传的文件，可以是FastAPI的UploadFile、二进制流或字节
            folder: 存储文件夹路径，默认为general
            filename: 自定义文件名，如不提供则使用原文件名或生成随机文件名
            content_type: 内容类型，如不提供则自动判断
            is_public: 是否存储到公共存储桶
            user_id: 用户ID，用于私有文件的访问控制
            tags: 文件标签列表
            description: 文件描述
            
        Returns:
            包含文件URL和其他元数据的字典
        """
        if user_id is None:
            raise ValueError("上传文件时必须提供用户ID")
        # 确保存储桶已初始化
        self._ensure_buckets_exist()
        
        try:
            bucket_name = self.config.public_bucket if is_public else self.config.private_bucket
            
            # 处理不同类型的文件输入
            if isinstance(file, UploadFile):
                file_data = file.file
                original_filename = file.filename
                content_type = file.content_type if not content_type else content_type
            elif isinstance(file, (io.BufferedIOBase, io.BytesIO)):
                file_data = file
                original_filename = filename or f"{uuid.uuid4()}"
            elif isinstance(file, bytes):
                file_data = io.BytesIO(file)
                original_filename = filename or f"{uuid.uuid4()}"
            else:
                raise ValueError("不支持的文件类型")
            
            # 确保文件名不重复
            final_filename = filename or f"{uuid.uuid4()}_{original_filename}" if original_filename else f"{uuid.uuid4()}"
            
            # 创建完整的对象路径
            user_prefix = self._get_user_path_prefix(user_id, folder)
            object_name = f"{user_prefix}{final_filename}"
            
            # 获取文件大小
            if isinstance(file, UploadFile):
                file_size = file.size if hasattr(file, 'size') else 0
            else:
                # 对于二进制流，获取其长度
                current_pos = file_data.tell()
                file_data.seek(0, io.SEEK_END)
                file_size = file_data.tell()
                file_data.seek(current_pos)  # 恢复位置
            
            # 创建元数据
            metadata = self._create_metadata(
                filename=final_filename,
                content_type=content_type,
                size=file_size,
                user_id=user_id,
                is_public=is_public,
                tags=tags,
                description=description
            )
            
            # 转换元数据为MinIO格式
            minio_metadata = {
                "X-Amz-Meta-Owner-Id": str(user_id),
                "X-Amz-Meta-Is-Public": str(is_public).lower(),
                "X-Amz-Meta-Tags": json.dumps(tags) if tags else "[]",
                "X-Amz-Meta-Description": description or ""
            }
            
            # 执行上传
            self.client.put_object(
                bucket_name=bucket_name,
                object_name=object_name,
                data=file_data,
                length=file_size,
                content_type=content_type,
                metadata=minio_metadata
            )
            
            # 构建URL
            protocol = "https" if self.config.secure else "http"
            url = f"{protocol}://{self.endpoint}/{bucket_name}/{object_name}"
            
            return {
                "success": True,
                "url": url,
                "bucket": bucket_name,
                "path": object_name,
                "filename": final_filename,
                "content_type": content_type,
                "size": file_size,
                "is_public": is_public,
                "tags": tags or [],
                "description": description or ""
            }
        
        except S3Error as e:
            logger.error(f"MinIO上传失败: {str(e)}")
            raise HTTPException(status_code=500, detail=f"文件上传失败: {str(e)}")
        except Exception as e:
            logger.error(f"文件上传过程中发生错误: {str(e)}")
            raise HTTPException(status_code=500, detail=f"上传处理失败: {str(e)}")
        finally:
            # 清理资源
            if isinstance(file, UploadFile):
                file.file.close()
    
    def get_presigned_url(self, object_name: str, bucket_name: Optional[str] = None, 
                         expires: int = 3600, user_id: Optional[int] = None) -> str:
        """
        获取文件的预签名URL
        
        Args:
            object_name: 对象名称/路径
            bucket_name: 存储桶名称，默认为私有桶
            expires: 过期时间，单位秒，默认1小时
            user_id: 用户ID，用于私有文件的访问控制
            
        Returns:
            预签名URL
        """
        # 确保存储桶已初始化
        self._ensure_buckets_exist()
        
        try:
            if not bucket_name:
                bucket_name = self.config.private_bucket
            
            # 对于私有文件，检查用户ID前缀
            if user_id and bucket_name == self.config.private_bucket:
                if not object_name.startswith(f"user_{user_id}/"):
                    object_name = f"user_{user_id}/{object_name}"
            
            # 生成预签名URL
            url = self.client.presigned_get_object(
                bucket_name=bucket_name,
                object_name=object_name,
                expires=timedelta(seconds=expires)
            )
            
            return url
        
        except S3Error as e:
            logger.error(f"获取预签名URL失败: {str(e)}")
            raise HTTPException(status_code=500, detail=f"获取文件访问链接失败: {str(e)}")

    def delete_file(self, object_name: str, bucket_name: Optional[str] = None, 
                   user_id: Optional[int] = None) -> bool:
        """
        删除文件
        
        Args:
            object_name: 对象名称/路径
            bucket_name: 存储桶名称，默认自动判断
            user_id: 用户ID，用于私有文件的访问控制
            
        Returns:
            是否删除成功
        """
        # 确保存储桶已初始化
        self._ensure_buckets_exist()
        
        try:
            if not bucket_name:
                # 如果包含用户ID前缀，可能是私有文件
                if user_id and object_name.startswith(f"user_{user_id}/"):
                    bucket_name = self.config.private_bucket
                else:
                    bucket_name = self.config.public_bucket
            
            # 对于私有文件，检查用户ID前缀
            if user_id and bucket_name == self.config.private_bucket:
                if not object_name.startswith(f"user_{user_id}/"):
                    object_name = f"user_{user_id}/{object_name}"
            
            # 删除文件
            self.client.remove_object(bucket_name, object_name)
            return True
        
        except S3Error as e:
            logger.error(f"MinIO删除失败: {str(e)}")
            raise HTTPException(status_code=500, detail=f"文件删除失败: {str(e)}")

    def list_files(self, prefix: str = "", bucket_name: Optional[str] = None, 
                  user_id: Optional[int] = None, recursive: bool = True) -> List[Dict]:
        """
        列出文件
        
        Args:
            prefix: 前缀路径
            bucket_name: 存储桶名称，默认为公共桶
            user_id: 用户ID，用于私有文件的访问控制
            recursive: 是否递归列出子目录文件
            
        Returns:
            文件列表
        """
        # 确保存储桶已初始化
        self._ensure_buckets_exist()
        
        try:
            if not bucket_name:
                bucket_name = self.config.public_bucket
            
            # 对于私有文件，添加用户ID前缀
            if user_id and bucket_name == self.config.private_bucket:
                prefix = f"user_{user_id}/{prefix}"
            
            # 列出对象
            objects = self.client.list_objects(bucket_name, prefix=prefix, recursive=recursive)
            result = []
            
            protocol = "https" if self.config.secure else "http"
            
            for obj in objects:
                # 构建URL
                url = f"{protocol}://{self.endpoint}/{bucket_name}/{obj.object_name}"
                
                # 对于公共文件，直接返回URL；对于私有文件，返回预签名URL
                if bucket_name == self.config.private_bucket:
                    url = self.get_presigned_url(obj.object_name, bucket_name, expires=3600)
                
                result.append({
                    "name": obj.object_name.split("/")[-1],
                    "path": obj.object_name,
                    "size": obj.size,
                    "last_modified": obj.last_modified,
                    "url": url,
                    "is_public": bucket_name == self.config.public_bucket
                })
            
            return result
        
        except S3Error as e:
            logger.error(f"列出文件失败: {str(e)}")
            raise HTTPException(status_code=500, detail=f"获取文件列表失败: {str(e)}")

# 创建全局单例实例
minio_service = MinioService()