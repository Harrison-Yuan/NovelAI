"""
索引构建器
分层提取 + 容错并发 + 断点续传 + 进度追踪
"""

import asyncio
import json
from pathlib import Path
from typing import Dict, List, Optional
from datetime import datetime

from app.core.logging_config import get_logger
from app.services.summary.unified_index_extractor import UnifiedIndexExtractor
from app.services.summary.l2_arc_extractor import L2ArcExtractor
from app.services.summary.l3_section_extractor import L3SectionExtractor
from app.services.summary.index_store import IndexStore
from app.services.chapter_service import get_chapters_by_work_id

logger = get_logger(__name__)


class ProgressTracker:
    """进度追踪器"""
    
    def __init__(self, work_id: str):
        self.work_id = work_id
        home = Path.home()
        self.progress_file = home / ".novelai" / "works" / work_id / "progress.json"
        self.progress_file.parent.mkdir(parents=True, exist_ok=True)
    
    def save_progress(self, stage: str, current: int, total: int, details: Dict = None):
        """保存进度"""
        progress = {
            "stage": stage,
            "current": current,
            "total": total,
            "percentage": round(current / total * 100, 2) if total > 0 else 0,
            "updated_at": datetime.now().isoformat(),
            "details": details or {}
        }
        
        with open(self.progress_file, 'w', encoding='utf-8') as f:
            json.dump(progress, f, ensure_ascii=False, indent=2)
        
        logger.info(f"📊 进度: {stage} {current}/{total} ({progress['percentage']}%)")
    
    def get_progress(self) -> Optional[Dict]:
        """获取进度"""
        if not self.progress_file.exists():
            return None
        
        with open(self.progress_file, 'r', encoding='utf-8') as f:
            return json.load(f)
    
    def clear_progress(self):
        """清除进度"""
        if self.progress_file.exists():
            self.progress_file.unlink()


