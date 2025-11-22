"""make_outline_work_id_nullable

Revision ID: 07c245d7cd12
Revises: 2760f524c026
Create Date: 2025-11-23 00:03:54.975884

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '07c245d7cd12'
down_revision: Union[str, None] = '2760f524c026'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 将 outlines.work_id 改为可空（允许模板不关联作品）
    op.alter_column('outlines', 'work_id',
               existing_type=sa.String(length=6),
               nullable=True)


def downgrade() -> None:
    # 恢复为不可空
    op.alter_column('outlines', 'work_id',
               existing_type=sa.String(length=6),
               nullable=False)
