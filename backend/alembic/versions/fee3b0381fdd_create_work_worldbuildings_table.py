"""create_work_worldbuildings_table

Revision ID: fee3b0381fdd
Revises: cb40a5e50621
Create Date: 2025-07-09 19:20:06.073088

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'fee3b0381fdd'
down_revision: Union[str, None] = 'cb40a5e50621'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 创建work_worldbuildings表
    op.create_table('work_worldbuildings',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('work_id', sa.String(length=6), nullable=False, comment='关联的作品ID'),
        sa.Column('environment_setting', sa.Text(), nullable=True, comment='环境设定'),
        sa.Column('social_structure', sa.Text(), nullable=True, comment='社会结构'),
        sa.Column('rule_system', sa.Text(), nullable=True, comment='规则体系'),
        sa.Column('historical_background', sa.Text(), nullable=True, comment='历史背景'),
        sa.Column('worldbuilding_extra', sa.JSON(), nullable=True, comment='世界观构建扩展字段'),
        sa.Column('user_id', sa.Integer(), nullable=False, comment='用户ID'),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
        sa.ForeignKeyConstraint(['work_id'], ['works.id'], ),
        sa.PrimaryKeyConstraint('id')
    )
    
    # 创建索引
    op.create_index(op.f('ix_work_worldbuildings_user_id'), 'work_worldbuildings', ['user_id'], unique=False)
    op.create_index(op.f('ix_work_worldbuildings_work_id'), 'work_worldbuildings', ['work_id'], unique=False)


def downgrade() -> None:
    # 删除work_worldbuildings表
    op.drop_index(op.f('ix_work_worldbuildings_work_id'), table_name='work_worldbuildings')
    op.drop_index(op.f('ix_work_worldbuildings_user_id'), table_name='work_worldbuildings')
    op.drop_table('work_worldbuildings')
