"""
项目管理 API 端点
"""

from fastapi import APIRouter, HTTPException, File, UploadFile, Form, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from pathlib import Path
from typing import Optional, List
from sqlalchemy.orm import Session
from datetime import datetime, timedelta, timezone

from app.services.project.project_manager import ProjectManager
from app.services.project.project_context import project_context
from app.core.clock import is_at_or_after
from app.core.logging_config import get_logger
from app.services.chapter.chapter_identity import chapter_ref
from app.services.chapter.chapter_store import VersionBackupFailed
from app.services.summary.storage_config import StorageConfig
from app.api.deps import get_db, get_optional_current_user
from app.core.entitlements import require_feature
from app.core.settings import ENV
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


def _owner_or_local(db: Session, current_user: Optional[User]) -> Optional[User]:
    """作品归属：本地桌面形态未登录时也落到镜像用户。

    作品列表读的是 `user_local_projects` 绑定表，而桌面端的登录态活在前端
    （token/刷新令牌）；一旦它丢了（过期、浏览器存储被清、沙箱写不了 userData），
    `/list` 就会 401，前端只剩一份可能过期的本地缓存 —— 用户看到的是
    "新建的作品重启后不见了"。本地库本来就只有 `local@local.dev` 一个用户，
    没有"别人的作品"需要隔离，所以 development 形态直接落回镜像用户。

    服务器形态（ENV != development）保持原语义：未登录就是未登录。
    """
    if current_user is not None:
        return current_user
    if ENV != "development":
        return None
    from app.api.deps import ensure_local_user

    return ensure_local_user(db)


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


