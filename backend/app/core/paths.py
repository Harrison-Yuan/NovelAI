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
"""

import os
from pathlib import Path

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


def ensure_all_dirs():
    """确保全局骨架目录存在。

    每个消费方自己也带 mkdir（幂等），这里集中建一次是为了 init_desktop_db
    这类初始化入口能一次性把目录摆好。
    """
    for dir_path in (LOG_DIR, PROJECTS_ROOT, MIGRATION_BACKUP_ROOT):
        Path(dir_path).mkdir(parents=True, exist_ok=True)
