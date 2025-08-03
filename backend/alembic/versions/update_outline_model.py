"""update outline model

Revision ID: update_outline_model
Revises: cb40a5e50621
Create Date: 2024-01-01 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import sqlite

# revision identifiers, used by Alembic.
revision = 'update_outline_model'
down_revision = 'cb40a5e50621'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 更新outlines表结构
    with op.batch_alter_table('outlines', schema=None) as batch_op:
        # 删除旧列
        batch_op.drop_column('content')
        batch_op.drop_column('chapters')
        
        # 修改work_id为非空
        batch_op.alter_column('work_id',
               existing_type=sa.VARCHAR(length=6),
               nullable=False)
        
        # 修改structure列为JSON类型
        batch_op.alter_column('structure',
               existing_type=sa.TEXT(),
               type_=sa.JSON(),
               nullable=False)
        
        # 添加新列
        batch_op.add_column(sa.Column('generation_prompt', sa.TEXT(), nullable=True))
        batch_op.add_column(sa.Column('generation_context', sa.JSON(), nullable=True))


def downgrade() -> None:
    # 回滚更改
    with op.batch_alter_table('outlines', schema=None) as batch_op:
        # 删除新列
        batch_op.drop_column('generation_context')
        batch_op.drop_column('generation_prompt')
        
        # 恢复旧列
        batch_op.add_column(sa.Column('content', sa.TEXT(), nullable=True))
        batch_op.add_column(sa.Column('chapters', sa.JSON(), nullable=True))
        
        # 恢复work_id为可空
        batch_op.alter_column('work_id',
               existing_type=sa.VARCHAR(length=6),
               nullable=True)
        
        # 恢复structure列为TEXT类型
        batch_op.alter_column('structure',
               existing_type=sa.JSON(),
               type_=sa.TEXT(),
               nullable=True) 