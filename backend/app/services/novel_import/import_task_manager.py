"""
小说导入任务管理器
基于最佳实践重新设计的导入流程：
1. 快速上传阶段：接收文件并保存
2. 后台解析阶段：智能章节拆分
3. 数据入库阶段：创建作品、卷、章节
"""
import asyncio
import os
import uuid
import tempfile
from typing import Dict, Any, Optional, Callable
from datetime import datetime
from enum import Enum
from sqlalchemy.orm import Session

from app.core.logging_config import get_logger
from app.db.session import SessionLocal

logger = get_logger(__name__)


class ImportStage(str, Enum):
    """导入阶段"""
    UPLOADING = "uploading"      # 上传中
    UPLOADED = "uploaded"        # 上传完成
    PARSING = "parsing"          # 解析中
    PARSED = "parsed"            # 解析完成
    IMPORTING = "importing"      # 入库中
    COMPLETED = "completed"      # 完成
    FAILED = "failed"            # 失败


class ImportTask:
    """导入任务"""
    
    def __init__(self, task_id: str, user_id: int, filename: str):
        self.task_id = task_id
        self.user_id = user_id
        self.filename = filename
        self.stage = ImportStage.UPLOADING
        self.progress = 0  # 0-100
        self.message = ""
        self.error: Optional[str] = None
        
        # 文件信息
        self.file_path: Optional[str] = None
        self.file_size: int = 0
        
        # 解析结果
        self.parsed_data: Optional[Dict[str, Any]] = None
        
        # 导入结果
        self.work_id: Optional[int] = None
        
        # 时间戳
        self.created_at = datetime.utcnow()
        self.uploaded_at: Optional[datetime] = None
        self.parsed_at: Optional[datetime] = None
        self.completed_at: Optional[datetime] = None
        
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "task_id": self.task_id,
            "user_id": self.user_id,
            "filename": self.filename,
            "stage": self.stage,
            "progress": self.progress,
            "message": self.message,
            "error": self.error,
            "work_id": self.work_id,
            "created_at": self.created_at.isoformat(),
            "uploaded_at": self.uploaded_at.isoformat() if self.uploaded_at else None,
            "parsed_at": self.parsed_at.isoformat() if self.parsed_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
        }


