"""临时脚本：创建数据库表"""
from app.models import Base
from app.db.session import engine

print("Creating all tables...")
Base.metadata.create_all(bind=engine)
print("✅ Tables created successfully")
