"""
章节映射表构建器

从文件系统或数据库构建/重建章节映射表
"""

import re
from pathlib import Path
from typing import Dict, List, Optional
from datetime import datetime
from sqlalchemy.orm import Session

from app.core.logging_config import get_logger
from app.services.chapter.chapter_registry import ChapterRegistry
from app.services.summary.storage_config import StorageConfig

logger = get_logger(__name__)


class ChapterRegistryBuilder:
    """章节映射表构建器
    
    功能：
    1. 从文件系统扫描章节文件并构建映射表
    2. 从数据库同步章节信息
    3. 合并文件系统和数据库的数据
    4. 自动修复不一致的数据
    """
    
    def __init__(self, project_path: Path):
        """初始化
        
        Args:
            project_path: 项目路径
        """
        if isinstance(project_path, str):
            project_path = Path(project_path)
        
        self.project_path = project_path
        self.chapters_dir = project_path / "chapters"
        self.l1_index_dir = StorageConfig.get_l1_index_dir(project_path)
        self.registry = ChapterRegistry(project_path)
    
    def build_from_filesystem(self, work_id: str = "", work_name: str = "") -> Dict:
        """从文件系统构建映射表
        
        扫描 chapters/ 目录下的所有章节文件，提取信息并构建映射表
        
        Args:
            work_id: 作品ID
            work_name: 作品名称
            
        Returns:
            构建结果统计
        """
        logger.info("🔨 开始从文件系统构建章节映射表...")
        
        try:
            # 检查章节目录
            if not self.chapters_dir.exists():
                logger.warning(f"⚠️ 章节目录不存在: {self.chapters_dir}")
                return {
                    "success": False,
                    "error": "章节目录不存在",
                    "total_chapters": 0
                }
            
            # 扫描章节文件
            chapter_files = list(self.chapters_dir.glob("chapter_*.md"))
            logger.info(f"📂 找到 {len(chapter_files)} 个章节文件")
            
            if not chapter_files:
                logger.warning("⚠️ 没有找到章节文件")
                return {
                    "success": True,
                    "total_chapters": 0,
                    "added": 0,
                    "skipped": 0
                }
            
            # 创建新的映射表
            registry_data = {
                "version": ChapterRegistry.VERSION,
                "work_id": work_id,
                "work_name": work_name,
                "last_updated": datetime.now().isoformat(),
                "total_chapters": 0,
                "chapters": {},
                "volumes": {}
            }
            
            added = 0
            skipped = 0
            current_order = 1  # 🔥 从1开始顺序分配
            
            # 🔥 处理每个章节文件（按文件名排序后顺序分配序号）
            for file_path in sorted(chapter_files):
                try:
                    # 🔥 提取章节信息，显式分配 order
                    chapter_info = self._extract_chapter_info(file_path, assigned_order=current_order)
                    
                    if not chapter_info:
                        logger.warning(f"⚠️ 无法提取章节信息: {file_path.name}")
                        skipped += 1
                        continue
                    
                    # 添加到映射表
                    order = chapter_info["order"]
                    registry_data["chapters"][str(order)] = chapter_info
                    added += 1
                    current_order += 1  # 🔥 递增序号
                    
                    logger.debug(f"✅ 已添加: order={order}, title={chapter_info['title']}")
                
                except Exception as e:
                    logger.error(f"❌ 处理章节文件失败: {file_path.name}, {e}")
                    skipped += 1
            
            # 更新总数
            registry_data["total_chapters"] = len(registry_data["chapters"])
            
            # 保存映射表
            self.registry._save_registry(registry_data)
            
            logger.info(f"✅ 映射表构建完成: 添加 {added} 章, 跳过 {skipped} 章")
            
            return {
                "success": True,
                "total_chapters": registry_data["total_chapters"],
                "added": added,
                "skipped": skipped
            }
        
        except Exception as e:
            logger.error(f"❌ 构建映射表失败: {e}", exc_info=True)
            return {
                "success": False,
                "error": str(e),
                "total_chapters": 0
            }
    
    def sync_from_database(self, db: Session, work_id: str) -> Dict:
        """从数据库同步章节信息
        
        将数据库中的章节信息同步到映射表
        
        Args:
            db: 数据库会话
            work_id: 作品ID
            
        Returns:
            同步结果统计
        """
        logger.info("🔄 开始从数据库同步章节信息...")
        
        try:
            from app.models import Chapter
            
            # 查询数据库中的章节
            chapters = db.query(Chapter).filter(
                Chapter.work_id == work_id
            ).order_by(Chapter.order).all()
            
            logger.info(f"📊 数据库中有 {len(chapters)} 个章节")
            
            if not chapters:
                logger.warning("⚠️ 数据库中没有章节")
                return {
                    "success": True,
                    "total_chapters": 0,
                    "synced": 0,
                    "skipped": 0
                }
            
            # 加载现有映射表
            registry_data = self.registry._load_registry()
            if not registry_data:
                # 创建新的映射表
                registry_data = self.registry._create_empty_registry()
                registry_data["work_id"] = work_id
            
            synced = 0
            skipped = 0
            
            # 同步每个章节
            for chapter in chapters:
                try:
                    order = chapter.order
                    
                    # 检查映射表中是否已存在
                    existing = registry_data["chapters"].get(str(order))
                    
                    if existing:
                        # 更新数据库ID
                        existing["db_id"] = chapter.id
                        existing["title"] = chapter.title or existing.get("title", "")
                        existing["word_count"] = chapter.word_count or existing.get("word_count", 0)
                        existing["updated_at"] = chapter.updated_at.isoformat() if chapter.updated_at else existing.get("updated_at")
                        synced += 1
                    else:
                        # 添加新章节
                        chapter_info = {
                            "order": order,
                            "chapter_id": f"chapter_{order:05d}",
                            "db_id": chapter.id,
                            "title": chapter.title or f"第 {order} 章",
                            "file_path": f"chapters/chapter_{order:05d}.md",
                            "l1_index_path": f".novelai/indexes/l1_index/chapter_{order:05d}.json",
                            "word_count": chapter.word_count or 0,
                            "has_content": bool(chapter.content),
                            "has_l1_index": False,
                            "created_at": chapter.created_at.isoformat() if chapter.created_at else datetime.now().isoformat(),
                            "updated_at": chapter.updated_at.isoformat() if chapter.updated_at else datetime.now().isoformat(),
                            "volume_id": chapter.volume_id,
                            "volume_order": chapter.order_in_volume
                        }
                        registry_data["chapters"][str(order)] = chapter_info
                        synced += 1
                
                except Exception as e:
                    logger.error(f"❌ 同步章节失败: order={chapter.order}, {e}")
                    skipped += 1
            
            # 更新总数
            registry_data["total_chapters"] = len(registry_data["chapters"])
            registry_data["last_updated"] = datetime.now().isoformat()
            
            # 保存映射表
            self.registry._save_registry(registry_data)
            
            logger.info(f"✅ 数据库同步完成: 同步 {synced} 章, 跳过 {skipped} 章")
            
            return {
                "success": True,
                "total_chapters": registry_data["total_chapters"],
                "synced": synced,
                "skipped": skipped
            }
        
        except Exception as e:
            logger.error(f"❌ 数据库同步失败: {e}", exc_info=True)
            return {
                "success": False,
                "error": str(e),
                "total_chapters": 0
            }
    
    def rebuild_registry(self, work_id: str = "", work_name: str = "", db: Optional[Session] = None) -> Dict:
        """重建映射表
        
        完全重建映射表，合并文件系统和数据库的数据
        
        Args:
            work_id: 作品ID
            work_name: 作品名称
            db: 数据库会话（可选）
            
        Returns:
            重建结果统计
        """
        logger.info("🔨 开始重建章节映射表...")
        
        try:
            # 1. 从文件系统构建
            fs_result = self.build_from_filesystem(work_id, work_name)
            
            if not fs_result["success"]:
                return fs_result
            
            # 2. 如果提供了数据库会话，同步数据库信息
            if db and work_id:
                db_result = self.sync_from_database(db, work_id)
                
                if not db_result["success"]:
                    logger.warning(f"⚠️ 数据库同步失败: {db_result.get('error')}")
            
            # 3. 检查L1索引
            self._check_l1_indexes()
            
            logger.info("✅ 映射表重建完成")
            
            return {
                "success": True,
                "total_chapters": self.registry.get_total_chapters(),
                "filesystem_added": fs_result.get("added", 0),
                "database_synced": db_result.get("synced", 0) if db else 0
            }
        
        except Exception as e:
            logger.error(f"❌ 重建映射表失败: {e}", exc_info=True)
            return {
                "success": False,
                "error": str(e),
                "total_chapters": 0
            }
    
    def update_chapter_from_file(self, order: int) -> bool:
        """从文件更新单个章节的信息
        
        Args:
            order: 章节序号
            
        Returns:
            是否成功
        """
        try:
            # 获取章节信息
            chapter = self.registry.get_chapter_by_order(order)
            if not chapter:
                logger.error(f"❌ 章节不存在: order={order}")
                return False
            
            # 获取文件路径
            file_path = self.project_path / chapter["file_path"]
            if not file_path.exists():
                logger.error(f"❌ 章节文件不存在: {file_path}")
                return False
            
            # 提取最新信息
            new_info = self._extract_chapter_info(file_path)
            if not new_info:
                logger.error(f"❌ 无法提取章节信息: {file_path}")
                return False
            
            # 更新映射表
            updates = {
                "title": new_info["title"],
                "word_count": new_info["word_count"],
                "has_content": new_info["has_content"],
                "updated_at": datetime.now().isoformat()
            }
            
            return self.registry.update_chapter(order, updates)
        
        except Exception as e:
            logger.error(f"❌ 更新章节失败: {e}", exc_info=True)
            return False
    
    # ==================== 内部方法 ====================
    
    def _extract_chapter_info(self, file_path: Path, assigned_order: int = None) -> Optional[Dict]:
        """从章节文件提取信息
        
        🔥 核心原则：order 独立维护，不依赖文件名！
        
        Args:
            file_path: 章节文件路径
            assigned_order: 指定的序号（如果不指定，则是新文件，使用下一个可用序号）
            
        Returns:
            章节信息字典，提取失败返回 None
        """
        try:
            filename = file_path.stem  # 不带扩展名
            
            # 🔥 从文件名只提取 chapter_id（用于标识和索引文件命名）
            # 不再从文件名提取 order！
            import re
            match = re.match(r'chapter_(\d+)', filename)
            if match:
                # 从文件名提取 chapter_id（只用于索引文件命名）
                file_chapter_num = match.group(1)
                chapter_id = f"chapter_{file_chapter_num.zfill(5)}"
            else:
                # 无法识别的文件名格式，生成随机 ID
                import uuid
                chapter_id = f"chapter_{uuid.uuid4().hex[:8]}"
                logger.warning(f"⚠️ 无法从文件名提取章节ID，使用随机ID: {chapter_id}")
            
            # 🔥 确定 order：
            # 1. 如果指定了 assigned_order，使用它
            # 2. 否则尝试从现有映射表查找（通过 chapter_id）
            # 3. 如果都没有，使用下一个可用序号
            if assigned_order is not None:
                order = assigned_order
                logger.debug(f"📋 使用指定序号: order={order}")
            else:
                # 尝试从现有映射表查找
                existing = self.registry.get_chapter_by_id(chapter_id)
                if existing:
                    order = existing.get("order")
                    logger.debug(f"📋 从映射表获取序号: chapter_id={chapter_id} -> order={order}")
                else:
                    # 新文件，使用下一个可用序号
                    order = self.registry.get_next_order()
                    logger.info(f"📋 分配新序号: order={order} -> {chapter_id}")
            
            # 读取文件内容
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            # 提取标题（第一行的 # 标题）
            title = self._extract_title(content)
            
            # 计算字数
            word_count = len(content.strip())
            
            # 检查L1索引是否存在
            l1_index_path = self.l1_index_dir / f"{chapter_id}.json"
            has_l1_index = l1_index_path.exists()
            
            # 获取文件时间
            stat = file_path.stat()
            created_at = datetime.fromtimestamp(stat.st_ctime).isoformat()
            updated_at = datetime.fromtimestamp(stat.st_mtime).isoformat()
            
            return {
                "order": order,
                "chapter_id": chapter_id,
                "db_id": None,  # 需要从数据库同步
                "title": title,
                "file_path": f"chapters/{file_path.name}",
                "l1_index_path": f".novelai/indexes/l1_index/{chapter_id}.json",
                "word_count": word_count,
                "has_content": bool(content.strip()),
                "has_l1_index": has_l1_index,
                "created_at": created_at,
                "updated_at": updated_at,
                "volume_id": None,  # 需要从数据库同步
                "volume_order": None
            }
        
        except Exception as e:
            logger.error(f"❌ 提取章节信息失败: {file_path.name}, {e}")
            return None
    
    def _extract_title(self, content: str) -> str:
        """从内容中提取标题
        
        Args:
            content: 章节内容
            
        Returns:
            章节标题
        """
        if not content:
            return "未知章节"
        
        lines = content.split('\n')
        for line in lines:
            line = line.strip()
            if line.startswith('# '):
                return line[2:].strip()
        
        return "未知章节"
    
    def _check_l1_indexes(self):
        """检查并更新L1索引状态"""
        try:
            all_chapters = self.registry.get_all_chapters()
            
            for chapter in all_chapters:
                order = chapter["order"]
                chapter_id = chapter["chapter_id"]
                
                # 检查L1索引文件
                l1_index_path = self.l1_index_dir / f"{chapter_id}.json"
                has_l1_index = l1_index_path.exists()
                
                # 更新状态
                if chapter.get("has_l1_index") != has_l1_index:
                    self.registry.update_chapter(order, {"has_l1_index": has_l1_index})
            
            logger.debug("✅ L1索引状态已更新")
        
        except Exception as e:
            logger.error(f"❌ 检查L1索引失败: {e}")

