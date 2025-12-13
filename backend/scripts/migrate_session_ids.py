"""
数据迁移脚本：为现有的空 session_id 消息生成会话 ID

使用方法:
    cd /Users/harrison/myDocument/novelai/backend
    python scripts/migrate_session_ids.py
"""
import sys
import os
from pathlib import Path

# 添加项目根目录到 Python 路径
backend_dir = Path(__file__).parent.parent
sys.path.insert(0, str(backend_dir))

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.langgraph_agent.memory_store import ConversationMessage, DB_PATH
from collections import defaultdict
import uuid
from datetime import datetime


def migrate_empty_sessions():
    """为空 session_id 的消息生成会话 ID"""
    
    print(f"📂 数据库路径: {DB_PATH}")
    
    # 备份数据库
    backup_path = f"{DB_PATH}.backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    import shutil
    if os.path.exists(DB_PATH):
        shutil.copy2(DB_PATH, backup_path)
        print(f"✅ 数据库已备份到: {backup_path}")
    
    # 连接数据库
    engine = create_engine(f"sqlite:///{DB_PATH}", connect_args={"check_same_thread": False})
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    
    db = SessionLocal()
    try:
        # 查找所有 session_id 为空的消息
        empty_session_messages = db.query(ConversationMessage).filter(
            ConversationMessage.session_id.is_(None)
        ).all()
        
        if not empty_session_messages:
            print("✅ 没有需要迁移的数据")
            return
        
        print(f"📊 找到 {len(empty_session_messages)} 条需要迁移的消息")
        
        # 按 user_id + work_id 分组
        groups = defaultdict(list)
        for msg in empty_session_messages:
            key = f"{msg.user_id}:{msg.work_id}"
            groups[key].append(msg)
        
        print(f"📊 共 {len(groups)} 个作品需要生成会话ID")
        
        # 为每组生成一个 session_id
        migrated_count = 0
        for key, msgs in groups.items():
            user_id, work_id = key.split(":", 1)
            session_id = f"migrated_{uuid.uuid4().hex[:16]}"
            
            print(f"  🔄 {key}: 生成会话 {session_id}，包含 {len(msgs)} 条消息")
            
            for msg in msgs:
                msg.session_id = session_id
                migrated_count += 1
        
        # 提交更改
        db.commit()
        
        print(f"\n✅ 迁移完成!")
        print(f"   - 处理了 {len(groups)} 个作品")
        print(f"   - 更新了 {migrated_count} 条消息")
        print(f"   - 备份文件: {backup_path}")
        
    except Exception as e:
        db.rollback()
        print(f"❌ 迁移失败: {e}")
        import traceback
        traceback.print_exc()
    finally:
        db.close()


def verify_migration():
    """验证迁移结果"""
    print("\n🔍 验证迁移结果...")
    
    engine = create_engine(f"sqlite:///{DB_PATH}", connect_args={"check_same_thread": False})
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    
    db = SessionLocal()
    try:
        # 统计空 session_id 的消息
        empty_count = db.query(ConversationMessage).filter(
            ConversationMessage.session_id.is_(None)
        ).count()
        
        # 统计总消息数
        total_count = db.query(ConversationMessage).count()
        
        # 统计会话数
        from sqlalchemy import func
        session_count = db.query(
            func.count(func.distinct(ConversationMessage.session_id))
        ).filter(
            ConversationMessage.session_id.isnot(None)
        ).scalar()
        
        print(f"📊 验证结果:")
        print(f"   - 总消息数: {total_count}")
        print(f"   - 空 session_id: {empty_count}")
        print(f"   - 会话数: {session_count}")
        
        if empty_count == 0:
            print("✅ 所有消息都有 session_id")
        else:
            print(f"⚠️  还有 {empty_count} 条消息没有 session_id")
        
    finally:
        db.close()


if __name__ == "__main__":
    print("=" * 60)
    print("会话ID迁移脚本")
    print("=" * 60)
    
    migrate_empty_sessions()
    verify_migration()
    
    print("\n" + "=" * 60)
    print("迁移完成！")
    print("=" * 60)
