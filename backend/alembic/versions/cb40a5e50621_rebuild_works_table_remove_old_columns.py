"""rebuild_works_table_remove_old_columns

Revision ID: cb40a5e50621
Revises: e6e46188cfa9
Create Date: 2025-07-09 19:18:24.288753

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.orm import Session
from sqlalchemy import Table, MetaData


# revision identifiers, used by Alembic.
revision: str = 'cb40a5e50621'
down_revision: Union[str, None] = 'e6e46188cfa9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 重建works表，只保留新的字段结构
    # 1. 重命名旧表
    op.rename_table('works', 'works_old')
    
    # 2. 创建新的works表结构
    op.create_table('works',
        sa.Column('id', sa.String(length=6), nullable=False),
        sa.Column('work_name', sa.String(length=255), nullable=False, comment='作品名称'),
        sa.Column('novel_genre', sa.String(length=50), nullable=False, comment='小说类型'),
        sa.Column('writing_style', sa.String(length=50), nullable=False, comment='写作风格'),
        sa.Column('basic_info_extra', sa.JSON(), nullable=True, comment='基本信息扩展字段'),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id')
    )
    
    # 3. 创建索引
    op.create_index(op.f('ix_works_user_id'), 'works', ['user_id'], unique=False)
    
    # 4. 从旧表迁移数据，使用ORM操作
    bind = op.get_bind()
    session = Session(bind=bind)
    
    # 定义临时表结构用于ORM操作
    metadata = MetaData()
    
    # 旧表结构
    works_old = Table('works_old', metadata,
        sa.Column('id', sa.String(6), primary_key=True),
        sa.Column('title', sa.String(255)),
        sa.Column('type', sa.String(50)),
        sa.Column('style', sa.String(50)),
        sa.Column('concept', sa.Text),
        sa.Column('outline', sa.Text),
        sa.Column('content', sa.Text),
        sa.Column('work_name', sa.String(255)),
        sa.Column('novel_genre', sa.String(50)),
        sa.Column('writing_style', sa.String(50)),
        sa.Column('basic_info_extra', sa.JSON),
        sa.Column('user_id', sa.Integer),
        sa.Column('created_at', sa.DateTime),
        sa.Column('updated_at', sa.DateTime),
    )
    
    # 新表结构
    works_new = Table('works', metadata,
        sa.Column('id', sa.String(6), primary_key=True),
        sa.Column('work_name', sa.String(255), nullable=False),
        sa.Column('novel_genre', sa.String(50), nullable=False),
        sa.Column('writing_style', sa.String(50), nullable=False),
        sa.Column('basic_info_extra', sa.JSON),
        sa.Column('user_id', sa.Integer, nullable=False),
        sa.Column('created_at', sa.DateTime),
        sa.Column('updated_at', sa.DateTime),
    )
    
    try:
        # 读取旧表数据
        old_works = session.execute(sa.select(works_old)).fetchall()
        
        # 转换并插入新表
        for old_work in old_works:
            # 数据映射和默认值处理
            work_name = old_work.work_name or old_work.title or '未命名作品'
            novel_genre = old_work.novel_genre or old_work.type or '其他'
            writing_style = old_work.writing_style or old_work.style or '其他'
            basic_info_extra = old_work.basic_info_extra or {}
            
            # 插入新表
            session.execute(works_new.insert().values(
                id=old_work.id,
                work_name=work_name,
                novel_genre=novel_genre,
                writing_style=writing_style,
                basic_info_extra=basic_info_extra,
                user_id=old_work.user_id,
                created_at=old_work.created_at,
                updated_at=old_work.updated_at
            ))
        
        session.commit()
    except Exception as e:
        session.rollback()
        raise e
    finally:
        session.close()
    
    # 5. 删除旧表
    op.drop_table('works_old')


def downgrade() -> None:
    # 回滚：重建包含旧字段的表结构
    # 1. 重命名当前表
    op.rename_table('works', 'works_new')
    
    # 2. 创建旧的works表结构
    op.create_table('works',
        sa.Column('id', sa.String(length=6), nullable=False),
        sa.Column('title', sa.String(length=255), nullable=False),
        sa.Column('type', sa.String(length=50), nullable=False),
        sa.Column('style', sa.String(length=50), nullable=False),
        sa.Column('concept', sa.Text(), nullable=True),
        sa.Column('outline', sa.Text(), nullable=True),
        sa.Column('content', sa.Text(), nullable=True),
        sa.Column('user_id', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id')
    )
    
    # 3. 创建旧的索引
    op.create_index(op.f('ix_works_new_id'), 'works', ['id'], unique=False)
    
    # 4. 从新表迁移数据回旧字段，使用ORM操作
    bind = op.get_bind()
    session = Session(bind=bind)
    
    # 定义临时表结构用于ORM操作
    metadata = MetaData()
    
    # 新表结构
    works_new = Table('works_new', metadata,
        sa.Column('id', sa.String(6), primary_key=True),
        sa.Column('work_name', sa.String(255)),
        sa.Column('novel_genre', sa.String(50)),
        sa.Column('writing_style', sa.String(50)),
        sa.Column('basic_info_extra', sa.JSON),
        sa.Column('user_id', sa.Integer),
        sa.Column('created_at', sa.DateTime),
        sa.Column('updated_at', sa.DateTime),
    )
    
    # 旧表结构
    works_old = Table('works', metadata,
        sa.Column('id', sa.String(6), primary_key=True),
        sa.Column('title', sa.String(255), nullable=False),
        sa.Column('type', sa.String(50), nullable=False),
        sa.Column('style', sa.String(50), nullable=False),
        sa.Column('concept', sa.Text),
        sa.Column('outline', sa.Text),
        sa.Column('content', sa.Text),
        sa.Column('user_id', sa.Integer),
        sa.Column('created_at', sa.DateTime),
        sa.Column('updated_at', sa.DateTime),
    )
    
    try:
        # 读取新表数据
        new_works = session.execute(sa.select(works_new)).fetchall()
        
        # 转换并插入旧表
        for new_work in new_works:
            # 数据映射
            session.execute(works_old.insert().values(
                id=new_work.id,
                title=new_work.work_name,
                type=new_work.novel_genre,
                style=new_work.writing_style,
                concept='',  # 空字符串作为默认值
                outline='',  # 空字符串作为默认值
                content='',  # 空字符串作为默认值
                user_id=new_work.user_id,
                created_at=new_work.created_at,
                updated_at=new_work.updated_at
            ))
        
        session.commit()
    except Exception as e:
        session.rollback()
        raise e
    finally:
        session.close()
    
    # 5. 删除新表
    op.drop_table('works_new')
