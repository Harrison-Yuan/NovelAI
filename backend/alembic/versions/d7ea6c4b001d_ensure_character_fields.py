"""ensure_character_fields

Revision ID: d7ea6c4b001d
Revises: 0f256ff6ac9b
Create Date: 2025-11-23 23:59:46.208349

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd7ea6c4b001d'
down_revision: Union[str, None] = '0f256ff6ac9b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 使用 IF NOT EXISTS 逻辑，确保字段存在
    # 如果字段已存在，不会报错
    
    # 检查并添加 category_id 字段
    op.execute("""
        DO $$ 
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns 
                WHERE table_name='characters' AND column_name='category_id'
            ) THEN
                ALTER TABLE characters ADD COLUMN category_id VARCHAR(36);
                CREATE INDEX IF NOT EXISTS ix_characters_category_id ON characters(category_id);
                ALTER TABLE characters ADD CONSTRAINT fk_characters_category 
                    FOREIGN KEY (category_id) REFERENCES character_categories(id);
            END IF;
        END $$;
    """)
    
    # 检查并添加 appearance 字段
    op.execute("""
        DO $$ 
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns 
                WHERE table_name='characters' AND column_name='appearance'
            ) THEN
                ALTER TABLE characters ADD COLUMN appearance TEXT;
            END IF;
        END $$;
    """)
    
    # 检查并添加 other 字段
    op.execute("""
        DO $$ 
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns 
                WHERE table_name='characters' AND column_name='other'
            ) THEN
                ALTER TABLE characters ADD COLUMN other TEXT;
            END IF;
        END $$;
    """)
    
    # 检查并添加 character_relationship 字段
    op.execute("""
        DO $$ 
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns 
                WHERE table_name='characters' AND column_name='character_relationship'
            ) THEN
                ALTER TABLE characters ADD COLUMN character_relationship VARCHAR(50);
            END IF;
        END $$;
    """)
    
    # 检查并添加 character_status 字段
    op.execute("""
        DO $$ 
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM information_schema.columns 
                WHERE table_name='characters' AND column_name='character_status'
            ) THEN
                ALTER TABLE characters ADD COLUMN character_status VARCHAR(50);
            END IF;
        END $$;
    """)


def downgrade() -> None:
    # 不执行回滚，避免数据丢失
    pass
