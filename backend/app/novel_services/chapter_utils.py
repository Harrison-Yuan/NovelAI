"""
章节工具函数 - 统一的章节查询接口

所有工具层应通过此模块访问章节信息，而不是直接解析文件名。
底层使用 ChapterRegistry 服务，提供高效的 O(1) 查询。
"""

from pathlib import Path
from typing import Optional, Dict, List
from app.core.logging_config import get_logger

logger = get_logger(__name__)

# 缓存 Registry 实例
_registry_cache: Dict[str, "ChapterRegistry"] = {}


def _get_registry(project_path: Path) -> Optional["ChapterRegistry"]:
    """获取章节映射表实例（带缓存）"""
    cache_key = str(project_path)
    
    if cache_key not in _registry_cache:
        try:
            from app.services.chapter import ChapterRegistry
            registry = ChapterRegistry(project_path)
            if registry.exists():
                _registry_cache[cache_key] = registry
            else:
                logger.debug(f"章节映射表不存在: {project_path}")
                return None
        except Exception as e:
            logger.debug(f"加载章节映射表失败: {e}")
            return None
    
    return _registry_cache.get(cache_key)


def clear_cache(project_path: Optional[Path] = None):
    """清除缓存
    
    Args:
        project_path: 指定项目路径，None 则清除所有
    """
    global _registry_cache
    if project_path:
        cache_key = str(project_path)
        if cache_key in _registry_cache:
            del _registry_cache[cache_key]
    else:
        _registry_cache = {}


# ==================== 查询函数 ====================

def get_chapter_by_order(project_path: Path, order: int) -> Optional[Dict]:
    """根据序号获取章节信息
    
    Args:
        project_path: 项目路径
        order: 章节序号（1-based）
        
    Returns:
        章节信息字典，包含:
        - order: 序号
        - chapter_id: 章节ID
        - title: 标题
        - file_path: 文件路径（相对）
        - l1_index_path: L1索引路径（相对）
        - word_count: 字数
        不存在返回 None
    """
    registry = _get_registry(project_path)
    if registry:
        return registry.get_chapter_by_order(order)
    return None


def get_chapter_by_id(project_path: Path, chapter_id: str) -> Optional[Dict]:
    """根据章节ID获取章节信息
    
    Args:
        project_path: 项目路径
        chapter_id: 章节ID（如 chapter_00001）
        
    Returns:
        章节信息字典，不存在返回 None
    """
    registry = _get_registry(project_path)
    if registry:
        return registry.get_chapter_by_id(chapter_id)
    return None


def get_chapter_by_db_id(project_path: Path, db_id: str) -> Optional[Dict]:
    """根据数据库ID获取章节信息
    
    Args:
        project_path: 项目路径
        db_id: 数据库ID（如 kXRYra）
        
    Returns:
        章节信息字典，不存在返回 None
    """
    registry = _get_registry(project_path)
    if registry:
        return registry.get_chapter_by_db_id(db_id)
    return None


def get_all_chapters(project_path: Path, sort_by: str = "order") -> List[Dict]:
    """获取所有章节
    
    Args:
        project_path: 项目路径
        sort_by: 排序字段（order/created_at/updated_at）
        
    Returns:
        章节列表
    """
    registry = _get_registry(project_path)
    if registry:
        return registry.get_all_chapters(sort_by=sort_by)
    return []


def get_chapter_range(project_path: Path, start: int, end: int) -> List[Dict]:
    """获取章节范围
    
    Args:
        project_path: 项目路径
        start: 起始序号（包含）
        end: 结束序号（包含）
        
    Returns:
        章节列表
    """
    registry = _get_registry(project_path)
    if registry:
        return registry.get_chapter_range(start, end)
    return []


def get_total_chapters(project_path: Path) -> int:
    """获取章节总数
    
    Args:
        project_path: 项目路径
        
    Returns:
        章节总数
    """
    registry = _get_registry(project_path)
    if registry:
        return registry.get_total_chapters()
    return 0


