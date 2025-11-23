"""fix_character_work_id_length

Revision ID: 3246e2885113
Revises: d7ea6c4b001d
Create Date: 2025-11-24 00:23:07.747774

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '3246e2885113'
down_revision: Union[str, None] = 'd7ea6c4b001d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 修改 characters 表的 work_id 字段长度从 6 改为 36
    op.alter_column('characters', 'work_id',
                    existing_type=sa.String(6),
                    type_=sa.String(36),
                    existing_nullable=True)


def downgrade() -> None:
    # 回滚：将 work_id 字段长度从 36 改回 6
    op.alter_column('characters', 'work_id',
                    existing_type=sa.String(36),
                    type_=sa.String(6),
                    existing_nullable=True)
