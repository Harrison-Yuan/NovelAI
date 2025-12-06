"""
简化的数据库迁移脚本 - 直接使用SQLite
"""

import sqlite3
import os

def create_task_lists_table():
    """创建task_lists表"""
    try:
        # 数据库文件路径
        db_path = "/Users/harrison/myDocument/novelai/backend/ainovel.db"
        
        if not os.path.exists(db_path):
            print(f"❌ 数据库文件不存在: {db_path}")
            return False
        
        # 连接数据库
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        # 创建表
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS task_lists (
            id TEXT PRIMARY KEY,
            session_id TEXT NOT NULL,
            user_id TEXT NOT NULL,
            work_id TEXT,
            tasks TEXT NOT NULL,
            total INTEGER DEFAULT 0,
            completed INTEGER DEFAULT 0,
            in_progress INTEGER DEFAULT 0,
            pending INTEGER DEFAULT 0,
            is_active INTEGER DEFAULT 1,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """)
        
        # 创建索引
        cursor.execute("CREATE INDEX IF NOT EXISTS ix_task_lists_session_id ON task_lists(session_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS ix_task_lists_user_id ON task_lists(user_id)")
        cursor.execute("CREATE INDEX IF NOT EXISTS ix_task_lists_work_id ON task_lists(work_id)")
        
        conn.commit()
        conn.close()
        
        print("✅ task_lists表创建成功")
        return True
        
    except Exception as e:
        print(f"❌ 创建表失败: {e}")
        return False


if __name__ == "__main__":
    create_task_lists_table()
