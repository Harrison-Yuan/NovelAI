"""
初始化大纲模板数据
将前端的模板数据导入到数据库
"""
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.models import Outline, User, Work
from app.core.settings import DATABASE_URL
import json

# 创建数据库连接
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(bind=engine)

# 莲花地图模板数据
LOTUS_MAP_TEMPLATE = {
    "title": "莲花地图总纲",
    "structure": {
        "total_chapters": 100,
        "target_word_count": 300000,
        "narrative_structure": "莲花地图式",
        "chapters": [
            {
                "chapter_number": 1,
                "title": "第一章：核心舞台",
                "summary": "介绍核心舞台，埋下秘密线索",
                "word_count_target": 3000,
                "notes": "重点描写古老符文和隐藏机关"
            },
            {
                "chapter_number": 2,
                "title": "第二章：秘密揭示",
                "summary": "主角发现第一个秘密",
                "word_count_target": 3000,
                "notes": "引出守护者角色"
            },
            # 可以添加更多章节...
        ]
    },
    "generation_prompt": "莲花地图式大纲：核心舞台埋藏着一堆秘密，解密牵引起不同地图的探索。",
    "generation_context": {
        "template_type": "lotus_map",
        "core_elements": ["核心舞台", "秘密线索", "地图探索"],
        "key_characters": ["守护者", "探索者"]
    }
}

def init_templates():
    """初始化模板数据"""
    db = SessionLocal()
    
    try:
        # 获取第一个用户
        user = db.query(User).first()
        if not user:
            print("❌ 数据库中没有用户，请先创建用户")
            return
        
        # 获取第一个作品
        work = db.query(Work).filter(Work.user_id == user.id).first()
        if not work:
            print("❌ 数据库中没有作品，请先创建作品")
            return
        
        print(f"✅ 找到用户: {user.email} (ID: {user.id})")
        print(f"✅ 找到作品: {work.work_name} (ID: {work.id})")
        
        # 检查是否已存在
        existing = db.query(Outline).filter(
            Outline.title == LOTUS_MAP_TEMPLATE["title"],
            Outline.user_id == user.id
        ).first()
        
        if existing:
            print(f"⚠️  模板已存在: {existing.title} (ID: {existing.id})")
            return
        
        # 创建大纲
        outline = Outline(
            work_id=work.id,
            user_id=user.id,
            title=LOTUS_MAP_TEMPLATE["title"],
            structure=LOTUS_MAP_TEMPLATE["structure"],
            generation_prompt=LOTUS_MAP_TEMPLATE["generation_prompt"],
            generation_context=LOTUS_MAP_TEMPLATE["generation_context"]
        )
        
        db.add(outline)
        db.commit()
        db.refresh(outline)
        
        print(f"\n✅ 成功创建模板: {outline.title}")
        print(f"   ID: {outline.id}")
        print(f"   作品: {work.work_name}")
        print(f"   章节数: {len(outline.structure.get('chapters', []))}")
        
    except Exception as e:
        db.rollback()
        print(f"❌ 创建失败: {str(e)}")
        import traceback
        traceback.print_exc()
    
    finally:
        db.close()


if __name__ == "__main__":
    print("开始初始化大纲模板...")
    init_templates()
    print("\n完成！")
