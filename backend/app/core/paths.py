"""
路径配置

统一管理应用的全局路径。

这里只放**有真实消费者**的路径。原清单里的 characters / worldbuilding /
relationships / outlines 四个"索引目录"和 cache/embeddings、cache/analysis、
logs 三个缓存目录全仓零消费者 —— 只在每次启动时凭空 mkdir 一堆空目录，已删除。
作品的角色、设定、大纲、索引一律落在项目自己的 .novelai/ 下
（唯一入口是 app/services/summary/storage_config.py），不在全局用户目录里另建一套。

同理，消费方必须复用这里的常量，不要回头再从 USER_DATA_DIR 重拼一遍：
重拼过一次就出现"常量指向 A、实际写到 B"的双线（BM25 就是这么废掉的）。
"""

import os
from pathlib import Path

from app.core.settings import USER_DATA_DIR

# ==================== 派生索引 ====================

# L1 实体/事件向量库（faiss）落盘目录
FAISS_INDEX_DIR = os.path.join(USER_DATA_DIR, "index", "faiss")

# ==================== 项目 ====================

# 作品根目录：放在 USER_DATA_DIR 下（避免 macOS Documents 权限限制）
PROJECTS_ROOT = os.path.join(USER_DATA_DIR, "projects")


def ensure_all_dirs():
    """确保全局骨架目录存在。

    每个消费方自己也带 mkdir（幂等），这里集中建一次是为了 init_desktop_db
    这类初始化入口能一次性把目录摆好。
    """
    for dir_path in (FAISS_INDEX_DIR, PROJECTS_ROOT):
        Path(dir_path).mkdir(parents=True, exist_ok=True)
