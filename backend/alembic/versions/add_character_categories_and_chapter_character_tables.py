"""add character categories and chapter character tables

Revision ID: add_char_cat_001
Revises: fee3b0381fdd
Create Date: 2024-11-23 23:30:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

# revision identifiers, used by Alembic.
revision = 'add_char_cat_001'
down_revision = 'fee3b0381fdd'
branch_labels = None
depends_on = None


def upgrade():
    # 创建角色分类表
    op.create_table('character_categories',
        sa.Column('id', sa.String(length=36), nullable=False, comment='分类ID (UUID)'),
        sa.Column('name', sa.String(length=255), nullable=False, comment='分类名称'),
        sa.Column('work_id', sa.String(length=6), nullable=True, comment='所属作品ID'),
        sa.Column('order', sa.Integer(), nullable=True, comment='排序顺序'),
        sa.Column('user_id', sa.Integer(), nullable=False, comment='用户ID'),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
        sa.ForeignKeyConstraint(['work_id'], ['works.id'], ),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_character_categories_id'), 'character_categories', ['id'], unique=False)
    op.create_index(op.f('ix_character_categories_user_id'), 'character_categories', ['user_id'], unique=False)
    op.create_index(op.f('ix_character_categories_work_id'), 'character_categories', ['work_id'], unique=False)

    # 创建章节-角色关联表
    op.create_table('chapter_characters',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('chapter_id', sa.String(length=6), nullable=False, comment='章节ID'),
        sa.Column('character_id', sa.String(length=36), nullable=False, comment='角色ID (UUID)'),
        sa.Column('user_id', sa.Integer(), nullable=False, comment='用户ID'),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['chapter_id'], ['chapters.id'], ),
        sa.ForeignKeyConstraint(['character_id'], ['characters.id'], ),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_chapter_characters_chapter_id'), 'chapter_characters', ['chapter_id'], unique=False)
    op.create_index(op.f('ix_chapter_characters_character_id'), 'chapter_characters', ['character_id'], unique=False)
    op.create_index(op.f('ix_chapter_characters_id'), 'chapter_characters', ['id'], unique=False)
    op.create_index(op.f('ix_chapter_characters_user_id'), 'chapter_characters', ['user_id'], unique=False)

    # 修改角色表ID为UUID
    op.execute('ALTER TABLE characters MODIFY COLUMN id VARCHAR(36) NOT NULL COMMENT "角色ID (UUID)"')
    
    # 为角色表添加新字段
    op.add_column('characters', sa.Column('category_id', sa.String(length=36), nullable=True, comment='所属分类ID (UUID)'))
    op.add_column('characters', sa.Column('appearance', sa.Text(), nullable=True, comment='外貌特征'))
    op.add_column('characters', sa.Column('other', sa.Text(), nullable=True, comment='其他信息'))
    op.add_column('characters', sa.Column('character_relationship', sa.String(length=50), nullable=True, comment='与主角的关系'))
    op.add_column('characters', sa.Column('character_status', sa.String(length=50), nullable=True, comment='当前状态'))
    op.create_index(op.f('ix_characters_category_id'), 'characters', ['category_id'], unique=False)
    op.create_foreign_key(None, 'characters', 'character_categories', ['category_id'], ['id'])


def downgrade():
    # 删除角色表的外键和新字段
    op.drop_constraint(None, 'characters', type_='foreignkey')
    op.drop_index(op.f('ix_characters_category_id'), table_name='characters')
    op.drop_column('characters', 'character_status')
    op.drop_column('characters', 'character_relationship')
    op.drop_column('characters', 'other')
    op.drop_column('characters', 'appearance')
    op.drop_column('characters', 'category_id')
    
    # 恢复角色表ID为原来的长度
    op.execute('ALTER TABLE characters MODIFY COLUMN id VARCHAR(6) NOT NULL COMMENT "角色ID"')

    # 删除章节-角色关联表
    op.drop_index(op.f('ix_chapter_characters_user_id'), table_name='chapter_characters')
    op.drop_index(op.f('ix_chapter_characters_id'), table_name='chapter_characters')
    op.drop_index(op.f('ix_chapter_characters_character_id'), table_name='chapter_characters')
    op.drop_index(op.f('ix_chapter_characters_chapter_id'), table_name='chapter_characters')
    op.drop_table('chapter_characters')

    # 删除角色分类表
    op.drop_index(op.f('ix_character_categories_work_id'), table_name='character_categories')
    op.drop_index(op.f('ix_character_categories_user_id'), table_name='character_categories')
    op.drop_index(op.f('ix_character_categories_id'), table_name='character_categories')
    op.drop_table('character_categories')
