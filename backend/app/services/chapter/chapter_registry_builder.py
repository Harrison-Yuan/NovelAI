"""
章节映射表构建器

负责从文件系统扫描章节文件，提取章节信息并构建映射表。
"""

import re
from typing import Dict, Optional, List
from pathlib import Path
from datetime import datetime

from app.core.logging_config import get_logger
from app.services.chapter.chapter_registry import ChapterRegistry

logger = get_logger(__name__)


class ChapterRegistryBuilder:
    """章节映射表构建器
    
    功能：
    1. 从文件系统构建映射表
    2. 从数据库同步信息
    3. 提取章节元数据
    """
    
    def __init__(self, project_path: Path):
        """初始化
        
        Args:
            project_path: 项目路径
        """
        self.project_path = project_path
        self.chapters_dir = project_path / "chapters"
        self.registry = ChapterRegistry(project_path)
        self.l1_index_dir = project_path / ".novelai" / "indexes" / "l1_index"
    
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
            
            logger.info(f"✅ 构建完成: added={added}, skipped={skipped}, total={registry_data['total_chapters']}")
            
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
    
    def rebuild_registry(self, work_id: str = "", work_name: str = "", db=None) -> Dict:
        """重建映射表
        
        从文件系统和数据库完全重建映射表
        
        Args:
            work_id: 作品ID
            work_name: 作品名称
            db: 数据库会话（可选）
            
        Returns:
            重建结果
        """
        logger.info("🔄 开始重建章节映射表...")
        
        try:
            # 1. 从文件系统构建
            fs_result = self.build_from_filesystem(work_id, work_name)
            
            if not fs_result["success"]:
                return fs_result
            
            # 2. 如果提供了数据库会话，同步数据库信息
            if db and work_id:
                logger.info("🔄 同步数据库信息...")
                self.sync_from_database(db, work_id)
            
            # 3. 重建 Kuzu 索引
            self._rebuild_kuzu_indexes()
            
            return fs_result
        
        except Exception as e:
            logger.error(f"❌ 重建映射表失败: {e}", exc_info=True)
            return {
                "success": False,
                "error": str(e),
                "total_chapters": 0
            }
    
    def sync_from_database(self, db, work_id: str) -> Dict:
        """从数据库同步信息到映射表
        
        Args:
            db: 数据库会话
            work_id: 作品ID
            
        Returns:
            同步结果
        """
        try:
            from app.models import Chapter as ChapterModel, Volume, Work
            
            # 获取作品的所有章节
            chapters = db.query(ChapterModel).filter(
                ChapterModel.work_id == work_id
            ).order_by(ChapterModel.order).all()
            
            if not chapters:
                logger.warning(f"⚠️ 数据库中没有章节记录: work_id={work_id}")
                return {"success": True, "total_chapters": 0, "updated": 0}
            
            # 获取当前的映射表
            registry = self.registry._load_registry()
            if not registry:
                logger.warning("⚠️ 映射表不存在，跳过数据库同步")
                return {"success": False, "error": "映射表不存在"}
            
            updated = 0
            
            for chapter in chapters:
                order = chapter.order
                chapter_id = f"chapter_{order:05d}"
                
                if str(order) in registry["chapters"]:
                    # 更新已有条目
                    entry = registry["chapters"][str(order)]
                    entry["db_id"] = chapter.id
                    entry["title"] = chapter.title or entry.get("title", "")
                    entry["word_count"] = chapter.word_count or entry.get("word_count", 0)
                    entry["has_content"] = chapter.content is not None and len(chapter.content) > 0
                else:
                    # 添加新条目
                    registry["chapters"][str(order)] = {
                        "order": order,
                        "chapter_id": chapter_id,
                        "db_id": chapter.id,
                        "title": chapter.title or f"第{order}章",
                        "file_path": f"chapters/{chapter_id}.md",
                        "l1_index_path": f".novelai/indexes/l1_index/{chapter_id}.json",
                        "word_count": chapter.word_count or 0,
                        "has_content": chapter.content is not None and len(chapter.content) > 0,
                        "created_at": datetime.now().isoformat(),
                        "updated_at": datetime.now().isoformat(),
                    }
                
                updated += 1
            
            # 更新总数
            registry["total_chapters"] = len(registry["chapters"])
            registry["last_updated"] = datetime.now().isoformat()
            
            # 保存
            self.registry._save_registry(registry)
            
            logger.info(f"✅ 数据库同步完成: updated={updated}, total={registry['total_chapters']}")
            
            return {
                "success": True,
                "total_chapters": registry["total_chapters"],
                "updated": updated
            }
        
        except Exception as e:
            logger.error(f"❌ 数据库同步失败: {e}", exc_info=True)
            return {
                "success": False,
                "error": str(e),
                "total_chapters": 0
            }
    
    def sync_chapter_from_file(self, file_path: Path) -> bool:
        """把单个章节文件同步进映射表：缺条目则登记，有条目则刷新（upsert）。

        🔥 为什么必须是 upsert 而不是 update：ChapterRegistry.update_chapter 在
        条目不存在时只会 return False（不创建）。章节第一次由 write_file 落盘时
        映射表里还没有它，于是"同步"静默失败、这一章始终不在 registry 里，
        随后所有按 order 取章节的工具（extract_chapter_l1 / deslop_chapter /
        update_story_state）一律报「章节不存在: order=N」，agent 任务在那一轮中断。
        实测两次复现，且 registry 条目要等到后续一次全量提取才被补上（晚 7 分钟）。

        Returns:
            是否同步成功（调用方必须判返回值——忽略它会打出假的"已同步"日志）
        """
        info = self._extract_chapter_info(file_path)
        if not info:
            logger.warning(f"⚠️ 无法从文件提取章节信息，映射表未同步: {file_path}")
            return False

        order = info["order"]
        # 🔥 文件名解析不出序号时 _extract_chapter_info 会把 order 兜底成 0：
        # 直接登记会让所有这类文件塌进同一个 "0" 条目（互相覆盖、且按真实 order 永远查不到）。
        # 与 l1_coverage.list_chapter_files 同一立场——解析不出序号的文件不认作章节。
        if order <= 0:
            logger.warning(f"⚠️ 文件名无有效章节序号，映射表未同步: {file_path.name}")
            return False

        if self.registry.chapter_exists(order):
            # created_at 不覆盖：它是章节的真实创建时间，只登记一次
            updates = {k: v for k, v in info.items() if k not in ("order", "created_at")}
            return self.registry.update_chapter(order, updates)
        return self.registry.add_chapter(info)

    def _extract_chapter_info(self, file_path: Path, assigned_order: int = None) -> Optional[Dict]:
        """从章节文件提取信息
        
        Args:
            file_path: 章节文件路径
            assigned_order: 显式分配的章节序号（可选）
            
        Returns:
            章节信息字典
        """
        try:
            # 从文件名提取ID
            filename = file_path.stem
            filename_parts = filename.split('_', 2)
            
            if len(filename_parts) < 2:
                logger.warning(f"文件名格式无效: {filename}")
                return None
            
            chapter_id = filename  # 完整ID: chapter_001 或 chapter_001_标题
            file_order = int(filename_parts[1]) if filename_parts[1].isdigit() else 0
            
            # 使用显式分配的序号（优先）
            order = assigned_order if assigned_order is not None else file_order
            
            # 读取文件内容
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            # 提取标题
            title = self._extract_title(content) or f"第{order}章"
            
            # 生成 L1 索引路径
            l1_index_path = self.l1_index_dir / f"{chapter_id}.json"
            
            # 计算字数
            word_count = len(content)
            
            # L1 索引状态（以文件系统为准）
            has_l1_index = l1_index_path.exists()
            
            return {
                "order": order,
                "chapter_id": chapter_id,
                "title": title,
                "file_path": f"chapters/{filename}.md",
                "l1_index_path": str(l1_index_path.relative_to(self.project_path)),
                "word_count": word_count,
                "has_content": word_count > 0,
                "has_l1_index": has_l1_index,  # 以文件系统为准
                "created_at": datetime.now().isoformat(),
                "updated_at": datetime.now().isoformat(),
            }
        
        except Exception as e:
            logger.error(f"提取章节信息失败: {file_path}, {e}")
            return None
    
    def _extract_title(self, content: str) -> Optional[str]:
        """从 Markdown 内容中提取标题
        
        Args:
            content: 章节内容
            
        Returns:
            标题，提取失败返回 None
        """
        lines = content.split('\n')
        for line in lines:
            line = line.strip()
            if line.startswith('# '):
                return line[2:].strip()
        
        return None
