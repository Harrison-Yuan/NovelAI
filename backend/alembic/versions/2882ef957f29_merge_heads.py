"""merge_heads

Revision ID: 2882ef957f29
Revises: add_abstract_tables, add_task_lists_table, 6c1f7383f3d6
Create Date: 2026-01-03 16:32:30.546660

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '2882ef957f29'
down_revision: Union[str, None] = ('add_abstract_tables', 'add_task_lists_table', '6c1f7383f3d6')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
