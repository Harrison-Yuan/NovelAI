"""将整数ID转换为哈希ID的迁移脚本

Revision ID: 9a7c3f4d2e1b
Revises: 
Create Date: 2023-05-21 10:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import sqlite
from app.utils.id_generator import generate_unique_hash_id
import random


# revision identifiers, used by Alembic.
revision = '9a7c3f4d2e1b'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    """升级数据库，将整数ID转换为哈希ID"""
    
    # 获取数据库连接
    connection = op.get_bind()
    
    # 为了便于迁移，我们使用临时表替换的方式
    # 创建新的works表（临时表）
    op.create_table('works_new',
        sa.Column('id', sa.String(6), primary_key=True, index=True),
        sa.Column('title', sa.String(255), nullable=False),
        sa.Column('type', sa.String(50), nullable=False),
        sa.Column('style', sa.String(50), nullable=False),
        sa.Column('concept', sa.Text(), nullable=True),
        sa.Column('outline', sa.Text(), nullable=True),
        sa.Column('content', sa.Text(), nullable=True),
        sa.Column('user_id', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
    )
    
    # 从旧表获取所有作品数据
    old_works = connection.execute(sa.text("SELECT * FROM works")).fetchall()
    
    # 用于存储旧ID到新ID的映射，方便后续更新关联表
    id_mapping = {}
    
    # 设置随机种子确保可重复性
    random.seed(42)
    
    # 将数据插入到新表，生成哈希ID
    for work in old_works:
        old_id = work[0]  # 假设第一列是id
        hash_id = generate_unique_hash_id(list(id_mapping.values()))
        id_mapping[old_id] = hash_id
        
        # 将旧数据插入到新表，使用新生成的哈希ID
        connection.execute(
            sa.text(
                """
                INSERT INTO works_new (id, title, type, style, concept, outline, content, user_id, created_at, updated_at)
                VALUES (:id, :title, :type, :style, :concept, :outline, :content, :user_id, :created_at, :updated_at)
                """
            ),
            {
                'id': hash_id,
                'title': work[1],  # title
                'type': work[2],   # type
                'style': work[3],  # style
                'concept': work[4], # concept
                'outline': work[5], # outline
                'content': work[6], # content
                'user_id': work[7], # user_id
                'created_at': work[8], # created_at
                'updated_at': work[9]  # updated_at
            }
        )
    
    # 删除旧表
    op.drop_table('works')
    
    # 将新表重命名为原表名
    op.rename_table('works_new', 'works')
    
    # 创建索引
    op.create_index(op.f('ix_works_id'), 'works', ['id'], unique=False)
    
    # 如果有其他表引用了works表的id，需要更新这些表中的引用
    # 例如，如果characters表引用works表的id，需要更新characters表中的work_id字段
    # 在此迁移中我们仅处理works表


def downgrade() -> None:
    """回滚数据库，将哈希ID转换回整数ID"""
    
    # 获取数据库连接
    connection = op.get_bind()
    
    # 创建临时表（使用整数ID）
    op.create_table('works_old',
        sa.Column('id', sa.Integer(), primary_key=True, autoincrement=True, index=True),
        sa.Column('title', sa.String(255), nullable=False),
        sa.Column('type', sa.String(50), nullable=False),
        sa.Column('style', sa.String(50), nullable=False),
        sa.Column('concept', sa.Text(), nullable=True),
        sa.Column('outline', sa.Text(), nullable=True),
        sa.Column('content', sa.Text(), nullable=True),
        sa.Column('user_id', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
    )
    
    # 从新表获取所有作品数据
    new_works = connection.execute(sa.text("SELECT * FROM works")).fetchall()
    
    # 将数据插入到旧表，恢复整数ID
    for i, work in enumerate(new_works, 1):
        # 将旧数据插入到新表，使用自增整数ID
        connection.execute(
            sa.text(
                """
                INSERT INTO works_old (id, title, type, style, concept, outline, content, user_id, created_at, updated_at)
                VALUES (:id, :title, :type, :style, :concept, :outline, :content, :user_id, :created_at, :updated_at)
                """
            ),
            {
                'id': i,  # 使用自增整数ID
                'title': work[1],  # title
                'type': work[2],   # type
                'style': work[3],  # style
                'concept': work[4], # concept
                'outline': work[5], # outline
                'content': work[6], # content
                'user_id': work[7], # user_id
                'created_at': work[8], # created_at
                'updated_at': work[9]  # updated_at
            }
        )
    
    # 删除新表
    op.drop_table('works')
    
    # 将旧表重命名为原表名
    op.rename_table('works_old', 'works')
    
    # 创建索引
    op.create_index(op.f('ix_works_id'), 'works', ['id'], unique=False) 