def _body_fingerprint(body: str) -> str:
    """一份正文的指纹 —— 保存时"我所依据的那一版"的判据。

    **只有这一处算**：`GET /chapter` 把它交给客户端、`POST /chapters/save` 拿它比对盘上
    那一份，两处各写一遍哈希口径（一个 sha256、一个 md5，或一个剥 H1 一个不剥），
    客户端带回来的基线就永远对不上 —— 那个错的表现形式是"每次保存都被拒"，
    而作者会觉得是自己在发疯。
    算的是**剥掉 H1 之后的正文**，与 `_chapter_body` / 审阅链路同一个口径。
    """
    import hashlib

    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def _stale_base_refusal(chapter_id: str) -> HTTPException:
    """作者手上的那份，已经不是磁盘上的那份 ⇒ 当场拒掉这次覆盖。

    409 与 `_backup_refusal` 同一族：这不是程序故障，是"照话做就能救回来"的外部状态。

    ⚠️ 这句话必须先回答"我写的字还在不在"，再回答该做什么。作者此刻按的是 ⌘S，
    他唯一关心的是手上这稿有没有丢 —— 而它**没丢**，它还在编辑器里，被拒的只是覆盖。
    真正丢不起的是另一头：这条拦截存在的唯一理由，是过去 AI 改了正文而屏幕不追平，
    作者一按保存就把 AI 那一整版从正文里换掉，全过程零提示（实测 108 秒内 12 次
    改写同一章，屏幕一直停在第 0 版）。少这一次拦截，就又是一次静默互相覆盖。
    """
    return HTTPException(status_code=409, detail={
        "reason": "external_modification",
        "chapter_id": chapter_id,
        "message": (
            "这一章在磁盘上已经被改过了（多半是 AI 刚写过它），而你编辑器里还是改前那一份 —— "
            "所以这次保存被拒绝：正文一个字没动，**你写的字还在编辑器里，没有丢**。"
            "别继续按保存：那等于拿一份旧稿盖掉新稿。"
            "请先在编辑器顶部那条提示里选一次——「看差异」看看 AI 改了什么，"
            "「用 AI 的版本」放弃你屏幕上这份未保存的改动，或「用我这份覆盖」"
            "（覆盖前 AI 那一版会先进版本历史，随时退得回来）。"
        ),
    })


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

        # 绑定本地项目到当前账号（幂等）——本地形态未登录也绑到镜像用户，不影响打开
        # ⚠️ 取 owner 也必须落在 try **里面**。`921a7144e` 把它写在 try 之前，于是
        # "这一次根本没有数据库会话"这种形状不再是一句 warning，而是 /open 直接 500，
        # 而它上面那行注释写的恰恰是"不影响打开"：绑定在这个端点里始终是尽力而为。
        try:
            owner = _owner_or_local(db, current_user)
            if owner:
                bind_local_project(
                    db,
                    owner.id,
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


def _discover_library_projects() -> List[dict]:
    """扫作品库（`PROJECTS_ROOT`）里真实存在的作品。

    作品的文件系统是唯一真相，`user_local_projects` 只是索引：索引少一行、
    或里面的绝对路径因为数据目录搬家而失效，都不该让作品从列表里消失。
    """
    import json
    from app.core import paths as core_paths

    root = Path(core_paths.PROJECTS_ROOT)
    if not root.is_dir():
        return []

    found = []
    for child in sorted(root.iterdir()):
        if not child.is_dir():
            continue
        # create=False：这里只是在"判断它是不是作品"，判定不该在用户的文件夹里建目录
        config_file = StorageConfig.get_project_config_path(child, create=False)
        if not config_file.exists():
            continue
        try:
            config = json.loads(config_file.read_text(encoding='utf-8'))
        except Exception:
            continue
        work_name = (config.get('work_name') or '').strip()
        if not work_name:
            continue
        found.append({
            'path': str(child),
            'work_id': config.get('work_id') or child.name,
            'work_name': work_name,
        })
    return found


def _sync_library_bindings(db: Session, owner: User) -> None:
    """把作品库里真实存在的作品补进绑定表，并修正失效的路径。

    两个真实事故都落在这条路上：
    · 数据目录 `%APPDATA%` → `%LOCALAPPDATA%` 迁移只 rename 目录，绑定表里的
      `project_path` 还是旧绝对路径 ⇒ `/list` 静默过滤，用户看到"作品没了"；
    · 旧版本在某些路径下没有写绑定（或 DB 被重建）⇒ 盘上有作品、列表里没有。
    ⇒ 每次列列表前按作品库对一次账：路径失效的按 `work_id` 找回并改门牌号，
      没绑定的补一行。索引损坏时最多慢一点，不会让作品消失。

    ⚠️ 只在本地桌面形态（ENV == development）跑：服务器形态下作品库可能属于多个账号，
    自动绑定等于把别人的作品塞给"第一个打开列表的人"。
    """
    if ENV != 'development':
        return

    found = _discover_library_projects()
    if not found:
        return

    bindings = db.query(UserLocalProject).filter(
        UserLocalProject.user_id == owner.id
    ).all()
    bound_paths = {b.project_path for b in bindings}
    by_id = {}
    by_dir_name = {}
    for item in found:
        by_id.setdefault(item['work_id'], item)
        by_dir_name.setdefault(Path(item['path']).name, item)

    changed = False
    for binding in bindings:
        if Path(binding.project_path).exists():
            continue
        target = by_id.get(binding.work_id) if binding.work_id else None
        # 老绑定行可能没有 work_id（那一列是后加的）：目录名就是 work_id，按它认
        if target is None:
            target = by_dir_name.get(Path(binding.project_path).name)
        # 目标路径已经被另一行绑着就不动：两行指向同一部作品会在列表里出现两次
        if target is None or target['path'] in bound_paths:
            continue
        logger.info(f"作品绑定路径已修正: {binding.project_path} -> {target['path']}")
        binding.project_path = target['path']
        bound_paths.add(target['path'])
        changed = True

    for item in found:
        if item['path'] in bound_paths:
            continue
        logger.info(f"作品库里发现未绑定的作品，已补进列表: {item['path']}")
        db.add(UserLocalProject(
            user_id=owner.id,
            project_path=item['path'],
            work_id=item['work_id'],
            work_name=item['work_name'],
        ))
        bound_paths.add(item['path'])
        changed = True

    if changed:
        db.commit()


@router.get("/list")
def list_user_projects(
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
    _: None = Depends(require_feature("本地作品存储")),
):
    """
    获取当前账号绑定的本地项目列表

    作品只存本地文件系统，账号通过绑定关系确认"该账号可打开的本地作品"。
    返回项目实时元数据（读取本地 project.json），已删除的项目自动过滤。

    本地形态未登录时落到镜像用户（见 `_owner_or_local`）：桌面端登录态一丢，
    作品列表不能跟着变成 401 —— 那在用户眼里就是"作品没了"。
    """
    owner = _owner_or_local(db, current_user)
    if owner is None:
        raise HTTPException(status_code=401, detail="未登录")

    # 绑定表只是索引：列列表之前先按作品库对一次账（补缺、修正搬家后的旧路径）。
    # 自愈失败不许把列表本身带崩——它只是让"找得回来"这件事暂时失效，作品仍在盘上。
    try:
        _sync_library_bindings(db, owner)
    except Exception as exc:
        db.rollback()
        logger.warning(f"作品库索引自愈失败（不影响本次列表）: {exc}")

    try:
        import json
        from pathlib import Path

        bindings = db.query(UserLocalProject).filter(
            UserLocalProject.user_id == owner.id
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
        body = body_of(text)
        return {
            "success": True,
            "chapter": {
                "id": chapter.chapter_id,
                "order": chapter.order,
                "title": chapter.title,
                "content": body,
                "word_count": count_words(text),
                # 编辑器把它存成"我所依据的那一版"，下次保存原样带回来（见
                # `SaveChapterRequest.base_hash`）。没有这一格，屏幕与磁盘之间
                # 就没有任何可比的东西，AI 改过的正文只能靠作者自己发现。
                "content_hash": _body_fingerprint(body),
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
## 这本账系统一直在算，只是原先只喂给模型（旧 `unmerged_review_note` 那句
## "N 章共 M 份待审提案尚未写入正文" —— 那句话随语义翻转一起删了）。
## 作者自己没有地方看，只能一章一章撞见。

#: 「最近」到底是多久 —— 这本账里**唯一的产地**。
#: 正文那一支（"最近动过哪几章"）与地基文件那一支（"最近 AI 动过哪几份资产"）说的是
#: 同一个"最近"。在两个函数里各写一遍 7，迟早有一处漂开，而漂开是看不出来的：
#: 作者只会看到两栏对"最近"给出不一样的答案（律一：一个口径一个家）。
RECENT_CHANGE_DAYS = 7


def _recent_change_cutoff() -> datetime:
    """窗口起点。整个「稿件改动」只在这一处算它，两支读法共用同一份 cutoff。"""
    return datetime.now(timezone.utc) - timedelta(days=RECENT_CHANGE_DAYS)


def _recent_asset_changes_column(project_path: Path, *, cutoff: datetime) -> list:
    """「最近动过的地基文件」那一栏的取数（失败只意味着这一栏空着）。

    单独收成一个小函数只为一件事：把"这一栏绝不拦住正文那本账"写在结构上而不是写在
    注释里。它读的是跨会话的事件流（比正文那本账多几次文件 IO），而正文那本账是权威、
    这一栏是提示 —— 提示读不出时该整块没有，不该把作者唯一那本能处置的账一起带崩。
    """
    from app.services.world_bible.changes import describe_recent_asset_changes

    try:
        return describe_recent_asset_changes(project_path, cutoff=cutoff)
    except Exception as e:      # 读不出 = 这一栏空着，正文那本账照常（见函数头那段）
        logger.warning(f"地基文件那一栏读不出（正文那本账照常返回）: {e}")
        return []


@router.get("/chapters/changes")
async def get_chapter_changes():
    """全书视角：哪些章还压着**未处置**的 AI 改动、哪些章最近动过、最近动过哪几份地基文件。

    这是左侧栏「稿件改动」面板的数据源。这些改动**已经写进正文**（AI 落盘那一刻就写了），
    这本账数的是"作者还没逐处收下或退回"，不是"还悬着等写入"。

    只列出"还有未处置改动"或"最近 `RECENT_CHANGE_DAYS` 天动过"的章：一本两百章的书
    全铺出来不叫总览。"最近动过"取的是章节文件的 mtime（正文最后一次变动的时刻），不是快照时间 ——
    快照存的是"那次写入**之前**的那一版"，永远慢一步，拿它当"上次改动"会少报。

    Returns:
        {"success","pending_hunks_total","recent_days","chapters":[
            {chapter_id, order, title, pending_proposals, pending_hunks, updated_at}],
         "assets":[{path, label, writes, last_at}]}
        ⚠️ `pending_*` 这一族键名是前端契约，本轮不改名；它们现在读作
        **未处置**：`pending_hunks` = 未处置处数，`pending_proposals` = 未处置份数，
        `pending_hunks_total` = **全书未处置处数**。
        三个数都只算**还退得回去**的那些（判据 `is_applicable`，读作"还能不能退回"）：
        作者已经把现文改掉原话的那些处既退不回去、也不显示 —— 它摆给作者看只会多出
        一个他清理不了的概念。
        排序：未处置多的在前，同样多的按章序。

        `assets` 是**只读的一栏**（最近 `recent_days` 天内 AI 动过的非正文物件，按文件聚合，
        最后一次改动时刻倒序）：它不进 `pending_hunks_total`，也没有任何可处置的动作 ——
        那一格现在的意思是"等你逐处收下或退回的处数"，把不需要处置的东西加进去，
        这个数字就变成谎话。`recent_days` 一支共用，没有第二个窗口。
        这一栏**读不到就是空**（不报错、不拦住正文那本账）：它是提示，权威账本在上面那一支。
    """
    try:
        project_path = _require_project_path()

        from app.novel_services import chapter_utils
        from app.services.chapter.chapter_proposal import (
            ChapterProposalStore,
            pending_review_summary,
        )

        cutoff = _recent_change_cutoff()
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
            if not hunks and not is_at_or_after(ch.get("updated_at") or "", cutoff):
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
        assets = _recent_asset_changes_column(project_path, cutoff=cutoff)
        return {
            "success": True,
            "pending_hunks_total": total,
            "recent_days": RECENT_CHANGE_DAYS,
            "chapters": chapters,
            "assets": [row.to_dict() for row in assets],
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取全书改动总览失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


# ==================== 章节改动账本处置（审阅） ====================
##
## ⚠️ 这一节的全部措辞在 2026-11-10 跟着语义翻过一次面，URL 路径本轮**不改名**（前端已接），
## 但每个端点的**对外含义**如下，读代码与改界面时按这张表读：
##
##   GET  /chapter/proposals          这一章有哪些已生效、尚未处置的改动
##   POST /chapter/proposals/apply    「退回」：把选中的那些处换回原文（**唯一写盘的那一个**）
##   POST /chapter/proposals/drop-hunk「收下」：作者认可这些处，只销账，正文一个字不动
##   POST /chapter/proposals/reject   「退回整份」：这一份账里的处全部退回原文
##   POST /chapter/proposals/reject-all「全撤回」：这一章的全部未处置改动退回原文
##
## 命名债务（`apply` 指的是退回、`drop` 指的是收下、`reject` 指的是退回而不是丢弃）：
## 这四个路径与 `Proposal*Request` 类名、`version_source="pre_accept"` 同属一笔债，
## 还债的位置在前端把手文案与本仓端点一起改名的那一轮，登记在这里以免被当成"名字与
## 行为不一致是有意为之"。真正危险的不一致只有一处：`apply` 与 `reject` 都会**写盘**，
## 而 `drop-hunk`（收下）**永远不写盘也不记被拒台账** —— 这三件事的区别在下面的 docstring 里。


class ProposalApplyRequest(BaseModel):
    """退回选中的那些处。hunk_ids 省略 = 这份账里全部退回；给了就只退回列出的那几处。

    按改动 id 寻址，不按"第几处"：账会被摘短（某一处被作者改掉现文、或部分处置后
    只剩几处），序号一前移，作者点的那块绿和系统取到的那一处就不是同一个东西了。
    """
    chapter_id: str
    proposal_id: str
    hunk_ids: Optional[List[str]] = None


class ProposalRejectRequest(BaseModel):
    """退回**整份**账：这份记录里的每一处都换回原文（不是只删记录）。"""
    chapter_id: str
    proposal_id: str


def _chapter_body(project_path: Path, chapter_no: int) -> str:
    """读某一章当前在磁盘上的正文（不含 H1）。

    口径与 GET /chapter 完全一致：审阅比的是"编辑器里那份"，
    退回时写的也是那一份。中间只要有一次 H1 的加/剥不对称，
    就会出现"H1 被删了"这种根本不存在的差异（见 chapter_version_manager.diff_against）。
    """
    from app.novel_services import chapter_utils
    from app.services.chapter.chapter_text import body_of

    text = chapter_utils.read_chapter(project_path, chapter_no)
    if text is None:
        raise HTTPException(status_code=500, detail=f"章节正文不可读: {chapter_no}")
    return body_of(text)


def _landing_refusal(landing) -> Optional[HTTPException]:
    """一次退回的三态 → HTTP 码；退回成功时返回 None。

    三个**会写盘**的处置端点（逐处退回 / 整份退回 / 整章「全撤回」）共用这一处翻译：
    各自翻译一遍，迟早一份改了判据另一份没改，同一个状态就在三颗按钮上给出三种码，
    前端没法为它画一句人话。状态本身也只有一份产地
    （`services/chapter/proposal_landing.py::land_proposal`，§E5 契约 1 / 契约 4）。
    """
    from app.services.chapter.proposal_landing import (
        STATUS_APPLIED,
        STATUS_BACKUP_FAILED,
        STATUS_CONFLICT,
        STATUS_GONE,
        STATUS_NOT_FOUND,
        STATUS_UNREADABLE,
    )

    if landing.status == STATUS_APPLIED:
        return None
    if landing.status == STATUS_NOT_FOUND:
        return HTTPException(
            status_code=404,
            detail=f"这份账不存在或已被处置: {landing.proposal_id}",
        )
    if landing.status == STATUS_CONFLICT:
        # 409 而不是 500：这不是故障，是"这一处的现文已被作者改掉，退不回去，请重读这一章"
        return HTTPException(status_code=409, detail={
            "reason": "conflict",
            "hunk_id": landing.hunk_id,
            "anchor": landing.anchor,
            "message": landing.message,
        })
    if landing.status == STATUS_GONE:
        return HTTPException(status_code=409, detail={
            "reason": "gone",
            "hunk_ids": list(landing.missing_hunk_ids),
            "message": landing.message,
        })
    if landing.status == STATUS_UNREADABLE:
        return HTTPException(status_code=500, detail=landing.message)
    if landing.status == STATUS_BACKUP_FAILED:
        # 服务层把异常原样带上来（`landing.error`），措辞仍由 `_backup_refusal` 分档：
        # "盘满"与"快照撞号"要给的下一步动作不一样，那两句人话属于界面不属于服务层。
        return _backup_refusal(landing.error)
    # 新增状态却忘了在这里翻译 ⇒ 宁可 500 也别回一句"成功"
    return HTTPException(status_code=500, detail=f"未知的处置状态: {landing.status}")


def _revert_and_record(project_path, store, proposal, hunk_ids: Optional[List[str]] = None):
    """退回这份账里点中的那些处，**退回成功后**才把它们归档成"作者已退回"的记录。

    顺序必须是先退回、后留痕，两个理由各要命：
    · `land_proposal` 成功会把这份账消费掉（全退完删记录，部分退完摘短），所以要留痕的
      那几处只能取自退回之前攥在手里的这份快照；
    · 反过来先留痕，一旦某一处退不回去（整体一字未写），账上就多出一条"作者已退回"，
      而正文里躺着的仍然是 AI 那一版 —— 下一轮模型读到的是一句对不上稿子的谎。

    留痕为什么不能省：`rejected_review_note` 与那条 notice 是"作者退回了这一处、
    别再把它改回去"唯一的依据。少了它，一次退回与"AI 根本没提过"在磁盘上完全同形，
    模型下一轮重读那一章只会原地再改一遍，作者原地再退一次（R3）。
    """
    from app.services.chapter.chapter_proposal import Proposal
    from app.services.chapter.proposal_landing import land_proposal

    landing = land_proposal(project_path, proposal.chapter_no, proposal.id, hunk_ids)
    if landing.ok:
        wanted = set(hunk_ids) if hunk_ids else None
        reverted = [h for h in proposal.hunks if wanted is None or h.id in wanted]
        store.record_rejection(
            Proposal(
                id=proposal.id,
                chapter_no=proposal.chapter_no,
                hunks=tuple(reverted),
                source_tool=proposal.source_tool,
                created_at=proposal.created_at,
                session_id=proposal.session_id,
                turn_seq=proposal.turn_seq,
            ),
            reason="all" if wanted is None else "+".join(h.id for h in reverted),
        )
    return landing


@router.get("/chapter/proposals")
async def get_chapter_proposals(chapter_id: str):
    """
    某章当前有哪些**已生效、尚未处置**的 AI 改动，以及它们在**当前正文**上各自长什么样。

    每次读都对着磁盘现算：改动落盘之后作者可能自己又改过（编辑器 3 秒防抖自动保存），
    缓存一份视图就会让人基于过期的差异点「收下」或「退回」。

    这个端点同时是**退不回去的账**的回收点：在**当前正文**上已经定位不上的那几处在这里
    被摘掉，不再返回（一处不剩的记录随之删除）。判据是 hunk_is_applicable，与退回用的是
    同一套段落定位 —— 被摘掉的那一处必然是点退回也会 409 的那一处，不存在"还能退却被删了"。
    摘的是账，作者手上的正文一个字不动（改动本来就在那里，它只是不再要求作者处置）。

    Args:
        chapter_id: 规范章节标识（chapter_00035）

    Returns:
        {"success","chapter_id","proposals":[{
            id, source_tool, created_at, hunks:[proposal_view…]}]}
        `hunks` 的每一项由 `proposal_view` 给出：`{id, kind, landed, original, anchor,
        added, removed}`。`landed` = **此刻正文里就是这几个字**，`original` = 点退回了会变回
        的文字；`kind` 按"AI 干了什么"命名（insert=AI 新增了这段 / delete=AI 删掉了那段 /
        replace=改写）。这里**没有** `old` / `new` 两个键 —— 存储层那一对是退回方向，
        按字面读必然读反（见 chapter_proposal.proposal_view）。
        返回里的每一处都是可以直接退回的：退不回去的已经被摘走，所以这里没有 conflict
        这种"看得见点不动"的状态，前端也不必为它多画一条解释。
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
            # 退不回去 = 作者已经改掉了那一处的现文 = 点退回必然 409 = 他永远处理不掉它。
            # 留着还占着读侧计数，作者对着一个反复点击、永远没反应的工具条只会以为界面坏了。
            # 回收是系统的活，不该做成按钮让作者去清理自己看不见的东西。
            logger.info(
                f"🧹 {chapter_ref(chapter_no)} 回收 {pruned} 处已退不回去的改动"
                f"（{dropped} 份账随之清空）"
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
        logger.error(f"获取本章未处置改动失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/chapter/proposals/apply")
async def post_chapter_proposal_apply(request: ProposalApplyRequest):
    """
    「退回」——把这份账里选中的那些处**换回原文**。这一刻才真正写盘。

    ⚠️ 路径叫 `apply`，做的是退回：那是旧语义（"采纳 = 把提案应用进正文"）留下的名字。
    URL 与函数名本轮不改（前端已接），这笔命名债务登记在本节开头的对照表里。

    **实现只有一处**：判据与写盘全在 `services/chapter/proposal_landing.py::land_proposal`，
    这个端点只做"三态 → HTTP 码"的翻译。另两个会写盘的端点（`reject` 整份 /
    `reject-all` 整章）调的是同一个服务函数 —— 两份退回实现迟早一份改了冲突判据另一份没改，
    后果是同一个动作点按钮成功、走另一条路半退（§E5 契约 1 / T5 封条）。

    事务性：选中的任何一处定位不上就整体不写并回 409，绝不写半成品。
    这不是保守，是唯一的正确选择 —— 半份退回（一段回到原文、隔壁留着 AI 那版）
    既不通顺，也没法靠再点一次撤销。

    只退回了一部分时，**未被退回的那些仍留在同一份账上等待处置**：内联审阅里
    每处改动各有「收下 / 退回」一对，用户点了其中一处不该顺手作废其余几处。

    走 ChapterStore.save_content 而不是自己写文件：备份、原子替换、标题保留、
    派生工件记账这些规矩全在那一处，绕开它就会有一份第二套写盘路径。

    版本快照的 `version_source` 仍写 `pre_accept`（名字是债务，含义是"**退回前**那一版"，
    也就是 AI 改成的那一版还躺在盘上的那一刻 —— 它是唯一能撤销这次退回的东西）。

    Args:
        request: chapter_id / proposal_id / hunk_ids（省略 = 全部）

    Returns:
        {"success","word_count","applied","remaining","message"}
        applied = 本次退回原文的处数；remaining = 该章**剩余未处置的账的份数**
        （部分退回后这份账仍在，所以它会大于 0）
        `applied` / `remaining` 这两个键名是前端契约，本轮不改。
        账目不在了 → 404；那一处的现文已被作者改掉 → 409 reason=conflict；
        请求里的 id 已不在这份账上（已退回/已收下/已被摘走）→ 409 reason=gone。
        两种 409 都一字未写，前端重拉一次列表即可。
        退回前那一版没能存进版本库 → 409 reason=version_backup_failed：
        一字未写、**账目也没被消费**，作者腾出磁盘后可以原样再退回一次。

    退成功的那几处会归档成一条 `rej_` 记录并 broadcast 一条 notice —— 那是读侧注解
    "作者已退回这一处、别再把它改回去"唯一的依据（见 `_revert_and_record`）。
    """
    try:
        project_path = _require_project_path()
        chapter_no = _require_chapter_no(project_path, request.chapter_id)

        from app.services.chapter.chapter_proposal import (
            ChapterProposalStore,
            note_rejection,
        )

        store = ChapterProposalStore(project_path)
        # 退回之前先攥住这份快照：land 成功会把它消费掉，而留痕要记的正是被退掉的那几处
        proposal = store.get(chapter_no, request.proposal_id)
        if proposal is None:
            raise HTTPException(
                status_code=404,
                detail=f"这份账不存在或已被处置: {request.proposal_id}",
            )

        landing = _revert_and_record(
            project_path, store, proposal, request.hunk_ids
        )
        refusal = _landing_refusal(landing)
        if refusal is not None:
            raise refusal

        if landing.applied:
            note_rejection(project_path, chapter_no, landing.applied)

        return {
            "success": True,
            "word_count": landing.word_count,
            "applied": landing.applied,
            "remaining": landing.remaining,
            "message": landing.message,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"退回改动失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


def _pick_hunks(proposal, hunk_ids: Optional[List[str]]):
    """按 id 取要点中的那些改动，保持文档顺序（顺序错乱会让锚点互相打架）。

    省略 = 全部。请求里出现账上没有的 id 就整体作罢、回 409：那说明客户端拿着的
    是一份过期列表（这一处已被作者退回、收下，或已被摘走），此时"对剩下的几处动手"
    等于替作者猜他要干什么 —— 而这些动作的后果是改写他的稿子。

    这里只做**校验**（把不在账上的 id 换成一个 409），不写盘：「收下」那条路要的就是
    "确认这一处还在账上，然后把它从账上摘掉"。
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
                "message": "这几处改动已经不在这份账上了（可能已被作者退回、收下，或被摘走）。"
                           "请重新审阅。",
            },
        )
    wanted = set(hunk_ids)
    return [h for h in proposal.hunks if h.id in wanted]


class ProposalDropHunkRequest(BaseModel):
    """「收下」账目中的某一处改动（其余各处照旧挂在同一份账上等待处置）。
    按改动 id 寻址，理由同退回。"""
    chapter_id: str
    proposal_id: str
    hunk_id: str


@router.post("/chapter/proposals/drop-hunk")
async def post_chapter_proposal_drop_hunk(request: ProposalDropHunkRequest):
    """
    「收下」账里的**一处**改动 —— 内联审阅里每处改动自己的「收下」把手走这里。

    ⚠️ 命名债务：路径与函数名都还叫 drop-hunk（旧语义里那一下点的是"放弃这一处"），
    而它现在做的是**收下**：作者认可 AI 改成的这几个字，把它们留在稿子里。

    这个端点**绝不写盘**：正文里此刻就是作者要留下的那一版，没有任何东西要写。
    它只销账 —— 把这一处从那份未处置的记录里摘掉，摘到一处不剩就连记录一起删。

    也**绝不记被拒台账**（不调 `store.reject`，也不调 `note_rejection`）：`rej_` 记录与那条
    notice 讲的都是"作者不要这一处"。收下是作者的**反面**表态，把它记成被拒会让模型
    下一轮读到"这处作者不要"，于是它主动去把作者刚收下的文字再改一遍 —— 方向完全相反，
    而这一次动手的是它。所以这里只走 `replace_hunks` / `delete` 这一对纯账目操作。

    id 不在账上 → 409（与退回同一口径）：这一处本来就已经不在了，但客户端的界面
    还是旧的，让前端借这个码重拉一次，把那块高亮从作者眼前收掉。

    Returns:
        {"success","remaining"}；这份账因此清空时 remaining 反映该章剩余未处置的份数。
    """
    try:
        project_path = _require_project_path()
        chapter_no = _require_chapter_no(project_path, request.chapter_id)

        from app.services.chapter.chapter_proposal import ChapterProposalStore

        store = ChapterProposalStore(project_path)
        proposal = store.get(chapter_no, request.proposal_id)
        if proposal is None:
            raise HTTPException(
                status_code=404, detail=f"这份账不存在或已被处置: {request.proposal_id}",
            )
        _pick_hunks(proposal, [request.hunk_id])  # 不在账上 → 409 gone

        # 内容完全相同的两处共享一个 id（见 `Hunk.id`），点一次「收下」就是两处一起收下，
        # 所以这里按 id 筛"其余各处"，而不是按序号切掉一个。
        kept = [h for h in proposal.hunks if h.id != request.hunk_id]
        # 一处不剩时 `replace_hunks` 会把这份记录连文件一起删掉（返回 None）
        store.replace_hunks(proposal, kept)
        remaining = len(store.list_pending(chapter_no))

        logger.info(
            f"👍 已收下 {len(proposal.hunks) - len(kept)} 处改动（正文一字未动）: "
            f"{chapter_ref(chapter_no)} {request.proposal_id}[{request.hunk_id}]，"
            f"该章还剩 {remaining} 份未处置"
        )
        return {"success": True, "remaining": remaining}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"收下改动失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/chapter/proposals/reject")
async def post_chapter_proposal_reject(request: ProposalRejectRequest):
    """
    退回**一整份**账 —— 这份记录里的每一处都换回原文，并**留下一次退回的痕迹**。

    ⚠️ 命名债务：路径里的 `reject` 在旧语义里是"丢弃一条从未生效的记录"（章节从没被
    动过，所以那时没有"恢复"要做）。新语义下这些改动**早就写进正文了**，"这一份我不要"
    只能靠把它们逐处退回原文来兑现 —— 只删记录等于按钮白点，而界面会写着"已拒绝"，
    稿子里却仍然满是作者刚说不要的那版文字。

    实现就是逐处走 `land_proposal`（与「退回那一处」同一个实现：冲突判据、版本归属、
    事务性一处都不另写）。整份里任何一处退不回去 → 409，**这份账一字不写**，
    既不会写出半份退回，也就不会留下半条"已退回"的台账。

    留痕与 notice 照旧要有（`_revert_and_record`）：一次退回与"AI 根本没提过"在磁盘上
    同形（都是原文），不回告的话模型下一轮只会原地再改一遍，作者原地再退一次（R3）。

    Returns:
        {"success","remaining","rejected","message"}；账目不存在 → 404。
        rejected = 这次退回了几处（与前端显示的处数同源，不另算一遍），
        remaining = 该章剩余未处置的份数（这份已退完，剩下的都是别的账）。
        某一处退不回去 → 409 reason=conflict（一字未写，账也原样留着）。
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
                status_code=404,
                detail=f"这份账不存在或已被处置: {request.proposal_id}",
            )

        landing = _revert_and_record(project_path, store, proposal)
        refusal = _landing_refusal(landing)
        if refusal is not None:
            raise refusal

        if landing.applied:
            note_rejection(project_path, chapter_no, landing.applied)

        logger.info(
            f"↩️ 整份改动已退回原文: {chapter_ref(chapter_no)} {request.proposal_id}"
            f"（{landing.applied} 处已记为退回），该章还剩 {landing.remaining} 份未处置"
        )
        return {
            "success": True,
            "remaining": landing.remaining,
            "rejected": landing.applied,
            "message": landing.message,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"退回整份改动失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


class ChapterScopeRequest(BaseModel):
    """只按章寻址的批量动作（目前没有别的字段）。"""
    chapter_id: str


@router.post("/chapter/proposals/reject-all")
async def post_chapter_proposals_reject_all(request: ChapterScopeRequest):
    """「全撤回」：把某一章**当前挂着的全部未处置改动**退回原文（编辑器顶栏那颗按钮）。

    ⚠️ 命名债务同 `reject`：这个动作必须**真的把稿子退回去**。旧语义里它是"清掉这一章
    的全部待审记录"（记录本来就压在盘外，删了就是"从未发生"）；今天改动已经生效，
    只删记录的话作者按了「全撤回」，稿子里仍然满是 AI 那一版 —— 而界面上写着"已全部撤回"。

    逐份走 `_revert_and_record`（= `land_proposal` 那一份实现），而不是自己再写一遍写盘循环：
    一处 / 一份 / 一章三种射程共用同一段收尾，各写一遍迟早各说一套。

    为什么不复用整份 reject 让前端循环：notice 是**按章**发的，前端逐份调就会把一句
    "这一章作者全退了" 发成 N 条几乎一样的通知，正好灌满下一轮的注入额度。
    留痕、计数、回告三件事因此必须收在这一个入口里。

    事务性的边界要说清：**章级整批不是一个大事务**。每一份账各自原子（某一处退不回去
    → 那一份一字不写、账也原样留着），其余各份照退。理由是把整章包成一个大事务会让
    "有一处退不回去"变成"这一章一处都退不掉"，而作者按的是「全撤回」。
    退不干净的那些**必须如实报出来**（`blocked` / `remaining`），界面不许只说"已撤回"。

    Returns:
        {"success","rejected","proposals","blocked","remaining","message"}
        rejected = 退回几处，proposals = 退干净几份账，blocked = 几份退不回去
        （它们的账仍挂在未处置里，等作者重读这一章再处理），remaining = 该章剩余份数。
        一章本来没有未处置项时 rejected / proposals 都是 0，这不是错误（按钮本来也不该那时出现）。
    """
    try:
        project_path = _require_project_path()
        chapter_no = _require_chapter_no(project_path, request.chapter_id)

        from app.services.chapter.chapter_proposal import (
            ChapterProposalStore,
            note_rejection,
        )

        store = ChapterProposalStore(project_path)
        proposals = store.list_pending(chapter_no)

        reverted = cleared = blocked = 0
        for proposal in proposals:
            landing = _revert_and_record(project_path, store, proposal)
            if landing.ok:
                reverted += landing.applied
                cleared += 1
            else:
                # 这一份一字未写、账也还在（`_revert_and_record` 失败时不留痕）
                blocked += 1

        if reverted:
            note_rejection(project_path, chapter_no, reverted)
        remaining = len(store.list_pending(chapter_no))

        if not proposals:
            message = "这一章没有未处置的改动，正文一个字没动。"
        elif blocked:
            message = (
                f"已把 {reverted} 处改动退回原文（{cleared} 份账）；"
                f"另有 {blocked} 份退不回去：那些地方的现文在 AI 落盘之后又被改动过，"
                f"它们的账仍挂着（该章还剩 {remaining} 份）。请重读这一章后再处理。"
            )
        else:
            message = f"已把 {reverted} 处改动退回原文（{cleared} 份账）。"

        logger.info(
            f"↩️ 本章未处置改动已退回: {chapter_ref(chapter_no)}"
            f"（{cleared} 份 / {reverted} 处已退回原文，{blocked} 份退不回去）"
        )
        return {
            "success": True,
            "rejected": reverted,
            "proposals": cleared,
            "blocked": blocked,
            "remaining": remaining,
            "message": message,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"整章退回改动失败: {e}", exc_info=True)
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
        from app.services.world_bible.assets import target_from_name
        from app.services.world_bible.storage import WorldBibleStorage

        # 白名单不在这里重写一遍：判据产地是 `world_bible/assets.py`，
        # 而它认的是**落点**（五个 json + 手稿 md）。以前这里手写 `module not in ASSET_MODULES`
        # ⇒ 写侧给手稿落了底，这个读口却说"这个名字不在射程里"，两份基线成了没人认的备份。
        target = target_from_name(module)
        if target is None:
            # 入口就拒：这不是"那一版读不回来"，是这个落点根本不在射程里（判据产地 assets.py）。
            raise HTTPException(
                status_code=400,
                detail=f"module 必须是作者资产的落点名（五个 json 的模块名，或 world_bible 下的"
                       f" .md 手稿文件名），收到: {module}",
            )
        result = WorldBibleStorage(project_path).baseline_diff(target, name=baseline)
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

    派生层为什么不用在这里补：`store.delete` 就是"删一章"的**唯一入口**，
    清 L1、重渲染追踪文件、排一轮树对账都在它里面（见 `ChapterStore.delete` 的 docstring）。
    这句话以前写的是"派生层不需要额外动作：账本是 L1 的投影，正文退回即全部跟着对" ——
    那句对**退回正文**成立，对**删掉一章**不成立：正文没了不会让 L1 自己消失，
    而账本 fold 的是 `glob("chapter_*.json")`，于是删掉的章永久留在账里被当成事实。
    实测作者真书就停在那个形状上（`docs/impact-surface.md` §三）。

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
    #: 客户端这份正文**所依据的磁盘那一版**的指纹（`GET /chapter` 交出去的 `content_hash`）。
    #: 带了它，磁盘已经不是那一版时就**拒绝覆盖**（409 external_modification）——
    #: 这是"AI 改了正文而屏幕没追平"之后唯一能挡住静默互相覆盖的东西。
    #: 省略 = 不做基线校验（非编辑器发起的写入，如导入、批量修复）。
    base_hash: Optional[str] = None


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

        # 🔥 基线校验：**先验后写**。客户端交出它所依据的那一版指纹，盘上已经不是那一版
        # 就说明中间有人（AI、另一个窗口、外部编辑器）改过这一章，这次保存是一次覆盖。
        # 默认拒 —— 一次误覆盖吃掉的是作者看不见的整段文字；而"我确实要用这份覆盖"
        # 由作者在那条提示里明说一次（前端把基线清空再发），代价是一次点击。
        if request.base_hash:
            if _body_fingerprint(_chapter_body(project_path, chapter_no)) != request.base_hash:
                raise _stale_base_refusal(request.chapter_id)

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
        # 把**写完之后**盘上那一版的指纹回给客户端，让它把基线推进一格。
        # 读回磁盘而不是就地算 `content` 的哈希：`save_content` 会重建 H1、规范化分隔，
        # 客户端下一轮要拿它和盘上比对 —— 基线必须来自磁盘，不能来自我们的推测。
        return {
            "success": True,
            "word_count": entry.word_count,
            "content_hash": _body_fingerprint(_chapter_body(project_path, chapter_no)),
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

    只有一个动作：`ChapterStore.delete`。**不在这里补任何"顺手清一下派生"** ——
    清 L1、重渲染追踪文件、排一轮树对账，全都住在那个方法里（为什么必须住在那儿：
    这段清理以前住在下面这个端点的私有函数里，于是「撤回任务」那条删章链一个都没清，
    已删章节的 L1 继续被账本折成事实 —— 见 `docs/impact-surface.md` §三）。
    编号不回退、永不复用 —— 否则新章会冒名领到旧章的历史（那是最难查的一类串号）。
    版本历史**保留**，但今天**没有**从快照重建已删章节的入口（登记为 D4）：
    `POST /chapter/rollback` 第一步 `_require_chapter_no` 就要求这一章还在。

    Args:
        chapter_id: 规范章节标识（chapter_00035）

    Returns:
        操作结果
    """
    try:
        project_path = _require_project_path()

        chapter_no = _require_chapter_no(project_path, chapter_id)
        _store(project_path).delete(chapter_no)

        return {
            "success": True,
            "message": "章节已删除"
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除章节失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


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

        # 绑定到当前账号（本地形态未登录也绑到镜像用户，否则重启后列表里没有它）
        # ⚠️ 同 /open：取 owner 也在 try 里面，拿不到会话只该留下一行 warning。
        try:
            owner = _owner_or_local(db, current_user)
            if owner:
                bind_local_project(
                    db,
                    owner.id,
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

            # 已登录时绑定导入的项目到当前账号（本地形态未登录也绑到镜像用户，不影响导入）
            # ⚠️ owner 必须在**这里**取，不能在函数开头取：`921a7144e` 把它写在最前面，
            # 于是"作品名称不能为空"这种 400 会被一次 owner 查询抢在前面（会话拿不到就是 500），
            # 而本文件那条规矩是"有效性检查排在前面，不让新规则抢走更基础的那个错误信息"。
            # 与 /open、/create 同一口径：绑定是尽力而为，失败只留一行 warning。
            try:
                owner = _owner_or_local(db, current_user)
                if owner:
                    bind_local_project(
                        db,
                        owner.id,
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


@router.post("/normalize-punctuation")
async def normalize_punctuation():
    """
    一键统一标点形状（目前只做半角双引号 → 中文弯引号）

    作者定形（2026-11-11）：「我更希望 agent 不要用来处理标点符号这种浪费资源的事情，
    标点符号的格式交给编辑器来」。这一条是那句话的另一半 —— agent 那一侧由
    `file_tools._punctuation_only_guard` 拒收，作者这一侧由这里做，做的是同一件事：
    **一次确定性遍历**，不是让模型逐行去猜哪个引号该弯。

    逐章走 `ChapterStore.save_content`（与 `/repair-paragraphs` 同一个理由：
    自己 open('w') 会绕过版本备份，一次批量处理能把作者的撤销余地整个抹掉）。

    三件事必须说清楚，都不静默：

    1. **有未处置改动的章跳过**，并把**显示序号**（`order`，侧栏上那个数）交回界面。任何改到"已高亮那一段字形"的整章变换，
       都会让对应 hunk 被 `prune_unapplicable` 判成"退不回去"而回收（判据见
       `chapter_proposal.hunk_is_applicable`）—— 拿标点规范化冲掉作者还没看的真改动，
       是这本账最不能犯的错误。先清账，再统一。
    2. **判不准就不动**（一段里引号数不成对、同段已混用弯引号、空引号对、对内没有中文）。
       每一种都在回执里给数与位置；宁可留着一个不统一的引号，也不要一次语义错误的静默覆盖。
    3. **归属是作者按的按钮**，不是 AI 动了稿子：`save_content` 不给 `version_source` 与
       归属 ⇒ 落成 `user_edit`，**不记改动账**（这本账记的是"AI 改了、作者可退回"，
       作者自己的手没有"退回 AI"这一说）。字形变了 ⇒ `text_hash` 变 ⇒ 那一章的索引
       判 stale，与手改同等待遇，读侧自己跟上。
    """
    try:
        project_path = _require_project_path()

        from app.novel_services import chapter_utils
        from app.services.chapter.chapter_proposal import ChapterProposalStore
        from app.services.chapter.chapter_text import body_of
        from app.services.chapter.punctuation import normalize_quotes

        store = _store(project_path)
        pending_store = ChapterProposalStore(project_path)
        chapters = chapter_utils.list_chapters(project_path)

        fixed = 0
        skipped = 0
        blocked = []
        changed = []
        errors = []
        converted = 0
        uncertain = 0
        spots: list = []

        for chapter in chapters:
            try:
                if pending_store.list_pending(chapter.chapter_no):
                    # 这两串是**念给作者读**的（界面把它们拼成「第1、2章」），所以交 order。
                    # `changed_chapters` 相反，它是拿来**寻址**的（比对当前打开的那一章），
                    # 所以留身份号 —— 判据：test_chapter_numbering.py。
                    blocked.append(chapter.order)
                    continue

                text = chapter_utils.read_chapter(project_path, chapter.chapter_no)
                if text is None:
                    skipped += 1
                    continue

                body = body_of(text)
                new_body, report = normalize_quotes(body)
                uncertain += report.uncertain_count()
                # 念给作者的位置用**顺序**（`chapter.order`，侧栏上显示的那个数），
                # 不是 `chapter_no` —— 那本删过章的书里作者的第3章是 chapter_00014，
                # 回执念"第14章"等于指一个不存在的章号（判据：test_chapter_numbering.py）。
                spots.extend(f"第{chapter.order}章 {s}" for s in report.spots[:8])
                if new_body == body:
                    skipped += 1
                    continue

                store.save_content(chapter.chapter_no, new_body)
                converted += report.converted
                fixed += 1
                changed.append(chapter.chapter_no)
                logger.info(
                    f"  ✅ 已统一标点: {chapter.path.name}（{report.converted} 对）"
                )

            except Exception as e:
                logger.warning(f"  ⚠️  标点规范化失败: {chapter.chapter_id}: {e}")
                errors.append(chapter.order)

        logger.info(
            f"✅ 标点规范化完成: 总计{len(chapters)}章, 改写{fixed}章, "
            f"一字未动{skipped}章, 有账跳过{len(blocked)}章, 错误{len(errors)}"
        )

        return {
            "success": True,
            "total": len(chapters),
            "fixed": fixed,
            "skipped": skipped,
            "changed_chapters": changed,
            "converted_pairs": converted,
            "uncertain": uncertain,
            "uncertain_spots": spots[:24],
            "blocked_by_pending": blocked,
            "errors": errors,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"标点规范化失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))
