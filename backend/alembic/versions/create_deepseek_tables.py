"""创建DeepSeek相关表

Revision ID: deepseek_001
Revises: 9a7c3f4d2e1b
Create Date: 2024-01-15 10:00:00.000000

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = 'deepseek_001'
down_revision = '9a7c3f4d2e1b'
branch_labels = None
depends_on = None


def upgrade():
    """创建DeepSeek相关表"""
    
    # 创建提示词模板表
    op.create_table(
        'prompt_templates',
        sa.Column('id', sa.Integer, primary_key=True, index=True),
        sa.Column('call_type', sa.String(50), nullable=False, unique=True, index=True),
        sa.Column('name', sa.String(100), nullable=False),
        sa.Column('description', sa.String(500), nullable=True),
        sa.Column('system_prompt', sa.Text, nullable=False),
        sa.Column('user_prompt_template', sa.Text, nullable=False),
        sa.Column('max_tokens', sa.Integer, default=2048),
        sa.Column('temperature', sa.Float, default=0.7),
        sa.Column('is_active', sa.Boolean, default=True),
        sa.Column('created_at', sa.DateTime, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime, onupdate=sa.func.now())
    )
    
    # 创建DeepSeek会话表
    op.create_table(
        'deepseek_sessions',
        sa.Column('id', sa.String(32), primary_key=True, index=True),
        sa.Column('user_id', sa.Integer, sa.ForeignKey('users.id'), nullable=False, index=True),
        sa.Column('call_type', sa.String(50), nullable=False, index=True),
        sa.Column('session_name', sa.String(200), nullable=True),
        sa.Column('context_data', sa.Text, nullable=True),  # JSON stored as text
        sa.Column('is_active', sa.Boolean, default=True),
        sa.Column('created_at', sa.DateTime, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime, onupdate=sa.func.now())
    )
    
    # 创建DeepSeek调用历史表
    op.create_table(
        'deepseek_calls',
        sa.Column('id', sa.Integer, primary_key=True, index=True),
        sa.Column('session_id', sa.String(32), sa.ForeignKey('deepseek_sessions.id'), nullable=False, index=True),
        sa.Column('user_id', sa.Integer, sa.ForeignKey('users.id'), nullable=False, index=True),
        sa.Column('call_type', sa.String(50), nullable=False, index=True),
        sa.Column('user_input', sa.Text, nullable=False),
        sa.Column('system_prompt', sa.Text, nullable=True),
        sa.Column('final_prompt', sa.Text, nullable=True),
        sa.Column('response', sa.Text, nullable=True),
        sa.Column('tokens_used', sa.Integer, nullable=True),
        sa.Column('cost', sa.Float, nullable=True),
        sa.Column('error_message', sa.Text, nullable=True),
        sa.Column('is_success', sa.Boolean, default=True),
        sa.Column('created_at', sa.DateTime, server_default=sa.func.now())
    )
    
    # 创建索引以优化查询性能
    op.create_index('idx_deepseek_sessions_user_type', 'deepseek_sessions', ['user_id', 'call_type'])
    op.create_index('idx_deepseek_sessions_user_active', 'deepseek_sessions', ['user_id', 'is_active'])
    op.create_index('idx_deepseek_calls_user_time', 'deepseek_calls', ['user_id', 'created_at'])
    op.create_index('idx_deepseek_calls_session_time', 'deepseek_calls', ['session_id', 'created_at'])
    op.create_index('idx_deepseek_calls_type_time', 'deepseek_calls', ['call_type', 'created_at'])


def downgrade():
    """删除DeepSeek相关表"""
    
    # 删除索引
    op.drop_index('idx_deepseek_calls_type_time')
    op.drop_index('idx_deepseek_calls_session_time')
    op.drop_index('idx_deepseek_calls_user_time')
    op.drop_index('idx_deepseek_sessions_user_active')
    op.drop_index('idx_deepseek_sessions_user_type')
    
    # 删除表
    op.drop_table('deepseek_calls')
    op.drop_table('deepseek_sessions')
    op.drop_table('prompt_templates') 