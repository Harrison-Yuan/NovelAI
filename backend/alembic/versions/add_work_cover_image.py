"""add work cover_image field

Revision ID: add_work_cover_image
Revises: add_volumes_chapters
Create Date: 2024-11-17 17:15:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'add_work_cover_image'
down_revision = 'add_volumes_chapters'
branch_labels = None
depends_on = None


def upgrade():
    """添加 cover_image 字段到 works 表"""
    op.add_column('works', sa.Column('cover_image', sa.String(500), nullable=True, comment='封面图片URL'))


def downgrade():
    """移除 cover_image 字段"""
    op.drop_column('works', 'cover_image')
