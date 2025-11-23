"""add_order_in_volume_to_chapters

Revision ID: 3210ad6af248
Revises: 7c3e679459f6
Create Date: 2025-11-23 14:35:37.398217

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '3210ad6af248'
down_revision: Union[str, None] = '7c3e679459f6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 添加 order_in_volume 字段（先允许为空）
    op.add_column('chapters', 
        sa.Column('order_in_volume', sa.Integer(), nullable=True)
    )
    
    # 迁移现有数据：为每个卷的章节设置卷内序号
    connection = op.get_bind()
    
    # 获取所有卷（按顺序）
    volumes_result = connection.execute(
        sa.text('SELECT id, work_id FROM volumes ORDER BY "order"')
    )
    volumes = volumes_result.fetchall()
    
    for volume in volumes:
        volume_id = volume[0]
        
        # 获取该卷的所有章节（按 order 排序）
        chapters_result = connection.execute(
            sa.text('SELECT id FROM chapters WHERE volume_id = :volume_id ORDER BY "order"'),
            {"volume_id": volume_id}
        )
        chapters = chapters_result.fetchall()
        
        # 设置卷内序号（从1开始）
        for idx, chapter in enumerate(chapters, 1):
            chapter_id = chapter[0]
            connection.execute(
                sa.text("UPDATE chapters SET order_in_volume = :order_in_volume WHERE id = :chapter_id"),
                {"order_in_volume": idx, "chapter_id": chapter_id}
            )
    
    # 将字段设置为非空（默认值为1）
    op.alter_column('chapters', 'order_in_volume',
                    existing_type=sa.Integer(),
                    nullable=False,
                    server_default='1')


def downgrade() -> None:
    # 删除 order_in_volume 字段
    op.drop_column('chapters', 'order_in_volume')
