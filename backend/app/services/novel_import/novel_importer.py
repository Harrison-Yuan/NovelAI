"""
小说导入器
负责将解析后的结构化数据导入数据库
"""
from typing import Dict, Any, Callable, Optional
from sqlalchemy.orm import Session

from app.core.logging_config import get_logger
from app.models import Work, Volume, Chapter
from app.schemas.work import WorkCreate

logger = get_logger(__name__)


class NovelImporter:
    """小说导入器"""
    
    @staticmethod
    async def import_to_database(
        db: Session,
        user_id: int,
        parsed_data: Dict[str, Any],
        update_progress: Optional[Callable] = None
    ) -> int:
        """
        将解析后的数据导入数据库
        
        Args:
            db: 数据库会话
            user_id: 用户ID
            parsed_data: 解析结果
            update_progress: 进度回调函数
            
        Returns:
            work_id: 创建的作品ID
        """
        if update_progress:
            await update_progress(0, "开始创建作品...")
        
        try:
            # 1. 创建作品
            work_name = parsed_data.get("work_name", "未命名作品")
            options = parsed_data.get("options", {})
            
            work = Work(
                user_id=user_id,
                work_name=work_name,
                novel_genre=options.get("genre", "其他"),
                writing_style=options.get("style", "现代"),
                core_selling_point=options.get("selling_point", ""),
                target_audience=options.get("audience", ""),
                protagonist_archetype=options.get("protagonist", ""),
                core_theme=options.get("theme", "")
            )
            db.add(work)
            db.flush()  # 获取work_id但不提交
            
            if update_progress:
                await update_progress(10, f"作品创建成功: {work_name}")
            
            # 2. 创建卷和章节
            volumes_data = parsed_data.get("volumes", [])
            total_volumes = len(volumes_data)
            
            # 用于计算全书章节顺序
            global_chapter_order = 0
            
            for vol_idx, volume_data in enumerate(volumes_data, 1):
                # 创建卷
                volume = Volume(
                    work_id=work.id,
                    user_id=user_id,
                    title=volume_data.get("title", f"第{vol_idx}卷"),
                    order=vol_idx
                )
                db.add(volume)
                db.flush()
                
                if update_progress:
                    progress = 10 + int((vol_idx / total_volumes) * 40)
                    await update_progress(progress, f"创建卷 {vol_idx}/{total_volumes}: {volume.title}")
                
                # 创建章节
                chapters_data = volume_data.get("chapters", [])
                total_chapters = len(chapters_data)
                
                for chap_idx, chapter_data in enumerate(chapters_data, 1):
                    global_chapter_order += 1
                    chapter = Chapter(
                        work_id=work.id,
                        volume_id=volume.id,
                        user_id=user_id,
                        title=chapter_data.get("title", f"第{chap_idx}章"),
                        content=chapter_data.get("content", ""),
                        order=global_chapter_order,
                        order_in_volume=chap_idx,
                        word_count=len(chapter_data.get("content", ""))
                    )
                    db.add(chapter)
                    
                    # 每10章更新一次进度
                    if chap_idx % 10 == 0:
                        if update_progress:
                            chap_progress = 50 + int((vol_idx / total_volumes) * 40) + int((chap_idx / total_chapters) * 10)
                            await update_progress(chap_progress, f"创建章节: {volume.title} - {chap_idx}/{total_chapters}")
            
            if update_progress:
                await update_progress(95, "提交数据...")
            
            # 3. 提交事务
            db.commit()
            
            if update_progress:
                await update_progress(100, "导入完成")
            
            logger.info(f"✅ 导入完成: work_id={work.id}, {total_volumes} 卷, {parsed_data.get('total_chapters', 0)} 章")
            
            return work.id
            
        except Exception as e:
            db.rollback()
            logger.error(f"❌ 导入失败: {str(e)}", exc_info=True)
            raise
