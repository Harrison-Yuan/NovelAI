"""
章节映射表同步工具

提供自动同步和监听功能
"""

from pathlib import Path
from typing import Optional
from sqlalchemy.orm import Session

from app.core.logging_config import get_logger
from app.services.chapter.chapter_registry import ChapterRegistry
from app.services.chapter.chapter_registry_builder import ChapterRegistryBuilder
from app.services.chapter.chapter_registry_validator import ChapterRegistryValidator

logger = get_logger(__name__)


class ChapterRegistrySync:
    """章节映射表同步工具
    
    功能：
    1. 自动同步文件系统和数据库
    2. 检测并修复不一致
    3. 提供增量更新
    """
    
    def __init__(self, project_path: Path):
        """初始化
        
        Args:
            project_path: 项目路径
        """
        if isinstance(project_path, str):
            project_path = Path(project_path)
        
        self.project_path = project_path
        self.registry = ChapterRegistry(project_path)
        self.builder = ChapterRegistryBuilder(project_path)
        self.validator = ChapterRegistryValidator(project_path)

    def _prune_missing_entries(self) -> int:
        """🔥 清理 registry 中文件不存在的条目"""
        import json
        registry_path = self.project_path / ".novelai" / "registry" / "chapter_registry.json"
        if not registry_path.exists():
            return 0

        with open(registry_path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        chapters = data.get("chapters", {})
        before = len(chapters)
        chapters_dir = self.project_path / "chapters"

        keys_to_delete = []
        for key, ch in chapters.items():
            file_path = ch.get("file_path", "")
            md = self.project_path / file_path if file_path else chapters_dir / f"chapter_{int(key):05d}.md"
            if not md.exists():
                keys_to_delete.append(key)

        for key in keys_to_delete:
            del chapters[key]

        if keys_to_delete:
            data["chapters"] = chapters
            data["total_chapters"] = len(chapters)
            data["last_updated"] = __import__("datetime").datetime.now().isoformat()
            with open(registry_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)

        return len(keys_to_delete)
    
    def auto_sync(self, work_id: str = "", work_name: str = "", db: Optional[Session] = None) -> dict:
        """自动同步
        
        智能检测并同步文件系统和数据库的变化
        
        Args:
            work_id: 作品ID
            work_name: 作品名称
            db: 数据库会话（可选）
            
        Returns:
            同步结果
        """
        logger.info("🔄 开始自动同步章节映射表...")
        
        try:
            # 1. 检查映射表是否存在
            if not self.registry.exists():
                logger.info("📝 映射表不存在，开始构建...")
                result = self.builder.rebuild_registry(work_id, work_name, db)
                return {
                    "action": "rebuild",
                    "success": result["success"],
                    "total_chapters": result.get("total_chapters", 0)
                }
            
            # 2. 验证映射表
            validation = self.validator.validate_all()
            
            # 3. 如果有严重错误，重建映射表
            if not validation["valid"]:
                logger.warning("⚠️ 映射表验证失败，开始重建...")
                result = self.builder.rebuild_registry(work_id, work_name, db)
                return {
                    "action": "rebuild",
                    "success": result["success"],
                    "total_chapters": result.get("total_chapters", 0),
                    "reason": "validation_failed"
                }
            
            # 4. 检查孤立文件
            orphans = self.validator.check_orphan_files()
            if orphans:
                logger.info(f"📂 发现 {len(orphans)} 个孤立文件，开始同步...")
                self._sync_orphan_files(orphans)
            
            # 5. 检查缺失文件
            missing = self.validator.check_missing_files()
            if missing:
                logger.warning(f"⚠️ 发现 {len(missing)} 个缺失文件")

            # 🔥 清理 registry 中文件不存在的条目（防止 total_chapters 膨胀）
            cleaned = self._prune_missing_entries()
            if cleaned > 0:
                logger.info(f"🧹 清理了 {cleaned} 个文件系统中已不存在的 registry 条目")
            
            # 6. 如果提供了数据库会话，同步数据库
            if db and work_id:
                logger.info("🔄 同步数据库信息...")
                self.builder.sync_from_database(db, work_id)
            
            # 7. 更新L1索引状态
            self.builder._check_l1_indexes()
            
            logger.info("✅ 自动同步完成")
            
            return {
                "action": "sync",
                "success": True,
                "total_chapters": self.registry.get_total_chapters(),
                "orphans_found": len(orphans),
                "missing_files": len(missing)
            }
        
        except Exception as e:
            logger.error(f"❌ 自动同步失败: {e}", exc_info=True)
            return {
                "action": "sync",
                "success": False,
                "error": str(e)
            }
    
    def sync_single_chapter(self, order: int) -> bool:
        """同步单个章节
        
        Args:
            order: 章节序号
            
        Returns:
            是否成功
        """
        try:
            logger.info(f"🔄 同步章节: order={order}")
            
            # 从文件更新章节信息
            success = self.builder.update_chapter_from_file(order)
            
            if success:
                logger.info(f"✅ 章节同步完成: order={order}")
            else:
                logger.error(f"❌ 章节同步失败: order={order}")
            
            return success
        
        except Exception as e:
            logger.error(f"❌ 同步章节失败: {e}", exc_info=True)
            return False
    
    def fix_inconsistencies(self) -> dict:
        """修复不一致
        
        Returns:
            修复结果
        """
        logger.info("🔧 开始修复不一致...")
        
        result = {
            "success": True,
            "fixed": [],
            "failed": []
        }
        
        try:
            # 1. 检查缺失文件
            missing_files = self.validator.check_missing_files()
            for order in missing_files:
                logger.warning(f"⚠️ 章节文件缺失: order={order}")
                result["failed"].append({
                    "order": order,
                    "issue": "missing_file",
                    "action": "需要手动恢复文件"
                })
            
            # 2. 同步孤立文件
            orphans = self.validator.check_orphan_files()
            if orphans:
                logger.info(f"🔧 修复 {len(orphans)} 个孤立文件...")
                fixed_count = self._sync_orphan_files(orphans)
                result["fixed"].append({
                    "issue": "orphan_files",
                    "count": fixed_count
                })
            
            # 3. 更新L1索引状态
            self.builder._check_l1_indexes()
            result["fixed"].append({
                "issue": "l1_index_status",
                "action": "已更新"
            })
            
            logger.info(f"✅ 修复完成: 修复 {len(result['fixed'])} 项, 失败 {len(result['failed'])} 项")
            
            return result
        
        except Exception as e:
            logger.error(f"❌ 修复失败: {e}", exc_info=True)
            result["success"] = False
            result["error"] = str(e)
            return result
    
    def _sync_orphan_files(self, orphan_files: list) -> int:
        """同步孤立文件
        
        Args:
            orphan_files: 孤立文件列表
            
        Returns:
            成功同步的数量
        """
        fixed_count = 0
        
        for filename in orphan_files:
            try:
                file_path = self.project_path / "chapters" / filename
                
                # 提取章节信息
                chapter_info = self.builder._extract_chapter_info(file_path)
                
                if chapter_info:
                    # 添加到映射表
                    success = self.registry.add_chapter(chapter_info)
                    if success:
                        fixed_count += 1
                        logger.info(f"✅ 已添加孤立文件: {filename}")
                    else:
                        logger.warning(f"⚠️ 添加孤立文件失败: {filename}")
                else:
                    logger.warning(f"⚠️ 无法提取章节信息: {filename}")
            
            except Exception as e:
                logger.error(f"❌ 处理孤立文件失败: {filename}, {e}")
        
        return fixed_count
    
    def get_sync_status(self) -> dict:
        """获取同步状态
        
        Returns:
            同步状态信息
        """
        try:
            validation = self.validator.validate_all()
            
            return {
                "registry_exists": self.registry.exists(),
                "is_valid": validation["valid"],
                "total_chapters": self.registry.get_total_chapters(),
                "errors": len(validation.get("errors", [])),
                "warnings": len(validation.get("warnings", [])),
                "statistics": validation.get("statistics", {}),
                "needs_sync": not validation["valid"] or len(validation.get("warnings", [])) > 0
            }
        
        except Exception as e:
            logger.error(f"❌ 获取同步状态失败: {e}")
            return {
                "registry_exists": False,
                "is_valid": False,
                "error": str(e)
            }

