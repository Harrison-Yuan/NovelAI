"""
项目管理 API 端点
"""

from fastapi import APIRouter, HTTPException, File, UploadFile, Form, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from typing import Optional, List, Any
from sqlalchemy.orm import Session
from datetime import datetime

from app.services.project.project_manager import ProjectManager
from app.services.project.project_context import project_context
from app.core.logging_config import get_logger
from app.services.summary.storage_config import StorageConfig
from app.api.deps import get_db, get_current_user, get_optional_current_user
from app.models import User, UserLocalProject

logger = get_logger(__name__)

router = APIRouter()


def bind_local_project(db: Session, user_id: int, project_path: str, work_id: str = "", work_name: str = "") -> None:
    """绑定本地项目到账号（幂等：存在则更新打开时间与元数据）"""
    binding = db.query(UserLocalProject).filter(
        UserLocalProject.user_id == user_id,
        UserLocalProject.project_path == project_path,
    ).first()
    if binding:
        if work_id:
            binding.work_id = work_id
        if work_name:
            binding.work_name = work_name
        binding.last_opened_at = datetime.utcnow()
    else:
        binding = UserLocalProject(
            user_id=user_id,
            project_path=project_path,
            work_id=work_id,
            work_name=work_name,
        )
        db.add(binding)
    db.commit()


def extract_chapter_number(title: str) -> Optional[int]:
    """
    从章节标题提取序号
    
    支持格式：
    - 第X章
    - 第X话
    - Chapter X
    - X章
    - 序章、楔子等特殊章节返回 0
    """
    import re
    
    if not title:
        return None
    
    # 特殊章节（序章、楔子等）
    special_chapters = ['序章', '楔子', '引子', '序言', '前言', 'prologue']
    for special in special_chapters:
        if special in title.lower():
            return 0
    
    # 正则匹配章节序号
    patterns = [
        r'第(\d+)章',
        r'第(\d+)话',
        r'Chapter\s*(\d+)',
        r'chapter\s*(\d+)',
        r'(\d+)章',
    ]
    
    for pattern in patterns:
        match = re.search(pattern, title, re.IGNORECASE)
        if match:
            return int(match.group(1))
    
    return None


class OpenProjectRequest(BaseModel):
    """打开项目请求"""
    project_path: str


class ChatMessageRequest(BaseModel):
    """对话消息请求"""
    session_id: str
    role: str
    content: str


