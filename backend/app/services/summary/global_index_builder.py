"""
全局索引构建器

完整的 L1→Ln 递归构建流程
"""

import asyncio
from typing import List, Dict
from datetime import datetime
from pathlib import Path

from app.core.logging_config import get_logger
from app.services.summary.unified_index_extractor import UnifiedIndexExtractor
from app.services.summary.l1_index_store import L1IndexStore
# 🔥 旧文件已弃用，移至 _deprecated_backup_20260106/
# from app.services.summary.l2_arc_store import L2ArcStore
# from app.services.summary.l3_global_store import L3GlobalStore
# from app.services.summary.l2_arc_extractor import L2ArcExtractor
# from app.services.summary.l2_markdown_converter import L2MarkdownConverter
# from app.services.summary.graph_aggregator import ...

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
                if not self.l1_store.exists(chapter_id):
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
            
            # 🔥 L1完成后填充核心大纲
            logger.info(f"\n📋 填充核心大纲...")
            try:
                from app.services.outline.outline_builder import OutlineBuilder
                outline_builder = OutlineBuilder(self.project_path)
                outline = outline_builder.build_from_l1_list(
                    l1_data_list=l1_data,
                    project_id=self.work_id,
                    title=""
                )
                logger.info(f"✅ 大纲填充完成: {len(outline.entities)} 实体, {len(outline.relations)} 关系")
            except Exception as e:
                logger.warning(f"⚠️ 大纲填充失败（不影响主流程）: {e}")
            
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
    
    async def _build_l2_layer(
        self,
        chapters: List[Dict],
        arc_size: int
    ) -> List[Dict]:
        """
        构建 L2 层（剧情弧）- 增量提取模式
        
        阶段0：检查现有 L2，跳过已存在的
        阶段1：Python 合并 L1 数据，生成初始 L2
        阶段2：并发 LLM 提取，优化 L2 数据
        """
        
        logger.info(f"\n📖 开始 L2 层构建（增量模式）")
        logger.info(f"  - 总章节数: {len(chapters)}")
        logger.info(f"  - 剧情弧大小: {arc_size} 章/弧")
        total_arcs = (len(chapters) + arc_size - 1) // arc_size
        logger.info(f"  - 预计剧情弧数: {total_arcs}")
        
        # ========== 阶段0：检查现有 L2 状态 ==========
        logger.info(f"\n{'='*60}")
        logger.info(f"阶段0：检查现有 L2 状态")
        logger.info(f"{'='*60}")
        
        arc_configs = []
        missing_arcs = []
        existing_arcs = []
        
        for i in range(0, len(chapters), arc_size):
            chunk = chapters[i:i+arc_size]
            arc_id = f"arc_{i//arc_size + 1:03d}"
            chunk_ids = [ch["id"] for ch in chunk]
            
            # 🔥 检查 L2 状态
            status = self.l2_store.get_l2_status(arc_id)
            
            if status["arc_exists"]:
                logger.info(f"  ✓ {arc_id} (章节 {chunk[0]['order']}-{chunk[-1]['order']}) 已存在，跳过")
                existing_arcs.append(arc_id)
                continue
            
            # 需要提取
            logger.info(f"  ✗ {arc_id} (章节 {chunk[0]['order']}-{chunk[-1]['order']}) 缺失，需要提取")
            missing_arcs.append(arc_id)
            
            arc_configs.append({
                "arc_id": arc_id,
                "chunk_ids": chunk_ids,
                "chunk": chunk
            })
        
        logger.info(f"\n统计:")
        logger.info(f"  - 已存在: {len(existing_arcs)} 个")
        logger.info(f"  - 需要提取: {len(missing_arcs)} 个")
        
        # 如果所有 L2 都已存在，直接返回
        if len(missing_arcs) == 0:
            logger.info(f"\n✅ 所有 L2 已存在，无需提取")
            return self.l2_store.get_all_l2()
        
        # ========== 阶段1：Python 合并 L1 数据（只处理缺失的）==========
        logger.info(f"\n{'='*60}")
        logger.info(f"阶段1：Python 合并 L1 数据（{len(missing_arcs)} 个）")
        logger.info(f"{'='*60}")
        
        initial_l2_arcs = []
        
        for config in arc_configs:
            arc_id = config["arc_id"]
            chunk = config["chunk"]
            chunk_ids = config["chunk_ids"]
            
            logger.info(f"  合并剧情弧: {arc_id} (章节 {chunk[0]['order']}-{chunk[-1]['order']})")
            
            # Python 合并 L1 数据
            initial_l2 = self._merge_l1_to_initial_l2(chunk, arc_id, chunk_ids)
            
            # 🔥 保存原始合并数据（JSON 格式，用于代码查询）
            from app.services.summary.l2_markdown_converter import L2MarkdownConverter
            L2MarkdownConverter.save_raw_data(
                raw_data=initial_l2["raw_data"],
                arc_id=arc_id,
                project_path=self.project_path
            )
            logger.info(f"    ✅ 已保存原始数据: {arc_id}_raw.json")
            
            # 🔥 转换并保存 Markdown 格式（用于 LLM 输入）
            markdown_text = L2MarkdownConverter.convert_raw_data_to_markdown(
                raw_data=initial_l2["raw_data"],
                arc_id=arc_id,
                start_chapter=chunk[0]['order'],
                end_chapter=chunk[-1]['order']
            )
            L2MarkdownConverter.save_markdown(
                markdown_text=markdown_text,
                arc_id=arc_id,
                project_path=self.project_path
            )
            logger.info(f"    ✅ 已保存 Markdown: {arc_id}.md")
            
            # 保存初始 L2 到本地（用于后续处理）
            self.l2_store.save_l2(initial_l2)
            initial_l2_arcs.append(initial_l2)
        
        logger.info(f"\n✅ 阶段1完成：已生成 {len(initial_l2_arcs)} 个初始 L2 剧情弧")
        
        # ========== 阶段2：并发 LLM 提取（只提取缺失的）==========
        logger.info(f"\n{'='*60}")
        logger.info(f"阶段2：LLM 提取优化（并发数=50，只提取 {len(missing_arcs)} 个）")
        logger.info(f"{'='*60}")
        
        # 初始化 L2 提取器
        if not hasattr(self, 'l2_extractor') or self.l2_extractor is None:
            self.l2_extractor = L2ArcExtractor(self.work_id, self.project_path)  # 🔥 传递 project_path
            await self.l2_extractor.initialize()
        
        # 🔥 创建并发任务（只提取缺失的）
        tasks = []
        for config in arc_configs:
            tasks.append(
                self.l2_extractor.extract_arc(
                    start_chapter=config["chunk"][0]["order"],
                    end_chapter=config["chunk"][-1]["order"],
                    arc_id=config["arc_id"]
                )
            )
        
        logger.info(f"\n🚀 并发提取 {len(tasks)} 个剧情弧...")
        
        # 并发执行（最大并发50）
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # 处理结果
        l2_arcs = [] # 存储新提取成功的 L2
        failed_arcs = []
        
        # 创建错误目录（使用统一配置）
        from app.services.summary.storage_config import StorageConfig
        error_dir = StorageConfig.get_l2_errors_dir(self.project_path)
        
        for i, (result, config) in enumerate(zip(results, arc_configs)):
            arc_id = config["arc_id"]
            
            if isinstance(result, Exception):
                error_type = type(result).__name__
                error_msg = str(result)
                
                # 保存错误信息到文件
                error_data = {
                    "arc_id": arc_id,
                    "chapter_range": {
                        "start": config["chunk"][0]["order"],
                        "end": config["chunk"][-1]["order"]
                    },
                    "error_type": error_type,
                    "error_message": error_msg,
                    "timestamp": datetime.now().isoformat(),
                    "initial_l2_path": str(StorageConfig.get_l2_arcs_dir(self.project_path) / f"{arc_id}.json")
                }
                
                # 保存错误文件
                error_file = error_dir / f"{arc_id}_error.json"
                import json
                with open(error_file, 'w', encoding='utf-8') as f:
                    json.dump(error_data, f, ensure_ascii=False, indent=2)
                
                failed_arcs.append({
                    "arc_id": arc_id,
                    "error": error_msg,
                    "error_file": str(error_file)
                })
                
                logger.error(
                    f"❌ 剧情弧提取失败 | "
                    f"ID: {arc_id} | "
                    f"章节: {config['chunk'][0]['order']}-{config['chunk'][-1]['order']} | "
                    f"错误类型: {error_type} | "
                    f"原因: {error_msg}"
                )
                logger.warning(f"  ⚠️  错误信息已保存到: {error_file}")
                logger.warning(f"  💡 提示: 可以使用初始 L2 数据作为备用")
            else:
                logger.info(f"✅ {arc_id} 提取成功")
                l2_arcs.append(result)
        
        # 汇总统计
        success_count = len(l2_arcs)
        failed_count = len(failed_arcs)
        total_extracted = len(missing_arcs)
        success_rate = (success_count / total_extracted * 100) if total_extracted > 0 else 0
        
        logger.info(
            f"\n✅ L2 层完成 | "
            f"新提取成功: {success_count}/{total_extracted} ({success_rate:.1f}%) | "
            f"失败: {failed_count} | "
            f"已存在: {len(existing_arcs)}"
        )
        
        # 如果有失败的剧情弧，显示失败摘要
        if failed_arcs:
            logger.warning(f"\n⚠️  失败剧情弧摘要:")
            for failed in failed_arcs:
                logger.warning(f"  - {failed['arc_id']}: {failed['error'][:100]}")
                logger.warning(f"    错误文件: {failed['error_file']}")
        
        # 🔥 返回所有 L2（包括已存在的和新提取的）
        logger.info(f"\n📚 加载所有 L2 剧情弧（包括已存在的）...")
        all_l2_arcs = self.l2_store.get_all_l2()
        logger.info(f"✅ 共加载 {len(all_l2_arcs)} 个 L2 剧情弧")
        
        return all_l2_arcs
    
    def _merge_l1_to_initial_l2(
        self,
        chunk: List[Dict],
        arc_id: str,
        chunk_ids: List[str]
    ) -> Dict:
        """
        3. 关系去重（相同的 source + target + type）
        4. 人物去重但记录所有出现
        5. 保留所有事件（重要性筛选交给 LLM）
        6. 摘要保留顺序，不做处理
        
        Args:
            chunk: L1 章节列表
            arc_id: 剧情弧 ID
            chunk_ids: 章节 ID 列表
            
        Returns:
            初始 L2 数据（优化后）
        """
        # 从 L1 store 读取完整的 L1 数据
        l1_data_list = []
        for chapter_id in chunk_ids:
            l1_data = self.l1_store.get_l1(chapter_id)
            if l1_data:
                l1_data_list.append(l1_data)
        
        # ========== 1. 合并事件（重新映射 ID + 移除 chunk 信息）==========
        all_events = []
        event_id_map = {}  # 旧 ID -> 新 ID 映射
        event_counter = 1
        
        for l1 in l1_data_list:
            tree_data = l1.get("tree_data", {})
            events = tree_data.get("events", [])
            chapter_id = l1.get("metadata", {}).get("chapter_id")
            chapter_order = l1.get("metadata", {}).get("chapter_num")
            
            for event in events:
                # 创建新的事件 ID（避免冲突）
                old_id = event.get("id")
                new_id = f"{arc_id}_evt_{event_counter:03d}"
                old_full_id = f"{chapter_id}_{old_id}"
                event_id_map[old_full_id] = new_id
                event_counter += 1
                
                # 优化事件数据：移除 chunk 信息，保留核心字段
                optimized_event = {
                    "id": new_id,
                    "original_id": old_id,  # 保留原始 ID 用于反向索引
                    "summary": event.get("summary"),
                    "type": event.get("type"),
                    "importance": event.get("importance"),
                    "participants": event.get("participants", []),
                    "caused_by": event.get("caused_by"),  # 稍后更新
                    "chapter_id": chapter_id,
                    "chapter_order": chapter_order
                }
                all_events.append(optimized_event)
        
        # 更新 caused_by 引用（映射到新的事件 ID）
        for event in all_events:
            if event["caused_by"]:
                old_ref = f"{event['chapter_id']}_{event['caused_by']}"
                event["caused_by"] = event_id_map.get(old_ref)
        
        # ========== 2. 合并人物（去重 + 记录所有出现）==========
        persons_dict = {}
        for l1 in l1_data_list:
            graph_data = l1.get("graph_data", {})
            entities = graph_data.get("entities", [])
            chapter_id = l1.get("metadata", {}).get("chapter_id")
            chapter_order = l1.get("metadata", {}).get("chapter_num")
            
            for entity in entities:
                if entity.get("type") != "Person":
                    continue
                
                name = entity.get("name")
                if name not in persons_dict:
                    # 首次出现，创建记录
                    persons_dict[name] = {
                        "name": name,
                        "type": "Person",
                        "role": entity.get("role"),
                        "importance": entity.get("importance", 0),
                        "first_chapter": chapter_order,
                        "appearances": [chapter_order]
                    }
                else:
                    # 后续出现，更新信息
                    # 取最高重要性
                    persons_dict[name]["importance"] = max(
                        persons_dict[name]["importance"],
                        entity.get("importance", 0)
                    )
                    # 记录出现章节
                    if chapter_order not in persons_dict[name]["appearances"]:
                        persons_dict[name]["appearances"].append(chapter_order)
        
        # 添加出现次数统计
        for person in persons_dict.values():
            person["total_appearances"] = len(person["appearances"])
        
        all_persons = list(persons_dict.values())
        
        # ========== 3. 合并关系（去重，不聚合）==========
        relationships_dict = {}
        for l1 in l1_data_list:
            graph_data = l1.get("graph_data", {})
            relations = graph_data.get("relations", [])
            chapter_id = l1.get("metadata", {}).get("chapter_id")
            chapter_order = l1.get("metadata", {}).get("chapter_num")
            
            for rel in relations:
                # 使用 (source, target, relation_type) 作为唯一键
                key = (rel.get("source"), rel.get("target"), rel.get("relation_type"))
                
                if key not in relationships_dict:
                    # 首次出现，保存关系
                    relationships_dict[key] = {
                        "source": rel.get("source"),
                        "target": rel.get("target"),
                        "relation_type": rel.get("relation_type"),
                        "sentiment": rel.get("sentiment"),
                        "chapter_id": chapter_id,
                        "chapter_order": chapter_order
                    }
                # 后续出现的相同关系，直接跳过（不聚合）
        
        all_relationships = list(relationships_dict.values())
        
        # ========== 4. 合并状态变更（去重）==========
        state_changes_dict = {}
        for l1 in l1_data_list:
            graph_data = l1.get("graph_data", {})
            state_changes = graph_data.get("state_changes", [])
            chapter_id = l1.get("metadata", {}).get("chapter_id")
            chapter_order = l1.get("metadata", {}).get("chapter_num")
            
            for sc in state_changes:
                # 使用 (entity, attribute) 作为唯一键
                key = (sc.get("entity"), sc.get("attribute"))
                
                if key not in state_changes_dict:
                    # 首次出现，保存状态变更
                    state_changes_dict[key] = {
                        "entity": sc.get("entity"),
                        "attribute": sc.get("attribute"),
                        "old_value": sc.get("old_value"),
                        "new_value": sc.get("new_value"),
                        "chapter_id": chapter_id,
                        "chapter_order": chapter_order
                    }
                # 后续出现的相同状态变更，直接跳过
        
        all_state_changes = list(state_changes_dict.values())
        
        # ========== 5. 合并伏笔（保留所有）==========
        all_open_loops = []
        for l1 in l1_data_list:
            graph_data = l1.get("graph_data", {})
            open_loops = graph_data.get("open_loops", [])
            chapter_id = l1.get("metadata", {}).get("chapter_id")
            chapter_order = l1.get("metadata", {}).get("chapter_num")
            
            for loop in open_loops:
                loop_with_chapter = {
                    "description": loop.get("description"),
                    "importance": loop.get("importance"),
                    "chapter_id": chapter_id,
                    "chapter_order": chapter_order
                }
                all_open_loops.append(loop_with_chapter)
        
        # ========== 6. 收集所有摘要（保留顺序，不做处理）==========
        all_summaries = []
        for l1 in l1_data_list:
            tree_data = l1.get("tree_data", {})
            summary_data = {
                "chapter_id": l1.get("metadata", {}).get("chapter_id"),
                "chapter_order": l1.get("metadata", {}).get("chapter_num"),
                "chapter_title": l1.get("metadata", {}).get("chapter_title"),
                "one_line_summary": tree_data.get("one_line_summary"),
                "detailed_summary": tree_data.get("detailed_summary"),
                "keywords": tree_data.get("keywords", [])
            }
            all_summaries.append(summary_data)
        
        # 构建初始 L2（优化后的数据）
        initial_l2 = {
            "arc_id": arc_id,
            "chapter_range": (chunk_ids[0], chunk_ids[-1]),  # 起止范围
            "chapter_count": len(chunk_ids),  # 章节数量
            
            # 优化后的原始数据
            "raw_data": {
                "events": all_events,  # 已重新映射 ID，移除 chunk 信息
                "persons": all_persons,  # 已去重，记录所有出现
                "relationships": all_relationships,  # 已去重
                "state_changes": all_state_changes,  # 已去重
                "open_loops": all_open_loops,  # 保留所有
                "summaries": all_summaries  # 保留顺序
            },
            
            # 统计信息
            "stats": {
                "total_events": len(all_events),
                "unique_persons": len(all_persons),
                "unique_relationships": len(all_relationships),
                "unique_state_changes": len(all_state_changes),
                "total_open_loops": len(all_open_loops)
            },
            
            "extracted_at": datetime.now().isoformat(),
            "is_initial": True
        }
        
        return initial_l2
    
    async def _build_l3_layer(self, l2_arcs: List[Dict]) -> Dict:
        """构建 L3 层（全局大纲）
        
        输出结构与L1一致：
        - metadata: 元数据
        - tree_data: 聚合的事件/实体（过滤低重要性）
        - graph_data: 聚合的关系
        - summary: 全局摘要
        """
        
        logger.info(f"  聚合 {len(l2_arcs)} 个剧情弧为全局大纲")
        
        try:
            # 1. 从L2聚合tree_data（过滤：只保留重要数据）
            all_events = []
            all_entities = []
            all_conflicts = []
            all_open_loops = []
            
            for arc in l2_arcs:
                tree_data = arc.get("tree_data", {})
                # 事件：只保留重要性>=8的
                events = tree_data.get("events", [])
                for e in events:
                    if isinstance(e, dict) and e.get("importance", 0) >= 8:
                        all_events.append(e)
                # 实体：全部保留
                all_entities.extend(tree_data.get("entities", []))
                # 冲突：全部保留
                all_conflicts.extend(tree_data.get("conflicts", []))
                # 伏笔：只保留Active的
                loops = tree_data.get("open_loops", [])
                for loop in loops:
                    if isinstance(loop, dict) and loop.get("status") == "Active":
                        all_open_loops.append(loop)
            
            # 2. 从L2聚合graph_data
            all_relationships = []
            for arc in l2_arcs:
                tree_data = arc.get("tree_data", {})
                all_relationships.extend(tree_data.get("relationships", []))
            
            # 3. 摘要聚合（纯代码）
            global_summary = aggregate_arcs_to_global_summary(l2_arcs)
            
            # 4. 构建统一结构的L3
            l3_global = {
                "unit_id": "global",
                "layer": "L3",
                
                # 元数据
                "metadata": {
                    "work_id": self.work_id,
                    "arc_count": len(l2_arcs),
                    "extracted_at": datetime.now().isoformat()
                },
                
                # tree_data（与L1结构一致，但内容是聚合后的）
                "tree_data": {
                    "events": all_events,           # 过滤后的重要事件
                    "entities": all_entities,       # 所有实体
                    "conflicts": all_conflicts,     # 所有冲突
                    "open_loops": all_open_loops    # 活跃伏笔
                },
                
                # graph_data（与L1结构一致）
                "graph_data": {
                    "relationships": all_relationships
                },
                
                # 摘要
                "summary": global_summary
            }
            
            # 5. 保存
            self.l3_store.save_l3(l3_global)
            
            logger.info(f"✅ L3 层完成: 事件{len(all_events)}, 实体{len(all_entities)}, 伏笔{len(all_open_loops)}")
            
            return l3_global
            
        except Exception as e:
            logger.error(f"❌ L3 层构建失败: {e}")
            raise
