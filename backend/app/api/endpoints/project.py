"""
项目管理 API 端点
"""

from fastapi import APIRouter, HTTPException, File, UploadFile, Form, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from pathlib import Path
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


# ==================== 章节接口公共前置 ====================


def _require_project_path() -> Path:
    """未打开项目一律 400。老写法把它包在 try 里再抛 500，前端那段
    "读 lastOpenedProjectPath 自动重开再重试"的逻辑就永远等不到 400 信号。"""
    if not project_context.is_project_open():
        raise HTTPException(status_code=400, detail="未打开项目")
    project_path = project_context.get_project_path()
    if not project_path:
        raise HTTPException(status_code=400, detail="项目路径无效")
    return project_path


def _chapter_no_or_400(chapter_id: str) -> int:
    """请求里的 chapter_id 必须是规范章节标识，否则 400。

    这里刻意**不**从文件名反解：文件名带标题投影，允许它当入参就等于允许前端继续
    拿文件名当身份（改名即换身份，那正是本次改造要消灭的东西）。
    """
    from app.services.chapter.chapter_identity import parse_id

    chapter_no = parse_id(chapter_id)
    if chapter_no is None:
        raise HTTPException(
            status_code=400,
            detail=f"chapter_id 必须是规范章节标识（形如 chapter_00035），收到: {chapter_id}",
        )
    return chapter_no


def _require_chapter_no(project_path: Path, chapter_id: str) -> int:
    """校验标识且确认这一章真的存在。"""
    from app.novel_services import chapter_utils

    chapter_no = _chapter_no_or_400(chapter_id)
    if chapter_utils.get_chapter(project_path, chapter_no) is None:
        raise HTTPException(status_code=404, detail=f"章节不存在: {chapter_id}")
    return chapter_no


def _store(project_path: Path):
    from app.services.chapter.chapter_store import ChapterStore

    return ChapterStore(project_path)


class OpenProjectRequest(BaseModel):
    """打开项目请求"""
    project_path: str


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
    获取当前项目的章节列表

    顺序取 chapters.json、标题取各文件 H1、字数与时间现场派生 —— 一律走
    chapter_utils，不在这儿再解析一遍文件名。原先这段自己 glob + 从标题里抠序号 +
    重排 order 1..N，与工具链看到的顺序是两套，插过章或删过章就会对不上。

    Returns:
        章节列表：[{id, chapter_no, order, title, word_count, updated_at}]
        id 是规范章节标识（chapter_00035），前端只当不透明键用；
        展示一律用 order + title。绝对路径不外泄。
    """
    try:
        if not project_context.is_project_open():
            raise HTTPException(status_code=400, detail="未打开项目")

        project_path = project_context.get_project_path()
        if not project_path:
            raise HTTPException(status_code=400, detail="项目路径无效")

        from app.novel_services import chapter_utils

        chapters = chapter_utils.public_list(project_path)
        logger.info(f"章节总数: {len(chapters)}")

        return {
            "success": True,
            "chapters": chapters
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取章节列表失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/chapter")
async def get_chapter(chapter_id: str):
    """
    获取单个章节的完整内容

    Args:
        chapter_id: 规范章节标识（chapter_00035）。文件名不是标识。

    Returns:
        chapter: {id, title, content, word_count, order}
        content 是不含 H1 标题行的正文（与 /chapters/save 的写回格式互逆）
    """
    try:
        if not project_context.is_project_open():
            raise HTTPException(status_code=400, detail="未打开项目")
        
        project_path = project_context.get_project_path()
        if not project_path:
            raise HTTPException(status_code=400, detail="项目路径无效")
        
        from app.novel_services import chapter_utils
        from app.services.chapter.chapter_text import body_of, count_words

        chapter = chapter_utils.get_chapter_by_id(project_path, chapter_id)
        if chapter is None:
            raise HTTPException(status_code=404, detail=f"章节不存在: {chapter_id}")

        text = chapter_utils.read_chapter(project_path, chapter.chapter_no)
        if text is None:
            raise HTTPException(status_code=500, detail=f"章节正文不可读: {chapter.path.name}")
        
        # 索引状态不在此返回：作品级事实，唯一口径见 /api/global-index/coverage
        return {
            "success": True,
            "chapter": {
                "id": chapter.chapter_id,
                "order": chapter.order,
                "title": chapter.title,
                "content": body_of(text),
                "word_count": count_words(text),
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
        chapter_id: 规范章节标识（chapter_00035）——版本目录就按它命名，
                    所以改标题、挪顺序都不会让版本历史变成孤儿

    Returns:
        版本列表
    """
    try:
        project_path = _require_project_path()
        _chapter_no_or_400(chapter_id)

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
        chapter_id: 规范章节标识（chapter_00035）
        version: 版本号
        
    Returns:
        版本内容
    """
    try:
        project_path = _require_project_path()
        _chapter_no_or_400(chapter_id)

        from app.services.chapter.chapter_text import count_words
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
            "word_count": count_words(content),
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
        chapter_id: 规范章节标识（chapter_00035）
        version: 版本号

    Returns:
        diff 文本（unified diff 格式）
        - version=1 或无 patch → diff 为空串、present=False
        - 版本不存在 → 404
    """
    try:
        project_path = _require_project_path()
        _chapter_no_or_400(chapter_id)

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
    """保存章节请求。chapter_id 是规范章节标识（chapter_00035），不是文件名。"""
    chapter_id: str
    content: str
    force_version: bool = False  # 🔥 ⌘S 手动保存时强制创建版本


