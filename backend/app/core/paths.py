"""
路径配置

统一管理应用的全局路径。

这里只放**有真实消费者**的路径。原清单里的 characters / worldbuilding /
relationships / outlines 四个"索引目录"和 cache/embeddings、cache/analysis
两个缓存目录全仓零消费者 —— 只在每次启动时凭空 mkdir 一堆空目录，已删除；
`index/faiss` 随着 L1 实体向量库一起消失（那套库从没写进过一条）。
作品的角色、设定、大纲、索引一律落在项目自己的 .novelai/ 下
（唯一入口是 app/services/summary/storage_config.py），不在全局用户目录里另建一套。

同理，消费方必须复用这里的常量，不要回头再从 USER_DATA_DIR 重拼一遍，
也不要用进程相对路径：拼过两遍、或者跟着 CWD 漂移的，BM25（写到 ./data/bm25）
和日志（写到 ./logs）都废过一次。

这里也没有"集中建目录"的入口了：原 `ensure_all_dirs()` + 根目录的 `init_desktop_db.py`
是一条重复的初始化通路 —— 服务启动那侧 `app.main.setup_db()` 本来就要建表，
而每个消费方自己也带 `mkdir(parents=True, exist_ok=True)`（幂等），
于是那两个"一次性把目录摆好"的入口全仓零调用方，第 3 刀之后一起撤掉。
死因由 `tests/test_module_imports.py` 那条封条钉住。

现在只有一个 `ensure_user_data_dirs()`，它和死掉的 `ensure_all_dirs()` 不是一回事：
后者是"凭空 mkdir 一堆没人写的目录"，这里只碰下面这几个**真有消费者**的目录，
而且不只是建出来，还要**验证可写** —— 目录不可写时，错误会在某个业务调用里
冒成 500（"作品创建失败"），看不出是权限问题。启动期验证一次，报错才能说清是哪个目录。
"""

import os

from app.core.settings import USER_DATA_DIR

# ==================== 运行日志 ====================

# 诊断产物：loguru 的 app/error/import 日志都写这里。
# 必须是绝对路径 —— 以前写成 Path("logs")，从哪儿启动日志就落在哪儿，
# 桌面端（CWD 由 Electron 决定）和测试（每次跑都往 backend/logs 追加）都受影响。
LOG_DIR = os.path.join(USER_DATA_DIR, "logs")

# ==================== 项目 ====================

# 作品根目录：放在 USER_DATA_DIR 下（避免 macOS Documents 权限限制）
PROJECTS_ROOT = os.path.join(USER_DATA_DIR, "projects")

# 迁移备份根目录：**必须**在 PROJECTS_ROOT 之外。
# 备份是作品目录的完整副本（有 chapters/、也有一份 work_name 相同的 project.json），
# 落在作品库里就会被任何"扫一遍作品库"的逻辑当成第二部真作品 ——
# 实测：刚迁完再跑一次 dry-run，它说要迁的正是那份备份。
MIGRATION_BACKUP_ROOT = os.path.join(USER_DATA_DIR, "migration-backups")


class UserDataDirError(RuntimeError):
    """用户数据目录不可用。消息直接面向用户：指出目录与改法。"""


def _unusable(directory: str, exc: OSError) -> str:
    return (
        f"用户数据目录不可写：{directory}（{exc}）。"
        "请检查该目录权限，或设置 AINOVEL_USER_DATA_DIR 指向一个可写目录。"
    )


def ensure_user_data_dirs() -> None:
    """启动期建齐用户数据目录并验证可写（幂等）。

    只处理下面这几个真有消费者的目录。验证方式是真的写一个探针文件：
    `mkdir(exist_ok=True)` 成功不代表写得进去（Windows 上目录可以是只读的）。
    """
    for directory in (USER_DATA_DIR, LOG_DIR, PROJECTS_ROOT, MIGRATION_BACKUP_ROOT):
        try:
            os.makedirs(directory, exist_ok=True)
        except OSError as exc:
            raise UserDataDirError(_unusable(directory, exc)) from exc

    probe = os.path.join(PROJECTS_ROOT, f".write-probe-{os.getpid()}")
    try:
        with open(probe, "w", encoding="utf-8") as fh:
            fh.write("ok")
    except OSError as exc:
        raise UserDataDirError(_unusable(PROJECTS_ROOT, exc)) from exc
    finally:
        try:
            os.remove(probe)
        except OSError:
            pass
