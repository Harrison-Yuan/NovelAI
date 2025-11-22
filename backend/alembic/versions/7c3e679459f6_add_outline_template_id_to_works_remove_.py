"""add_outline_template_id_to_works_remove_work_id_from_outlines

Revision ID: 7c3e679459f6
Revises: 70e3e01224ea
Create Date: 2025-11-23 00:09:50.290117

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '7c3e679459f6'
down_revision: Union[str, None] = '70e3e01224ea'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. 在 works 表添加 outline_template_id 字段
    op.add_column('works', sa.Column('outline_template_id', sa.String(length=6), nullable=True, comment='关联的大纲模板ID'))
    op.create_foreign_key('works_outline_template_id_fkey', 'works', 'outlines', ['outline_template_id'], ['id'])
    
    # 2. 删除 outlines 表的 work_id 外键约束
    op.drop_constraint('outlines_work_id_fkey', 'outlines', type_='foreignkey')
    
    # 3. 删除 outlines 表的 work_id 列
    op.drop_column('outlines', 'work_id')


def downgrade() -> None:
    # 1. 恢复 outlines 表的 work_id 列
    op.add_column('outlines', sa.Column('work_id', sa.String(length=6), nullable=True))
    op.create_foreign_key('outlines_work_id_fkey', 'outlines', 'works', ['work_id'], ['id'], ondelete='SET NULL')
    
    # 2. 删除 works 表的 outline_template_id 外键约束
    op.drop_constraint('works_outline_template_id_fkey', 'works', type_='foreignkey')
    
    # 3. 删除 works 表的 outline_template_id 列
    op.drop_column('works', 'outline_template_id')
