"""
数据库迁移脚本: 创建task_lists表
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers
revision = 'add_task_lists_table'
down_revision = None  # 根据实际情况设置
branch_labels = None
depends_on = None


def upgrade():
    """创建task_lists表"""
    op.create_table(
        'task_lists',
        sa.Column('id', sa.String(), nullable=False),
        sa.Column('session_id', sa.String(), nullable=False),
        sa.Column('user_id', sa.String(), nullable=False),
        sa.Column('work_id', sa.String(), nullable=True),
        sa.Column('tasks', sa.JSON(), nullable=False),
        sa.Column('total', sa.Integer(), nullable=True, server_default='0'),
        sa.Column('completed', sa.Integer(), nullable=True, server_default='0'),
        sa.Column('in_progress', sa.Integer(), nullable=True, server_default='0'),
        sa.Column('pending', sa.Integer(), nullable=True, server_default='0'),
        sa.Column('is_active', sa.Boolean(), nullable=True, server_default='true'),
        sa.Column('created_at', sa.DateTime(), server_default=sa.text('now()'), nullable=True),
        sa.Column('updated_at', sa.DateTime(), server_default=sa.text('now()'), nullable=True),
        sa.PrimaryKeyConstraint('id')
    )
    
    # 创建索引
    op.create_index('ix_task_lists_session_id', 'task_lists', ['session_id'])
    op.create_index('ix_task_lists_user_id', 'task_lists', ['user_id'])
    op.create_index('ix_task_lists_work_id', 'task_lists', ['work_id'])


def downgrade():
    """删除task_lists表"""
    op.drop_index('ix_task_lists_work_id', table_name='task_lists')
    op.drop_index('ix_task_lists_user_id', table_name='task_lists')
    op.drop_index('ix_task_lists_session_id', table_name='task_lists')
    op.drop_table('task_lists')