@router.post("/open")
async def open_project(
    request: OpenProjectRequest,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    """
    打开项目（本地优先：未登录也可打开；已登录时自动绑定到账号）
    
    Args:
        request: 包含项目路径
        
    Returns:
        项目配置信息
    """
    try:
        from pathlib import Path
        
        # 打开项目
        success = project_context.open_project(request.project_path)
        
        if not success:
            # 提供更详细的错误信息
            project_path = Path(request.project_path)
            
            if not project_path.exists():
                raise HTTPException(
                    status_code=400, 
                    detail=f"项目目录不存在: {request.project_path}"
                )
            
            if not project_path.is_dir():
                raise HTTPException(
                    status_code=400, 
                    detail=f"路径不是目录: {request.project_path}"
                )
            
            # 检查是否缺少 project.json
            config_path = StorageConfig.get_project_config_path(project_path)
            if not config_path.exists():
                raise HTTPException(
                    status_code=400, 
                    detail=f"无效的NovelAI项目: 缺少 .novelai/project.json 文件。请确保选择的是正确的项目目录。"
                )
            
            raise HTTPException(status_code=400, detail="无效的NovelAI项目")
        
        # 获取项目配置
        config = project_context.get_config()
        
        # 验证项目状态
        if not project_context.is_project_open():
            logger.error(f"⚠️ 警告：项目打开成功但状态检查失败")
        else:
            logger.info(f"✅ 项目状态已确认：{config['work_name']}")

        # 绑定本地项目到当前账号（幂等）——未登录跳过绑定，不影响打开
        if current_user:
            try:
                bind_local_project(
                    db,
                    current_user.id,
                    request.project_path,
                    work_id=config.get("work_id", ""),
                    work_name=config.get("work_name", ""),
                )
            except Exception as bind_err:
                logger.warning(f"绑定项目到账号失败（不影响打开）: {bind_err}")

        return {
            "success": True,
            "project": {
                "path": request.project_path,
                "work_id": config.get("work_id"),
                "work_name": config.get("work_name"),
                "author": config.get("author"),
                "metadata": config.get("metadata"),
                "volumes": config.get("volumes", [])  # 返回卷信息
            }
        }
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"打开项目失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))
@router.get("/current")
async def get_current_project(
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    """
    获取当前打开的项目（按账号校验：未登录或项目不属于该账号时返回 None）

    Returns:
        当前项目信息
    """
    try:
        if not project_context.is_project_open():
            return {
                "success": True,
                "project": None
            }

        project_path = str(project_context.get_project_path())

        # 账号隔离：只有绑定过该本地项目的账号才能恢复
        if current_user is None:
            return {"success": True, "project": None}
        binding = db.query(UserLocalProject).filter(
            UserLocalProject.user_id == current_user.id,
            UserLocalProject.project_path == project_path,
        ).first()
        if not binding:
            return {"success": True, "project": None}

        config = project_context.get_config()

        return {
            "success": True,
            "project": {
                "path": project_path,
                "work_id": config.get("work_id"),
                "work_name": config.get("work_name"),
                "author": config.get("author"),
                "metadata": config.get("metadata")
            }
        }
    
    except Exception as e:
        logger.error(f"获取当前项目失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/list")
def list_user_projects(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    获取当前账号绑定的本地项目列表

    作品只存本地文件系统，账号通过绑定关系确认"该账号可打开的本地作品"。
    返回项目实时元数据（读取本地 project.json），已删除的项目自动过滤。
    """
    try:
        import json
        from pathlib import Path

        bindings = db.query(UserLocalProject).filter(
            UserLocalProject.user_id == current_user.id
        ).order_by(UserLocalProject.last_opened_at.desc()).all()

        projects = []
        for binding in bindings:
            project_path = Path(binding.project_path)
            if not project_path.exists():
                continue

            config_file = StorageConfig.get_project_config_path(project_path)
            if not config_file.exists():
                continue

            try:
                config = json.loads(config_file.read_text(encoding='utf-8'))
            except Exception:
                continue

            # 兼容新旧两种配置格式
            # 新格式: work_name, work_id, created_at, updated_at
            # 旧格式: metadata.title, projectId, metadata.createdAt
            metadata = config.get('metadata', {})
            projects.append({
                "path": str(project_path),
                "title": (config.get('work_name')
                          or metadata.get('title')
                          or project_path.name),
                "projectId": (config.get('work_id')
                              or config.get('projectId', '')),
                "createdAt": (config.get('created_at')
                              or metadata.get('createdAt', '')),
                "updatedAt": (config.get('updated_at')
                              or metadata.get('updatedAt', '')),
                "statistics": metadata or config.get('statistics', {}),
            })

        return {
            "success": True,
            "data": projects
        }

    except Exception as e:
        logger.error(f"获取账号项目列表失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/chapters")
async def get_project_chapters():
    """
    获取当前项目的章节列表（从本地文件系统读取）
    
    Returns:
        章节列表
    """
    try:
        if not project_context.is_project_open():
            raise HTTPException(status_code=400, detail="未打开项目")
        
        project_path = project_context.get_project_path()
        if not project_path:
            raise HTTPException(status_code=400, detail="项目路径无效")
        
        chapters_dir = project_path / "chapters"
        if not chapters_dir.exists():
            return {
                "success": True,
                "chapters": []
            }
        
        # 读取所有章节文件
        chapters = []
        for chapter_file in chapters_dir.glob("chapter_*.md"):
            try:
                # 从文件名提取章节序号和标题
                filename = chapter_file.stem  # chapter_001 或 chapter_001_标题
                parts = filename.split("_", 2)  # 最多分割成3部分：['chapter', '001', '标题']
                
                if len(parts) < 2:
                    continue
                
                # 🔥 只读取第一行标题（性能优化）
                with open(chapter_file, 'r', encoding='utf-8') as f:
                    first_line = f.readline().strip()
                
                # 提取标题
                title = "未命名章节"
                if first_line.startswith('# '):
                    title = first_line[2:].strip()
                
                # 🔥 从标题提取章节序号
                ch_num = extract_chapter_number(title)
                
                # 🔥 如果标题没有序号，使用文件名中的序号
                if ch_num is None:
                    try:
                        file_num = int(parts[1])  # chapter_001 中的 001
                        ch_num = file_num
                    except (ValueError, IndexError):
                        ch_num = 999999  # 无法提取序号，放到最后
                        logger.warning(f"无法提取序号: {filename}")
                
                # 使用完整的文件名（不含扩展名）作为章节 ID
                chapter_id = filename
                
                # 🔥 计算准确字数（读取文件但不存储内容）
                with open(chapter_file, 'r', encoding='utf-8') as f:
                    full_content = f.read()
                
                # 提取实际内容（跳过标题和空行）
                lines = full_content.split('\n')
                if lines and lines[0].startswith('# '):
                    actual_content = '\n'.join(lines[2:]) if len(lines) > 2 else ''
                else:
                    actual_content = full_content
                
                word_count = len(actual_content.strip())
                
                # 🔥 检查 L1 索引状态
                index_status = "unknown"
                vector_status = "unknown"
                try:
                    from app.services.summary.storage_config import StorageConfig
                    l1_dir = StorageConfig.get_l1_index_dir(project_path)
                    l1_file = l1_dir / f"{chapter_id}.json"
                    
                    # 调试：输出路径信息
                    if len(chapters) <= 3:
                        logger.info(f"  检查章节 {chapter_id}:")
                        logger.info(f"    L1目录: {l1_dir}")
                        logger.info(f"    L1文件: {l1_file}")
                        logger.info(f"    文件存在: {l1_file.exists()}")
                    
                    if l1_file.exists():
                        index_status = "indexed"
                        
                        # 检查向量索引状态
                        try:
                            from app.services.search import get_vector_index
                            vector_index = await get_vector_index()
                            if vector_index:
                                # 检查向量是否存在
                                # TODO: 实现向量存在性检查
                                vector_status = "indexed"  # 暂时假设已索引
                            else:
                                vector_status = "not_indexed"
                        except Exception:
                            vector_status = "unknown"
                    else:
                        index_status = "not_indexed"
                        vector_status = "not_indexed"
                except Exception as e:
                    logger.warning(f"检查索引状态失败: {e}")
                    index_status = "unknown"
                    vector_status = "unknown"
                
                chapters.append({
                    "id": chapter_id,
                    "title": title,
                    "order": 0,  # 临时值，后面会重新分配
                    "chapter_number": ch_num,  # 用于排序
                    "word_count": word_count,
                    "content": "",  # 列表不返回内容
                    "created_at": None,
                    "updated_at": None,
                    "volume_id": None,
                    "index_status": index_status,  # L1 提取状态
                    "vector_status": vector_status  # 向量索引状态
                })
                
                # 调试：输出前3章的状态
                if len(chapters) <= 3:
                    logger.info(f"  章节 {chapter_id}: index={index_status}, vector={vector_status}")
            
            except Exception as e:
                logger.error(f"读取章节文件失败: {chapter_file}, {e}")
                continue
        
        # 🔥 按章节序号排序
        chapters.sort(key=lambda x: x["chapter_number"])
        
        # 🔥 调试：输出前10章的排序信息
        logger.info(f"章节总数: {len(chapters)}")
        for i, ch in enumerate(chapters[:10], 1):
            logger.info(f"  {i}. {ch['title']} (chapter_number={ch.get('chapter_number', 'N/A')})")
        
        # 重新分配 order
        for i, ch in enumerate(chapters, 1):
            ch["order"] = i
            # 删除临时的 chapter_number 字段
            del ch["chapter_number"]
        
        return {
            "success": True,
            "chapters": chapters
        }
    
    except Exception as e:
        logger.error(f"获取章节列表失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/chapter")
async def get_chapter(chapter_id: str):
    """
    获取单个章节的完整内容
    
    Args:
        chapter_id: 章节ID（文件名，不含扩展名）
        
    Returns:
        章节详细信息（包含完整内容）
    """
    try:
        if not project_context.is_project_open():
            raise HTTPException(status_code=400, detail="未打开项目")
        
        project_path = project_context.get_project_path()
        if not project_path:
            raise HTTPException(status_code=400, detail="项目路径无效")
        
        # 读取章节文件
        chapter_file = project_path / "chapters" / f"{chapter_id}.md"
        if not chapter_file.exists():
            raise HTTPException(status_code=404, detail=f"章节文件不存在: {chapter_id}")
        
        with open(chapter_file, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # 提取标题
        lines = content.split('\n')
        title = "未命名章节"
        actual_content = content
        
        if lines and lines[0].startswith('# '):
            title = lines[0][2:].strip()
            # 内容从第3行开始（跳过标题和空行）
            actual_content = '\n'.join(lines[2:]) if len(lines) > 2 else ''
        
        # 计算字数
        word_count = len(actual_content.strip())
        
        # 🔥 检查 L1 索引状态
        index_status = "unknown"  # unknown, indexed, not_indexed, failed
        vector_status = "unknown"
        try:
            from app.services.summary.storage_config import StorageConfig
            l1_dir = StorageConfig.get_l1_index_dir(project_path)
            l1_file = l1_dir / f"{chapter_id}.json"
            
            if l1_file.exists():
                index_status = "indexed"
                
                # 检查向量索引状态
                try:
                    from app.services.search import get_vector_index
                    vector_index = await get_vector_index()
                    if vector_index:
                        # TODO: 实现向量存在性检查
                        vector_status = "indexed"
                    else:
                        vector_status = "not_indexed"
                except Exception:
                    vector_status = "unknown"
            else:
                index_status = "not_indexed"
                vector_status = "not_indexed"
        except Exception as e:
            logger.warning(f"检查索引状态失败: {e}")
            index_status = "unknown"
            vector_status = "unknown"
        
        return {
            "success": True,
            "chapter": {
                "id": chapter_id,
                "title": title,
                "content": actual_content,
                "word_count": word_count,
                "index_status": index_status,  # 🔥 L1 提取状态
                "vector_status": vector_status  # 🔥 向量索引状态
            }
        }
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取章节失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))

# ==================== 章节版本历史 API ====================

@router.get("/chapter/versions")
async def get_chapter_versions(chapter_id: str):
    """
    获取章节的版本历史列表
    
    Args:
        chapter_id: 章节ID
        
    Returns:
        版本列表
    """
    try:
        if not project_context.is_project_open():
            raise HTTPException(status_code=400, detail="未打开项目")
        
        project_path = project_context.get_project_path()
        if not project_path:
            raise HTTPException(status_code=400, detail="项目路径无效")
        
        from app.novel_services.data.chapter_version_manager import ChapterVersionManager
        version_mgr = ChapterVersionManager(project_path)
        versions = version_mgr.list_versions(chapter_id)
        
        return {
            "success": True,
            "chapter_id": chapter_id,
            "versions": versions,
            "total": len(versions)
        }
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取版本历史失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/chapter/version-content")
async def get_chapter_version_content(chapter_id: str, version: int):
    """
    获取章节某个版本的完整内容
    
    Args:
        chapter_id: 章节ID
        version: 版本号
        
    Returns:
        版本内容
    """
    try:
        if not project_context.is_project_open():
            raise HTTPException(status_code=400, detail="未打开项目")
        
        project_path = project_context.get_project_path()
        if not project_path:
            raise HTTPException(status_code=400, detail="项目路径无效")
        
        from app.novel_services.data.chapter_version_manager import ChapterVersionManager
        version_mgr = ChapterVersionManager(project_path)
        
        content = version_mgr.get_version_content(chapter_id, version)
        if content is None:
            raise HTTPException(status_code=404, detail=f"版本 v{version} 不存在")
        
        # 从版本列表中获取该版本的元数据
        versions = version_mgr.list_versions(chapter_id)
        version_meta = next((v for v in versions if v["version"] == version), {})
        
        return {
            "success": True,
            "chapter_id": chapter_id,
            "version": version,
            "content": content,
            "word_count": len(content.strip()),
            "timestamp": version_meta.get("timestamp"),
            "source": version_meta.get("source")
        }
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取版本内容失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/chapter/version-diff")
async def get_chapter_version_diff(chapter_id: str, version: int):
    """
    获取章节某版本相对上一版本的增量差异（R3 消费端：unified diff）

    Args:
        chapter_id: 章节ID
        version: 版本号

    Returns:
        diff 文本（unified diff 格式）
        - version=1 或无 patch → diff 为空串、present=False
        - 版本不存在 → 404
    """
    try:
        if not project_context.is_project_open():
            raise HTTPException(status_code=400, detail="未打开项目")

        project_path = project_context.get_project_path()
        if not project_path:
            raise HTTPException(status_code=400, detail="项目路径无效")

        from app.novel_services.data.chapter_version_manager import ChapterVersionManager
        version_mgr = ChapterVersionManager(project_path)

        result = version_mgr.read_diff(chapter_id, version)
        if result is None:
            raise HTTPException(status_code=404, detail=f"版本 v{version} 不存在")

        return {
            "success": True,
            "chapter_id": chapter_id,
            **result,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取版本差异失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


class SaveChapterRequest(BaseModel):
    """保存章节请求"""
    chapter_id: str
    content: str
    force_version: bool = False  # 🔥 ⌘S 手动保存时强制创建版本


class RenameChapterRequest(BaseModel):
    """重命名章节请求"""
    chapter_id: str
    title: str


@router.post("/chapters/save")
async def save_chapter_content(request: SaveChapterRequest):
    """
    保存章节内容到本地文件
    
    Args:
        request: 包含章节ID和内容
        
    Returns:
        操作结果
    """
    try:
        if not project_context.is_project_open():
            raise HTTPException(status_code=400, detail="未打开项目")
        
        project_path = project_context.get_project_path()
        if not project_path:
            raise HTTPException(status_code=400, detail="项目路径无效")
        
        chapters_dir = project_path / "chapters"
        chapters_dir.mkdir(parents=True, exist_ok=True)
        
        # 构造文件路径
        chapter_file = chapters_dir / f"{request.chapter_id}.md"
        
        # 读取现有文件以获取标题
        title = "未命名章节"
        old_content = ""
        if chapter_file.exists():
            with open(chapter_file, 'r', encoding='utf-8') as f:
                full_content = f.read()
                lines = full_content.split('\n')
                if lines and lines[0].startswith('# '):
                    title = lines[0][2:].strip()
                old_content = full_content
        
        # 🔥 用户编辑保存前，备份旧版本（带去重：1分钟内不重复备份）
        # force_version=True 时跳过去重（⌘S 手动保存）
        if old_content.strip():
            try:
                from app.novel_services.data.chapter_version_manager import ChapterVersionManager
                version_mgr = ChapterVersionManager(project_path)
                source = "manual_save" if request.force_version else "user_edit"
                if request.force_version or version_mgr.should_save_version(request.chapter_id, source):
                    version_mgr.save_version(
                        chapter_id=request.chapter_id,
                        content=old_content,
                        source="user_edit"
                    )
            except Exception as ve:
                logger.warning(f"⚠️ 版本备份失败（不影响保存）: {ve}")
        
        # 写入文件（保留标题）
        with open(chapter_file, 'w', encoding='utf-8') as f:
            f.write(f"# {title}\n\n")
            f.write(request.content)
        
        # 计算字数
        word_count = len(request.content.strip())
        
        logger.info(f"✅ 章节已保存: {request.chapter_id}, 字数: {word_count}")
        
        return {
            "success": True,
            "word_count": word_count,
            "message": "章节已保存"
        }
    
    except Exception as e:
        logger.error(f"保存章节失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/chapters/{chapter_id}")
async def delete_chapter(chapter_id: str):
    """
    删除章节文件
    
    Args:
        chapter_id: 章节ID
        
    Returns:
        操作结果
    """
    try:
        if not project_context.is_project_open():
            raise HTTPException(status_code=400, detail="未打开项目")
        
        project_path = project_context.get_project_path()
        if not project_path:
            raise HTTPException(status_code=400, detail="项目路径无效")
        
        chapter_file = project_path / "chapters" / f"{chapter_id}.md"
        
        if not chapter_file.exists():
            raise HTTPException(status_code=404, detail="章节文件不存在")
        
        # 删除文件
        chapter_file.unlink()
        
        logger.info(f"✅ 章节已删除: {chapter_id}")
        
        return {
            "success": True,
            "message": "章节已删除"
        }
    
    except Exception as e:
        logger.error(f"删除章节失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


class CreateChapterRequest(BaseModel):
    """创建章节请求"""
    title: str


@router.post("/chapters/create")
async def create_chapter(request: CreateChapterRequest):
    """
    创建新章节
    
    Args:
        request: 包含章节标题
        
    Returns:
        新创建的章节信息
    """
    try:
        if not project_context.is_project_open():
            raise HTTPException(status_code=400, detail="未打开项目")
        
        project_path = project_context.get_project_path()
        if not project_path:
            raise HTTPException(status_code=400, detail="项目路径无效")
        
        chapters_dir = project_path / "chapters"
        chapters_dir.mkdir(exist_ok=True)
        
        # 🔥 从标题提取章节序号
        ch_num = extract_chapter_number(request.title)
        
        if ch_num is not None:
            # 用户指定了章节序号（如"第50章"）
            next_order = ch_num
            logger.info(f"从标题提取到章节序号: {next_order}")
        else:
            # 用户没有指定序号（如"新章节"）
            # 扫描现有章节，找到最大序号 + 1
            existing_chapters = list(chapters_dir.glob("chapter_*.md"))
            max_order = 0
            
            for ch_file in existing_chapters:
                try:
                    with open(ch_file, 'r', encoding='utf-8') as f:
                        first_line = f.readline().strip()
                        ch_title = first_line[2:].strip() if first_line.startswith('# ') else ""
                    
                    num = extract_chapter_number(ch_title)
                    if num is not None and num > max_order:
                        max_order = num
                except Exception as e:
                    logger.warning(f"读取章节文件失败: {ch_file}, {e}")
                    continue
            
            next_order = max_order + 1
            logger.info(f"自动分配章节序号: {next_order} (最大序号: {max_order})")
        
        # 生成章节 ID（格式：chapter_序号_标题）
        import re
        # 清理标题中的非法字符
        safe_title = re.sub(r'[<>:"/\\|?*]', '_', request.title)
        chapter_id = f"chapter_{next_order:05d}_{safe_title}"
        
        # 创建章节文件
        chapter_file = chapters_dir / f"{chapter_id}.md"
        
        # 如果文件已存在，添加时间戳避免冲突
        if chapter_file.exists():
            import time
            timestamp = int(time.time())
            chapter_id = f"chapter_{next_order:05d}_{safe_title}_{timestamp}"
            chapter_file = chapters_dir / f"{chapter_id}.md"
        
        # 写入初始内容
        with open(chapter_file, 'w', encoding='utf-8') as f:
            f.write(f"# {request.title}\n\n")
        
        logger.info(f"✅ 章节已创建: {chapter_id}")
        
        return {
            "success": True,
            "chapter": {
                "id": chapter_id,
                "title": request.title,
                "content": "",
                "order": next_order,
                "word_count": 0,
                "created_at": None,  # 由前端设置
                "updated_at": None,  # 由前端设置
            },
            "message": "章节已创建"
        }
    
    except Exception as e:
        logger.error(f"创建章节失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/chapters/rename")
async def rename_chapter(request: RenameChapterRequest):
    """
    重命名章节
    
    Args:
        request: 包含章节ID和新标题
        
    Returns:
        操作结果
    """
    try:
        if not project_context.is_project_open():
            raise HTTPException(status_code=400, detail="未打开项目")
        
        project_path = project_context.get_project_path()
        if not project_path:
            raise HTTPException(status_code=400, detail="项目路径无效")
        
        chapters_dir = project_path / "chapters"
        old_file = chapters_dir / f"{request.chapter_id}.md"
        
        if not old_file.exists():
            raise HTTPException(status_code=404, detail="章节文件不存在")
        
        # 从章节ID提取序号（chapter_001 -> 001）
        parts = request.chapter_id.split("_")
        if len(parts) >= 2:
            order = parts[1]
        else:
            raise HTTPException(status_code=400, detail="无效的章节ID格式")
        
        # 清理标题，移除文件名中不允许的字符
        safe_title = request.title.replace("/", "_").replace("\\", "_").replace(":", "_").replace("*", "_").replace("?", "_").replace('"', "_").replace("<", "_").replace(">", "_").replace("|", "_")
        
        # 新文件名：chapter_序号_标题.md
        new_filename = f"chapter_{order}_{safe_title}.md"
        new_file = chapters_dir / new_filename
        
        # 读取现有内容
        with open(old_file, 'r', encoding='utf-8') as f:
            lines = f.read().split('\n')
        
        # 更新标题（第一行）
        if lines and lines[0].startswith('# '):
            lines[0] = f"# {request.title}"
        else:
            # 如果没有标题行，添加一个
            lines.insert(0, f"# {request.title}")
            lines.insert(1, "")
        
        # 写入新文件
        with open(new_file, 'w', encoding='utf-8') as f:
            f.write('\n'.join(lines))
        
        # 删除旧文件（如果文件名不同）
        if old_file != new_file:
            old_file.unlink()
        
        new_chapter_id = f"chapter_{order}_{safe_title}"
        
        logger.info(f"✅ 章节已重命名: {request.chapter_id} -> {new_chapter_id} ({request.title})")
        
        return {
            "success": True,
            "new_chapter_id": new_chapter_id,
            "message": "章节已重命名"
        }
    
    except Exception as e:
        logger.error(f"重命名章节失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/close")
async def close_project():
    """
    关闭当前项目
    
    Returns:
        操作结果
    """
    try:
        project_context.close_project()
        
        return {
            "success": True,
            "message": "项目已关闭"
        }
    
    except Exception as e:
        logger.error(f"关闭项目失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/chat/message")
async def save_chat_message(request: ChatMessageRequest):
    """
    保存对话消息
    
    Args:
        request: 对话消息
        
    Returns:
        操作结果
    """
    try:
        if not project_context.is_project_open():
            raise HTTPException(status_code=400, detail="未打开项目")
        
        project_context.save_chat_message(
            session_id=request.session_id,
            message={
                "role": request.role,
                "content": request.content
            }
        )
        
        return {
            "success": True,
            "message": "消息已保存"
        }
    
    except Exception as e:
        logger.error(f"保存消息失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/chat/sessions")
async def list_chat_sessions():
    """
    列出所有会话
    
    Returns:
        会话列表
    """
    try:
        if not project_context.is_project_open():
            # 如果没有打开项目，返回空列表而不是错误
            return {
                "success": True,
                "data": {
                    "sessions": [],
                    "total": 0
                }
            }
        
        sessions = project_context.list_chat_sessions()
        
        return {
            "success": True,
            "data": {
                "sessions": sessions,
                "total": len(sessions)
            }
        }
    
    except Exception as e:
        logger.error(f"列出会话失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))

from fastapi import UploadFile, File, Form
from pathlib import Path
import tempfile
import os
import json
import chardet


@router.post("/preview-txt")
async def preview_txt_file(
    file: UploadFile = File(...),
):
    """
    预览TXT文件章节结构（不导入）

    扫描文件内容，返回所有识别的章节候选列表，
    供用户在导入前确认/调整。
    """
    from app.services.project.novel_splitter import scan_chapter_candidates

    try:
        raw_data = await file.read()

        # 检测编码
        detected = chardet.detect(raw_data)
        enc = detected.get('encoding', 'utf-8') or 'utf-8'
        content = raw_data.decode(enc, errors='replace')

        # 全量扫描章节候选
        candidates = scan_chapter_candidates(content)

        return {
            "success": True,
            "data": {
                "total_chars": len(content),
                "detected_encoding": enc,
                "candidates": candidates,  # 全量返回，不限量
                "candidate_count": len(candidates),
            }
        }

    except Exception as e:
        logger.error(f"预览TXT失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/import-txt")
async def import_txt_file(
    file: UploadFile = File(...),
    work_name: str = Form(...),
    author: str = Form(default=""),
    chapters: str = Form(default=""),
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    """
    导入TXT文件并创建本地项目（SSE 流式响应，实时推送进度）

    🔥 不强制登录：桌面端本地导入不依赖 token；已登录时自动绑定到账号。
    """
    raw_data = await file.read()
    user_id = current_user.id if current_user else None
    work_name_clean = work_name

    async def _sse_event(data: dict) -> str:
        """生成 SSE 事件文本"""
        return f"data: {json.dumps(data, ensure_ascii=False)}\n\n"

    async def import_generator():
        import uuid
        import chardet
        from app.core.paths import PROJECTS_ROOT
        from app.services.project.novel_splitter import split_by_candidates

        try:
            # === 阶段 1: 创建项目目录 ===
            yield await _sse_event({
                "type": "progress",
                "phase": "creating_project",
                "progress": 0,
                "message": "正在创建项目目录..."
            })

            projects_root = Path(PROJECTS_ROOT)
            projects_root.mkdir(parents=True, exist_ok=True)

            work_id = str(uuid.uuid4())[:8]
            project_path = projects_root / work_name_clean

            # 🔥 同名项目已存在（重复导入同一部作品）→ 复用原 work_id，
            # 保持作品身份一致，避免新 id 造成缓存/绑定出现同一路径两条记录
            existing_config = project_path / ".novelai" / "project.json"
            if existing_config.exists():
                try:
                    existing = json.loads(existing_config.read_text(encoding="utf-8"))
                    if existing.get("work_id"):
                        work_id = existing["work_id"]
                        logger.info(
                            f"♻️ 同名作品已存在，复用 work_id: {work_id} ({work_name_clean})"
                        )
                except Exception:
                    pass

            # 创建项目结构
            if not ProjectManager.create_project(
                str(project_path), work_id, work_name_clean, author, force=True
            ):
                yield await _sse_event({
                    "type": "error",
                    "message": "项目创建失败",
                    "progress": 0
                })
                return

            yield await _sse_event({
                "type": "progress",
                "phase": "analyzing",
                "progress": 5,
                "message": "项目目录创建完成，正在分析章节..."
            })

            # === 阶段 2: 解析确认的章节候选 ===
            confirmed_chapters = None
            if chapters:
                try:
                    confirmed_chapters = json.loads(chapters)
                except json.JSONDecodeError:
                    pass

            if not confirmed_chapters:
                yield await _sse_event({
                    "type": "error",
                    "message": "未获取到章节列表",
                    "progress": 0
                })
                return

            # 检测编码并拆分章节
            detected = chardet.detect(raw_data)
            enc = detected.get('encoding', 'utf-8') or 'utf-8'
            content = raw_data.decode(enc, errors='replace')

            yield await _sse_event({
                "type": "progress",
                "phase": "splitting",
                "progress": 10,
                "message": f"正在按 {len(confirmed_chapters)} 个章节候选拆分内容..."
            })

            chapters_data = split_by_candidates(content, confirmed_chapters)

            yield await _sse_event({
                "type": "progress",
                "phase": "saving_chapters",
                "progress": 15,
                "message": f"章节拆分完成，共 {len(chapters_data)} 章，开始保存到磁盘...",
                "total": len(chapters_data),
                "current": 0
            })

            # === 阶段 3: 逐章保存（报告进度） ===
            total_chapters = len(chapters_data)
            for i, chapter in enumerate(chapters_data):
                chapter_file = project_path / "chapters" / f"chapter_{i+1:05d}.md"
                chapter_file.parent.mkdir(parents=True, exist_ok=True)
                with open(chapter_file, 'w', encoding='utf-8') as f:
                    f.write(f"# {chapter['title']}\n\n")
                    f.write(chapter['content'])

                # 每保存一章或每 5% 报告一次进度
                progress = 15 + int((i + 1) / total_chapters * 70)
                if (i + 1) % max(1, total_chapters // 20) == 0 or i + 1 == total_chapters:
                    yield await _sse_event({
                        "type": "progress",
                        "phase": "saving_chapters",
                        "progress": progress,
                        "message": f"正在保存章节 ({i+1}/{total_chapters})...",
                        "total": total_chapters,
                        "current": i + 1
                    })

            # === 阶段 4: 更新元数据 ===
            yield await _sse_event({
                "type": "progress",
                "phase": "finalizing",
                "progress": 90,
                "message": "正在更新项目配置..."
            })

            total_words = sum(ch.get("length", 0) for ch in chapters_data)
            ProjectManager._update_project_metadata(project_path, {
                "chapter_count": total_chapters,
                "word_count": total_words,
            })

            # === 阶段 5: 打开项目 ===
            yield await _sse_event({
                "type": "progress",
                "phase": "opening_project",
                "progress": 95,
                "message": "正在打开项目..."
            })

            project_context.open_project(str(project_path))
            config = project_context.get_config()

            # 已登录时绑定导入的项目到当前账号（未登录跳过，不影响导入）
            if user_id:
                try:
                    bind_local_project(
                        db,
                        user_id,
                        str(project_path),
                        work_id=config.get("work_id", ""),
                        work_name=config.get("work_name", ""),
                    )
                except Exception as bind_err:
                    logger.warning(f"绑定导入项目到账号失败（不影响导入）: {bind_err}")

            yield await _sse_event({
                "type": "progress",
                "phase": "complete",
                "progress": 100,
                "message": f"导入完成！共 {total_chapters} 章，{total_words} 字"
            })

            # 发送完成事件
            yield await _sse_event({
                "type": "complete",
                "success": True,
                "project_path": str(project_path),
                "work_id": config.get("work_id"),
                "work_name": config.get("work_name"),
                "chapter_count": total_chapters,
                "word_count": total_words,
            })

            logger.info(f"✅ TXT导入完成: {work_name_clean} ({total_chapters} 章, {total_words} 字)")

        except Exception as e:
            logger.error(f"❌ 导入TXT失败: {e}", exc_info=True)
            yield await _sse_event({
                "type": "error",
                "message": str(e),
                "progress": 0
            })

    return StreamingResponse(
        import_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"
        }
    )


# ==================== 卷管理 API ====================

class CreateVolumeRequest(BaseModel):
    """创建卷请求"""
    title: str


class RenameVolumeRequest(BaseModel):
    """重命名卷请求"""
    volume_id: str
    title: str


@router.post("/volumes/create")
async def create_volume(request: CreateVolumeRequest):
    """
    创建新卷
    
    Args:
        request: 包含卷标题
        
    Returns:
        新创建的卷信息
    """
    try:
        if not project_context.is_project_open():
            raise HTTPException(status_code=400, detail="未打开项目")
        
        project_path = project_context.get_project_path()
        if not project_path:
            raise HTTPException(status_code=400, detail="项目路径无效")
        
        config_file = StorageConfig.get_project_config_path(project_path)
        
        # 读取配置
        import json
        with open(config_file, 'r', encoding='utf-8') as f:
            config = json.load(f)
        
        # 获取现有卷列表
        volumes = config.get("volumes", [])
        
        # 生成卷 ID
        import uuid
        volume_id = str(uuid.uuid4())[:6]
        
        # 创建新卷
        new_volume = {
            "id": volume_id,
            "title": request.title,
            "order": len(volumes) + 1,
            "created_at": None,  # 由前端设置
            "updated_at": None,  # 由前端设置
        }
        
        # 添加到配置
        volumes.append(new_volume)
        config["volumes"] = volumes
        
        # 保存配置
        with open(config_file, 'w', encoding='utf-8') as f:
            json.dump(config, f, ensure_ascii=False, indent=4)
        
        logger.info(f"✅ 卷已创建: {volume_id} ({request.title})")
        
        return {
            "success": True,
            "volume": new_volume,
            "message": "卷已创建"
        }
    
    except Exception as e:
        logger.error(f"创建卷失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/volumes/{volume_id}")
async def delete_volume(volume_id: str):
    """
    删除卷
    
    Args:
        volume_id: 卷ID
        
    Returns:
        操作结果
    """
    try:
        if not project_context.is_project_open():
            raise HTTPException(status_code=400, detail="未打开项目")
        
        project_path = project_context.get_project_path()
        if not project_path:
            raise HTTPException(status_code=400, detail="项目路径无效")
        
        config_file = StorageConfig.get_project_config_path(project_path)
        
        # 读取配置
        import json
        with open(config_file, 'r', encoding='utf-8') as f:
            config = json.load(f)
        
        # 获取现有卷列表
        volumes = config.get("volumes", [])
        
        # 查找并删除卷
        original_count = len(volumes)
        volumes = [v for v in volumes if v["id"] != volume_id]
        
        if len(volumes) == original_count:
            raise HTTPException(status_code=404, detail="卷不存在")
        
        # 保存配置
        config["volumes"] = volumes
        with open(config_file, 'w', encoding='utf-8') as f:
            json.dump(config, f, ensure_ascii=False, indent=4)
        
        logger.info(f"✅ 卷已删除: {volume_id}")
        
        return {
            "success": True,
            "message": "卷已删除"
        }
    
    except Exception as e:
        logger.error(f"删除卷失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/volumes/rename")
async def rename_volume(request: RenameVolumeRequest):
    """
    重命名卷
    
    Args:
        request: 包含卷ID和新标题
        
    Returns:
        操作结果
    """
    try:
        if not project_context.is_project_open():
            raise HTTPException(status_code=400, detail="未打开项目")
        
        project_path = project_context.get_project_path()
        if not project_path:
            raise HTTPException(status_code=400, detail="项目路径无效")
        
        config_file = StorageConfig.get_project_config_path(project_path)
        
        # 读取配置
        import json
        with open(config_file, 'r', encoding='utf-8') as f:
            config = json.load(f)
        
        # 获取现有卷列表
        volumes = config.get("volumes", [])
        
        # 查找并更新卷
        found = False
        for volume in volumes:
            if volume["id"] == request.volume_id:
                volume["title"] = request.title
                found = True
                break
        
        if not found:
            raise HTTPException(status_code=404, detail="卷不存在")
        
        # 保存配置
        config["volumes"] = volumes
        with open(config_file, 'w', encoding='utf-8') as f:
            json.dump(config, f, ensure_ascii=False, indent=4)
        
        logger.info(f"✅ 卷已重命名: {request.volume_id} ({request.title})")
        
        return {
            "success": True,
            "message": "卷已重命名"
        }
    
    except Exception as e:
        logger.error(f"重命名卷失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/repair-paragraphs")
async def repair_paragraphs():
    """
    一键修复所有已有章节的段落格式

    将 TXT 导入遗留的单 \n 段落转换为 Markdown 兼容的双 \n\n 段落格式。
    不影响标题行，只处理正文内容。安全幂等。
    """
    try:
        if not project_context.is_project_open():
            raise HTTPException(status_code=400, detail="未打开项目")

        project_path = project_context.get_project_path()
        if not project_path:
            raise HTTPException(status_code=400, detail="项目路径无效")

        from app.services.project.novel_splitter import normalize_txt_paragraphs

        chapters_dir = project_path / "chapters"
        if not chapters_dir.exists():
            return {"success": True, "total": 0, "fixed": 0, "skipped": 0}

        fixed = 0
        skipped = 0
        errors = 0

        for f in sorted(chapters_dir.glob("chapter_*.md")):
            try:
                with open(f, 'r', encoding='utf-8') as fh:
                    content = fh.read()

                # 提取标题行和正文
                idx = content.find('\n')
                if idx == -1:
                    skipped += 1
                    continue

                title_line = content[:idx]
                if not title_line.startswith('# '):
                    skipped += 1
                    continue

                body = content[idx + 1:].lstrip('\n\r')

                # 对正文应用段落转换
                new_body = normalize_txt_paragraphs(body)

                if new_body == body:
                    skipped += 1
                    continue

                # 写回文件（标题和正文间保留一个空行）
                with open(f, 'w', encoding='utf-8') as fh:
                    fh.write(f"{title_line}\n\n{new_body}")

                fixed += 1
                logger.info(f"  ✅ 已修复: {f.name}")

            except Exception as e:
                logger.warning(f"  ⚠️  修复失败: {f.name}: {e}")
                errors += 1

        logger.info(f"✅ 段落修复完成: 总计{fixed+skipped+errors}章, "
                     f"修复{fixed}章, 跳过{skipped}章, 错误{errors}")

        return {
            "success": True,
            "total": fixed + skipped + errors,
            "fixed": fixed,
            "skipped": skipped,
            "errors": errors,
        }

    except Exception as e:
        logger.error(f"段落修复失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))
