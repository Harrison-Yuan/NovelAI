"""
项目管理 API 端点
"""

from fastapi import APIRouter, HTTPException, File, UploadFile, Form, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from pathlib import Path
from typing import Optional, List
from sqlalchemy.orm import Session
from datetime import datetime

from app.services.project.project_manager import ProjectManager
from app.services.project.project_context import project_context
from app.core.logging_config import get_logger
from app.services.chapter.chapter_store import VersionBackupFailed
from app.services.summary.storage_config import StorageConfig
from app.api.deps import get_db, get_current_user, get_optional_current_user
from app.core.entitlements import require_feature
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
    """未打开项目一律 400。老写法把它包在 try 里再抛 500，前端 axios 拦截器那段
    "GET 撞 400 就自动重开再重试一次"的自愈逻辑靠的就是 400 这个信号。"""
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


def _backup_refusal_text(e: VersionBackupFailed) -> str:
    """被拒时给作者看的那句话——**两种被拒分开说，因为下一步动作不一样**。

    · 版本目录写不进（盘满、权限）：作者处理得了，照话做就能继续（腾出空间再存一次）；
    · 快照撞号：账本与盘对不上账，此时"再试一次"是**错的指引**（同一个号还会再撞），
      要紧的是先把已有历史整体备份一份，而不是反复按 ⌘S。
    ⇒ 共用一句就等于把作者支去做错的那件事（错误分档上本仓摔过同形的一次：文案让人换别名，
    而真问题是本机没存上 key）。这里按 `e.cause` 的类型分，不按字符串猜。
    """
    from app.novel_services.data.chapter_version_manager import VersionSnapshotCollision

    if isinstance(e.cause, VersionSnapshotCollision):
        return (
            "版本历史里已经有一版占着这个号，所以这次改动被拒绝了：磁盘上的正文一个字没动，"
            "你写的东西还在编辑器里。请先把整个作品文件夹拷一份（或用 Git 提交一次）保住现有历史，"
            "再来保存；如果反复被拒，请把手上这稿另存一份到别处——这一章的版本历史需要人工处理。"
        )
    return (
        "上一版没能存进版本历史，所以这次改动被拒绝了：磁盘上的正文一个字没动，"
        "你写的东西还在编辑器里。请先确认磁盘没有满、作品目录还能写入，再试一次。"
    )


def _backup_refusal(e: VersionBackupFailed) -> HTTPException:
    """版本库进不去 ⇒ 这次写入被当场拒绝。四个写盘端点共用这一句话，别各写一套。

    409 而不是 500：盘满 / 目录不能写是**作者自己处理得了**的外部状态，不是程序故障
    （与 pinned_limit 同一条理由：能照话做出下一步的动作，才谈得上"人话"）。
    措辞见 `_backup_refusal_text`——开头必须先讲"正文一个字没动"，
    作者在这一刻唯一关心的是手上这稿还在不在。
    """
    return HTTPException(status_code=409, detail={
        "reason": "version_backup_failed",
        "chapter_id": e.chapter_id,
        "message": _backup_refusal_text(e),
    })


class OpenProjectRequest(BaseModel):
    """打开项目请求"""
    project_path: str


def _projects_root() -> Path:
    """作品库唯一根目录。每次现取（不缓存字符串）：测试要能把它指到 tmp。"""
    from app.core.paths import PROJECTS_ROOT

    return Path(PROJECTS_ROOT)


def _work_name_of(path: Path) -> str:
    return ((ProjectManager.get_project_config(path) or {}).get("work_name") or "").strip()


def _under_projects_root(path: Path) -> bool:
    """作品是否住在唯一根之下（根目录自己不算一部作品）"""
    root = _projects_root().resolve()
    try:
        rel = path.resolve().relative_to(root)
    except ValueError:
        return False
    return rel != Path(".")


@router.get("/root")
async def get_projects_root(_: None = Depends(require_feature("本地作品存储"))):
    """作品库根目录。

    存在的意义只有一个：让"打开项目"的目录选择框开在它里面。
    选择框开在别处，用户看到的作品就和列表里的不是同一批（实测过：列表 3 部、框里 2 部）。
    """
    root = _projects_root()
    root.mkdir(parents=True, exist_ok=True)
    return {"success": True, "path": str(root)}


class IngestProjectRequest(BaseModel):
    """入库请求"""
    project_path: str


