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
async def get_projects_root():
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
            logger.error(f"⚠️ 警告：项目打开成功但状态检查失败")
        else:
            logger.info(f"✅ 项目状态已确认：{config.get('work_name')}")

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
async def post_chapter_diff_vs_content(request: DiffVsContentRequest):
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


# ==================== 章节改动提案（审阅模式） ====================
##
## 提案是"尚未生效的改动"：AI 改已有章节时先落在这里，磁盘上的正文一个字没动。
## 因此这三个端点是整套审阅体验的收口 —— 采纳才写盘，拒绝只是删掉一条记录。


class ProposalApplyRequest(BaseModel):
    """采纳提案。hunk_indexes 省略 = 全部采纳；给了就只采纳列出的那几处。"""
    chapter_id: str
    proposal_id: str
    hunk_indexes: Optional[List[int]] = None


class ProposalRejectRequest(BaseModel):
    """拒绝提案：丢弃未生效的改动，章节保持原样。"""
    chapter_id: str
    proposal_id: str


def _chapter_body(project_path: Path, chapter_no: int) -> str:
    """读某一章当前在磁盘上的正文（不含 H1）。

    口径与 GET /chapter 完全一致：审阅面板比的是"编辑器里那份"，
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

    Args:
        chapter_id: 规范章节标识（chapter_00035）

    Returns:
        {"success","chapter_id","review_enabled","proposals":[{
            id, source_tool, created_at, conflict, hunks:[{index,kind,old,new,
            added,removed,anchor,locatable}]}]}
        conflict 非空表示该提案已与当前正文对不上，hunks 仅供辨认、不可采纳。
    """
    try:
        project_path = _require_project_path()
        chapter_no = _require_chapter_no(project_path, chapter_id)

        from app.services.chapter.chapter_proposal import (
            ChapterProposalStore,
            is_review_enabled,
            proposal_view,
        )

        current_body = _chapter_body(project_path, chapter_no)
        proposals = [
            {"id": p.id, "source_tool": p.source_tool, "created_at": p.created_at,
             **proposal_view(p, current_body)}
            for p in ChapterProposalStore(project_path).list_pending(chapter_no)
        ]
        return {
            "success": True,
            "chapter_id": chapter_id,
            "review_enabled": is_review_enabled(project_path),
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
        request: chapter_id / proposal_id / hunk_indexes（省略 = 全部）

    Returns:
        {"success","word_count","applied","remaining","message"}
        applied = 本次写入的处数；remaining = 该章**剩余待审提案份数**
        （部分采纳后这份提案仍在，所以它会大于 0）
        提案不存在 → 404；与当前正文冲突 → 409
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

        selected, applied_indexes = _selected_hunks(proposal, request.hunk_indexes)
        current_body = _chapter_body(project_path, chapter_no)

        try:
            new_body = apply_hunks(current_body, selected)
        except LocateError as e:
            # 409 而不是 500：这不是故障，是"基线已经变了，请重新审阅"这一种正常状态
            raise HTTPException(status_code=409, detail={
                "reason": "conflict",
                "index": e.index,
                "anchor": e.hunk.preview()["anchor"],
                "message": "章节正文自提案产生后已改动，这一处已无法定位。请重新审阅后再采纳。",
            })

        entry = _store(project_path).save_content(chapter_no, new_body, force_version=True)

        # 只采纳了一部分 → 剩下的继续挂在同一份提案上等用户，不能顺手作废。
        # 采纳全部（或省略 hunk_indexes）才是"这份提案处理完了"。
        applied = set(applied_indexes)
        rest = [h for i, h in enumerate(proposal.hunks) if i not in applied]
        if rest:
            store.replace_hunks(proposal, rest)
        else:
            store.delete(chapter_no, proposal.id)

        remaining = len(store.list_pending(chapter_no))
        try:
            from app.novel_services.data.story_state import schedule_auto_update

            schedule_auto_update(project_path, chapter_no, new_body)
        except Exception as e:  # 记账失败不能让采纳失败——改动已经写进正文了
            logger.warning(f"⚠️ 自动记账调度失败（不影响采纳）: {entry.chapter_id} ({e})")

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
    except Exception as e:
        logger.error(f"采纳提案失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


def _selected_hunks(proposal, indexes: Optional[List[int]]):
    """按用户勾选的序号取 hunks，保持文档顺序（顺序错乱会让锚点互相打架）。

    同时回传这些序号在原提案中的位置 —— 采纳完要把"没被采纳的那些"留回提案，
    靠的是原下标，不是内容（两处改动可能一模一样）。
    """
    if not indexes:
        return list(proposal.hunks), list(range(len(proposal.hunks)))
    known = set(range(len(proposal.hunks)))
    unknown = sorted(set(indexes) - known)
    if unknown:
        raise HTTPException(
            status_code=400,
            detail=f"hunk_indexes 越界: {unknown}（本提案共 {len(proposal.hunks)} 处改动）",
        )
    picked = sorted(set(indexes))
    return [proposal.hunks[i] for i in picked], picked


class ProposalDropHunkRequest(BaseModel):
    """放弃提案中的某一处改动（其余各处保持待审）。"""
    chapter_id: str
    proposal_id: str
    hunk_index: int


@router.post("/chapter/proposals/drop-hunk")
async def post_chapter_proposal_drop_hunk(request: ProposalDropHunkRequest):
    """
    拒绝提案里的**一处**改动 —— 内联审阅里每处改动自己的 ✕ 走这里。

    与"部分采纳"是两件事：采纳会把选中的写进正文，这里只把这一处从提案上摘掉，
    正文一个字都不动。所以它不需要走 ChapterStore，也就没有冲突可言。

    Returns:
        {"success","remaining"}；提案已因此清空时 remaining 反映章节剩余提案数。
        提案/序号不存在 → 404 / 400
    """
    try:
        project_path = _require_project_path()
        chapter_no = _require_chapter_no(project_path, request.chapter_id)

        from app.services.chapter.chapter_proposal import ChapterProposalStore

        store = ChapterProposalStore(project_path)
        proposal = store.get(chapter_no, request.proposal_id)
        if proposal is None:
            raise HTTPException(
                status_code=404,
                detail=f"提案不存在或已被处理: {request.proposal_id}",
            )
        if not (0 <= request.hunk_index < len(proposal.hunks)):
            raise HTTPException(
                status_code=400,
                detail=f"hunk_index 越界: {request.hunk_index}（本提案共 {len(proposal.hunks)} 处改动）",
            )

        rest = [h for i, h in enumerate(proposal.hunks) if i != request.hunk_index]
        store.replace_hunks(proposal, rest)

        remaining = len(store.list_pending(chapter_no))
        logger.info(
            f"🗑️ 已放弃一处改动: 第{chapter_no}章 {request.proposal_id}"
            f"[{request.hunk_index}]，剩余待审 {remaining}"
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
    拒绝提案 —— 删掉这条待审记录即可，章节从来没有任何时刻被改动过。

    这正是"推迟写入"换来的东西：回退不是一个反向操作，而是"那次操作根本没发生"。

    Returns:
        {"success","remaining"}；提案不存在 → 404
    """
    try:
        project_path = _require_project_path()
        chapter_no = _require_chapter_no(project_path, request.chapter_id)

        from app.services.chapter.chapter_proposal import ChapterProposalStore

        store = ChapterProposalStore(project_path)
        if not store.delete(chapter_no, request.proposal_id):
            raise HTTPException(
                status_code=404,
                detail=f"提案不存在或已被处理: {request.proposal_id}",
            )

        remaining = len(store.list_pending(chapter_no))
        logger.info(f"🗑️ 提案已拒绝: 第{chapter_no}章 {request.proposal_id}，剩余待审 {remaining}")
        return {"success": True, "remaining": remaining}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"拒绝提案失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


class ReviewModeRequest(BaseModel):
    """审阅模式开关。enabled=true 时 AI 改已有章节会先出提案，由作者逐处决定。"""
    enabled: bool


@router.get("/review-mode")
async def get_review_mode():
    """
    本书是否处于审阅模式。

    开关是**作者**的偏好，不是模型每次调用能传的参数：交给模型决定就等于
    它随时可能"忘了传"而绕过审阅 —— 那正是要防的静默失效。
    所以读的是项目配置，前端只在设置界面调它一次。
    """
    try:
        project_path = _require_project_path()

        from app.services.chapter.chapter_proposal import is_review_enabled

        return {"success": True, "enabled": is_review_enabled(project_path)}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"读取审阅模式失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/review-mode")
async def post_review_mode(request: ReviewModeRequest):
    """
    切换审阅模式。关闭不会清掉已有提案 —— 那等于偷偷丢掉作者还没看的东西。
    """
    try:
        project_path = _require_project_path()

        from app.services.chapter.chapter_proposal import set_review_enabled

        if not set_review_enabled(project_path, request.enabled):
            raise HTTPException(status_code=500, detail="审阅设置写入失败")

        logger.info(f"🔍 审阅模式已{'开启' if request.enabled else '关闭'}")
        return {"success": True, "enabled": request.enabled}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"切换审阅模式失败: {e}", exc_info=True)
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
            logger.warning(f"⚠️ 自动记账调度失败（不影响保存）: {entry.chapter_id} ({e})")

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
        _purge_chapter_derived(project_path, chapter_no)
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