class IndexBuilder:
    """索引构建器（分层提取）"""
    
    def __init__(self, work_id: str, max_concurrency: int = 5):
        self.work_id = work_id
        self.max_concurrency = max_concurrency
        
        # 初始化组件
        self.index_store = IndexStore(work_id)
        self.l1_extractor = UnifiedIndexExtractor(work_id, max_concurrency)
        self.l2_extractor = L2ArcExtractor(work_id)
        self.l3_extractor = L3SectionExtractor(work_id)
        self.progress = ProgressTracker(work_id)
        
        self.initialized = False
    
    async def initialize(self):
        """初始化所有提取器"""
        if self.initialized:
            return
        
        logger.info("🔧 初始化索引构建器...")
        await self.l1_extractor.initialize()
        await self.l2_extractor.initialize()
        await self.l3_extractor.initialize()
        
        self.initialized = True
        logger.info("✅ 索引构建器初始化完成")
    
    async def build_full_index(self, force_rebuild: bool = False) -> Dict:
        """
        构建完整索引
        
        Args:
            force_rebuild: 是否强制重建（忽略已有数据）
            
        Returns:
            构建结果统计
        """
        try:
            await self.initialize()
            
            logger.info("=" * 80)
            logger.info("🏗️  开始构建完整索引")
            logger.info("=" * 80)
            logger.info("")
            
            # 阶段1：提取全部L1
            logger.info("📖 阶段1：提取L1（章节级）")
            l1_results = await self._extract_all_l1(force_rebuild)
            logger.info(f"✅ L1完成: 成功{l1_results['success']}/{l1_results['total']}章")
            logger.info("")
            
            # 阶段2：提取全部L2
            logger.info("�� 阶段2：提取L2（剧情弧级）")
            l2_results = await self._extract_all_l2(force_rebuild)
            logger.info(f"✅ L2完成: 成功{l2_results['success']}/{l2_results['total']}个剧情弧")
            logger.info("")
            
            # 阶段3：提取全部L3
            logger.info("📖 阶段3：提取L3（篇章级）")
            l3_results = await self._extract_all_l3(force_rebuild)
            logger.info(f"✅ L3完成: 成功{l3_results['success']}/{l3_results['total']}个篇章")
            logger.info("")
            
            # 阶段4：生成ROOT
            logger.info("📖 阶段4：生成ROOT（全局索引）")
            root = await self._build_root()
            logger.info(f"✅ ROOT完成")
            logger.info("")
            
            # 清除进度
            self.progress.clear_progress()
            
            logger.info("=" * 80)
            logger.info("🎉 完整索引构建成功！")
            logger.info("=" * 80)
            
            return {
                "l1": l1_results,
                "l2": l2_results,
                "l3": l3_results,
                "root": root,
                "success": True
            }
            
        except Exception as e:
            logger.error(f"❌ 索引构建失败: {e}", exc_info=True)
            return {
                "success": False,
                "error": str(e)
            }
    
    async def _extract_all_l1(self, force_rebuild: bool = False) -> Dict:
        """提取全部L1（容错并发 + 断点续传）"""
        try:
            # 获取所有章节
            chapters = await get_chapters_by_work_id(self.work_id)
            total_chapters = len(chapters)
            
            if not force_rebuild:
                # 检查已有的L1
                existing_l1 = self.index_store.get_all_l1()
                existing_chapters = {u['metadata']['chapter_num'] for u in existing_l1}
                
                # 只提取缺失的章节
                missing_chapters = [
                    ch for ch in chapters 
                    if ch['order'] not in existing_chapters
                ]
                
                if not missing_chapters:
                    logger.info(f"✅ 所有{total_chapters}章L1已存在，跳过提取")
                    return {
                        "total": total_chapters,
                        "success": total_chapters,
                        "failed": 0,
                        "skipped": total_chapters
                    }
                
                logger.info(f"📖 需要提取{len(missing_chapters)}章（已有{len(existing_chapters)}章）")
                chapters_to_extract = missing_chapters
            else:
                logger.info(f"📖 强制重建，提取全部{total_chapters}章")
                chapters_to_extract = chapters
            
            # 容错并发提取
            tasks = [
                self._extract_l1_safe(ch, i, len(chapters_to_extract))
                for i, ch in enumerate(chapters_to_extract)
            ]
            
            results = await asyncio.gather(*tasks, return_exceptions=True)
            
            # 统计结果
            success_count = sum(1 for r in results if not isinstance(r, Exception))
            failed_indices = [i for i, r in enumerate(results) if isinstance(r, Exception)]
            
            # 重试失败的章节
            if failed_indices:
                logger.warning(f"🔄 重试{len(failed_indices)}个失败的章节...")
                retry_results = await self._retry_failed_l1(chapters_to_extract, failed_indices)
                success_count += retry_results['success']
            
            return {
                "total": total_chapters,
                "success": success_count + (total_chapters - len(chapters_to_extract)),
                "failed": len(chapters_to_extract) - success_count,
                "skipped": total_chapters - len(chapters_to_extract) if not force_rebuild else 0
            }
            
        except Exception as e:
            logger.error(f"❌ L1提取失败: {e}", exc_info=True)
            raise
    
    async def _extract_l1_safe(self, chapter: Dict, index: int, total: int):
        """安全提取L1（捕获异常）"""
        try:
            # 更新进度
            self.progress.save_progress("L1", index + 1, total, {
                "chapter": chapter['order'],
                "title": chapter['title']
            })
            
            result = await self.l1_extractor.extract_chapter_l1(
                chapter_id=chapter['id'],
                chapter_text=chapter['content'],
                chapter_title=chapter['title'],
                chapter_order=chapter['order']
            )
            
            logger.info(f"✅ L1 [{index+1}/{total}] 章节{chapter['order']}: {chapter['title']}")
            return result
            
        except Exception as e:
            logger.error(f"❌ L1 [{index+1}/{total}] 章节{chapter['order']}失败: {e}")
            return e
    
    async def _retry_failed_l1(self, chapters: List[Dict], failed_indices: List[int]) -> Dict:
        """重试失败的L1"""
        retry_tasks = [
            self._extract_l1_safe(chapters[i], i, len(failed_indices))
            for i in failed_indices
        ]
        
        retry_results = await asyncio.gather(*retry_tasks, return_exceptions=True)
        success_count = sum(1 for r in retry_results if not isinstance(r, Exception))
        
        logger.info(f"🔄 重试结果: 成功{success_count}/{len(failed_indices)}")
        
        return {"success": success_count}
    
    async def _extract_all_l2(self, force_rebuild: bool = False) -> Dict:
        """提取全部L2（每10章一个剧情弧）"""
        try:
            # 获取所有L1
            all_l1 = self.index_store.get_all_l1()
            
            if not all_l1:
                logger.warning("⚠️  没有L1数据，跳过L2提取")
                return {"total": 0, "success": 0, "failed": 0}
            
            # 计算需要多少个L2剧情弧
            total_chapters = len(all_l1)
            arc_count = (total_chapters + 9) // 10  # 向上取整
            
            if not force_rebuild:
                # 检查已有的L2
                existing_l2 = self.index_store.get_all_l2()
                existing_arc_ids = {arc['arc_id'] for arc in existing_l2}
                
                # 计算缺失的L2
                missing_arcs = []
                for i in range(arc_count):
                    arc_id = f"arc_{i+1:03d}"
                    if arc_id not in existing_arc_ids:
                        start_chapter = i * 10 + 1
                        end_chapter = min((i + 1) * 10, total_chapters)
                        missing_arcs.append((arc_id, start_chapter, end_chapter))
                
                if not missing_arcs:
                    logger.info(f"✅ 所有{arc_count}个L2剧情弧已存在，跳过提取")
                    return {
                        "total": arc_count,
                        "success": arc_count,
                        "failed": 0,
                        "skipped": arc_count
                    }
                
                logger.info(f"📖 需要提取{len(missing_arcs)}个L2（已有{len(existing_arc_ids)}个）")
                arcs_to_extract = missing_arcs
            else:
                logger.info(f"📖 强制重建，提取全部{arc_count}个L2")
                arcs_to_extract = [
                    (f"arc_{i+1:03d}", i * 10 + 1, min((i + 1) * 10, total_chapters))
                    for i in range(arc_count)
                ]
            
            # 提取L2
            tasks = [
                self._extract_l2_safe(arc_id, start, end, i, len(arcs_to_extract))
                for i, (arc_id, start, end) in enumerate(arcs_to_extract)
            ]
            
            results = await asyncio.gather(*tasks, return_exceptions=True)
            
            success_count = sum(1 for r in results if not isinstance(r, Exception))
            
            return {
                "total": arc_count,
                "success": success_count + (arc_count - len(arcs_to_extract)),
                "failed": len(arcs_to_extract) - success_count,
                "skipped": arc_count - len(arcs_to_extract) if not force_rebuild else 0
            }
            
        except Exception as e:
            logger.error(f"❌ L2提取失败: {e}", exc_info=True)
            raise
    
    async def _extract_l2_safe(self, arc_id: str, start: int, end: int, index: int, total: int):
        """安全提取L2"""
        try:
            self.progress.save_progress("L2", index + 1, total, {
                "arc_id": arc_id,
                "chapters": f"{start}-{end}"
            })
            
            result = await self.l2_extractor.extract_arc(
                start_chapter=start,
                end_chapter=end,
                arc_id=arc_id
            )
            
            logger.info(f"✅ L2 [{index+1}/{total}] {arc_id} (章节{start}-{end})")
            return result
            
        except Exception as e:
            logger.error(f"❌ L2 [{index+1}/{total}] {arc_id}失败: {e}")
            return e
    
    async def _extract_all_l3(self, force_rebuild: bool = False) -> Dict:
        """提取全部L3（每10个L2一个篇章）"""
        try:
            # 获取所有L2
            all_l2 = self.index_store.get_all_l2()
            
            if not all_l2:
                logger.warning("⚠️  没有L2数据，跳过L3提取")
                return {"total": 0, "success": 0, "failed": 0}
            
            # 计算需要多少个L3篇章
            section_count = (len(all_l2) + 9) // 10
            
            if not force_rebuild:
                # 检查已有的L3
                existing_l3 = self.index_store.get_all_l3()
                existing_section_ids = {sec['section_id'] for sec in existing_l3}
                
                # 计算缺失的L3
                missing_sections = []
                for i in range(section_count):
                    section_id = f"section_{i+1:03d}"
                    if section_id not in existing_section_ids:
                        start_arc = i * 10
                        end_arc = min((i + 1) * 10, len(all_l2))
                        arc_ids = [all_l2[j]['arc_id'] for j in range(start_arc, end_arc)]
                        missing_sections.append((section_id, arc_ids))
                
                if not missing_sections:
                    logger.info(f"✅ 所有{section_count}个L3篇章已存在，跳过提取")
                    return {
                        "total": section_count,
                        "success": section_count,
                        "failed": 0,
                        "skipped": section_count
                    }
                
                logger.info(f"📖 需要提取{len(missing_sections)}个L3（已有{len(existing_section_ids)}个）")
                sections_to_extract = missing_sections
            else:
                logger.info(f"📖 强制重建，提取全部{section_count}个L3")
                sections_to_extract = [
                    (
                        f"section_{i+1:03d}",
                        [all_l2[j]['arc_id'] for j in range(i * 10, min((i + 1) * 10, len(all_l2)))]
                    )
                    for i in range(section_count)
                ]
            
            # 提取L3
            tasks = [
                self._extract_l3_safe(section_id, arc_ids, i, len(sections_to_extract))
                for i, (section_id, arc_ids) in enumerate(sections_to_extract)
            ]
            
            results = await asyncio.gather(*tasks, return_exceptions=True)
            
            success_count = sum(1 for r in results if not isinstance(r, Exception))
            
            return {
                "total": section_count,
                "success": success_count + (section_count - len(sections_to_extract)),
                "failed": len(sections_to_extract) - success_count,
                "skipped": section_count - len(sections_to_extract) if not force_rebuild else 0
            }
            
        except Exception as e:
            logger.error(f"❌ L3提取失败: {e}", exc_info=True)
            raise
    
    async def _extract_l3_safe(self, section_id: str, arc_ids: List[str], index: int, total: int):
        """安全提取L3"""
        try:
            self.progress.save_progress("L3", index + 1, total, {
                "section_id": section_id,
                "arc_count": len(arc_ids)
            })
            
            result = await self.l3_extractor.extract_section(
                arc_ids=arc_ids,
                section_id=section_id
            )
            
            logger.info(f"✅ L3 [{index+1}/{total}] {section_id} ({len(arc_ids)}个剧情弧)")
            return result
            
        except Exception as e:
            logger.error(f"❌ L3 [{index+1}/{total}] {section_id}失败: {e}")
            return e
    
    async def _build_root(self) -> Dict:
        """生成ROOT全局索引"""
        try:
            # 获取所有L3
            all_l3 = self.index_store.get_all_l3()
            
            # 获取所有L1统计
            all_l1 = self.index_store.get_all_l1()
            
            root_data = {
                "work_id": self.work_id,
                "generated_at": datetime.now().isoformat(),
                "statistics": {
                    "total_chapters": len(all_l1),
                    "total_arcs": len(self.index_store.get_all_l2()),
                    "total_sections": len(all_l3)
                },
                "sections": [sec['section_id'] for sec in all_l3],
                "version": "1.0"
            }
            
            self.index_store.save_root(root_data)
            
            return root_data
            
        except Exception as e:
            logger.error(f"❌ ROOT生成失败: {e}", exc_info=True)
            raise