class ImportTaskManager:
    """导入任务管理器（单例）"""
    
    _instance = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        self._initialized = True
        self.tasks: Dict[str, ImportTask] = {}
        self._lock = asyncio.Lock()
        logger.info("📦 导入任务管理器初始化完成")
        
    async def create_upload_task(
        self,
        user_id: int,
        filename: str,
        file_content: bytes
    ) -> str:
        """
        阶段1: 创建上传任务并保存文件
        
        这个方法会立即返回，不阻塞API响应
        
        Returns:
            task_id: 任务ID
        """
        task_id = str(uuid.uuid4())
        task = ImportTask(task_id, user_id, filename)
        
        async with self._lock:
            self.tasks[task_id] = task
        
        # 保存文件到临时目录
        try:
            temp_dir = tempfile.mkdtemp(prefix=f"novel_import_{user_id}_")
            file_path = os.path.join(temp_dir, filename)
            
            with open(file_path, 'wb') as f:
                f.write(file_content)
            
            task.file_path = file_path
            task.file_size = len(file_content)
            task.stage = ImportStage.UPLOADED
            task.uploaded_at = datetime.utcnow()
            task.progress = 10
            task.message = "文件上传成功"
            
            logger.info(f"✅ 文件上传成功: {filename} ({len(file_content)} bytes) -> {file_path}")
            
        except Exception as e:
            task.stage = ImportStage.FAILED
            task.error = f"文件保存失败: {str(e)}"
            logger.error(f"❌ 文件保存失败: {str(e)}", exc_info=True)
        
        return task_id
    
    async def start_parsing(
        self,
        task_id: str,
        work_name: str,
        options: Dict[str, Any],
        parser_func: Callable
    ):
        """
        阶段2: 启动后台解析任务
        
        这个方法会在后台异步执行，不阻塞
        """
        task = self.tasks.get(task_id)
        if not task:
            logger.error(f"❌ 任务不存在: {task_id}")
            return
        
        if task.stage != ImportStage.UPLOADED:
            logger.warning(f"⚠️ 任务状态不正确: {task.stage}")
            return
        
        # 更新状态
        task.stage = ImportStage.PARSING
        task.progress = 20
        task.message = "开始解析章节..."
        
        try:
            # 读取文件内容
            with open(task.file_path, 'rb') as f:
                content = f.read()
            
            # 进度回调
            async def update_progress(progress: int, message: str):
                task.progress = 20 + int(progress * 0.5)  # 20-70%
                task.message = message
                logger.debug(f"📊 解析进度: {task.progress}% - {message}")
            
            # 调用解析函数
            parsed_data = await parser_func(
                content=content,
                work_name=work_name,
                options=options,
                update_progress=update_progress
            )
            
            # 保存解析结果
            task.parsed_data = parsed_data
            task.stage = ImportStage.PARSED
            task.parsed_at = datetime.utcnow()
            task.progress = 70
            task.message = f"章节解析完成，共 {parsed_data.get('total_chapters', 0)} 章"
            
            logger.info(f"✅ 解析完成: {task.filename} - {parsed_data.get('total_chapters', 0)} 章")
            
        except Exception as e:
            task.stage = ImportStage.FAILED
            task.error = f"解析失败: {str(e)}"
            task.message = f"解析失败: {str(e)}"
            logger.error(f"❌ 解析失败: {str(e)}", exc_info=True)
    
    async def start_importing(
        self,
        task_id: str,
        importer_func: Callable
    ):
        """
        阶段3: 启动数据入库任务
        
        这个方法会在后台异步执行，不阻塞
        """
        task = self.tasks.get(task_id)
        if not task:
            logger.error(f"❌ 任务不存在: {task_id}")
            return
        
        if task.stage != ImportStage.PARSED:
            logger.warning(f"⚠️ 任务状态不正确: {task.stage}")
            return
        
        # 更新状态
        task.stage = ImportStage.IMPORTING
        task.progress = 75
        task.message = "开始导入数据..."
        
        # 创建独立的数据库会话
        db = SessionLocal()
        
        try:
            # 进度回调
            async def update_progress(progress: int, message: str):
                task.progress = 75 + int(progress * 0.25)  # 75-100%
                task.message = message
                logger.debug(f"📊 导入进度: {task.progress}% - {message}")
            
            # 调用导入函数
            work_id = await importer_func(
                db=db,
                user_id=task.user_id,
                parsed_data=task.parsed_data,
                update_progress=update_progress
            )
            
            # 完成
            task.work_id = work_id
            task.stage = ImportStage.COMPLETED
            task.completed_at = datetime.utcnow()
            task.progress = 100
            task.message = "导入完成"
            
            logger.info(f"✅ 导入完成: work_id={work_id}")
            
            # 清理临时文件
            try:
                if task.file_path and os.path.exists(task.file_path):
                    temp_dir = os.path.dirname(task.file_path)
                    os.remove(task.file_path)
                    os.rmdir(temp_dir)
                    logger.info(f"🗑️ 清理临时文件: {task.file_path}")
            except Exception as e:
                logger.warning(f"⚠️ 清理临时文件失败: {str(e)}")
            
        except Exception as e:
            task.stage = ImportStage.FAILED
            task.error = f"导入失败: {str(e)}"
            task.message = f"导入失败: {str(e)}"
            logger.error(f"❌ 导入失败: {str(e)}", exc_info=True)
        
        finally:
            db.close()
    
    async def execute_full_pipeline(
        self,
        task_id: str,
        work_name: str,
        options: Dict[str, Any],
        parser_func: Callable,
        importer_func: Callable
    ):
        """
        执行完整的导入流程：解析 -> 入库
        
        这个方法会在后台异步执行
        """
        # 阶段2: 解析
        await self.start_parsing(task_id, work_name, options, parser_func)
        
        task = self.tasks.get(task_id)
        if not task or task.stage != ImportStage.PARSED:
            logger.error(f"❌ 解析失败，终止导入流程")
            return
        
        # 阶段3: 入库
        await self.start_importing(task_id, importer_func)
    
    def get_task(self, task_id: str) -> Optional[ImportTask]:
        """获取任务信息"""
        return self.tasks.get(task_id)
    
    def get_user_tasks(self, user_id: int) -> list[ImportTask]:
        """获取用户的所有任务"""
        return [task for task in self.tasks.values() if task.user_id == user_id]
    
    async def cancel_task(self, task_id: str):
        """取消任务"""
        task = self.tasks.get(task_id)
        if task and task.stage not in [ImportStage.COMPLETED, ImportStage.FAILED]:
            task.stage = ImportStage.FAILED
            task.error = "任务已取消"
            task.message = "任务已取消"
            logger.info(f"🚫 任务已取消: {task_id}")


# 全局单例
import_task_manager = ImportTaskManager()
