"""add abstract tables

Revision ID: add_abstract_tables
Revises: 
Create Date: 2024-11-27 19:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

# revision identifiers, used by Alembic.
revision = 'add_abstract_tables'
down_revision = None  # 请根据实际情况修改为上一个版本ID
branch_labels = None
depends_on = None


def upgrade():
    """创建抽象索引相关表"""
    
    # 1. 章节抽象表
    op.create_table(
        'chapter_abstracts',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('chapter_id', sa.String(6), nullable=False, comment='章节ID'),
        sa.Column('chapter_number', sa.Integer(), nullable=False, comment='章节序号'),
        sa.Column('work_id', sa.String(6), nullable=False, comment='作品ID'),
        sa.Column('volume_id', sa.String(6), nullable=True, comment='卷ID'),
        sa.Column('user_id', sa.Integer(), nullable=False, comment='用户ID'),
        sa.Column('abstract', sa.JSON(), nullable=False, comment='章节抽象数据'),
        sa.Column('vector_id', sa.Integer(), nullable=True, comment='Faiss向量索引ID'),
        sa.Column('created_at', sa.DateTime(), nullable=True, comment='创建时间'),
        sa.Column('updated_at', sa.DateTime(), nullable=True, comment='更新时间'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('chapter_id')
    )
    
    # 创建索引
    op.create_index('ix_chapter_abstracts_chapter_id', 'chapter_abstracts', ['chapter_id'])
    op.create_index('ix_chapter_abstracts_work_id', 'chapter_abstracts', ['work_id'])
    op.create_index('ix_chapter_abstracts_volume_id', 'chapter_abstracts', ['volume_id'])
    op.create_index('ix_chapter_abstracts_user_id', 'chapter_abstracts', ['user_id'])
    
    # 2. 卷级抽象表
    op.create_table(
        'volume_abstracts',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('volume_id', sa.String(6), nullable=False, comment='卷ID'),
        sa.Column('volume_number', sa.Integer(), nullable=False, comment='卷序号'),
        sa.Column('work_id', sa.String(6), nullable=False, comment='作品ID'),
        sa.Column('user_id', sa.Integer(), nullable=False, comment='用户ID'),
        sa.Column('abstract', sa.JSON(), nullable=False, comment='卷级抽象数据'),
        sa.Column('vector_id', sa.Integer(), nullable=True, comment='Faiss向量索引ID'),
        sa.Column('created_at', sa.DateTime(), nullable=True, comment='创建时间'),
        sa.Column('updated_at', sa.DateTime(), nullable=True, comment='更新时间'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('volume_id')
    )
    
    # 创建索引
    op.create_index('ix_volume_abstracts_volume_id', 'volume_abstracts', ['volume_id'])
    op.create_index('ix_volume_abstracts_work_id', 'volume_abstracts', ['work_id'])
    op.create_index('ix_volume_abstracts_user_id', 'volume_abstracts', ['user_id'])
    
    # 3. 作品级抽象表
    op.create_table(
        'work_abstracts',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('work_id', sa.String(6), nullable=False, comment='作品ID'),
        sa.Column('user_id', sa.Integer(), nullable=False, comment='用户ID'),
        sa.Column('abstract', sa.JSON(), nullable=False, comment='作品级抽象数据'),
        sa.Column('vector_id', sa.Integer(), nullable=True, comment='Faiss向量索引ID'),
        sa.Column('created_at', sa.DateTime(), nullable=True, comment='创建时间'),
        sa.Column('updated_at', sa.DateTime(), nullable=True, comment='更新时间'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('work_id')
    )
    
    # 创建索引
    op.create_index('ix_work_abstracts_work_id', 'work_abstracts', ['work_id'])
    op.create_index('ix_work_abstracts_user_id', 'work_abstracts', ['user_id'])
    
    # 4. 情节进展索引表
    op.create_table(
        'plot_structure_indexes',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('work_id', sa.String(6), nullable=False, comment='作品ID'),
        sa.Column('user_id', sa.Integer(), nullable=False, comment='用户ID'),
        sa.Column('plot_structure', sa.JSON(), nullable=False, comment='情节进展结构'),
        sa.Column('current_position', sa.JSON(), nullable=True, comment='当前创作位置'),
        sa.Column('created_at', sa.DateTime(), nullable=True, comment='创建时间'),
        sa.Column('updated_at', sa.DateTime(), nullable=True, comment='更新时间'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('work_id')
    )
    
    # 创建索引
    op.create_index('ix_plot_structure_indexes_work_id', 'plot_structure_indexes', ['work_id'])
    op.create_index('ix_plot_structure_indexes_user_id', 'plot_structure_indexes', ['user_id'])


def downgrade():
    """删除抽象索引相关表"""
    
    # 删除索引
    op.drop_index('ix_plot_structure_indexes_user_id', 'plot_structure_indexes')
    op.drop_index('ix_plot_structure_indexes_work_id', 'plot_structure_indexes')
    op.drop_index('ix_work_abstracts_user_id', 'work_abstracts')
    op.drop_index('ix_work_abstracts_work_id', 'work_abstracts')
    op.drop_index('ix_volume_abstracts_user_id', 'volume_abstracts')
    op.drop_index('ix_volume_abstracts_work_id', 'volume_abstracts')
    op.drop_index('ix_volume_abstracts_volume_id', 'volume_abstracts')
    op.drop_index('ix_chapter_abstracts_user_id', 'chapter_abstracts')
    op.drop_index('ix_chapter_abstracts_volume_id', 'chapter_abstracts')
    op.drop_index('ix_chapter_abstracts_work_id', 'chapter_abstracts')
    op.drop_index('ix_chapter_abstracts_chapter_id', 'chapter_abstracts')
    
    # 删除表
    op.drop_table('plot_structure_indexes')
    op.drop_table('work_abstracts')
    op.drop_table('volume_abstracts')
    op.drop_table('chapter_abstracts')
