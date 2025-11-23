"""merge_character_and_other_migrations

Revision ID: 0f256ff6ac9b
Revises: 3210ad6af248, add_char_cat_001
Create Date: 2025-11-23 23:59:08.289663

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0f256ff6ac9b'
down_revision: Union[str, None] = ('3210ad6af248', 'add_char_cat_001')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
