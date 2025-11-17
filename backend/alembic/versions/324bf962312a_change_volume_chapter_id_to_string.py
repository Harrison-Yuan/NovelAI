"""change_volume_chapter_id_to_string

Revision ID: 324bf962312a
Revises: a0eeaabc1b24
Create Date: 2025-11-17 10:26:51.294571

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '324bf962312a'
down_revision: Union[str, None] = 'a0eeaabc1b24'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """
    将 volumes 和 chapters 表的 id 从 Integer 改为 String(6)
    
    步骤：
    1. 创建临时表存储数据
    2. 删除原表
    3. 创建新表（使用 String(6) 作为 ID）
    4. 迁移数据并生成新的 UUID
    """
    import random
    import string
    
    def generate_hash_id(length=6):
        """生成6位哈希ID"""
        chars = string.ascii_letters + string.digits
        return ''.join(random.choice(chars) for _ in range(length))
    
    # 获取数据库连接
    connection = op.get_bind()
    
    # ========== 迁移 volumes 表 ==========
    
    # 1. 读取现有 volumes 数据
    volumes_data = connection.execute(sa.text(
        'SELECT id, work_id, user_id, title, "order", created_at, updated_at FROM volumes'
    )).fetchall()
    
    # 2. 读取现有 chapters 数据（需要保留 volume_id 映射）
    chapters_data = connection.execute(sa.text(
        'SELECT id, work_id, volume_id, user_id, title, content, "order", word_count, created_at, updated_at FROM chapters'
    )).fetchall()
    
    # 3. 创建 ID 映射表（old_id -> new_id）
    volume_id_mapping = {}
    for volume in volumes_data:
        old_id = volume[0]
        new_id = generate_hash_id(6)
        # 确保新 ID 唯一
        while new_id in volume_id_mapping.values():
            new_id = generate_hash_id(6)
        volume_id_mapping[old_id] = new_id
    
    # 4. 删除 chapters 表（因为有外键约束）
    op.drop_table('chapters')
    
    # 5. 删除 volumes 表
    op.drop_table('volumes')
    
    # 6. 创建新的 volumes 表（使用 String(6) 作为 ID）
    op.create_table(
        'volumes',
        sa.Column('id', sa.String(6), primary_key=True, index=True),
        sa.Column('work_id', sa.String(6), sa.ForeignKey('works.id'), nullable=False, index=True),
        sa.Column('user_id', sa.Integer, sa.ForeignKey('users.id'), nullable=False, index=True),
        sa.Column('title', sa.String(255), nullable=False),
        sa.Column('order', sa.Integer, nullable=False),
        sa.Column('created_at', sa.DateTime, nullable=True),
        sa.Column('updated_at', sa.DateTime, nullable=True),
    )
    
    # 7. 创建新的 chapters 表（使用 String(6) 作为 ID 和 volume_id）
    op.create_table(
        'chapters',
        sa.Column('id', sa.String(6), primary_key=True, index=True),
        sa.Column('work_id', sa.String(6), sa.ForeignKey('works.id'), nullable=False, index=True),
        sa.Column('volume_id', sa.String(6), sa.ForeignKey('volumes.id'), nullable=True, index=True),
        sa.Column('user_id', sa.Integer, sa.ForeignKey('users.id'), nullable=False, index=True),
        sa.Column('title', sa.String(255), nullable=False),
        sa.Column('content', sa.Text, nullable=True),
        sa.Column('order', sa.Integer, nullable=False),
        sa.Column('word_count', sa.Integer, nullable=True),
        sa.Column('created_at', sa.DateTime, nullable=True),
        sa.Column('updated_at', sa.DateTime, nullable=True),
    )
    
    # 8. 插入 volumes 数据（使用新的 UUID）
    for volume in volumes_data:
        old_id = volume[0]
        new_id = volume_id_mapping[old_id]
        connection.execute(sa.text(
            'INSERT INTO volumes (id, work_id, user_id, title, "order", created_at, updated_at) '
            'VALUES (:id, :work_id, :user_id, :title, :order, :created_at, :updated_at)'
        ), {
            'id': new_id,
            'work_id': volume[1],
            'user_id': volume[2],
            'title': volume[3],
            'order': volume[4],
            'created_at': volume[5],
            'updated_at': volume[6],
        })
    
    # 9. 插入 chapters 数据（使用新的 UUID 和映射后的 volume_id）
    for chapter in chapters_data:
        old_volume_id = chapter[2]
        new_volume_id = volume_id_mapping.get(old_volume_id) if old_volume_id else None
        new_chapter_id = generate_hash_id(6)
        
        connection.execute(sa.text(
            'INSERT INTO chapters (id, work_id, volume_id, user_id, title, content, "order", word_count, created_at, updated_at) '
            'VALUES (:id, :work_id, :volume_id, :user_id, :title, :content, :order, :word_count, :created_at, :updated_at)'
        ), {
            'id': new_chapter_id,
            'work_id': chapter[1],
            'volume_id': new_volume_id,
            'user_id': chapter[3],
            'title': chapter[4],
            'content': chapter[5],
            'order': chapter[6],
            'word_count': chapter[7],
            'created_at': chapter[8],
            'updated_at': chapter[9],
        })


def downgrade() -> None:
    """
    回滚操作：将 String(6) 改回 Integer
    
    注意：这会丢失数据，因为无法将 UUID 转换回原始的 Integer ID
    """
    # 删除表
    op.drop_table('chapters')
    op.drop_table('volumes')
    
    # 重新创建旧表结构（使用 Integer ID）
    op.create_table(
        'volumes',
        sa.Column('id', sa.Integer, primary_key=True, index=True),
        sa.Column('work_id', sa.String(6), sa.ForeignKey('works.id'), nullable=False, index=True),
        sa.Column('user_id', sa.Integer, sa.ForeignKey('users.id'), nullable=False, index=True),
        sa.Column('title', sa.String(255), nullable=False),
        sa.Column('order', sa.Integer, nullable=False),
        sa.Column('created_at', sa.DateTime, nullable=True),
        sa.Column('updated_at', sa.DateTime, nullable=True),
    )
    
    op.create_table(
        'chapters',
        sa.Column('id', sa.Integer, primary_key=True, index=True),
        sa.Column('work_id', sa.String(6), sa.ForeignKey('works.id'), nullable=False, index=True),
        sa.Column('volume_id', sa.Integer, sa.ForeignKey('volumes.id'), nullable=True, index=True),
        sa.Column('user_id', sa.Integer, sa.ForeignKey('users.id'), nullable=False, index=True),
        sa.Column('title', sa.String(255), nullable=False),
        sa.Column('content', sa.Text, nullable=True),
        sa.Column('order', sa.Integer, nullable=False),
        sa.Column('word_count', sa.Integer, nullable=True),
        sa.Column('created_at', sa.DateTime, nullable=True),
        sa.Column('updated_at', sa.DateTime, nullable=True),
    )
