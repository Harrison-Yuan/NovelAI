"""add character relationships table

Revision ID: add_char_rel_001
Revises: 21ff7f3eff2a
Create Date: 2024-11-25 11:47:00.000000

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

# revision identifiers, used by Alembic.
revision = 'add_char_rel_001'
down_revision = '21ff7f3eff2a'
branch_labels = None
depends_on = None


def upgrade():
    # 创建角色关系表
    op.create_table(
        'character_relationships',
        sa.Column('id', sa.String(6), primary_key=True, index=True, comment='6位哈希ID'),
        sa.Column('work_id', sa.String(6), sa.ForeignKey('works.id'), nullable=False, index=True, comment='所属作品ID'),
        sa.Column('source_character_id', sa.String(6), sa.ForeignKey('characters.id'), nullable=False, index=True, comment='源角色ID'),
        sa.Column('target_character_id', sa.String(6), sa.ForeignKey('characters.id'), nullable=False, index=True, comment='目标角色ID'),
        sa.Column('relationship_type', sa.String(50), comment='关系类型: family, friend, enemy, mentor, lover, other'),
        sa.Column('relationship_label', sa.String(100), comment='关系标签，如：父子、师徒、情侣'),
        sa.Column('description', sa.Text, comment='关系详细描述'),
        sa.Column('strength', sa.Integer, default=5, comment='关系强度 1-10'),
        sa.Column('is_bidirectional', sa.Boolean, default=True, comment='是否双向关系'),
        sa.Column('is_auto_detected', sa.Boolean, default=False, comment='是否由AI自动识别'),
        sa.Column('confidence_score', sa.Float, comment='AI识别的置信度 0-1'),
        sa.Column('user_id', sa.Integer, sa.ForeignKey('users.id'), nullable=False, index=True),
        sa.Column('created_at', sa.DateTime, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime, server_default=sa.func.now(), onupdate=sa.func.now()),
        mysql_charset='utf8mb4',
        mysql_collate='utf8mb4_unicode_ci'
    )


def downgrade():
    op.drop_table('character_relationships')
