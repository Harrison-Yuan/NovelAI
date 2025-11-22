"""add_cascade_delete_to_outlines

Revision ID: 2760f524c026
Revises: a4402c21ed4a
Create Date: 2025-11-22 23:58:17.597950

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '2760f524c026'
down_revision: Union[str, None] = 'a4402c21ed4a'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 删除旧的外键约束
    op.drop_constraint('outlines_work_id_fkey', 'outlines', type_='foreignkey')
    
    # 添加新的外键约束，带级联删除
    op.create_foreign_key(
        'outlines_work_id_fkey',
        'outlines', 'works',
        ['work_id'], ['id'],
        ondelete='CASCADE'
    )


def downgrade() -> None:
    # 删除带级联的外键约束
    op.drop_constraint('outlines_work_id_fkey', 'outlines', type_='foreignkey')
    
    # 恢复原来的外键约束（不带级联）
    op.create_foreign_key(
        'outlines_work_id_fkey',
        'outlines', 'works',
        ['work_id'], ['id']
    )
