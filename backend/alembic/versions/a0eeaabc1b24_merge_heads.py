"""merge_heads

Revision ID: a0eeaabc1b24
Revises: 2e7c7877bb60, add_volumes_chapters
Create Date: 2025-11-17 10:26:48.010871

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a0eeaabc1b24'
down_revision: Union[str, None] = ('2e7c7877bb60', 'add_volumes_chapters')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
