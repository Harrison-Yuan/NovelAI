"""
全局索引构建器

完整的 L1→Ln 递归构建流程
"""

import asyncio
import hashlib
from typing import List, Dict
from datetime import datetime
from pathlib import Path

from app.core.logging_config import get_logger
from app.services.summary.unified_index_extractor import UnifiedIndexExtractor
from app.services.summary.l1_index_store import L1IndexStore
# 旧的 L2/L3 单独处理类已废弃（_deprecated_backup_20260106/），
# 现由 LnRecursiveBuilder 统一处理 L1→Ln 的递归聚合。

logger = get_logger(__name__)


class GlobalIndexBuilder:
    """全局索引构建器"""
    
    def __init__(self, project_path: Path, max_concurrency: int = 50):
        self.project_path = project_path  # 本地项目路径
        self.max_concurrency = max_concurrency
        
        # 从项目配置获取 work_id
        from app.api.endpoints.global_index import _get_work_id_from_project
        self.work_id = _get_work_id_from_project(project_path)
        
        logger.info(f"📂 项目路径: {project_path}")
        logger.info(f"📂 work_id: {self.work_id}")
        
        # ========== 使用新的统一存储 ==========
        self.l1_store = L1IndexStore(project_path)
        
        # 初始化提取器（用于L1提取）
        self.extractor = UnifiedIndexExtractor(project_path, max_concurrency)
        # 🔥 LnRecursiveBuilder 在 build_complete_index 中动态创建

    
    async def build_complete_index(
        self,
        chapters: List[Dict],
        arc_size: int = 10,
        progress_callback: callable = None
    ) -> Dict:
        """
        构建完整的全局索引
        
        Args:
            chapters: 章节列表 [{"id": "ch1", "title": "...", "content": "...", "order": 1}]
            arc_size: 每个剧情弧包含的章节数（默认10章）
            progress_callback: 进度回调函数，签名 (current: int, total: int, phase: str) -> None
            
        Returns:
            构建统计信息
        """
        start_time = datetime.now()
        logger.info(f"🚀 开始构建全局索引: work_id={self.work_id}, 章节数={len(chapters)}")
        
        try:
            # 初始化L1提取器
            await self.extractor.initialize()
            
            # Phase 1: 构建 L1 层（增量提取 + 缺失检测）
            logger.info(f"\n{'='*60}")
            logger.info(f"Phase 1: L1 层提取（增量 + 缺失检测）")
            logger.info(f"{'='*60}")
            
            # 检测未索引的章节
            unindexed_chapters = []
            missing_chapter_info = []  # 记录缺失章节信息
            
            for chapter in chapters:
                chapter_id = chapter["id"]
                # 🔥 增量对账：无索引 或 章节内容已变更（text_hash 不一致）→ 重新提取
                content_hash = hashlib.md5(chapter["content"].encode()).hexdigest()
                if self.l1_store.needs_reindex(chapter_id, content_hash):
                    unindexed_chapters.append(chapter)
                    missing_chapter_info.append({
                        "order": chapter["order"],
                        "id": chapter_id,
                        "title": chapter["title"]
                    })
            
            indexed_count = len(chapters) - len(unindexed_chapters)
            
            # 详细的索引状态报告
            logger.info(f"\n📊 索引状态检查:")
            logger.info(f"  - 总章节数: {len(chapters)}")
            logger.info(f"  - 已索引: {indexed_count}")
            logger.info(f"  - 待索引: {len(unindexed_chapters)}")
            
            if missing_chapter_info:
                logger.info(f"\n🔍 缺失章节详情:")
                
                # 按章节顺序排序
                missing_chapter_info.sort(key=lambda x: x["order"])
                
                # 显示缺失章节（最多显示前 10 个）
                display_count = min(10, len(missing_chapter_info))
                for i in range(display_count):
                    info = missing_chapter_info[i]
                    logger.info(f"  - 第 {info['order']} 章: {info['id']} ({info['title']})")
                
                if len(missing_chapter_info) > 10:
                    logger.info(f"  - ... 还有 {len(missing_chapter_info) - 10} 个缺失章节")
                
                # 统计缺失章节分布
                total = len(chapters)
                early_missing = sum(1 for info in missing_chapter_info if info["order"] <= total * 0.33)
                mid_missing = sum(1 for info in missing_chapter_info if total * 0.33 < info["order"] <= total * 0.66)
                late_missing = sum(1 for info in missing_chapter_info if info["order"] > total * 0.66)
                
                logger.info(f"\n📈 缺失分布:")
                logger.info(f"  - 前期 (1-{int(total*0.33)}章): {early_missing} 个")
                logger.info(f"  - 中期 ({int(total*0.33)+1}-{int(total*0.66)}章): {mid_missing} 个")
                logger.info(f"  - 后期 ({int(total*0.66)+1}-{total}章): {late_missing} 个")
                
                logger.info(f"\n🚀 将 {len(unindexed_chapters)} 个缺失章节加入并发队列（并发数={self.max_concurrency}）...")
                
                # 🔥 创建包装的进度回调（支持tokens）
                total_chapters = len(chapters)
                def wrapped_callback(current, _total, phase, tokens_used=0):
                    if progress_callback:
                        # current = 已索引数 + 新完成数
                        # total = 总章节数
                        progress_callback(indexed_count + current, total_chapters, phase, tokens_used)
                
                l1_data = await self._build_l1_layer(unindexed_chapters, wrapped_callback)
            else:
                logger.info("\n✅ 所有章节已索引，跳过 L1 提取")
                # 🔥 通知进度已完成（所有章节都已索引）
                if progress_callback:
                    progress_callback(len(chapters), len(chapters), "building_l1")
                # 🔥 从存储中加载已有的 L1 数据，用于 Ln 聚合
                l1_data = []
                for chapter in chapters:
                    chapter_id = chapter["id"]
                    l1 = self.l1_store.get_l1(chapter_id)
                    if l1:
                        l1_data.append(l1)
                logger.info(f"  📚 已加载 {len(l1_data)} 个 L1 单元")
            
            # Phase 2: 构建 L2 层（剧情弧）
            logger.info(f"\n{'='*60}")
            logger.info(f"Phase 2: L2 层聚合 (每{arc_size}章→1弧)")
            logger.info(f"{'='*60}")
            
            # 🔥 L1完成后自动触发Worldbuilding重建（后台非阻塞）
            logger.info(f"\n🌍 L1完成，后台启动世界观设定构建...")
            import threading
            def build_worldbuilding_async():
                import asyncio
                try:
                    loop = asyncio.new_event_loop()
                    asyncio.set_event_loop(loop)
                    try:
                        from app.services.worldbuilding.llm_integrator import rebuild_worldbuilding
                        loop.run_until_complete(rebuild_worldbuilding(self.project_path))
                        logger.info(f"✅ 世界观设定构建完成")
                    finally:
                        loop.close()
                except Exception as e:
                    logger.warning(f"⚠️ 世界观设定构建失败（不影响主流程）: {e}")
            
            threading.Thread(target=build_worldbuilding_async, daemon=True).start()
            
            # 🔥 L1完成后填充 World Bible（替代旧 OutlineBuilder）
            logger.info(f"\n📋 填充 World Bible...")
            try:
                from app.services.world_bible import WorldBibleSyncService
                wb_sync = WorldBibleSyncService(str(self.project_path))
                # 统计文风众数
                wb_sync.finalize_style()
                logger.info(f"✅ World Bible 填充完成")
            except Exception as e:
                logger.warning(f"⚠️ World Bible 填充失败（不影响主流程）: {e}")
            
            # 🔥 Phase 2-n: 使用递归聚合构建所有高层级
            logger.info(f"\n{'='*60}")
            logger.info(f"Phase 2+: 递归聚合 (L1 → 顶层)")
            logger.info(f"{'='*60}")
            
            # 🔥 重新从存储中加载所有 L1 数据，确保使用完整数据
            # （因为 l1_data 可能只包含新提取的，不包括之前已索引的）
            all_l1_data = []
            for chapter in chapters:
                chapter_id = chapter["id"]
                l1 = self.l1_store.get_l1(chapter_id)
                if l1:
                    all_l1_data.append(l1)
            
            logger.info(f"  📚 共加载 {len(all_l1_data)} 个 L1 单元用于 Ln 聚合")
            
            from app.services.summary.ln_recursive_builder import LnRecursiveBuilder
            ln_builder = LnRecursiveBuilder(self.project_path, self.work_id)
            
            # 🔥 计算 Ln 总单元数（用于进度显示）
            import math
            batch_size = 10
            ln_total_units = 0
            prev_count = len(all_l1_data)
            while prev_count > 1:
                ln_total_units += math.ceil(prev_count / batch_size)
                prev_count = math.ceil(prev_count / batch_size)
            
            ln_completed_units = [0]  # 使用列表以便在闭包中修改
            
            # 🔥 Ln 进度回调：传递到外部 progress_callback 更新前端
            def ln_progress_callback(msg, cur, total):
                logger.info(f"   [{cur}/{total}] {msg}")
                ln_completed_units[0] += 1
                if progress_callback:
                    # 提取层级信息（如 "完成L2_arc_001" -> "L2"）
                    layer = "Ln"
                    if "L2" in msg:
                        layer = "building_l2"
                    elif "L3" in msg:
                        layer = "building_l3"
                    elif "L4" in msg:
                        layer = "building_l4"
                    else:
                        layer = "building_ln"
                    progress_callback(ln_completed_units[0], ln_total_units, layer)
            
            result = await ln_builder.build_all_layers(
                l1_list=all_l1_data,  # 🔥 使用完整的 L1 数据
                progress_callback=ln_progress_callback
            )
            
            top_layer = result["top_layer"]
            top_unit = result["top_unit"]
            all_layers = result["all_layers"]
            
            # 统计
            end_time = datetime.now()
            duration = (end_time - start_time).total_seconds()
            
            stats = {
                "work_id": self.work_id,
                "total_chapters": len(chapters),
                "l1_count": len(l1_data),
                "top_layer": top_layer,
                "layers": list(all_layers.keys()),
                "duration_seconds": duration,
                "duration_minutes": duration / 60,
                "completed_at": end_time.isoformat()
            }
            
            logger.info(f"\n{'='*60}")
            logger.info(f"🎉 全局索引构建完成!")
            logger.info(f"{'='*60}")
            logger.info(f"  总章节数: {stats['total_chapters']}")
            logger.info(f"  L1 章节: {stats['l1_count']}")
            logger.info(f"  层级: {' → '.join(stats['layers'])}")
            logger.info(f"  顶层: {top_layer}")
            logger.info(f"  总耗时: {stats['duration_minutes']:.2f} 分钟")
            logger.info(f"{'='*60}\n")
            
            return stats
            
        except Exception as e:
            logger.error(f"❌ 全局索引构建失败: {e}", exc_info=True)
            raise
    
    async def _build_l1_layer(
        self, 
        chapters: List[Dict],
        progress_callback: callable = None
    ) -> List[Dict]:
        """构建 L1 层（并行提取，支持进度回调）
        
        Args:
            chapters: 章节列表
            progress_callback: 进度回调函数，签名 (current: int, total: int, phase: str) -> None
        """
        total = len(chapters)
        completed = 0
        first_result = None  # 预热结果
        warmup_chapter_idx = None  # 预热成功的章节索引
        
        # 🔥 缓存预热：尝试提取一章让DeepSeek建立缓存（最多尝试3个不同章节）
        if chapters:
            max_warmup_attempts = min(3, len(chapters))
            for attempt_idx in range(max_warmup_attempts):
                warmup_chapter = chapters[attempt_idx]
                logger.info(f"🔥 缓存预热尝试 {attempt_idx + 1}/{max_warmup_attempts}：{warmup_chapter['title']}")
                try:
                    first_result = await self.extractor.extract_chapter_l1(
                        chapter_id=warmup_chapter["id"],
                        chapter_text=warmup_chapter["content"],
                        chapter_title=warmup_chapter["title"],
                        chapter_order=warmup_chapter["order"]
                    )
                    completed += 1
                    warmup_chapter_idx = attempt_idx
                    tokens_used = first_result.get("tokens_used", 0) if first_result else 0
                    if progress_callback:
                        progress_callback(completed, total, "building_l1", tokens_used)
                    logger.info(f"✅ 缓存预热完成，开始并发提取剩余 {total - 1} 章")
                    break  # 预热成功，退出重试循环
                except Exception as e:
                    logger.warning(f"⚠️ 缓存预热失败 (尝试 {attempt_idx + 1}): {e}")
                    if attempt_idx == max_warmup_attempts - 1:
                        # 所有尝试都失败，终止提取节省tokens
                        logger.error(f"❌ 缓存预热全部失败，终止提取以节省tokens")
                        raise RuntimeError(f"缓存预热失败，无法建立DeepSeek缓存: {e}")
            
            # 剩余章节（排除预热成功的章节）
            if warmup_chapter_idx is not None:
                remaining_chapters = chapters[:warmup_chapter_idx] + chapters[warmup_chapter_idx + 1:]
            else:
                remaining_chapters = chapters
        else:
            remaining_chapters = []
        
        # 创建任务映射，用于追踪每个任务对应的章节
        async def extract_with_tracking(chapter):
            nonlocal completed
            result = await self.extractor.extract_chapter_l1(
                chapter_id=chapter["id"],
                chapter_text=chapter["content"],
                chapter_title=chapter["title"],
                chapter_order=chapter["order"]
            )
            completed += 1
            # 🔥 传递tokens到回调
            tokens_used = result.get("tokens_used", 0) if result else 0
            if progress_callback:
                progress_callback(completed, total, "building_l1", tokens_used)
            return result
        
        # 创建剩余任务
        tasks = [extract_with_tracking(ch) for ch in remaining_chapters]
        
        # 并发执行剩余任务
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # 过滤错误并记录详细信息
        l1_data = []
        failed_chapters = []
        
        # 🔥 合并预热成功的结果
        if chapters and 'first_result' in locals() and first_result and not isinstance(first_result, Exception):
            l1_data.append(first_result)
        
        # 处理并发结果（对应remaining_chapters）
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                # 🔥 使用remaining_chapters获取章节信息
                chapter_info = remaining_chapters[i]
                error_type = type(result).__name__
                error_msg = str(result)
                
                # 记录失败的章节
                failed_chapters.append({
                    "id": chapter_info['id'],
                    "order": chapter_info['order'],
                    "title": chapter_info['title'],
                    "error": error_msg
                })
                
                # 详细的错误日志
                logger.error(
                    f"❌ 章节提取失败 | "
                    f"ID: {chapter_info['id']} | "
                    f"顺序: 第{chapter_info['order']}章 | "
                    f"标题: {chapter_info['title'][:30]} | "
                    f"错误类型: {error_type} | "
                    f"原因: {error_msg}"
                )
                
                # 如果需要调试，打印堆栈跟踪
                logger.opt(exception=result).debug("堆栈跟踪")
            else:
                l1_data.append(result)
        
        # 汇总统计
        success_count = len(l1_data)
        failed_count = len(failed_chapters)
        total_count = len(chapters)
        success_rate = (success_count / total_count * 100) if total_count > 0 else 0
        
        logger.info(
            f"✅ L1 层完成 | "
            f"成功: {success_count}/{total_count} ({success_rate:.1f}%) | "
            f"失败: {failed_count}"
        )
        
        # 如果有失败的章节，显示失败摘要
        if failed_chapters:
            logger.warning(f"\n⚠️  失败章节摘要:")
            for failed in failed_chapters[:10]:  # 最多显示前10个
                logger.warning(f"  - 第{failed['order']}章 ({failed['id']}): {failed['error'][:100]}")
            
            if len(failed_chapters) > 10:
                logger.warning(f"  - ... 还有 {len(failed_chapters) - 10} 个失败章节")
        
        return l1_data
    
    # ——— _build_l2_layer 和 _build_l3_layer 已由 LnRecursiveBuilder 替代，已删除 ———
    # LnRecursiveBuilder.build_all_layers() 在 build_complete_index 中统一调用，
    # 递归完成 L1→L2→L3→...→顶层的所有层级聚合，不需要单独方法。