def chapter_exists(project_path: Path, order: int) -> bool:
    """检查章节是否存在
    
    Args:
        project_path: 项目路径
        order: 章节序号
        
    Returns:
        是否存在
    """
    registry = _get_registry(project_path)
    if registry:
        return registry.chapter_exists(order)
    return False


# ==================== 路径获取函数 ====================

def get_chapter_file_path(project_path: Path, order: int) -> Optional[Path]:
    """获取章节文件的绝对路径
    
    Args:
        project_path: 项目路径
        order: 章节序号
        
    Returns:
        章节文件绝对路径，不存在返回 None
    """
    chapter = get_chapter_by_order(project_path, order)
    if chapter and chapter.get("file_path"):
        return project_path / chapter["file_path"]
    return None


def get_l1_index_path(project_path: Path, order: int) -> Optional[Path]:
    """获取章节 L1 索引的绝对路径
    
    Args:
        project_path: 项目路径
        order: 章节序号
        
    Returns:
        L1 索引绝对路径，不存在返回 None
    """
    chapter = get_chapter_by_order(project_path, order)
    if chapter and chapter.get("l1_index_path"):
        return project_path / chapter["l1_index_path"]
    return None


def get_l1_index_path_by_id(project_path: Path, chapter_id: str) -> Optional[Path]:
    """根据章节ID获取 L1 索引的绝对路径
    
    Args:
        project_path: 项目路径
        chapter_id: 章节ID
        
    Returns:
        L1 索引绝对路径，不存在返回 None
    """
    chapter = get_chapter_by_id(project_path, chapter_id)
    if chapter and chapter.get("l1_index_path"):
        return project_path / chapter["l1_index_path"]
    return None


# ==================== 序号提取函数 ====================

def get_order_by_id(project_path: Path, chapter_id: str) -> Optional[int]:
    """根据章节ID获取序号
    
    Args:
        project_path: 项目路径
        chapter_id: 章节ID
        
    Returns:
        章节序号，不存在返回 None
    """
    chapter = get_chapter_by_id(project_path, chapter_id)
    if chapter:
        return chapter.get("order")
    return None


def get_order_by_db_id(project_path: Path, db_id: str) -> Optional[int]:
    """根据数据库ID获取序号
    
    Args:
        project_path: 项目路径
        db_id: 数据库ID
        
    Returns:
        章节序号，不存在返回 None
    """
    chapter = get_chapter_by_db_id(project_path, db_id)
    if chapter:
        return chapter.get("order")
    return None


# ==================== 权威元数据（从 .md 文件直接读，不使用快照）====================

def get_chapter_metadata_fresh(project_path: Path, order: int) -> Optional[Dict]:
    """从章节 .md 文件直接读权威元数据（标题、字数）

    ChapterRegistry 是索引构建时的快照，章节文件被编辑后可能过期。
    此函数以 .md 文件为权威来源，registry 仅用于定位文件路径。

    Returns:
        {"title": str, "word_count": int, "file_path": str, "exists": bool}
    """
    # 从 registry 获取文件路径（结构信息，不会过期）
    chapter = get_chapter_by_order(project_path, order)
    if not chapter:
        md_path = project_path / "chapters" / f"chapter_{order:05d}.md"
    else:
        md_path = project_path / chapter["file_path"]

    result = {
        "order": order,
        "file_path": str(chapter["file_path"]) if chapter else f"chapters/chapter_{order:05d}.md",
        "exists": md_path.exists(),
        "title": "",
        "word_count": 0,
        "id": chapter.get("chapter_id") if chapter else f"chapter_{order:05d}",
        "has_l1_index": False,  # 🔥 新增：初始化为 False，后续从文件系统检查
    }

    if not md_path.exists():
        return result

    try:
        content = md_path.read_text(encoding="utf-8")
    except Exception:
        return result

    result["word_count"] = len(content)

    first_line = content.splitlines()[0].strip() if content else ""
    if first_line.startswith("# "):
        result["title"] = first_line[2:].strip()

    # 🔥 检查 L1 索引文件是否存在
    l1_path = project_path / ".novelai" / "indexes" / "l1_index" / f"{result['id']}.json"
    result["has_l1_index"] = l1_path.exists()

    return result
