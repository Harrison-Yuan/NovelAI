"""
SQLite数据库初始化脚本

创建设定系统和伏笔回收的表结构
"""

from app.db.session import engine
from sqlalchemy import text


def init_knowledge_tables():
    """初始化知识图谱相关表"""
    
    with engine.connect() as conn:
        # ==================== 设定系统 ====================
        
        # 设定主表
        conn.execute(text("""
        CREATE TABLE IF NOT EXISTS world_settings (
            id TEXT PRIMARY KEY,
            work_id TEXT NOT NULL,
            name TEXT NOT NULL,
            category TEXT NOT NULL,
            subcategory TEXT,
            description TEXT,
            level TEXT,
            first_appearance_chapter TEXT,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
        """))
        
        # 设定层次关系表
        conn.execute(text("""
        CREATE TABLE IF NOT EXISTS setting_hierarchy (
            id TEXT PRIMARY KEY,
            parent_setting_id TEXT REFERENCES world_settings(id),
            child_setting_id TEXT REFERENCES world_settings(id),
            relationship_type TEXT,
            UNIQUE(parent_setting_id, child_setting_id)
        )
        """))
        
        # 设定引用关系表
        conn.execute(text("""
        CREATE TABLE IF NOT EXISTS setting_references (
            id TEXT PRIMARY KEY,
            from_setting_id TEXT REFERENCES world_settings(id),
            to_setting_id TEXT REFERENCES world_settings(id),
            reference_type TEXT,
            description TEXT
        )
        """))
        
        # 设定出现记录表
        conn.execute(text("""
        CREATE TABLE IF NOT EXISTS setting_appearances (
            id TEXT PRIMARY KEY,
            setting_id TEXT REFERENCES world_settings(id),
            chapter_id TEXT NOT NULL,
            context TEXT,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
        """))
        
        # ==================== 伏笔回收 ====================
        
        # 伏笔主表
        conn.execute(text("""
        CREATE TABLE IF NOT EXISTS foreshadowing (
            id TEXT PRIMARY KEY,
            work_id TEXT NOT NULL,
            name TEXT NOT NULL,
            plant_chapter_id TEXT NOT NULL,
            plant_content TEXT NOT NULL,
            type TEXT,
            importance TEXT,
            status TEXT DEFAULT '未回收',
            expected_impact TEXT,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
        """))
        
        # 伏笔回收记录表
        conn.execute(text("""
        CREATE TABLE IF NOT EXISTS foreshadowing_payoffs (
            id TEXT PRIMARY KEY,
            foreshadowing_id TEXT REFERENCES foreshadowing(id),
            payoff_chapter_id TEXT NOT NULL,
            payoff_content TEXT NOT NULL,
            payoff_type TEXT,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
        """))
        
        # 伏笔标签表
        conn.execute(text("""
        CREATE TABLE IF NOT EXISTS foreshadowing_tags (
            id TEXT PRIMARY KEY,
            foreshadowing_id TEXT REFERENCES foreshadowing(id),
            tag TEXT NOT NULL,
            UNIQUE(foreshadowing_id, tag)
        )
        """))
        
        # ==================== 索引 ====================
        
        # 设定系统索引
        conn.execute(text("CREATE INDEX IF NOT EXISTS idx_settings_category ON world_settings(category)"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS idx_settings_work ON world_settings(work_id)"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS idx_hierarchy_parent ON setting_hierarchy(parent_setting_id)"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS idx_hierarchy_child ON setting_hierarchy(child_setting_id)"))
        
        # 伏笔回收索引
        conn.execute(text("CREATE INDEX IF NOT EXISTS idx_foreshadowing_work ON foreshadowing(work_id)"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS idx_foreshadowing_status ON foreshadowing(status)"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS idx_foreshadowing_plant_chapter ON foreshadowing(plant_chapter_id)"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS idx_payoffs_foreshadowing ON foreshadowing_payoffs(foreshadowing_id)"))
        conn.execute(text("CREATE INDEX IF NOT EXISTS idx_payoffs_chapter ON foreshadowing_payoffs(payoff_chapter_id)"))
        
        conn.commit()
        
        print("✅ 知识图谱表结构初始化完成")


if __name__ == "__main__":
    init_knowledge_tables()