class RenameChapterRequest(BaseModel):
    """重命名章节请求。改名不换身份：响应里的 id 与请求里的 chapter_id 相同。"""
    chapter_id: str
    title: str


class MoveChapterRequest(BaseModel):
    """挪动章节显示位置请求。target_order 是 1-based 的目标位次。"""
    chapter_id: str
    target_order: int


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
        project_path = _require_project_path()

        chapter_no = _require_chapter_no(project_path, request.chapter_id)
        entry = _store(project_path).save_content(
            chapter_no, request.content, force_version=bool(request.force_version)
        )

        logger.info(f"✅ 章节已保存: {entry.chapter_id}, 字数: {entry.word_count}")
        return {
            "success": True,
            "word_count": entry.word_count,
            "message": "章节已保存"
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"保存章节失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/chapters/{chapter_id}")
async def delete_chapter(chapter_id: str):
    """
    删除章节

    删文件 + 把编号移出顺序表 + 清掉这一章的派生工件（L1 索引、图谱痕迹）。
    编号不回退、永不复用 —— 否则新章会冒名领到旧章的历史（那是最难查的一类串号）。
    版本历史**保留**：它是这一章最后已知内容的副本，用户反悔时是唯一能捞回来的东西。

    Args:
        chapter_id: 规范章节标识（chapter_00035）

    Returns:
        操作结果
    """
    try:
        project_path = _require_project_path()

        chapter_no = _require_chapter_no(project_path, chapter_id)
        _store(project_path).delete(chapter_no)
        await _purge_chapter_derived(project_path, chapter_no)
        return {
            "success": True,
            "message": "章节已删除"
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除章节失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


async def _purge_chapter_derived(project_path: Path, chapter_no: int) -> None:
    """删掉一章之后，清掉以这一章为键的派生工件

    只清可再生的东西（L1 索引、图谱里这一章的节点与边）。不该清的留在原地：
    正文的历史版本是这一章最后已知内容的副本，用户反悔时唯一能捞回来的就是它。

    图谱清理失败不改变删除结果：文件与顺序表已经删干净了，Kuzu 里残留的孤儿事件
    会在下次整库重建时消失，绝不该把用户已经点下去的删除回滚成失败。
    """
    from app.services.chapter.chapter_identity import format_id
    from app.services.summary.l1_index_store import L1IndexStore

    L1IndexStore(project_path).delete_l1(format_id(chapter_no))

    try:
        from app.services.knowledge_graph.kuzu_client import get_kuzu_client

        client = await get_kuzu_client()
        await client.clear_chapter_data(chapter_no)
    except Exception as e:
        logger.warning(f"章节 {chapter_no} 的图谱残留清理失败（不影响删除）: {e}")


class CreateChapterRequest(BaseModel):
    """创建章节请求"""
    title: str
    at_order: Optional[int] = None  # 插入到第几章（1-based）；不给就追加到末尾


@router.post("/chapters/create")
async def create_chapter(request: CreateChapterRequest):
    """
    创建新章节

    编号由 chapters.json 单调发放（永不复用），标题里的"第N章"不参与身份与排序 ——
    旧实现从标题文本里抠序号、还扫描全书取最大值，标题一写"第50章"就会凭空插出 49 个空洞。

    Args:
        request: 标题，以及可选的插入位置

    Returns:
        新章节信息（id 即规范章节标识，之后不会因改名/挪序而改变）
    """
    try:
        project_path = _require_project_path()

        entry = _store(project_path).create(request.title, "", at_order=request.at_order)

        logger.info(f"✅ 章节已创建: {entry.chapter_id}（第{entry.order}章「{entry.title}」）")
        return {
            "success": True,
            "chapter": {
                "id": entry.chapter_id,
                "title": entry.title,
                "content": "",
                "order": entry.order,
                "word_count": entry.word_count,
                "updated_at": entry.updated_at,
            },
            "message": "章节已创建"
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"创建章节失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/chapters/rename")
async def rename_chapter(request: RenameChapterRequest):
    """
    重命名章节：改 H1 标题 + 按新标题重命名投影文件，两个动作，到此为止。

    身份（chapter_no）不变，所以返回体里**没有** new_chapter_id：
    旧实现把标题编进文件名当身份，改名要前端换掉本地键、连带换 L1 文件名与版本目录名，
    实测一次改名就把已提取的摘要判成"从未提取"。现在这些都消失了。

    Args:
        request: 规范章节标识 + 新标题

    Returns:
        chapter: {id, title, order, updated_at}
    """
    try:
        project_path = _require_project_path()

        chapter_no = _require_chapter_no(project_path, request.chapter_id)
        title = (request.title or "").strip()
        if not title:
            raise HTTPException(status_code=400, detail="章节标题不能为空")

        entry = _store(project_path).rename(chapter_no, title)

        logger.info(f"✅ 章节已重命名: {entry.chapter_id} -> 「{entry.title}」（身份不变）")
        return {
            "success": True,
            "chapter": {
                "id": entry.chapter_id,
                "title": entry.title,
                "order": entry.order,
                "updated_at": entry.updated_at,
            },
            "message": "章节已重命名"
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"重命名章节失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/chapters/move")
async def move_chapter_order(request: MoveChapterRequest):
    """
    挪动章节的显示位置。只改 chapters.json 的数组位置：
    不碰文件、不碰编号，因此 L1 / 版本 / 图谱 / 向量零影响。

    Args:
        request: 规范章节标识 + 目标位置（1-based）

    Returns:
        挪动后的完整章节顺序（id 列表），前端可直接据此重排
    """
    try:
        project_path = _require_project_path()
        from app.novel_services import chapter_utils

        chapter_no = _require_chapter_no(project_path, request.chapter_id)
        if not isinstance(request.target_order, int) or request.target_order < 1:
            raise HTTPException(status_code=400, detail="target_order 必须是 >= 1 的整数")

        entry = _store(project_path).move(chapter_no, request.target_order)
        return {
            "success": True,
            "chapter": {"id": entry.chapter_id, "order": entry.order},
            "chapter_ids": [e.chapter_id for e in chapter_utils.list_chapters(project_path)],
            "message": "章节顺序已更新"
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"挪动章节失败: {e}", exc_info=True)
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


class CreateProjectRequest(BaseModel):
    """新建空白作品请求"""
    work_name: str


@router.post("/create")
async def create_empty_project(
    request: CreateProjectRequest,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    """
    新建空白作品（标准目录树 + 一个空第一章，创建后直接打开）

    🔥 不强制登录：桌面端本地创建不依赖 token；已登录时自动绑定到账号。
    与「导入」的区别：这里只建空作品，不写任何正文；覆盖同名作品属导入语义，此处一律拒绝。
    """
    import re
    import uuid
    from pathlib import Path
    from app.core.paths import PROJECTS_ROOT

    try:
        work_name = request.work_name.strip()
        if not work_name:
            raise HTTPException(status_code=400, detail="作品名称不能为空")

        # 目录名清洗：过滤文件系统非法字符与控制符，避免越出 projects 根目录
        safe_name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", work_name).strip(" .")
        if not safe_name:
            raise HTTPException(status_code=400, detail="作品名称不合法")

        projects_root = Path(PROJECTS_ROOT)
        projects_root.mkdir(parents=True, exist_ok=True)
        project_path = projects_root / safe_name

        # 同名作品已存在 → 拒绝，避免静默覆盖已有内容
        if ProjectManager.is_novelai_project(project_path):
            raise HTTPException(
                status_code=409,
                detail=f"作品《{safe_name}》已存在，请更换名称；如需覆盖请用「导入作品」",
            )

        work_id = str(uuid.uuid4())[:8]
        if not ProjectManager.create_project(str(project_path), work_id, work_name, ""):
            raise HTTPException(status_code=500, detail="作品创建失败")

        # 首章命名与导入保持一致（chapter_00001.md），保证章节列表排序规则统一
        chapters_dir = project_path / "chapters"
        chapters_dir.mkdir(parents=True, exist_ok=True)
        with open(chapters_dir / "chapter_00001.md", "w", encoding="utf-8") as f:
            f.write("# 第一章\n\n")

        ProjectManager._update_project_metadata(project_path, {"chapter_count": 1, "word_count": 0})

        if not project_context.open_project(str(project_path)):
            raise HTTPException(status_code=500, detail="作品已创建但打开失败，请从作品列表重新打开")

        # 绑定到当前账号（未登录跳过，不影响创建）
        if current_user:
            try:
                bind_local_project(
                    db,
                    current_user.id,
                    str(project_path),
                    work_id=work_id,
                    work_name=work_name,
                )
            except Exception as bind_err:
                logger.warning(f"绑定新建作品到账号失败（不影响创建）: {bind_err}")

        logger.info(f"✅ 新建空白作品: {work_name} ({project_path})")

        return {
            "success": True,
            "project": {
                "work_id": work_id,
                "work_name": work_name,
                "path": str(project_path),
            },
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"新建作品失败: {e}", exc_info=True)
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

            # === 阶段 3: 批量保存（一次领号、一次登记顺序表） ===
            # 不在这里逐章 open/写：那会绕过 ChapterStore，导入完的作品在
            # chapters.json 里一条都没有，只能等下次打开项目被 reconcile 补上。
            total_chapters = len(chapters_data)
            entries = _store(project_path).create_many(
                (ch["title"], ch["content"]) for ch in chapters_data
            )

            yield await _sse_event({
                "type": "progress",
                "phase": "saving_chapters",
                "progress": 85,
                "message": f"章节已保存 ({total_chapters}/{total_chapters})...",
                "total": total_chapters,
                "current": total_chapters
            })

            # === 阶段 4: 更新元数据 ===
            yield await _sse_event({
                "type": "progress",
                "phase": "finalizing",
                "progress": 90,
                "message": "正在更新项目配置..."
            })

            total_words = sum(e.word_count for e in entries)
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
