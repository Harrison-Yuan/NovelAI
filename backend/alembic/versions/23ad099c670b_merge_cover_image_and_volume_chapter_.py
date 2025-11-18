"""merge cover_image and volume_chapter heads

Revision ID: 23ad099c670b
Revises: 324bf962312a, add_work_cover_image
Create Date: 2025-11-17 17:22:32.439562

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '23ad099c670b'
down_revision: Union[str, None] = ('324bf962312a', 'add_work_cover_image')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
