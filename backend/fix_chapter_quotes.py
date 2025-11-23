"""
修复章节内容中的引号完整性问题
"""
import asyncio
from sqlalchemy.orm import Session
from app.db.session import SessionLocal
from app.models import Chapter
from app.utils.paragraph_formatter import format_paragraphs


def fix_chapter_quotes(db: Session, preview: bool = True, limit: int = None):
    """
    修复章节引号完整性
    
    Args:
        db: 数据库会话
        preview: 是否只预览，不实际修改
        limit: 限制处理的章节数量
    """
    # 查询所有有内容的章节
    query = db.query(Chapter).filter(Chapter.content.isnot(None), Chapter.content != '')
    
    if limit:
        query = query.limit(limit)
    
    chapters = query.all()
    
    print(f"找到 {len(chapters)} 个章节需要检查")
    
    fixed_count = 0
    error_count = 0
    
    for i, chapter in enumerate(chapters, 1):
        try:
            original_content = chapter.content
            
            # 使用段落格式化器修复引号（包含成对符号检查）
            fixed_content = format_paragraphs(original_content)
            
            # 检查是否有变化
            if original_content != fixed_content:
                print(f"\n{'='*60}")
                print(f"章节 {i}/{len(chapters)}: {chapter.title} (ID: {chapter.id})")
                print(f"用户ID: {chapter.user_id}")
                print(f"原始长度: {len(original_content)}, 修复后长度: {len(fixed_content)}")
                
                # 显示前100个字符的对比
                print(f"\n原始内容（前100字）:\n{original_content[:100]}")
                print(f"\n修复后内容（前100字）:\n{fixed_content[:100]}")
                
                if not preview:
                    chapter.content = fixed_content
                    fixed_count += 1
                    print("✅ 已修复")
                else:
                    print("⚠️  预览模式，未实际修改")
                    fixed_count += 1
            
        except Exception as e:
            print(f"处理章节 {chapter.id} 时出错: {str(e)}")
            error_count += 1
            continue
    
    if not preview:
        db.commit()
        print(f"\n{'='*60}")
        print(f"✅ 修复完成！")
        print(f"总计: {len(chapters)} 个章节")
        print(f"修复: {fixed_count} 个章节")
        print(f"错误: {error_count} 个章节")
    else:
        print(f"\n{'='*60}")
        print(f"📋 预览完成！")
        print(f"总计: {len(chapters)} 个章节")
        print(f"需要修复: {fixed_count} 个章节")
        print(f"错误: {error_count} 个章节")
        print(f"\n运行 uv run python fix_chapter_quotes.py --fix 来实际修复")


def main():
    import argparse
    
    parser = argparse.ArgumentParser(description='修复章节引号完整性')
    parser.add_argument('--fix', action='store_true', help='实际修复（默认只预览）')
    parser.add_argument('--limit', type=int, help='限制处理的章节数量')
    
    args = parser.parse_args()
    
    db = SessionLocal()
    try:
        fix_chapter_quotes(
            db=db,
            preview=not args.fix,
            limit=args.limit
        )
    finally:
        db.close()


if __name__ == "__main__":
    main()
