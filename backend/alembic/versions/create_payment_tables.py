"""create payment tables

Revision ID: a9b5c7d1e3f2
Revises: 
Create Date: 2023-05-15 12:34:56.789012

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = 'a9b5c7d1e3f2'
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    # 使用 postgresql.ENUM 并设置 create_type=False 避免重复创建
    # 枚举类型会在模型中自动创建，这里只需要引用
    
    # 创建支付表
    op.create_table('payments',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=True),
        sa.Column('payment_method', postgresql.ENUM('alipay', 'wechat', name='paymentmethod', create_type=False), nullable=True),
        sa.Column('amount', sa.Float(), nullable=False),
        sa.Column('transaction_id', sa.String(length=128), nullable=True),
        sa.Column('order_id', sa.String(length=128), nullable=False),
        sa.Column('status', postgresql.ENUM('pending', 'success', 'failed', 'refunded', 'cancelled', name='paymentstatus', create_type=False), default='pending', nullable=True),
        sa.Column('callback_data', postgresql.JSON(astext_type=sa.Text()), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('order_id'),
        sa.UniqueConstraint('transaction_id')
    )
    
    # 创建订阅表
    op.create_table('subscriptions',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=True),
        sa.Column('plan', postgresql.ENUM('free', 'pro', 'enterprise', name='subscriptionplan', create_type=False), default='free', nullable=True),
        sa.Column('billing_cycle', postgresql.ENUM('monthly', 'yearly', name='billingcycle', create_type=False), default='monthly', nullable=True),
        sa.Column('start_date', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=True),
        sa.Column('end_date', sa.DateTime(timezone=True), nullable=False),
        sa.Column('is_active', sa.Boolean(), default=True, nullable=True),
        sa.Column('auto_renew', sa.Boolean(), default=True, nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
        sa.PrimaryKeyConstraint('id')
    )
    
    # 添加索引
    op.create_index(op.f('ix_payments_id'), 'payments', ['id'], unique=False)
    op.create_index(op.f('ix_payments_user_id'), 'payments', ['user_id'], unique=False)
    op.create_index(op.f('ix_subscriptions_id'), 'subscriptions', ['id'], unique=False)
    op.create_index(op.f('ix_subscriptions_user_id'), 'subscriptions', ['user_id'], unique=False)
    op.create_index(op.f('ix_subscriptions_is_active'), 'subscriptions', ['is_active'], unique=False)


def downgrade():
    # 删除表和索引
    op.drop_index(op.f('ix_subscriptions_is_active'), table_name='subscriptions')
    op.drop_index(op.f('ix_subscriptions_user_id'), table_name='subscriptions')
    op.drop_index(op.f('ix_subscriptions_id'), table_name='subscriptions')
    op.drop_index(op.f('ix_payments_user_id'), table_name='payments')
    op.drop_index(op.f('ix_payments_id'), table_name='payments')
    op.drop_table('subscriptions')
    op.drop_table('payments')
    
    # 删除枚举类型
    sa.Enum(name='billingcycle').drop(op.get_bind(), checkfirst=False)
    sa.Enum(name='subscriptionplan').drop(op.get_bind(), checkfirst=False)
    sa.Enum(name='paymentmethod').drop(op.get_bind(), checkfirst=False)
    sa.Enum(name='paymentstatus').drop(op.get_bind(), checkfirst=False) 