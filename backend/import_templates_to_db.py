"""
将导出的模板数据导入到数据库
使用方法：
1. 先在浏览器执行 export_templates_from_localstorage.py 中的代码
2. 将下载的 outline_templates_export.json 放到 backend 目录
3. 运行此脚本: uv run python import_templates_to_db.py
"""
import json
import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.models import Outline, User, Work
from app.core.settings import DATABASE_URL
from datetime import datetime

# 创建数据库连接
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(bind=engine)


def import_templates():
    """导入模板数据到数据库"""
    db = SessionLocal()
    
    try:
        # 读取导出的 JSON 文件
        json_file = 'outline_templates_export.json'
        if not os.path.exists(json_file):
            print(f"❌ 文件不存在: {json_file}")
            print(f"请先在浏览器中执行导出脚本，并将文件放到 backend 目录")
            return
        
        with open(json_file, 'r', encoding='utf-8') as f:
            templates = json.load(f)
        
        print(f"📦 读取到 {len(templates)} 个模板")
        print()
        
        # 获取第一个用户
        user = db.query(User).first()
        if not user:
            print("❌ 数据库中没有用户，请先创建用户")
            return
        
        print("📝 模板将作为独立的 Outline 记录存储（不关联 Work）")
        print()
        
        # 导入每个模板
        success_count = 0
        skip_count = 0
        error_count = 0
        
        for i, template in enumerate(templates, 1):
            try:
                template_name = template.get('name', f'未命名模板{i}')
                
                # 检查是否已存在
                existing = db.query(Outline).filter(
                    Outline.title == template_name,
                    Outline.user_id == user.id
                ).first()
                
                if existing:
                    print(f"⏭️  [{i}/{len(templates)}] 跳过已存在: {template_name}")
                    skip_count += 1
                    continue
                
                # 创建大纲记录（模板不关联 work_id）
                outline = Outline(
                    work_id=None,  # 模板不关联作品
                    user_id=user.id,
                    title=template_name,
                    structure={
                        "total_chapters": 0,
                        "target_word_count": 0,
                        "narrative_structure": template.get('category', 'general'),
                        "chapters": []
                    },
                    generation_prompt=template.get('description', ''),
                    generation_context={
                        "source": template.get('source', 'yuewen'),  # 通过 source 识别模板
                        "template_id": template.get('id', ''),
                        "category": template.get('category', 'general'),
                        "author": template.get('author', '阅文创作'),
                        "mindmap": template.get('mindMap'),
                        "usage_count": template.get('usageCount', 0),
                        "imported_at": datetime.now().isoformat(),
                        "is_template": True  # 标记为模板
                    }
                )
                
                db.add(outline)
                db.commit()
                db.refresh(outline)
                
                print(f"✅ [{i}/{len(templates)}] 导入成功: {template_name} (ID: {outline.id})")
                success_count += 1
                
            except Exception as e:
                print(f"❌ [{i}/{len(templates)}] 导入失败: {template.get('name', '未知')} - {str(e)}")
                error_count += 1
                db.rollback()
                continue
        
        print()
        print("=" * 60)
        print(f"📊 导入统计:")
        print(f"  ✅ 成功: {success_count}")
        print(f"  ⏭️  跳过: {skip_count}")
        print(f"  ❌ 失败: {error_count}")
        print(f"  📦 总计: {len(templates)}")
        print("=" * 60)
        
    except Exception as e:
        db.rollback()
        print(f"❌ 导入过程出错: {str(e)}")
        import traceback
        traceback.print_exc()
    
    finally:
        db.close()


if __name__ == "__main__":
    print("=" * 60)
    print("🚀 开始导入大纲模板到数据库")
    print("=" * 60)
    print()
    import_templates()
    print()
    print("✅ 完成！")
