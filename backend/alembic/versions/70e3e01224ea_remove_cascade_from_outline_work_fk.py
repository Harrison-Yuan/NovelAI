"""remove_cascade_from_outline_work_fk

Revision ID: 70e3e01224ea
Revises: 07c245d7cd12
Create Date: 2025-11-23 00:06:49.987353

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '70e3e01224ea'
down_revision: Union[str, None] = '07c245d7cd12'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 删除带级联的外键约束
    op.drop_constraint('outlines_work_id_fkey', 'outlines', type_='foreignkey')
    
    # 重新创建外键约束，不带级联删除（模板独立存在）
    op.create_foreign_key(
        'outlines_work_id_fkey',
        'outlines', 'works',
        ['work_id'], ['id'],
        ondelete='SET NULL'  # 删除 Work 时，将 work_id 设为 NULL
    )


def downgrade() -> None:
    # 删除 SET NULL 的外键约束
    op.drop_constraint('outlines_work_id_fkey', 'outlines', type_='foreignkey')
    
    # 恢复带级联删除的外键约束
    op.create_foreign_key(
        'outlines_work_id_fkey',
        'outlines', 'works',
        ['work_id'], ['id'],
        ondelete='CASCADE'
    )