@router.post("/ingest")
async def ingest_project(
    request: IngestProjectRequest,
    db: Session = Depends(get_db),
    _: None = Depends(require_feature("本地作品存储")),
):
    """把一个外部作品目录收进唯一根，返回它的新路径。

    只做"校验 + 搬家 + 改掉门牌号"：不打开、不新建绑定 —— 打开与绑定还是 /open 的活，
    前端拿到新路径照常走 loadWorkByPath。一个端点一个职责，少一处"两处都能做、结果不一致"。

    目录名一律换成 work_id（与「新建」「导入」同一条规则）：目录名是身份不是标签，
    跟着作品名走的目录，改一次名就要搬一次家。

    已经在根里的原样返回（幂等）：调用方不必先判断"这个要不要入库"。
    """
    src = Path(request.project_path).expanduser()
    if not src.is_dir():
        raise HTTPException(status_code=400, detail=f"目录不存在: {request.project_path}")
    if not ProjectManager.is_novelai_project(src):
        raise HTTPException(
            status_code=400,
            detail=f"不是有效的 NovelAI 作品（缺少 .novelai/config/project.json）: {src}",
        )

    if _under_projects_root(src):
        return {"success": True, "path": str(src), "moved": False,
                "work_name": _work_name_of(src)}

    root = _projects_root()
    root.mkdir(parents=True, exist_ok=True)

    work_id = ((ProjectManager.get_project_config(src) or {}).get("work_id") or "").strip()
    if not work_id:
        raise HTTPException(
            status_code=400,
            detail=f"作品配置缺少 work_id，无法入库（目录: {src}）。请先修好 project.json 再入库",
        )

    target = root / work_id
    if target.exists():
        raise HTTPException(
            status_code=409,
            detail=f"作品库里已有同一 work_id 的目录，不敢猜哪份是真的：{target} 与 {src}",
        )

    import shutil

    try:
        shutil.move(str(src), str(target))
    except Exception as e:
        logger.error(f"❌ 作品入库失败: {src} -> {target}, {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"入库失败: {e}")

    retargeted = _relocate_bindings(db, str(src), str(target))
    work_name = _work_name_of(target)
    logger.info(
        f"📚 作品已入库: {src} → {target}（《{work_name}》，顺带改掉 {retargeted} 条账号绑定）"
    )
    return {"success": True, "path": str(target), "moved": True, "work_name": work_name}


def _relocate_bindings(db: Optional[Session], old: str, new: str) -> int:
    """搬家之后把绑定表里的门牌号改掉。

    绑定指向的是"那个目录"，不是那串字符；目录挪了就还指着老地方，于是
    `/list` 因为路径不存在而把它静默过滤掉 —— 作者看到的正是"作品凭空少了一部"。
    """
    if db is None:
        return 0
    # 同一路径可能有两种写法（用户传的与解析过的），一并改掉
    rows = db.query(UserLocalProject).filter(UserLocalProject.project_path.in_([old, new])).all()
    moved = 0
    for row in rows:
        if row.project_path != new:
            row.project_path = new
            moved += 1
    if moved:
        db.commit()
    return moved


@router.post("/open")
async def open_project(
    request: OpenProjectRequest,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
    _: None = Depends(require_feature("本地作品存储")),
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

        # 🔥 作品只有一个家：根目录之外的项目一律不就地打开，先走 /ingest 收进来。
        #    旧写法接受任意目录"就地注册"，于是作品实际住在两个地方 ——
        #    列表按绑定表给 3 部、目录框按位置只看得见 2 部，谁都没错，只是不同源。
        #    有效性检查排在前面：根本不是作品的目录继续报它原来那条"缺 project.json"，
        #    不让新规则抢走更基础的那个错误信息。
        picked = Path(request.project_path)
        if ProjectManager.is_novelai_project(picked) and not _under_projects_root(picked):
            raise HTTPException(
                status_code=400,
                detail=(
                    f"该作品不在作品库目录内，请先入库（/api/project/ingest），"
                    f"作品库: {_projects_root()}"
                ),
            )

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
                    detail=f"无效的NovelAI项目: 缺少 {config_path} 文件。请确保选择的是正确的项目目录。",
                )
            
            raise HTTPException(status_code=400, detail="无效的NovelAI项目")
        
        # 获取项目配置
        config = project_context.get_config()
        
        # 验证项目状态
        if not project_context.is_project_open():
            logger.error("⚠️ 警告：项目打开成功但状态检查失败")
        else:
            logger.info(f"✅ 项目状态已确认：{config.get('work_name')}")

        # 打开即对账一轮理解（§6.5 T3）。选"打开"作为总入口，是为了覆盖"书从别处来"
        # 的所有路子——入库、迁移、磁盘恢复——不逐一接它们：凡是用这本书，必先打开它。
        # 稳态的对账是纯读（指纹全符 ⇒ 零 LLM），缺的章才会被喂满；调度器自带单飞，
        # 重复打开不会叠任务。
        from app.services.summary import understanding

        understanding.ensure_understanding(request.project_path, reason="open", delay_s=0)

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
    _: None = Depends(require_feature("本地作品存储")),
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
    _: None = Depends(require_feature("本地作品存储")),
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

            # create=False：这里只是在"判断它是不是作品"，判定不该在用户的文件夹里建目录
            config_file = StorageConfig.get_project_config_path(project_path, create=False)
            if not config_file.exists():
                continue

            try:
                config = json.loads(config_file.read_text(encoding='utf-8'))
            except Exception:
                continue

            metadata = config.get('metadata', {})
            work_name = (config.get('work_name') or '').strip()
            if not work_name:
                # 不再拿目录名冒充作品名：目录名是 work_id，作者看了也不认识。
                # project.json 里没有 work_name 只可能是配置损坏，跳过并报出来。
                logger.warning(f"作品缺少 work_name，跳过列表: {project_path}")
                continue
            projects.append({
                "path": str(project_path),
                "title": work_name,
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
async def get_chapter_versions(
    chapter_id: str,
    _: None = Depends(require_feature("章节版本历史与回退")),
):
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
async def get_chapter_version_content(
    chapter_id: str,
    version: int,
    _: None = Depends(require_feature("章节版本历史与回退")),
):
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
async def get_chapter_version_diff(
    chapter_id: str,
    version: int,
    _: None = Depends(require_feature("章节版本历史与回退")),
):
    """
    章节某版本相对上一版本的差异（两版快照现算，不落盘）

    Args:
        chapter_id: 规范章节标识（chapter_00035）
        version: 版本号

    Returns:
        {"diff","version","from_version","reason","stats"}
        - diff 为 unified diff 文本；reason 为 None 时才有内容可看
        - reason: initial（第 1 版无上一版）| baseline_missing（基准版已被淘汰）
                  | unchanged（两版一字不差）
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


class DiffVsContentRequest(BaseModel):
    """某一版快照 vs 手上这份正文（编辑器里未成版的改动）。chapter_id 是规范章节标识。"""
    chapter_id: str
    version: int
    content: str


@router.post("/chapter/diff-vs-content")
async def post_chapter_diff_vs_content(
    request: DiffVsContentRequest,
    _: None = Depends(require_feature("章节版本历史与回退")),
):
    """
    指定版本与传入正文的差异 —— 算法只在后端一处，前端不再自己实现一遍 diff

    Args:
        request: chapter_id / version（作为基准的那一版）/ content（当前正文）

    Returns:
        与 /chapter/version-diff 同构，另带 against="content"；
        reason 多一种 same_as_version（正文与那一版一字不差）。版本不存在 → 404
    """
    try:
        project_path = _require_project_path()
        _chapter_no_or_400(request.chapter_id)

        from app.novel_services.data.chapter_version_manager import ChapterVersionManager
        version_mgr = ChapterVersionManager(project_path)

        result = version_mgr.diff_against(
            request.chapter_id, request.version, request.content
        )
        if result is None:
            raise HTTPException(status_code=404, detail=f"版本 v{request.version} 不存在")

        return {
            "success": True,
            "chapter_id": request.chapter_id,
            **result,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取正文与版本差异失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


# ==================== 回撤与版本标注 ====================
##
## 快照本来就有，缺的是把某一版写回正文的那根线（见 ChapterVersionManager.rollback
## 曾经全仓零调用方、而前端连"恢复"按钮都没有）。回撤对写小说比对写代码更重要：
## 代码有编译器和 git 兜底，稿子改坏了只有作者自己在三章之后才发现语气不对。


class ChapterRollbackRequest(BaseModel):
    """退回某一版。version 必填 —— 不做"默认退到上一版"那种猜测：两档保留曲线不同、
    又有时间衰减，列表里的"倒数第二条"可能是半年前 AI 改写前的备份，不是上一版。"""
    chapter_id: str
    version: int


@router.post("/chapter/rollback")
async def post_chapter_rollback(
    request: ChapterRollbackRequest,
    _: None = Depends(require_feature("章节版本历史与回退")),
):
    """把某一版的正文写回章节 —— 作者的回撤出口。

    顺序是这套设计的全部要点：

    1. **先把当前正文存一版**（source=pre_rollback），再写回目标版。反过来做的话，
       点错一次就把手上这稿永久丢了 —— 回撤本身绝不能是一个不可回撤的动作。
    2. 写回走 ChapterStore.save_content，不自己写文件：原子替换、标题保留、
       派生工件记账那一套规矩全在那一处（与采纳提案同一条理由）。
    3. 目标版**不删**：退回去之后它仍然是历史里的一版，还能继续往前后往后退。

    Args:
        request: chapter_id / version

    Returns:
        {"success","chapter_id","word_count","restored_version","saved_current_version"}
        saved_current_version 为 None 表示没有产生新的保护版（这一章原本没有正文）。
        版本不存在 → 404。
        退回前那一版没能存进版本库 → 409 reason=version_backup_failed（当前稿原样留着）。
    """
    try:
        project_path = _require_project_path()
        chapter_no = _require_chapter_no(project_path, request.chapter_id)

        from app.novel_services.data.chapter_version_manager import (
            SOURCE_PRE_ROLLBACK,
            ChapterVersionManager,
        )
        from app.services.chapter.chapter_text import body_of

        version_mgr = ChapterVersionManager(project_path)
        snapshot = version_mgr.get_version_content(request.chapter_id, request.version)
        if snapshot is None:
            raise HTTPException(
                status_code=404, detail=f"版本 v{request.version} 不存在或快照已丢失"
            )

        # 快照存的是整份文件（含 H1），save_content 收的是不含 H1 的正文
        before_latest = version_mgr.get_latest_version(request.chapter_id)
        entry = _store(project_path).save_content(
            chapter_no,
            body_of(snapshot),
            force_version=True,
            version_source=SOURCE_PRE_ROLLBACK,
        )
        after_latest = version_mgr.get_latest_version(request.chapter_id)
        saved_current = (
            after_latest
            if after_latest and (before_latest or 0) < after_latest
            else None
        )

        # 正文换了就要让 L1 跟上，与 POST /chapters/save 同一条链：少了这一步，
        # 退回来的稿子和索引/账本就对不上了。
        # ⚠️ 这里**不需要**、也没有"重算账本"这一步：账本是 L1 的投影（见
        # novel_services/data/story_state.py 文件头），L1 换掉了账本就是新的。
        # 以前这一步是"再调度一次就地合并"，于是被回退那一版记进去的事件永远留在账里。
        # fire-and-forget 保留（刷新失败不该让回撤失败），但**必须留下可见的痕迹**：
        # 缺了哪一章的索引，read_story_state 会用 computed_from_chapters 报出来。
        try:
            from app.novel_services.data.story_state import schedule_auto_update

            schedule_auto_update(project_path, chapter_no, body_of(snapshot))
        except Exception as e:  # 记账失败绝不能让回撤失败
            logger.warning(f"⚠️ 索引刷新调度失败（不影响回撤，但账本会缺这一章）: {entry.chapter_id} ({e})")

        logger.info(
            f"⏪ 已退回 {entry.chapter_id} 至 v{request.version}"
            f"（退回前的当前稿存为 v{saved_current}）"
        )
        return {
            "success": True,
            "chapter_id": entry.chapter_id,
            "word_count": entry.word_count,
            "restored_version": request.version,
            "saved_current_version": saved_current,
        }

    except HTTPException:
        raise
    except VersionBackupFailed as e:
        # 退回更要拦：这一步本来就是为了"保住手上这稿再去拿旧稿"，
        # 保不住还照样写，等于用回撤造一次新的丢失
        raise _backup_refusal(e)
    except Exception as e:
        logger.error(f"退回版本失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


class ChapterVersionAnnotateRequest(BaseModel):
    """给某一版写作者自己的标记与说明，或者钉住 / 解钉它。

    None = 这个字段不动，"" = 清空。pinned 没有"不动"以外的第三种：True 钉、False 解钉。
    """
    chapter_id: str
    version: int
    label: Optional[str] = None
    note: Optional[str] = None
    pinned: Optional[bool] = None


@router.put("/chapter/version-annotate")
async def put_chapter_version_annotate(
    request: ChapterVersionAnnotateRequest,
    _: None = Depends(require_feature("章节版本历史与回退")),
):
    """标注一个版本 —— 补上 git 用 commit message 解决的那件事。

    一版只有"时间 + 来源 + 字数"，作者三天后回来面对二十行"自动保存 14:32 3,102 字"
    是挑不出"人物动机改对了的那版"的。label 走 tag 的路子（"定稿"/"投稿版"），
    note 记这一版改了什么。

    **只有作者能写这两个字段**，系统一律不代填 —— 来源标签已经说明这一版是谁产生的，
    再让机器编一句"改动说明"只会造出像是人写的假话。

    pinned 也走这里：钉住 = 把这一版交给"事后认领"（作者翻历史时才发现某版值得留），
    而**解钉只有这里能做** —— 定稿接口只管钉、不管解，取消定稿必须是一次明确的
    pinned=false，不能靠"把名字改了"顺手解除保护（见 annotate 的 docstring）。

    Returns:
        {"success","version","label","note"}；版本不存在 → 404；
        超长 / 什么都没给 → 400；钉住数已满 → 409 reason=pinned_limit。
        钉没钉上不必回给前端：定稿序号与名额要整表才算得准，前端本来就是重拉一次列表。
    """
    # 在 try 之前导入：except 子句里要用 PinnedLimitReached 这个名字，
    # 而 except 求值时函数内的局部名可能还没绑定（异常发生在 import 之前）→ UnboundLocalError
    from app.novel_services.data.chapter_version_manager import (
        ChapterVersionManager,
        PinnedLimitReached,
    )

    try:
        project_path = _require_project_path()
        _chapter_no_or_400(request.chapter_id)

        if request.label is None and request.note is None and request.pinned is None:
            raise HTTPException(
                status_code=400,
                detail="label / note / pinned 至少要给一个（都不给就是没有要改的东西）",
            )

        meta = ChapterVersionManager(project_path).annotate(
            request.chapter_id, request.version, request.label, request.note,
            request.pinned,
        )
        if meta is None:
            raise HTTPException(status_code=404, detail=f"版本 v{request.version} 不存在")

        return {
            "success": True,
            "version": request.version,
            "label": meta.get("label", ""),
            "note": meta.get("note", ""),
        }

    except HTTPException:
        raise
    except PinnedLimitReached as e:
        raise HTTPException(status_code=409, detail={
            "reason": "pinned_limit",
            "limit": e.limit,
            "message": f"这一章已经定了 {e.limit} 稿，先到版本历史里取消一个再定",
        })
    except ValueError as e:
        # 长度不合法是调用方的错，原话回过去比默默截断有用
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"标注版本失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


class ChapterFinalizeRequest(BaseModel):
    """定稿：把现在这一版钉住。label 可空 —— 空着就叫"定稿 #N"，系统不代填。"""
    chapter_id: str
    label: Optional[str] = None


@router.post("/chapter/finalize")
async def post_chapter_finalize(
    request: ChapterFinalizeRequest,
    _: None = Depends(require_feature("章节版本历史与回退")),
):
    """作者点头："这一版我认了，别把它弄丢。"

    与"保存"的区别就是钉住与否：保存只是写盘，快照仍会随时间衰减、被后来的改动挤出
    名额；定稿把这一版从两条淘汰曲线里整个摘出来（见 _evict）。没有这一步，
    "上个月那版才是对的"迟早会退无可退 —— 手动保存那一档只留最近 80 版、旧的按周收敛。

    **钉的是磁盘上现在这一份**，不是编辑器里那份：前端调这个接口之前必须先保存
    （和退回一样，脏稿不冲干净就不该定稿，否则定的是作者没看过的东西）。
    也不走 save_content —— 那条路存的是"被覆盖掉的上一稿"，定稿要保的是当前稿。

    Returns:
        {"success","version","reused","pinned_count"}
        reused=True 表示最新一版和当前正文一字不差，只把它钉上、没有新建快照。
        本章没有正文 → 400；钉住数已达上限 → 409 reason=pinned_limit；标记超长 → 400。
    """
    # 同 annotate：except 子句要读这个名字，必须在 try 之前完成导入
    from app.novel_services.data.chapter_version_manager import (
        ChapterVersionManager,
        PinnedLimitReached,
    )

    try:
        project_path = _require_project_path()
        chapter_no = _require_chapter_no(project_path, request.chapter_id)

        from app.novel_services import chapter_utils
        from app.services.chapter.chapter_text import body_of

        text = chapter_utils.read_chapter(project_path, chapter_no)
        if not text or not body_of(text).strip():
            raise HTTPException(status_code=400, detail="这一章还没有正文，没有可定稿的内容")

        result = ChapterVersionManager(project_path).finalize(
            request.chapter_id, text, (request.label or "").strip()
        )
        logger.info(
            f"📌 定稿 {request.chapter_id} -> v{result['version']}"
            f"（{'复用已有快照' if result['reused'] else '新建快照'}，"
            f"本章共 {result['pinned_count']} 个定稿）"
        )
        return {"success": True, **result}

    except HTTPException:
        raise
    except PinnedLimitReached as e:
        raise HTTPException(status_code=409, detail={
            "reason": "pinned_limit",
            "limit": e.limit,
            "message": f"这一章已经定了 {e.limit} 稿，先到版本历史里取消一个再定",
        })
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"定稿失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


# ==================== 全书改动总览 ====================
##
## 这本账系统一直在算，只是原先只喂给模型（unmerged_review_note 那句
## "N 章共 M 份待审提案尚未写入正文"）。作者自己没有地方看，只能一章一章撞见。


def _touched_after(updated_at: str, cutoff) -> bool:
    """章节文件的 mtime 是否晚于 cutoff。时间戳读不懂就当"没动过" —— 宁可不显示，
    也不要在总览里摆一章对不上号的记录。"""
    if not updated_at:
        return False
    from datetime import datetime

    try:
        stamp = datetime.fromisoformat(updated_at.replace("Z", "+00:00"))
    except ValueError:
        return False
    return stamp >= cutoff


@router.get("/chapters/changes")
async def get_chapter_changes():
    """全书视角：哪些章还压着未落地的 AI 改动、哪些章最近动过。

    只列出"还悬着"或"最近 7 天动过"的章：一本两百章的书全铺出来不叫总览。
    "最近动过"取的是章节文件的 mtime（正文最后一次变动的时刻），不是快照时间 ——
    快照存的是"那次写入**之前**的那一版"，永远慢一步，拿它当"上次改动"会少报。

    Returns:
        {"success","pending_hunks_total","recent_days","chapters":[
            {chapter_id, order, title, pending_proposals, pending_hunks, updated_at}]}
        pending_hunks / pending_proposals 只数**还能应用**的那些：作者已经改掉了那一处
        本身的（段落定位不上）既不算待审、也不显示 —— 它落地不了，摆给作者看只会多出
        一个他清理不了的概念。
        排序：悬着多的在前，同样多的按章序。
    """
    try:
        project_path = _require_project_path()

        from datetime import datetime, timedelta, timezone

        from app.novel_services import chapter_utils
        from app.services.chapter.chapter_proposal import (
            ChapterProposalStore,
            pending_review_summary,
        )

        recent_days = 7
        cutoff = datetime.now(timezone.utc) - timedelta(days=recent_days)
        counts = ChapterProposalStore(project_path).count_pending_by_chapter()

        chapters = []
        total = 0
        for ch in chapter_utils.public_list(project_path):
            proposals = hunks = 0
            if counts.get(ch["id"]):
                whole = chapter_utils.read_chapter(project_path, ch["chapter_no"]) or ""
                summary = pending_review_summary(project_path, ch["chapter_no"], whole)
                proposals = summary["proposals"]
                hunks = summary["hunks"]
            if not hunks and not _touched_after(ch.get("updated_at") or "", cutoff):
                continue
            chapters.append(
                {
                    "chapter_id": ch["id"],
                    "order": ch["order"],
                    "title": ch["title"],
                    "pending_proposals": proposals,
                    "pending_hunks": hunks,
                    "updated_at": ch.get("updated_at", ""),
                }
            )
            total += hunks

        chapters.sort(key=lambda c: (-c["pending_hunks"], c["order"]))
        return {
            "success": True,
            "pending_hunks_total": total,
            "recent_days": recent_days,
            "chapters": chapters,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取全书改动总览失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


# ==================== 章节改动提案（审阅模式） ====================
##
## 提案是"尚未生效的改动"：AI 改已有章节时先落在这里，磁盘上的正文一个字没动。
## 因此这三个端点是整套审阅体验的收口 —— 采纳才写盘，拒绝只是删掉一条记录。


class ProposalApplyRequest(BaseModel):
    """采纳提案。hunk_ids 省略 = 全部采纳；给了就只采纳列出的那几处。

    按改动 id 寻址，不按"第几处"：提案会被摘短（某处被作者改掉原话、或部分采纳后
    只剩几处），序号一前移，作者点的那块绿和系统取到的那一处就不是同一个东西了。
    """
    chapter_id: str
    proposal_id: str
    hunk_ids: Optional[List[str]] = None


class ProposalRejectRequest(BaseModel):
    """拒绝提案：丢弃未生效的改动，章节保持原样。"""
    chapter_id: str
    proposal_id: str


def _chapter_body(project_path: Path, chapter_no: int) -> str:
    """读某一章当前在磁盘上的正文（不含 H1）。

    口径与 GET /chapter 完全一致：审阅比的是"编辑器里那份"，
    提案采纳后写的也是那一份。中间只要有一次 H1 的加/剥不对称，
    就会出现"H1 被删了"这种根本不存在的差异（见 chapter_version_manager.diff_against）。
    """
    from app.novel_services import chapter_utils
    from app.services.chapter.chapter_text import body_of

    text = chapter_utils.read_chapter(project_path, chapter_no)
    if text is None:
        raise HTTPException(status_code=500, detail=f"章节正文不可读: {chapter_no}")
    return body_of(text)


@router.get("/chapter/proposals")
async def get_chapter_proposals(chapter_id: str):
    """
    某章当前有哪些待审改动，以及它们在**当前正文**上各自会长成什么样。

    每次读都对着磁盘现算：提案产生之后用户可能自己又改过（编辑器 3 秒防抖自动保存），
    缓存一份视图就会让人基于过期的差异点同意。

    这个端点同时是废改动的回收点：在**当前正文**上已经定位不上的那几处在这里被摘掉，
    不再返回（一处不剩的提案随之删除）。判据是 hunk_is_applicable，与 apply 用的是同一
    套段落定位 —— 被摘掉的那一处必然是 apply 也会 409 的那一处，不存在"还能用却被删了"。
    摘的是记录，作者手上的正文一个字不动。

    Args:
        chapter_id: 规范章节标识（chapter_00035）

    Returns:
        {"success","chapter_id","proposals":[{
            id, source_tool, created_at, hunks:[{index,kind,old,new,added,removed,anchor}]}]}
        返回里的每一处改动都是可以直接采纳的：落不了地的已经被摘走，所以这里没有
        conflict 这种"看得见点不动"的状态，前端也不必为它多画一条解释。
    """
    try:
        project_path = _require_project_path()
        chapter_no = _require_chapter_no(project_path, chapter_id)

        from app.services.chapter.chapter_proposal import (
            ChapterProposalStore,
            proposal_view,
        )

        current_body = _chapter_body(project_path, chapter_no)
        store = ChapterProposalStore(project_path)
        dropped, pruned = store.prune_unapplicable(chapter_no, current_body)
        if dropped or pruned:
            # 落不了地 = 作者已经改掉了那一处的原话 = apply 必然 409 = 他永远处理不掉它。
            # 留着还占 MAX_PENDING_PER_CHAPTER 的额度，攒够就把整章审阅顶死。
            # 回收是系统的活，不该做成按钮让作者去清理自己看不见的东西。
            logger.info(
                f"🧹 第{chapter_no}章回收 {pruned} 处已失效改动"
                f"（{dropped} 份提案随之清空）"
            )
        proposals = [
            {
                "id": p.id,
                "source_tool": p.source_tool,
                "created_at": p.created_at,
                "hunks": proposal_view(p),
            }
            for p in store.list_pending(chapter_no)
        ]
        return {
            "success": True,
            "chapter_id": chapter_id,
            "proposals": proposals,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取待审提案失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/chapter/proposals/apply")
async def post_chapter_proposal_apply(request: ProposalApplyRequest):
    """
    采纳提案中选定的改动 —— 这一刻才真正写盘。

    事务性：选中的任何一处定位不上就整体不写并回 409，绝不写半成品。
    这不是保守，是唯一的正确选择 —— 半份改动既不通顺，也没法靠再点一次撤销。

    只采纳了一部分时，**未被采纳的那些仍留在同一份提案上待审**：内联审阅里
    每处改动各有一对 ✓/✕，用户点了其中一处不该顺手作废其余几处。

    走 ChapterStore.save_content 而不是自己写文件：备份、原子替换、标题保留、
    派生工件记账这些规矩全在那一处，绕开它就会有一份第二套写盘路径。

    Args:
        request: chapter_id / proposal_id / hunk_ids（省略 = 全部）

    Returns:
        {"success","word_count","applied","remaining","message"}
        applied = 本次写入的处数；remaining = 该章**剩余待审提案份数**
        （部分采纳后这份提案仍在，所以它会大于 0）
        提案不存在 → 404；那一处的原话已被作者改掉 → 409 reason=conflict；
        请求里的 id 已不在提案上（被摘走或已采纳过）→ 409 reason=gone。
        两种 409 都一字未写，前端重拉一次列表即可。
        采纳前那一版没能存进版本库 → 409 reason=version_backup_failed：
        一字未写、**提案也没被消费**，作者腾出磁盘后可以原样再采纳一次。
    """
    try:
        project_path = _require_project_path()
        chapter_no = _require_chapter_no(project_path, request.chapter_id)

        from app.services.chapter.chapter_proposal import (
            ChapterProposalStore,
            LocateError,
            apply_hunks,
        )

        store = ChapterProposalStore(project_path)
        proposal = store.get(chapter_no, request.proposal_id)
        if proposal is None:
            raise HTTPException(
                status_code=404,
                detail=f"提案不存在或已被处理: {request.proposal_id}",
            )

        selected = _pick_hunks(proposal, request.hunk_ids)
        current_body = _chapter_body(project_path, chapter_no)

        try:
            new_body = apply_hunks(current_body, selected)
        except LocateError as e:
            # 409 而不是 500：这不是故障，是"这一处的原文已被作者改掉，请重新审阅"
            raise HTTPException(status_code=409, detail={
                "reason": "conflict",
                "hunk_id": e.hunk.id,
                "anchor": e.hunk.preview()["anchor"],
                "message": "这一处的原文已被改动，无法定位。请重新审阅后再采纳。",
            })

        # 标 pre_accept 而不是笼统的"手动保存"：这一版是"AI 要改掉之前的原稿"，
        # 它是唯一能撤销这次采纳的东西，必须留在里程碑档（不随时间衰减），
        # 也不能混在 ⌘S 那一堆里让作者翻历史时认不出来。
        #
        # 归属从**提案身上**取，不在这里现读当前轮次：采纳是作者的一次独立 HTTP
        # 请求，那一刻不在任何 Agent 轮次之内。现读要么拿到 (None, None)，
        # 要么更糟 —— 恰好有另一个会话在跑，就把作者的这次点击记到别人那轮头上。
        # 于是"整体撤回这轮任务"会退错版本，而界面看起来完全成功。
        entry = _store(project_path).save_content(
            chapter_no,
            new_body,
            force_version=True,
            version_source="pre_accept",
            version_attribution=(proposal.session_id, proposal.turn_seq),
        )

        # 只采纳了一部分 → 剩下的继续挂在同一份提案上等用户，不能顺手作废。
        # 采纳全部（或省略 hunk_ids）才是"这份提案处理完了"。
        # 认 id 不认位置：剩下的各处保持自己的身份，客户端那份列表不会错位。
        applied_ids = {h.id for h in selected}
        rest = [h for h in proposal.hunks if h.id not in applied_ids]
        if rest:
            store.replace_hunks(proposal, rest)
        else:
            store.delete(chapter_no, proposal.id)

        remaining = len(store.list_pending(chapter_no))
        try:
            from app.novel_services.data.story_state import schedule_auto_update

            schedule_auto_update(project_path, chapter_no, new_body)
        except Exception as e:  # 记账失败不能让采纳失败——改动已经写进正文了
            logger.warning(f"⚠️ 索引刷新调度失败（不影响采纳）: {entry.chapter_id} ({e})")

        logger.info(
            f"✅ 提案已采纳: {entry.chapter_id} {proposal.id}"
            f"（{len(selected)}/{len(proposal.hunks)} 处），剩余待审 {remaining}"
        )
        return {
            "success": True,
            "word_count": entry.word_count,
            "applied": len(selected),
            "remaining": remaining,
            "message": f"已采纳 {len(selected)} 处改动",
        }

    except HTTPException:
        raise
    except VersionBackupFailed as e:
        # 提案**不会被消费**：拒绝发生在 replace_hunks/delete 之前，作者修好磁盘再采纳
        raise _backup_refusal(e)
    except Exception as e:
        logger.error(f"采纳提案失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


def _pick_hunks(proposal, hunk_ids: Optional[List[str]]):
    """按 id 取要采纳的那些改动，保持文档顺序（顺序错乱会让锚点互相打架）。

    省略 = 全部。请求里出现提案上没有的 id 就整体作罢、回 409：那说明客户端拿着的
    是一份过期列表（这一处已被摘走或已采纳过），此时"把剩下的几处写进去"等于替作者
    猜他要干什么 —— 而采纳这个动作的后果是改写他的稿子。
    """
    if not hunk_ids:
        return list(proposal.hunks)
    have = {h.id for h in proposal.hunks}
    missing = [i for i in hunk_ids if i not in have]
    if missing:
        raise HTTPException(
            status_code=409,
            detail={
                "reason": "gone",
                "hunk_ids": missing,
                "message": "这几处改动已经不在这份提案里了（可能被作者改掉了原文，或已采纳过）。"
                           "请重新审阅。",
            },
        )
    wanted = set(hunk_ids)
    return [h for h in proposal.hunks if h.id in wanted]


class ProposalDropHunkRequest(BaseModel):
    """放弃提案中的某一处改动（其余各处保持待审）。按改动 id 寻址，理由同采纳。"""
    chapter_id: str
    proposal_id: str
    hunk_id: str


@router.post("/chapter/proposals/drop-hunk")
async def post_chapter_proposal_drop_hunk(request: ProposalDropHunkRequest):
    """
    拒绝提案里的**一处**改动 —— 内联审阅里每处改动自己的 ✕ 走这里。

    与"部分采纳"是两件事：采纳会把选中的写进正文，这里只把这一处从提案上摘掉，
    正文一个字都不动。所以它不需要走 ChapterStore，也就没有冲突可言。

    id 不在提案上 → 409（与采纳同一口径）：这一处本来就已经不在了，但客户端的界面
    还是旧的，让前端借这个码重拉一次，把那块绿字从作者眼前收掉。

    Returns:
        {"success","remaining"}；提案已因此清空时 remaining 反映章节剩余提案数。
    """
    try:
        project_path = _require_project_path()
        chapter_no = _require_chapter_no(project_path, request.chapter_id)

        from app.services.chapter.chapter_proposal import (
            ChapterProposalStore,
            note_rejection,
        )

        store = ChapterProposalStore(project_path)
        proposal = store.get(chapter_no, request.proposal_id)
        if proposal is None:
            raise HTTPException(
                status_code=404, detail=f"提案不存在或已被处理: {request.proposal_id}",
            )
        _pick_hunks(proposal, [request.hunk_id])  # 不在提案上 → 409 gone

        # 走 store.reject 而不是自己 replace_hunks：单处拒绝同样**必须留下被拒记录**，
        # 那是读侧注解唯一的依据。漏掉它，这一处就成了"没提过"，下一轮原样再来一遍。
        dropped, remaining = store.reject(chapter_no, request.proposal_id, [request.hunk_id])
        note_rejection(project_path, chapter_no, dropped)

        logger.info(
            f"🗑️ 已放弃一处改动: 第{chapter_no}章 {request.proposal_id}"
            f"[{request.hunk_id}]，剩余待审 {remaining}"
        )
        return {"success": True, "remaining": remaining}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"放弃单处改动失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/chapter/proposals/reject")
async def post_chapter_proposal_reject(request: ProposalRejectRequest):
    """
    拒绝提案 —— 摘掉这条待审记录，并**留下一次被拒的痕迹**。

    章节从来没有任何时刻被改动过，所以这里没有"恢复"要做什么：回退不是一个反向操作，
    而是"那次操作根本没发生"。但"没发生"不等于"没说过" —— 模型说过什么、作者怎么答的，
    必须留得下来，否则下一轮它重读这一章，看到的只是磁盘原文，与"我根本没提过"
    完全不可区分，于是原地重提（作者再拒一次）。这条链就是 R3。

    Returns:
        {"success","remaining","rejected"}；提案不存在 → 404。
        rejected = 这次记下几处被拒（与前端显示的处数同源，不另算一遍）。
    """
    try:
        project_path = _require_project_path()
        chapter_no = _require_chapter_no(project_path, request.chapter_id)

        from app.services.chapter.chapter_proposal import (
            ChapterProposalStore,
            note_rejection,
        )

        store = ChapterProposalStore(project_path)
        rejected, remaining = store.reject(chapter_no, request.proposal_id)
        if not rejected:
            raise HTTPException(
                status_code=404,
                detail=f"提案不存在或已被处理: {request.proposal_id}",
            )
        note_rejection(project_path, chapter_no, rejected)

        logger.info(
            f"🗑️ 提案已拒绝: 第{chapter_no}章 {request.proposal_id}"
            f"（{rejected} 处已记为被拒），剩余待审 {remaining}"
        )
        return {"success": True, "remaining": remaining, "rejected": rejected}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"拒绝提案失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


class ChapterScopeRequest(BaseModel):
    """只按章寻址的批量动作（目前没有别的字段）。"""
    chapter_id: str


@router.post("/chapter/proposals/reject-all")
async def post_chapter_proposals_reject_all(request: ChapterScopeRequest):
    """拒掉某一章**当前挂着的全部**待审提案（正文里那块「全撤回」按钮）。

    为什么不复用整份 reject 让前端循环：notice 是按章发的，前端逐份调就会把一句
    "这一章作者全不要了" 发成 N 条几乎一样的通知，正好灌满下一轮的注入额度。
    留痕、计数、回告三件事因此必须收在这一个入口里（一处 / 一份 / 一章三种射程
    共用同一段收尾，各写一遍迟早各说一套）。

    Returns:
        {"success","rejected","proposals"}；rejected = 记下几处，proposals = 清掉几份。
        一章本来没有待审项时两个数都是 0，这不是错误（按钮本来也不该在那时出现）。
    """
    try:
        project_path = _require_project_path()
        chapter_no = _require_chapter_no(project_path, request.chapter_id)

        from app.services.chapter.chapter_proposal import (
            ChapterProposalStore,
            note_rejection,
        )

        rejected, proposals = ChapterProposalStore(project_path).reject_all(chapter_no)
        note_rejection(project_path, chapter_no, rejected)

        logger.info(
            f"🗑️ 本章提案已全部拒绝: 第{chapter_no}章"
            f"（{proposals} 份 / {rejected} 处已记为被拒）"
        )
        return {"success": True, "rejected": rejected, "proposals": proposals}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"批量拒绝本章提案失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


# ==================== 改动任务（Change Task）====================
##
## 记账单位从这里开始变化：前面所有端点都以「章」为单位，而作者心里的单位是
## 「这次 AI 干的活」（"这三章路子不对，全不要了"）。这一节把那层坐标补上。
## 算法与它唯一的分支判据都在 `services/chapter/change_task.py`，这里只做参数与状态码。


class TaskScope(BaseModel):
    """一次任务的坐标：哪条会话的第几轮（可多轮一起退）。

    `session_id` 必填：轮号只在会话内有意义，跨会话同号是必然的（每条会话都有自己的第 3 轮）。
    少了它，"撤回第 3 轮"会连带命中别的会话的第 3 轮 —— 那是退别人的稿子。
    """
    session_id: str
    turns: List[int]

    @property
    def normalized(self) -> List[int]:
        """去重升序，并丢掉非正数（轮次从 1 开始，0 是"还没开轮"，没有可退的东西）"""
        return sorted({int(t) for t in self.turns if int(t) > 0})


class TaskRollbackRequest(TaskScope):
    """整体撤回一次任务。

    confirm_overlap=True 表示作者已经看过 diff、同意连带退掉期间那些无法归属的改动
    （多半是他自己的手改）。默认 False：那些章**一字不动**，只回在 unconfirmed 里。

    void_conversation 默认 True：随撤回一起把这几轮的对话从模型上下文里剔掉。
    之所以留一个开关而不是无条件做：三层里只有正文是"要退就得整章退"的，
    对话可以单独留 —— 作者有时候要的是"稿子退回去，但这段讨论我还要接着聊"。
    """
    confirm_overlap: bool = False
    void_conversation: bool = True


def _collect_turns(turn: Optional[int], turns: Optional[str], no_turn_reason: str) -> List[int]:
    """`?turn=3` / `?turns=3,5` 这一对参数的唯一解析处。

    为什么收成一处：这条边界要说的是"**没有轮次就没有落点**"——章侧按最早同标快照算落点，
    作者资产侧按本轮第一次写入的基线算改前那一版，两侧同一条前提。三个端点各写一遍
    拆分与校验，迟早有一处忘了拒绝空轮次，而那一处就会把**整条会话**的改动混成一张卡
    （那不是"少一个过滤"，那是答错问题）。
    """
    collected: List[int] = []
    if turn is not None:
        collected.append(turn)
    if turns:
        for piece in str(turns).split(","):
            piece = piece.strip()
            if piece:
                try:
                    collected.append(int(piece))
                except ValueError:
                    raise HTTPException(
                        status_code=400, detail=f"turns 必须是逗号分隔的整数: {turns!r}"
                    )
    if not [t for t in collected if isinstance(t, int) and t > 0]:
        raise HTTPException(status_code=400, detail=f"必须给 turn 或 turns：{no_turn_reason}")
    return collected


@router.get("/chapters/changes/by-task")
async def get_changes_by_task(session_id: str, turn: Optional[int] = None,
                              turns: Optional[str] = None):
    """这次任务触及了哪些章、每章压着几处待审、哪些已经落盘。

    纯读投影，不落任何新存储（`change_task` 文件头有理由）。给前端"任务改动卡"用：
    贴在 AI 每轮回答下方，列出会退掉哪几章、落点在第几版、期间有没有作者自己的手改。

    Args:
        session_id: 会话 id
        turn: 单轮快捷写法；turns 是逗号分隔的多轮（"3,5"）。两者可并存。

    Returns:
        TaskReport.to_dict()：{"session_id","turn_seqs","generated_at","summary","chapters"}
        没有有效轮次 → 400（没有轮次就没有落点，绝不能"那就全部退掉吧"）。
    """
    try:
        project_path = _require_project_path()
        collected = _collect_turns(turn, turns, "没有轮次就没有落点")

        from app.services.chapter.change_task import describe_task

        return {
            "success": True,
            **describe_task(project_path, session_id=session_id, turns=collected).to_dict(),
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"查询任务改动失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/chapters/changes/flow")
async def get_changes_flow(session_id: str, turn: Optional[int] = None,
                           turns: Optional[str] = None):
    """这次任务**改了什么**（逐章 diff）——§6.8 变更流视图的数据源。

    与 /changes/by-task 的分工是那一节的判据决定的：by-task 答"要退哪几版"（撤回计划），
    flow 答"改了些什么"（净改动内容）。两者共用同一个落点（最早同标快照）——
    作者看着 diff 决定要不要退，两边必须是同一份稿子的两种说法。

    纯读投影：diff 现算（两版快照都在盘上），不落任何补丁文件——
    与 `chapter_version_manager.read_diff` 退役 `.patch` 存盘是同一个理由。

    Returns:
        {"success", "chapters": [ChapterChange.to_dict()]}，只含触及章。
        没有有效轮次 → 400（没有轮次就没有落点，diff 无从谈起）。
    """
    try:
        project_path = _require_project_path()
        collected = _collect_turns(turn, turns, "没有轮次就没有落点")

        from app.services.chapter.change_task import task_change_detail

        chapters = task_change_detail(
            project_path, session_id=session_id, turns=collected
        )
        return {"success": True, "chapters": [c.to_dict() for c in chapters]}

    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"查询任务改动内容失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/world-bible/changes/by-task")
async def get_asset_changes_by_task(session_id: str, turn: Optional[int] = None,
                                    turns: Optional[str] = None):
    """这一轮 AI 改了哪几份**作者资产**（大纲/人物/矛盾/伏笔/设定）——L0-8 那一格的读数口。

    与章侧 `/chapters/changes/by-task` 的分工照同一族纪律：这里只答"动了哪几份、
    各自动了几次、净改动从哪一版起算"，**逐行差异不在这里算**（那是点开那一格时
    `/world-bible/changes/diff` 现算的事）。

    纯读投影：原料是 `nonchapter/write` 事件 + 盘上的基线，一张卡查完作品目录里
    必须一个字节都没多（有封条实扫盘面）。射程判据取自 `world_bible/assets.py`，
    与刀 1 的写侧防线、投影里那个 `counts.asset_writes` 是同一条 —— 不在这里拼第二遍。

    Returns:
        AssetChangeReport.to_dict()：{"session_id","turns","generated_at","changes"}
        没有有效轮次 → 400（没有轮次就没有"改前那一版"，绝不把整条会话混成一张卡）。
    """
    try:
        project_path = _require_project_path()
        collected = _collect_turns(turn, turns, "没有轮次就没有改前的那一版")

        from app.services.world_bible.changes import describe_asset_changes

        return {
            "success": True,
            **describe_asset_changes(
                project_path, session_id=session_id, turns=collected
            ).to_dict(),
        }

    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"查询作者资产改动失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/world-bible/changes/diff")
async def get_asset_change_diff(module: str, baseline: Optional[str] = None):
    """某一版基线与现在这份的逐行差异（现算，不落盘）。

    读者是改动卡上"看改了什么"那一次展开，以及模型侧的 `read_asset_version_diff`
    （同一个 `WorldBibleStorage.baseline_diff`，两个车道共用一个取数口）。

    `baseline` 省略 = 取**最近落下的那一份**：作者问"大纲被改成什么样了"的时候，
    模型手上只有那份文件、没有坐标，这一档让它不必猜。

    Returns:
        {"success", "module", "baseline"?, "diff"?, "stats"?, "reason"?}
        `reason` 各族（no_baselines / baseline_missing / current_missing / unchanged）
        说的是不同的事实，界面上必须各写各的一句话 —— 把"没有可比的那一版"说成
        "没有变化"，等于替 AI 向作者保证"这一版什么都没改"。
        **差异永不截断**：这里给的是答案本身，要控体积的是消费方（章侧同一条规矩）。
    """
    try:
        project_path = _require_project_path()
        from app.services.world_bible.assets import ASSET_MODULES
        from app.services.world_bible.storage import WorldBibleStorage

        if module not in ASSET_MODULES:
            # 入口就拒：这不是"那一版读不回来"，是这个名字根本不在射程里（判据产地 assets.py）。
            raise HTTPException(
                status_code=400,
                detail=f"module 必须是作者资产之一（{', '.join(ASSET_MODULES)}），收到: {module}",
            )
        result = WorldBibleStorage(project_path).baseline_diff(module, name=baseline)
        return {"success": True, **result}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"查询作者资产版本差异失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/chapters/proposals/discard-task")
async def post_discard_task_proposals(request: TaskScope):
    """一键丢弃这次任务的全部**待审**提案（跨章）。

    与单章 reject 是同一件事的批量形态，但**只按归属删**：属于别的轮次、别的会话、
    以及打标之前那些证不了归属的提案一律不动。把别人的待审项顺手清了，
    比不清更糟 —— 那些内容还没落盘，删了就再也回不来。

    Returns:
        {"success","dropped","kept"}；kept = 因不属于本次任务而保留的份数
    """
    try:
        project_path = _require_project_path()
        turns = request.normalized
        if not turns:
            raise HTTPException(status_code=400, detail="turns 不能为空")

        from app.services.chapter.change_task import discard_task_proposals

        result = discard_task_proposals(project_path, request.session_id, turns=turns)
        return {"success": True, **result}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"按任务丢弃提案失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/chapter/rollback-task")
async def post_rollback_task(request: TaskRollbackRequest):
    """把这次任务**已落盘**的改动退回任务开始前（跨章，一次点完）。

    四个动作在同一件事里，缺一个就是"点了但没退干净"：
    • 本任务新建的章 → 删除（编号不复用）
    • 本任务改掉的章 → 恢复"打了这个标的最早那版"（落点规则见 change_task 文件头）
    • 本任务的待审提案 → 拒掉并留痕（下一轮要回告给模型，见 R3）
    • 这几轮的对话 → 从**模型上下文**里作废（`void_conversation`，默认开）

    派生层（账本 / L1 / 图谱 / tracking）不需要额外动作：账本是 L1 的投影，
    正文退回即全部跟着对。

    ⚠️ "作废对话"不是"删除聊天记录"：事件流仍然 append-only，只多出一条 `turn/voided`；
    作者那一侧照旧看得见那一轮（画成已作废），模型那一侧忘掉内容但通过 notice 知道
    "这几轮被撤过"。要真的另开一条接着写，走既有的 `POST /sessions/{id}/fork`。

    Returns:
        {"success", ...RollbackResult.to_dict()}。`note` 非空就是"没退干净"的清单，
        前端必须显示，不许把 success 当成"全退了"。
        `voided_turns` / `later_turns` 是给界面的：前者是实际作废了哪几轮，
        后者是"建立在被退稿子之上的更晚轮次"——界面要拿它问一句"一并作废吗"，
        不替作者决定（与文件层的 `unconfirmed` 同一条纪律）。
        没有有效轮次 → 400。
    """
    try:
        project_path = _require_project_path()
        turns = request.normalized
        if not turns:
            raise HTTPException(status_code=400, detail="turns 不能为空")

        from app.services.chapter.change_task import rollback_task

        result = rollback_task(
            project_path,
            request.session_id,
            turns=turns,
            confirm_overlap=request.confirm_overlap,
            void_conversation=request.void_conversation,
        )
        payload = result.to_dict()
        logger.info(
            f"⏪ 任务撤回: {request.session_id} 轮次 {turns} → "
            f"删 {len(payload['deleted'])} 章、退 {len(payload['restored'])} 章、"
            f"待确认 {len(payload['unconfirmed'])} 章"
            + (f"；{payload['note']}" if payload["note"] else "")
        )
        return {"success": True, **payload}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"任务撤回失败: {e}", exc_info=True)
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

        # 正文一落盘就调度记账。记账链路会顺带保证 L1 索引存在且新鲜
        # （story_state._ensure_l1：text_hash 一致就复用，不一致才花一次 LLM 重提）。
        # 以前这条链只挂在 agent 的 write_file/edit_file 与 watcher 的 2 秒轮询上：
        # 用户自己在编辑器里 ⌘S 保存，账本/L1/圣经候选都不会更新，
        # "为什么角色没长出来"只能靠轮询运气。fire-and-forget，不阻塞保存。
        try:
            from app.novel_services.data.story_state import schedule_auto_update

            schedule_auto_update(project_path, chapter_no, request.content)
        except Exception as e:  # 记账失败绝不能让保存失败
            logger.warning(f"⚠️ 索引刷新调度失败（不影响保存）: {entry.chapter_id} ({e})")

        logger.info(f"✅ 章节已保存: {entry.chapter_id}, 字数: {entry.word_count}")
        return {
            "success": True,
            "word_count": entry.word_count,
            "message": "章节已保存"
        }

    except HTTPException:
        raise
    except VersionBackupFailed as e:
        # ⌘S 与防抖自动保存都落在这里：拒绝必须回一句人话，
        # 让作者知道"没存成"而不是"存好了但历史空了一格"
        raise _backup_refusal(e)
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
        _purge_chapter_derived(project_path, chapter_no)

        # 删章改变成员集合 → 排一轮树对账（去抖）：孤儿单元会被对账清掉，
        # 受影响的弧与上层链在下轮重建（§6.5 T2/T3）。
        from app.services.summary import understanding

        understanding.ensure_understanding(project_path, reason="chapter_delete")

        return {
            "success": True,
            "message": "章节已删除"
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除章节失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


def _purge_chapter_derived(project_path: Path, chapter_no: int) -> None:
    """删掉一章之后，清掉以这一章为键的派生工件

    只清可再生的东西（L1 索引）。不该清的留在原地：正文的历史版本是这一章最后
    已知内容的副本，用户反悔时唯一能捞回来的就是它。

    这里不需要"清图谱"这一步：图谱是 L1 的只读投影（app/services/graph/projection.py），
    每次请求现算，删了 L1 就等于删了图。以前这里还要去 Kuzu 里 DELETE 一遍，
    既可能失败留下孤儿节点，也不是图谱数据的真源。
    """
    from app.services.chapter.chapter_identity import format_id
    from app.services.summary.l1_index_store import L1IndexStore

    L1IndexStore(project_path).delete_l1(format_id(chapter_no))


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
    except VersionBackupFailed as e:
        raise _backup_refusal(e)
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
async def close_project(_: None = Depends(require_feature("本地作品存储"))):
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
    _: None = Depends(require_feature("本地作品存储")),
):
    """
    新建空白作品（标准目录树 + 一个空第一章，创建后直接打开）

    🔥 不强制登录：桌面端本地创建不依赖 token；已登录时自动绑定到账号。
    与「导入」的区别：这里只建空作品，不写任何正文；同名作品一律拒绝。

    目录名用 work_id 而不是作品名。旧写法把作品名当目录名，改名就等于搬目录，
    账号绑定里的 project_path、前端缓存的 lastOpenedProjectPath、派生索引分片
    会一起断掉——所以旧版压根不敢提供改名。身份与标签分开之后改名才成立。
    """
    from pathlib import Path
    from app.core.paths import PROJECTS_ROOT

    try:
        work_name = request.work_name.strip()
        if not work_name:
            raise HTTPException(status_code=400, detail="作品名称不能为空")

        projects_root = Path(PROJECTS_ROOT)
        projects_root.mkdir(parents=True, exist_ok=True)

        # 同名作品已存在 → 拒绝。判据是配置里的 work_name，不是目录名。
        if ProjectManager.find_work_by_name(projects_root, work_name):
            raise HTTPException(
                status_code=409,
                detail=f"作品《{work_name}》已存在，请更换名称",
            )

        work_id = ProjectManager.new_work_id()
        project_path = projects_root / work_id
        if not ProjectManager.create_project(str(project_path), work_id, work_name, ""):
            raise HTTPException(status_code=500, detail="作品创建失败")

        # 首章走 ChapterStore：直接写文件的旁路会在 chapters.json 里少一条登记，
        # 作品在清单对账（open_project）之前是"有一章但没有章"的状态。
        _store(project_path).create("第一章", "")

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


class RenameWorkRequest(BaseModel):
    """作品重命名请求。只改展示用的 work_name，目录与 work_id 都不动。"""
    work_name: str


@router.put("/work")
async def rename_work(
    request: RenameWorkRequest,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
    _: None = Depends(require_feature("本地作品存储")),
):
    """
    重命名当前作品：改 project.json 的 work_name，再把所有持有旧名的地方刷新一遍。

    作品名此前没有写接口——作者只能在文件系统里改目录名，而目录名正是身份，
    结果是后端继续按老路径找、派生索引按老路径分片，agent 检测不到变化。
    现在名字是纯标签：改它不碰目录，因此也就没有什么会断。

    Returns:
        project: {work_id, work_name, path}
    """
    try:
        project_path = _require_project_path()
        work_name = request.work_name.strip()
        if not work_name:
            raise HTTPException(status_code=400, detail="作品名称不能为空")

        work_id = ProjectManager.get_work_id(project_path)
        old_name = ProjectManager.get_work_name(project_path)

        if work_name != old_name:
            from app.core.paths import PROJECTS_ROOT

            conflict = ProjectManager.find_work_by_name(Path(PROJECTS_ROOT), work_name)
            if conflict and conflict.resolve() != project_path.resolve():
                raise HTTPException(status_code=409, detail=f"作品《{work_name}》已存在，请更换名称")

            ProjectManager.rename_work(project_path, work_name)

        # 内存缓存不失效的话，这次改名对 agent 与前端的 current 接口都不可见
        project_context.reload_config()

        # user_local_projects.work_name 是列表页的展示副本，同步；查询失败不影响改名
        if current_user:
            try:
                db.query(UserLocalProject).filter(
                    UserLocalProject.user_id == current_user.id,
                    UserLocalProject.project_path == str(project_path),
                ).update({"work_name": work_name}, synchronize_session=False)
                db.commit()
            except Exception as bind_err:
                logger.warning(f"同步作品名到账号绑定失败（不影响改名）: {bind_err}")

        logger.info(f"✅ 作品已重命名: 《{old_name}》-> 《{work_name}》（work_id={work_id} 不变）")
        return {
            "success": True,
            "project": {
                "work_id": work_id,
                "work_name": work_name,
                "path": str(project_path),
            },
            "message": "作品已重命名",
        }

    except HTTPException:
        raise
    except FileNotFoundError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"重命名作品失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/chat/sessions")
async def list_chat_sessions(
    parent: Optional[str] = None,
    include_children: bool = False,
):
    """
    列出会话

    Args:
        parent: 只返回这条会话派出的子运行（父侧那一格点开"派了哪几个子"时用它）
        include_children: 列表里连委派子运行一起返回

    默认返回的是**用户自己发起的**会话：委派出来的子运行属于父的某一次
    `spawn_subagent`，混进平级清单只会把列表灌水——它们在这里靠 `parent` 按需取。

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

        sessions = project_context.list_chat_sessions(
            include_delegated=include_children,
            parent_session=parent,
        )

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

from pathlib import Path
import json
import chardet


@router.post("/preview-txt")
async def preview_txt_file(
    file: UploadFile = File(...),
    _: None = Depends(require_feature("本地作品存储")),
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
    _: None = Depends(require_feature("本地作品存储")),
):
    """
    导入TXT文件并创建本地项目（SSE 流式响应，实时推送进度）

    🔥 不强制登录：桌面端本地导入不依赖 token；已登录时自动绑定到账号。
    """
    raw_data = await file.read()
    user_id = current_user.id if current_user else None
    # 作品名只进 project.json，不进目录名，因此不再需要文件系统清洗；strip 即可
    work_name_clean = (work_name or "").strip()
    if not work_name_clean:
        raise HTTPException(status_code=400, detail="作品名称不能为空")

    async def _sse_event(data: dict) -> str:
        """生成 SSE 事件文本"""
        return f"data: {json.dumps(data, ensure_ascii=False)}\n\n"

    async def import_generator():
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

            # 目录名用 work_id（只含十六进制字符）。旧写法直接把用户输入的作品名
            # 当目录名，既没有像 /create 那样过滤 `../`，也没清洗非法字符——
            # 一个带斜杠的作品名就能把内容写到 projects 根目录外面去。
            # 同名作品（重复导入同一部）→ 复用原目录与 work_id，保持身份一致。
            existing_path = ProjectManager.find_work_by_name(projects_root, work_name_clean)
            work_id = (
                ProjectManager.get_work_id(existing_path)
                if existing_path else ProjectManager.new_work_id()
            )
            if not work_id:
                work_id = ProjectManager.new_work_id()
            project_path = existing_path or projects_root / work_id
            if existing_path:
                logger.info(f"♻️ 同名作品已存在，复用 work_id: {work_id} ({work_name_clean})")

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

            # === 阶段 5.5: 导入即建理解（§6.5 T3，翻案 F1）===
            # 不阻塞导入返回：调度一轮后台对账（喂满 L1 → 对账 Ln 树），
            # 进度沿用侧栏"待索引 N"徽标与 /global-index/progress，中断可续——
            # L1 与树单元都是幂等对账，重启后从缺处继续。
            from app.services.summary import understanding

            understanding.ensure_understanding(project_path, reason="import", delay_s=0)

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
                "message": f"导入完成！共 {total_chapters} 章，{total_words} 字；正在后台建立理解（侧栏可看进度）"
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

    逐章走 ChapterStore.save_content：自己 glob + 手工切 H1 + 直接 open('w') 的写法
    绕过了版本备份，一次批量修复能把作者的撤销余地整个抹掉；标题切分规则也与
    chapter_text.body_of 各写一份，迟早对不上。
    """
    try:
        project_path = _require_project_path()

        from app.novel_services import chapter_utils
        from app.services.chapter.chapter_text import body_of
        from app.services.project.novel_splitter import normalize_txt_paragraphs

        store = _store(project_path)
        chapters = chapter_utils.list_chapters(project_path)

        fixed = 0
        skipped = 0
        errors = 0

        for chapter in chapters:
            try:
                text = chapter_utils.read_chapter(project_path, chapter.chapter_no)
                if text is None:
                    skipped += 1
                    continue

                body = body_of(text)
                new_body = normalize_txt_paragraphs(body)
                if new_body == body:
                    skipped += 1
                    continue

                store.save_content(chapter.chapter_no, new_body)
                fixed += 1
                logger.info(f"  ✅ 已修复: {chapter.path.name}")

            except Exception as e:
                logger.warning(f"  ⚠️  修复失败: {chapter.chapter_id}: {e}")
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
