"""
园丁任务调度器

负责在合适的时机触发园丁维护任务
"""

import asyncio
from typing import Optional

from app.core.logging_config import get_logger
from app.services.knowledge_graph.gardener_agent import get_gardener_agent

logger = get_logger(__name__)


class GardenerScheduler:
    """
    园丁任务调度器
    
    触发策略：
    - 每处理 N 章触发一次维护
    - 支持手动触发
    """
    
    def __init__(self, trigger_interval: int = 5):
        """
        Args:
            trigger_interval: 每处理多少章触发一次维护（默认 5 章）
        """
        self.trigger_interval = trigger_interval
        self.chapter_counter = 0
        self.last_trigger_chapter: Optional[str] = None
        
        logger.info(f"🌱 园丁调度器初始化: 每 {trigger_interval} 章触发一次维护")
    
    async def on_chapter_processed(self, chapter_id: str, work_id: str):
        """
        章节处理完成时调用
        
        Args:
            chapter_id: 处理完成的章节ID
            work_id: 作品ID
        """
        self.chapter_counter += 1
        
        logger.debug(f"📊 章节计数: {self.chapter_counter}/{self.trigger_interval}")
        
        if self.chapter_counter >= self.trigger_interval:
            logger.info(f"🌱 触发园丁维护 (已处理 {self.chapter_counter} 章)")
            
            # 异步执行维护任务（不阻塞主流程）
            asyncio.create_task(self._run_maintenance_async(chapter_id, work_id))
            
            # 重置计数器
            self.chapter_counter = 0
            self.last_trigger_chapter = chapter_id
    
    async def _run_maintenance_async(self, chapter_id: str, work_id: str):
        """
        异步执行维护任务
        
        Args:
            chapter_id: 触发维护的章节ID
            work_id: 作品ID
        """
        try:
            gardener = await get_gardener_agent()
            report = await gardener.run_maintenance(work_id, chapter_id)
            
            logger.info(f"✅ 园丁维护完成")
            logger.debug(f"   维护报告: {report}")
            
        except Exception as e:
            logger.error(f"❌ 园丁维护失败: {e}", exc_info=True)
    
    async def trigger_manual_maintenance(self, chapter_id: str, work_id: str):
        """
        手动触发维护任务
        
        Args:
            chapter_id: 当前章节ID
            work_id: 作品ID
            
        Returns:
            维护报告
        """
        logger.info(f"🌱 手动触发园丁维护 (章节: {chapter_id})")
        
        gardener = await get_gardener_agent()
        report = await gardener.run_maintenance(work_id, chapter_id)
        
        self.last_trigger_chapter = chapter_id
        
        return report
    
    def reset_counter(self):
        """重置章节计数器"""
        self.chapter_counter = 0
        logger.info("🔄 园丁计数器已重置")
    
    def get_status(self) -> dict:
        """
        获取调度器状态
        
        Returns:
            状态信息
        """
        return {
            "trigger_interval": self.trigger_interval,
            "chapter_counter": self.chapter_counter,
            "chapters_until_next_trigger": self.trigger_interval - self.chapter_counter,
            "last_trigger_chapter": self.last_trigger_chapter
        }


# 全局单例
_gardener_scheduler: Optional[GardenerScheduler] = None


def get_gardener_scheduler(trigger_interval: int = 5) -> GardenerScheduler:
    """
    获取园丁调度器单例
    
    Args:
        trigger_interval: 触发间隔（仅在首次创建时生效）
    """
    global _gardener_scheduler
    
    if _gardener_scheduler is None:
        _gardener_scheduler = GardenerScheduler(trigger_interval)
    
    return _gardener_scheduler
