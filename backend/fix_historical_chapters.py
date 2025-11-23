"""
批量修复历史章节数据的格式问题
修复引号分离、段落格式等问题
"""

import asyncio
from sqlalchemy.orm import Session
from app.db.session import SessionLocal
from app.models import Chapter
from app.utils.paragraph_formatter import format_paragraphs
from app.core.logging_config import get_logger

logger = get_logger(__name__)


def fix_all_chapters():
    """批量修复所有章节的格式问题"""
    db: Session = SessionLocal()
    
    try:
        # 获取所有章节
        chapters = db.query(Chapter).all()
        total = len(chapters)
        
        logger.info(f"开始批量修复章节格式，共 {total} 个章节")
        
        fixed_count = 0
        skipped_count = 0
        error_count = 0
        
        for i, chapter in enumerate(chapters, 1):
            try:
                # 跳过空内容
                if not chapter.content or not chapter.content.strip():
                    logger.debug(f"[{i}/{total}] 跳过空章节: {chapter.id} - {chapter.title}")
                    skipped_count += 1
                    continue
                
                # 记录原始内容
                original_content = chapter.content
                original_length = len(original_content)
                
                # 格式化内容
                formatted_content = format_paragraphs(original_content)
                formatted_length = len(formatted_content)
                
                # 检查是否有变化
                if original_content == formatted_content:
                    logger.debug(f"[{i}/{total}] 无需修复: {chapter.id} - {chapter.title}")
                    skipped_count += 1
                    continue
                
                # 更新章节
                chapter.content = formatted_content
                chapter.word_count = formatted_length
                
                logger.info(
                    f"[{i}/{total}] ✅ 修复成功: {chapter.id} - {chapter.title} "
                    f"({original_length} → {formatted_length} 字)"
                )
                fixed_count += 1
                
                # 每10个章节提交一次
                if fixed_count % 10 == 0:
                    db.commit()
                    logger.info(f"已提交 {fixed_count} 个修复")
                
            except Exception as e:
                logger.error(f"[{i}/{total}] ❌ 修复失败: {chapter.id} - {chapter.title}, 错误: {str(e)}")
                error_count += 1
                continue
        
        # 最终提交
        db.commit()
        
        # 输出统计
        logger.info("=" * 60)
        logger.info("批量修复完成！")
        logger.info(f"总章节数: {total}")
        logger.info(f"修复成功: {fixed_count}")
        logger.info(f"无需修复: {skipped_count}")
        logger.info(f"修复失败: {error_count}")
        logger.info("=" * 60)
        
        return {
            "total": total,
            "fixed": fixed_count,
            "skipped": skipped_count,
            "errors": error_count
        }
        
    except Exception as e:
        logger.error(f"批量修复过程中发生错误: {str(e)}")
        db.rollback()
        raise
    finally:
        db.close()


def preview_fixes(limit: int = 5):
    """预览修复效果（不实际修改数据库）"""
    db: Session = SessionLocal()
    
    try:
        # 获取前N个有内容的章节
        chapters = db.query(Chapter).filter(
            Chapter.content.isnot(None),
            Chapter.content != ''
        ).limit(limit).all()
        
        logger.info(f"预览前 {len(chapters)} 个章节的修复效果：")
        logger.info("=" * 80)
        
        for i, chapter in enumerate(chapters, 1):
            original = chapter.content
            formatted = format_paragraphs(original)
            
            if original != formatted:
                logger.info(f"\n章节 {i}: {chapter.title} (ID: {chapter.id})")
                logger.info(f"原始长度: {len(original)} 字")
                logger.info(f"修复后长度: {len(formatted)} 字")
                logger.info("-" * 40)
                logger.info("原始内容前200字:")
                logger.info(original[:200])
                logger.info("-" * 40)
                logger.info("修复后内容前200字:")
                logger.info(formatted[:200])
                logger.info("=" * 80)
            else:
                logger.info(f"\n章节 {i}: {chapter.title} - 无需修复")
        
    finally:
        db.close()


if __name__ == "__main__":
    import sys
    
    if len(sys.argv) > 1 and sys.argv[1] == "--preview":
        # 预览模式
        limit = int(sys.argv[2]) if len(sys.argv) > 2 else 5
        print(f"\n🔍 预览模式：查看前 {limit} 个章节的修复效果\n")
        preview_fixes(limit)
    else:
        # 实际修复模式
        print("\n⚠️  即将批量修复所有章节数据！")
        print("这将修改数据库中的章节内容。")
        confirm = input("确认继续？(yes/no): ")
        
        if confirm.lower() == 'yes':
            print("\n开始批量修复...\n")
            result = fix_all_chapters()
            print(f"\n✅ 修复完成！")
            print(f"   修复成功: {result['fixed']} 个")
            print(f"   无需修复: {result['skipped']} 个")
            print(f"   修复失败: {result['errors']} 个")
        else:
            print("\n❌ 已取消")
