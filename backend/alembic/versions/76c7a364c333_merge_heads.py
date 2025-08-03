"""merge heads

Revision ID: 76c7a364c333
Revises: fee3b0381fdd, update_outline_model
Create Date: 2025-07-20 05:10:15.694716

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '76c7a364c333'
down_revision: Union[str, None] = ('fee3b0381fdd', 'update_outline_model')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
