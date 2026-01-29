"""
章节映射表管理器

统一管理章节序号、ID、文件路径、L1索引路径等信息
替代从文件名提取序号的尴尬方式
"""

import json
from pathlib import Path
from typing import Optional, Dict, List
from datetime import datetime
from app.core.logging_config import get_logger
from app.services.summary.storage_config import StorageConfig

logger = get_logger(__name__)


class ChapterRegistry:
    """章节映射表管理器
    
    核心功能：
    1. 维护章节序号、ID、文件路径、L1索引路径的映射关系
    2. 提供快速查询接口（按序号、ID、数据库ID查询）
    3. 自动同步文件系统和数据库
    4. 支持章节的增删改查操作
    
    数据结构：
    {
        "version": "1.0",
        "work_id": "abc123",
        "work_name": "作品名称",
        "last_updated": "2026-01-27T10:30:00",
        "total_chapters": 201,
        "chapters": {
            "1": {
                "order": 1,
                "chapter_id": "chapter_00001",
                "db_id": "kXRYra",
                "title": "第一章 标题",
                "file_path": "chapters/chapter_00001.md",
                "l1_index_path": ".novelai/indexes/l1_index/chapter_00001.json",
                "word_count": 3245,
                "has_content": true,
                "has_l1_index": true,
                "created_at": "2025-12-01T10:00:00",
                "updated_at": "2026-01-15T14:30:00",
                "volume_id": null,
                "volume_order": null
            }
        },
        "volumes": {}
    }
    """
    
    VERSION = "1.0"
    
    def __init__(self, project_path: Path):
        """初始化
        
        Args:
            project_path: 项目路径
        """
        if isinstance(project_path, str):
            project_path = Path(project_path)
        
        self.project_path = project_path
        self.registry_path = self._get_registry_path()
        self._cache: Optional[Dict] = None
        self._cache_timestamp: Optional[float] = None
    
    def _get_registry_path(self) -> Path:
        """获取映射表文件路径"""
        storage_dir = StorageConfig.get_project_storage_dir(self.project_path)
        registry_dir = storage_dir / "registry"
        registry_dir.mkdir(parents=True, exist_ok=True)
        return registry_dir / "chapter_registry.json"
    
    # ==================== 查询接口 ====================
    
    def get_chapter_by_order(self, order: int) -> Optional[Dict]:
        """根据章节序号查询章节信息
        
        Args:
            order: 章节序号（1-based）
            
        Returns:
            章节信息字典，不存在返回 None
        """
        registry = self._load_registry()
        if not registry:
            return None
        
        chapters = registry.get("chapters", {})
        return chapters.get(str(order))
    
    def get_chapter_by_id(self, chapter_id: str) -> Optional[Dict]:
        """根据章节ID查询章节信息
        
        Args:
            chapter_id: 章节ID（如 chapter_00001）
            
        Returns:
            章节信息字典，不存在返回 None
        """
        registry = self._load_registry()
        if not registry:
            return None
        
        chapters = registry.get("chapters", {})
        for chapter in chapters.values():
            if chapter.get("chapter_id") == chapter_id:
                return chapter
        
        return None
    
    def get_chapter_by_db_id(self, db_id: str) -> Optional[Dict]:
        """根据数据库ID查询章节信息
        
        Args:
            db_id: 数据库ID（如 kXRYra）
            
        Returns:
            章节信息字典，不存在返回 None
        """
        registry = self._load_registry()
        if not registry:
            return None
        
        chapters = registry.get("chapters", {})
        for chapter in chapters.values():
            if chapter.get("db_id") == db_id:
                return chapter
        
        return None
    
    def get_chapters_by_volume(self, volume_id: str) -> List[Dict]:
        """根据卷ID查询章节列表
        
        Args:
            volume_id: 卷ID
            
        Returns:
            章节列表（按序号排序）
        """
        registry = self._load_registry()
        if not registry:
            return []
        
        chapters = registry.get("chapters", {})
        result = []
        
        for chapter in chapters.values():
            if chapter.get("volume_id") == volume_id:
                result.append(chapter)
        
        # 按序号排序
        result.sort(key=lambda x: x.get("order", 0))
        return result
    
    def get_all_chapters(self, sort_by: str = "order") -> List[Dict]:
        """获取所有章节
        
        Args:
            sort_by: 排序字段（order/created_at/updated_at）
            
        Returns:
            章节列表
        """
        registry = self._load_registry()
        if not registry:
            return []
        
        chapters = list(registry.get("chapters", {}).values())
        
        # 排序
        if sort_by == "order":
            chapters.sort(key=lambda x: x.get("order", 0))
        elif sort_by == "created_at":
            chapters.sort(key=lambda x: x.get("created_at", ""))
        elif sort_by == "updated_at":
            chapters.sort(key=lambda x: x.get("updated_at", ""), reverse=True)
        
        return chapters
    
    def get_total_chapters(self) -> int:
        """获取章节总数"""
        registry = self._load_registry()
        if not registry:
            return 0
        
        return registry.get("total_chapters", 0)
    
    def chapter_exists(self, order: int) -> bool:
        """检查章节是否存在
        
        Args:
            order: 章节序号
            
        Returns:
            是否存在
        """
        return self.get_chapter_by_order(order) is not None
    
    def get_chapter_range(self, start: int, end: int) -> List[Dict]:
        """获取指定范围的章节
        
        Args:
            start: 起始序号（包含）
            end: 结束序号（包含）
            
        Returns:
            章节列表
        """
        registry = self._load_registry()
        if not registry:
            return []
        
        chapters = registry.get("chapters", {})
        result = []
        
        for order in range(start, end + 1):
            chapter = chapters.get(str(order))
            if chapter:
                result.append(chapter)
        
        return result
    
    def get_last_chapter(self) -> Optional[Dict]:
        """获取最后一章"""
        total = self.get_total_chapters()
        if total == 0:
            return None
        
        return self.get_chapter_by_order(total)
    
    def get_next_order(self) -> int:
        """获取下一个可用的章节序号"""
        total = self.get_total_chapters()
        return total + 1
    
    # ==================== 修改接口 ====================
    
    def add_chapter(self, chapter_info: Dict) -> bool:
        """添加章节
        
        Args:
            chapter_info: 章节信息字典，必须包含：
                - order: 章节序号
                - chapter_id: 章节ID
                - title: 章节标题
                - file_path: 文件路径（相对于项目根目录）
                
        Returns:
            是否成功
        """
        try:
            # 验证必需字段
            required_fields = ["order", "chapter_id", "title", "file_path"]
            for field in required_fields:
                if field not in chapter_info:
                    logger.error(f"❌ 缺少必需字段: {field}")
                    return False
            
            registry = self._load_registry()
            if not registry:
                # 创建新的映射表
                registry = self._create_empty_registry()
            
            order = chapter_info["order"]
            
            # 检查是否已存在
            if str(order) in registry["chapters"]:
                logger.warning(f"⚠️ 章节已存在: order={order}")
                return False
            
            # 添加默认字段
            chapter_data = {
                "order": order,
                "chapter_id": chapter_info["chapter_id"],
                "db_id": chapter_info.get("db_id"),
                "title": chapter_info["title"],
                "file_path": chapter_info["file_path"],
                "l1_index_path": chapter_info.get("l1_index_path", f".novelai/indexes/l1_index/{chapter_info['chapter_id']}.json"),
                "word_count": chapter_info.get("word_count", 0),
                "has_content": chapter_info.get("has_content", False),
                "has_l1_index": chapter_info.get("has_l1_index", False),
                "created_at": chapter_info.get("created_at", datetime.now().isoformat()),
                "updated_at": chapter_info.get("updated_at", datetime.now().isoformat()),
                "volume_id": chapter_info.get("volume_id"),
                "volume_order": chapter_info.get("volume_order")
            }
            
            # 添加到映射表
            registry["chapters"][str(order)] = chapter_data
            registry["total_chapters"] = len(registry["chapters"])
            registry["last_updated"] = datetime.now().isoformat()
            
            # 保存
            self._save_registry(registry)
            
            logger.info(f"✅ 章节已添加到映射表: order={order}, title={chapter_info['title']}")
            return True
        
        except Exception as e:
            logger.error(f"❌ 添加章节失败: {e}", exc_info=True)
            return False
    
    def update_chapter(self, order: int, updates: Dict) -> bool:
        """更新章节信息
        
        Args:
            order: 章节序号
            updates: 要更新的字段
            
        Returns:
            是否成功
        """
        try:
            registry = self._load_registry()
            if not registry:
                logger.error("❌ 映射表不存在")
                return False
            
            chapters = registry.get("chapters", {})
            if str(order) not in chapters:
                logger.error(f"❌ 章节不存在: order={order}")
                return False
            
            # 更新字段
            chapter = chapters[str(order)]
            for key, value in updates.items():
                if key != "order":  # 不允许修改序号
                    chapter[key] = value
            
            # 更新时间戳
            chapter["updated_at"] = datetime.now().isoformat()
            registry["last_updated"] = datetime.now().isoformat()
            
            # 保存
            self._save_registry(registry)
            
            logger.info(f"✅ 章节已更新: order={order}")
            return True
        
        except Exception as e:
            logger.error(f"❌ 更新章节失败: {e}", exc_info=True)
            return False
    
    def delete_chapter(self, order: int) -> bool:
        """删除章节
        
        Args:
            order: 章节序号
            
        Returns:
            是否成功
        """
        try:
            registry = self._load_registry()
            if not registry:
                logger.error("❌ 映射表不存在")
                return False
            
            chapters = registry.get("chapters", {})
            if str(order) not in chapters:
                logger.error(f"❌ 章节不存在: order={order}")
                return False
            
            # 删除章节
            del chapters[str(order)]
            
            # 更新总数
            registry["total_chapters"] = len(chapters)
            registry["last_updated"] = datetime.now().isoformat()
            
            # 保存
            self._save_registry(registry)
            
            logger.info(f"✅ 章节已删除: order={order}")
            return True
        
        except Exception as e:
            logger.error(f"❌ 删除章节失败: {e}", exc_info=True)
            return False
    
    def reorder_chapters(self, old_order: int, new_order: int) -> bool:
        """重新排序章节
        
        Args:
            old_order: 旧序号
            new_order: 新序号
            
        Returns:
            是否成功
        """
        try:
            registry = self._load_registry()
            if not registry:
                logger.error("❌ 映射表不存在")
                return False
            
            chapters = registry.get("chapters", {})
            
            # 检查章节是否存在
            if str(old_order) not in chapters:
                logger.error(f"❌ 章节不存在: order={old_order}")
                return False
            
            # 获取要移动的章节
            chapter = chapters[str(old_order)]
            
            # 重新构建映射表
            new_chapters = {}
            
            if old_order < new_order:
                # 向后移动
                for order_str, ch in chapters.items():
                    order = int(order_str)
                    if order < old_order or order > new_order:
                        new_chapters[order_str] = ch
                    elif order == old_order:
                        continue  # 跳过，稍后添加
                    else:  # old_order < order <= new_order
                        ch["order"] = order - 1
                        new_chapters[str(order - 1)] = ch
                
                # 添加移动的章节
                chapter["order"] = new_order
                new_chapters[str(new_order)] = chapter
            
            else:
                # 向前移动
                for order_str, ch in chapters.items():
                    order = int(order_str)
                    if order < new_order or order > old_order:
                        new_chapters[order_str] = ch
                    elif order == old_order:
                        continue  # 跳过，稍后添加
                    else:  # new_order <= order < old_order
                        ch["order"] = order + 1
                        new_chapters[str(order + 1)] = ch
                
                # 添加移动的章节
                chapter["order"] = new_order
                new_chapters[str(new_order)] = chapter
            
            # 更新映射表
            registry["chapters"] = new_chapters
            registry["last_updated"] = datetime.now().isoformat()
            
            # 保存
            self._save_registry(registry)
            
            logger.info(f"✅ 章节已重新排序: {old_order} -> {new_order}")
            return True
        
        except Exception as e:
            logger.error(f"❌ 重新排序失败: {e}", exc_info=True)
            return False
    
    # ==================== 内部方法 ====================
    
    def _load_registry(self, use_cache: bool = True) -> Optional[Dict]:
        """加载映射表
        
        Args:
            use_cache: 是否使用缓存
            
        Returns:
            映射表数据，不存在返回 None
        """
        try:
            # 检查缓存
            if use_cache and self._cache is not None:
                # 检查文件是否被修改
                if self.registry_path.exists():
                    file_mtime = self.registry_path.stat().st_mtime
                    if self._cache_timestamp and file_mtime <= self._cache_timestamp:
                        return self._cache
            
            # 文件不存在
            if not self.registry_path.exists():
                logger.debug("📂 映射表文件不存在")
                return None
            
            # 读取文件
            with open(self.registry_path, 'r', encoding='utf-8') as f:
                registry = json.load(f)
            
            # 更新缓存
            self._cache = registry
            self._cache_timestamp = self.registry_path.stat().st_mtime
            
            logger.debug(f"📖 映射表已加载: {len(registry.get('chapters', {}))} 章")
            return registry
        
        except Exception as e:
            logger.error(f"❌ 加载映射表失败: {e}", exc_info=True)
            return None
    
    def _save_registry(self, registry: Dict) -> bool:
        """保存映射表
        
        Args:
            registry: 映射表数据
            
        Returns:
            是否成功
        """
        try:
            # 确保目录存在
            self.registry_path.parent.mkdir(parents=True, exist_ok=True)
            
            # 保存到临时文件
            temp_path = self.registry_path.with_suffix('.tmp')
            with open(temp_path, 'w', encoding='utf-8') as f:
                json.dump(registry, f, ensure_ascii=False, indent=2)
            
            # 原子性替换
            temp_path.replace(self.registry_path)
            
            # 更新缓存
            self._cache = registry
            self._cache_timestamp = self.registry_path.stat().st_mtime
            
            logger.debug(f"💾 映射表已保存: {len(registry.get('chapters', {}))} 章")
            return True
        
        except Exception as e:
            logger.error(f"❌ 保存映射表失败: {e}", exc_info=True)
            return False
    
    def _create_empty_registry(self) -> Dict:
        """创建空的映射表"""
        return {
            "version": self.VERSION,
            "work_id": "",
            "work_name": "",
            "last_updated": datetime.now().isoformat(),
            "total_chapters": 0,
            "chapters": {},
            "volumes": {}
        }
    
    def clear_cache(self):
        """清除缓存"""
        self._cache = None
        self._cache_timestamp = None
        logger.debug("🗑️ 映射表缓存已清除")
    
    def reload(self):
        """重新加载映射表（清除缓存后加载）"""
        self.clear_cache()
        return self._load_registry(use_cache=False)
    
    def exists(self) -> bool:
        """检查映射表是否存在"""
        return self.registry_path.exists()
    
    def get_registry_info(self) -> Dict:
        """获取映射表基本信息"""
        registry = self._load_registry()
        if not registry:
            return {
                "exists": False,
                "total_chapters": 0,
                "work_id": "",
                "work_name": "",
                "last_updated": ""
            }
        
        return {
            "exists": True,
            "total_chapters": registry.get("total_chapters", 0),
            "work_id": registry.get("work_id", ""),
            "work_name": registry.get("work_name", ""),
            "last_updated": registry.get("last_updated", ""),
            "version": registry.get("version", "")
        }

