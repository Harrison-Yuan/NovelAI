"""
路径配置

统一管理应用的所有路径配置
"""

import os
from pathlib import Path
from app.core.settings import USER_DATA_DIR

# ==================== 索引路径 ====================

# Faiss 索引
FAISS_INDEX_DIR = os.path.join(USER_DATA_DIR, "index", "faiss")

# BM25 索引
BM25_INDEX_DIR = os.path.join(USER_DATA_DIR, "index", "bm25")

# 角色索引
CHARACTER_INDEX_DIR = os.path.join(USER_DATA_DIR, "index", "characters")

# 世界观索引
WORLDBUILDING_INDEX_DIR = os.path.join(USER_DATA_DIR, "index", "worldbuilding")

# 角色关系索引
RELATIONSHIP_INDEX_DIR = os.path.join(USER_DATA_DIR, "index", "relationships")

# 大纲索引
OUTLINE_INDEX_DIR = os.path.join(USER_DATA_DIR, "index", "outlines")

# ==================== 缓存路径 ====================

# 缓存根目录
CACHE_DIR = os.path.join(USER_DATA_DIR, "cache")

# Embedding 缓存
EMBEDDING_CACHE_DIR = os.path.join(CACHE_DIR, "embeddings")

# 分析结果缓存
ANALYSIS_CACHE_DIR = os.path.join(CACHE_DIR, "analysis")

# ==================== 日志路径 ====================

# 日志目录
LOG_DIR = os.path.join(USER_DATA_DIR, "logs")

# ==================== 项目路径 ====================

# 项目根目录
# 使用 USER_DATA_DIR 下的 projects 目录（避免 macOS Documents 权限限制）
PROJECTS_ROOT = os.path.join(USER_DATA_DIR, "projects")


def ensure_all_dirs():
    """确保所有目录存在"""
    dirs = [
        FAISS_INDEX_DIR,
        BM25_INDEX_DIR,
        CHARACTER_INDEX_DIR,
        WORLDBUILDING_INDEX_DIR,
        RELATIONSHIP_INDEX_DIR,
        OUTLINE_INDEX_DIR,
        CACHE_DIR,
        EMBEDDING_CACHE_DIR,
        ANALYSIS_CACHE_DIR,
        LOG_DIR,
        PROJECTS_ROOT
    ]
    
    for dir_path in dirs:
        Path(dir_path).mkdir(parents=True, exist_ok=True)
