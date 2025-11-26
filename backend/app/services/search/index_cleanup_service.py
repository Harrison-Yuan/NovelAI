"""
索引数据一致性检查和自动清理服务

功能：
1. 检查索引数据与数据库的一致性
2. 自动清理孤立的索引数据
3. 定期执行清理任务
4. 提供手动清理接口

触发时机：
- 应用启动时：检查并清理孤立索引
- 定期任务：每天凌晨3点执行
- 删除操作后：立即清理相关索引
- 手动触发：管理员可手动执行
"""
import asyncio
from typing import List, Dict, Any, Optional
from datetime import datetime
from sqlalchemy.orm import Session
from sqlalchemy import select

from app.core.logging_config import get_logger
from app.models import Work, Chapter, Character
from app.services.search.faiss_local_search import FaissLocalSearch

logger = get_logger(__name__)


class IndexCleanupService:
    """索引清理服务"""
    
    def __init__(self, db: Session, faiss_search: FaissLocalSearch):
        self.db = db
        self.faiss_search = faiss_search
        self._cleanup_task: Optional[asyncio.Task] = None
    
    async def start_periodic_cleanup(self):
        """启动定期清理任务（每天凌晨3点）"""
        if self._cleanup_task and not self._cleanup_task.done():
            logger.warning("定期清理任务已在运行")
            return
        
        self._cleanup_task = asyncio.create_task(self._periodic_cleanup_loop())
        logger.info("✅ 索引定期清理任务已启动")
    
    async def stop_periodic_cleanup(self):
        """停止定期清理任务"""
        if self._cleanup_task:
            self._cleanup_task.cancel()
            try:
                await self._cleanup_task
            except asyncio.CancelledError:
                pass
            logger.info("✅ 索引定期清理任务已停止")
    
    async def _periodic_cleanup_loop(self):
        """定期清理循环（每天凌晨3点）"""
        while True:
            try:
                # 计算到凌晨3点的等待时间
                now = datetime.now()
                next_run = now.replace(hour=3, minute=0, second=0, microsecond=0)
                if next_run <= now:
                    # 如果已经过了今天凌晨3点，设置为明天凌晨3点
                    from datetime import timedelta
                    next_run += timedelta(days=1)
                
                wait_seconds = (next_run - now).total_seconds()
                logger.info(f"下次索引清理时间: {next_run}, 等待 {wait_seconds/3600:.1f} 小时")
                
                await asyncio.sleep(wait_seconds)
                
                # 执行清理
                logger.info("🔄 开始定期索引清理...")
                await self.cleanup_all()
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"定期清理任务出错: {str(e)}", exc_info=True)
                # 出错后等待1小时再重试
                await asyncio.sleep(3600)
    
    async def cleanup_all(self) -> Dict[str, Any]:
        """
        完整的索引清理
        
        检查并清理：
        1. 孤立的章节索引（章节已删除）
        2. 孤立的作品索引（作品已删除）
        3. 孤立的角色索引（角色已删除）
        
        Returns:
            清理统计信息
        """
        logger.info("🔍 开始完整索引清理检查...")
        
        stats = {
            "start_time": datetime.now().isoformat(),
            "orphan_chapters": 0,
            "orphan_works": 0,
            "orphan_characters": 0,
            "total_cleaned": 0,
            "errors": []
        }
        
        try:
            # 1. 清理孤立的章节索引
            orphan_chapters = await self.cleanup_orphan_chapter_indexes()
            stats["orphan_chapters"] = orphan_chapters
            
            # 2. 清理孤立的作品索引
            orphan_works = await self.cleanup_orphan_work_indexes()
            stats["orphan_works"] = orphan_works
            
            # 3. 清理孤立的角色索引（如果有角色索引）
            # orphan_characters = await self.cleanup_orphan_character_indexes()
            # stats["orphan_characters"] = orphan_characters
            
            stats["total_cleaned"] = orphan_chapters + orphan_works
            stats["end_time"] = datetime.now().isoformat()
            
            logger.info(
                f"✅ 索引清理完成：\n"
                f"   孤立章节索引: {orphan_chapters} 个\n"
                f"   孤立作品索引: {orphan_works} 个\n"
                f"   总计清理: {stats['total_cleaned']} 个"
            )
            
        except Exception as e:
            logger.error(f"❌ 索引清理失败: {str(e)}", exc_info=True)
            stats["errors"].append(str(e))
        
        return stats
    
    async def cleanup_orphan_chapter_indexes(self) -> int:
        """
        清理孤立的章节索引
        
        策略：
        1. 获取 Faiss 中所有章节ID
        2. 检查数据库中是否存在
        3. 删除不存在的章节索引
        
        Returns:
            清理的索引数量
        """
        logger.info("🔍 检查孤立的章节索引...")
        
        try:
            # 获取 Faiss 中所有章节ID
            indexed_chapter_ids = await self.faiss_search.get_all_content_ids()
            
            if not indexed_chapter_ids:
                logger.info("   Faiss 中没有章节索引")
                return 0
            
            logger.info(f"   Faiss 中共有 {len(indexed_chapter_ids)} 个章节索引")
            
            # 获取数据库中所有章节ID
            db_chapter_ids = set(
                row[0] for row in 
                self.db.query(Chapter.id).all()
            )
            
            logger.info(f"   数据库中共有 {len(db_chapter_ids)} 个章节")
            
            # 找出孤立的索引（在 Faiss 中但不在数据库中）
            orphan_ids = [
                cid for cid in indexed_chapter_ids 
                if cid not in db_chapter_ids
            ]
            
            if not orphan_ids:
                logger.info("   ✅ 没有发现孤立的章节索引")
                return 0
            
            logger.warning(f"   ⚠️  发现 {len(orphan_ids)} 个孤立的章节索引")
            
            # 批量删除孤立索引
            cleaned_count = 0
            for chapter_id in orphan_ids:
                try:
                    await self.faiss_search.delete_content(chapter_id)
                    cleaned_count += 1
                    logger.debug(f"      删除孤立索引: {chapter_id}")
                except Exception as e:
                    logger.error(f"      删除索引失败 {chapter_id}: {str(e)}")
            
            logger.info(f"   ✅ 清理完成：删除 {cleaned_count} 个孤立章节索引")
            return cleaned_count
            
        except Exception as e:
            logger.error(f"清理孤立章节索引失败: {str(e)}", exc_info=True)
            return 0
    
    async def cleanup_orphan_work_indexes(self) -> int:
        """
        清理孤立的作品索引
        
        策略：
        1. 获取所有章节索引的 work_id
        2. 检查作品是否存在
        3. 删除不存在作品的所有章节索引
        
        Returns:
            清理的索引数量
        """
        logger.info("🔍 检查孤立的作品索引...")
        
        try:
            # 获取所有章节索引
            indexed_chapter_ids = await self.faiss_search.get_all_content_ids()
            
            if not indexed_chapter_ids:
                return 0
            
            # 获取每个章节的 work_id（从数据库）
            work_chapter_map: Dict[str, List[str]] = {}
            
            for chapter_id in indexed_chapter_ids:
                chapter = self.db.query(Chapter).filter(Chapter.id == chapter_id).first()
                if chapter:
                    work_id = chapter.work_id
                    if work_id not in work_chapter_map:
                        work_chapter_map[work_id] = []
                    work_chapter_map[work_id].append(chapter_id)
            
            # 检查每个作品是否存在
            db_work_ids = set(
                row[0] for row in 
                self.db.query(Work.id).all()
            )
            
            # 找出不存在的作品
            orphan_work_ids = [
                work_id for work_id in work_chapter_map.keys()
                if work_id not in db_work_ids
            ]
            
            if not orphan_work_ids:
                logger.info("   ✅ 没有发现孤立的作品索引")
                return 0
            
            logger.warning(f"   ⚠️  发现 {len(orphan_work_ids)} 个孤立的作品")
            
            # 删除这些作品的所有章节索引
            cleaned_count = 0
            for work_id in orphan_work_ids:
                chapter_ids = work_chapter_map[work_id]
                logger.info(f"      清理作品 {work_id} 的 {len(chapter_ids)} 个章节索引")
                
                for chapter_id in chapter_ids:
                    try:
                        await self.faiss_search.delete_content(chapter_id)
                        cleaned_count += 1
                    except Exception as e:
                        logger.error(f"      删除索引失败 {chapter_id}: {str(e)}")
            
            logger.info(f"   ✅ 清理完成：删除 {cleaned_count} 个孤立作品的章节索引")
            return cleaned_count
            
        except Exception as e:
            logger.error(f"清理孤立作品索引失败: {str(e)}", exc_info=True)
            return 0
    
    async def cleanup_work_indexes(self, work_id: str) -> int:
        """
        清理指定作品的所有索引
        
        用于作品删除后立即清理
        
        Args:
            work_id: 作品ID
            
        Returns:
            清理的索引数量
        """
        logger.info(f"🔍 清理作品 {work_id} 的索引...")
        
        try:
            # 获取该作品的所有章节ID
            chapter_ids = [
                row[0] for row in 
                self.db.query(Chapter.id).filter(Chapter.work_id == work_id).all()
            ]
            
            if not chapter_ids:
                logger.info(f"   作品 {work_id} 没有章节索引")
                return 0
            
            # 批量删除索引
            cleaned_count = 0
            for chapter_id in chapter_ids:
                try:
                    await self.faiss_search.delete_content(chapter_id)
                    cleaned_count += 1
                except Exception as e:
                    logger.warning(f"   删除章节索引失败 {chapter_id}: {str(e)}")
            
            logger.info(f"   ✅ 清理完成：删除 {cleaned_count} 个章节索引")
            return cleaned_count
            
        except Exception as e:
            logger.error(f"清理作品索引失败: {str(e)}", exc_info=True)
            return 0
    
    async def cleanup_chapter_index(self, chapter_id: str) -> bool:
        """
        清理指定章节的索引
        
        用于章节删除后立即清理
        
        Args:
            chapter_id: 章节ID
            
        Returns:
            是否成功清理
        """
        try:
            await self.faiss_search.delete_content(chapter_id)
            logger.info(f"✅ 清理章节索引: {chapter_id}")
            return True
        except Exception as e:
            logger.error(f"清理章节索引失败 {chapter_id}: {str(e)}")
            return False
    
    async def verify_index_consistency(self) -> Dict[str, Any]:
        """
        验证索引一致性（不执行清理）
        
        Returns:
            一致性检查报告
        """
        logger.info("🔍 开始索引一致性检查...")
        
        report = {
            "check_time": datetime.now().isoformat(),
            "total_indexed_chapters": 0,
            "total_db_chapters": 0,
            "orphan_indexes": [],
            "missing_indexes": [],
            "consistent": True
        }
        
        try:
            # 获取索引中的章节
            indexed_ids = set(await self.faiss_search.get_all_content_ids())
            report["total_indexed_chapters"] = len(indexed_ids)
            
            # 获取数据库中的章节
            db_ids = set(row[0] for row in self.db.query(Chapter.id).all())
            report["total_db_chapters"] = len(db_ids)
            
            # 找出孤立索引（在索引中但不在数据库中）
            orphan_ids = indexed_ids - db_ids
            report["orphan_indexes"] = list(orphan_ids)
            
            # 找出缺失索引（在数据库中但不在索引中）
            missing_ids = db_ids - indexed_ids
            report["missing_indexes"] = list(missing_ids)
            
            # 判断是否一致
            report["consistent"] = len(orphan_ids) == 0 and len(missing_ids) == 0
            
            if report["consistent"]:
                logger.info("✅ 索引数据一致性检查通过")
            else:
                logger.warning(
                    f"⚠️  索引数据不一致：\n"
                    f"   孤立索引: {len(orphan_ids)} 个\n"
                    f"   缺失索引: {len(missing_ids)} 个"
                )
            
        except Exception as e:
            logger.error(f"一致性检查失败: {str(e)}", exc_info=True)
            report["error"] = str(e)
        
        return report


# 全局实例（延迟初始化）
_cleanup_service: Optional[IndexCleanupService] = None


async def get_cleanup_service(
    db: Session,
    faiss_search: FaissLocalSearch
) -> IndexCleanupService:
    """获取索引清理服务实例"""
    global _cleanup_service
    
    if _cleanup_service is None:
        _cleanup_service = IndexCleanupService(db, faiss_search)
        # 启动定期清理任务
        await _cleanup_service.start_periodic_cleanup()
    
    return _cleanup_service


async def shutdown_cleanup_service():
    """关闭索引清理服务"""
    global _cleanup_service
    
    if _cleanup_service:
        await _cleanup_service.stop_periodic_cleanup()
        _cleanup_service = None
