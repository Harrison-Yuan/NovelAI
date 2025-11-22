"""change_outline_id_to_string

Revision ID: a4402c21ed4a
Revises: 23ad099c670b
Create Date: 2025-11-22 23:19:38.019862

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a4402c21ed4a'
down_revision: Union[str, None] = '23ad099c670b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 由于已有数据使用整数ID，需要先备份数据，删除表，重建表，然后重新导入
    # 这个迁移需要手动处理，因为涉及到主键类型变更
    
    # 1. 创建临时表存储现有数据
    op.execute("""
        CREATE TABLE outlines_backup AS 
        SELECT * FROM outlines
    """)
    
    # 2. 删除原表
    op.drop_table('outlines')
    
    # 3. 重建表，使用字符串ID
    op.create_table(
        'outlines',
        sa.Column('id', sa.String(6), primary_key=True, index=True),
        sa.Column('title', sa.String(255), nullable=False, comment='大纲标题'),
        sa.Column('work_id', sa.String(6), sa.ForeignKey('works.id'), nullable=False, index=True, comment='所属作品ID'),
        sa.Column('structure', sa.JSON, nullable=False, comment='大纲结构数据'),
        sa.Column('generation_prompt', sa.Text, comment='生成提示词'),
        sa.Column('generation_context', sa.JSON, server_default='{}', comment='生成上下文数据'),
        sa.Column('outline_extra', sa.JSON, server_default='{}', comment='大纲扩展字段'),
        sa.Column('user_id', sa.Integer, sa.ForeignKey('users.id'), nullable=False, index=True),
        sa.Column('created_at', sa.DateTime, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime, server_default=sa.func.now(), onupdate=sa.func.now()),
    )
    
    # 注意：旧数据需要通过 import_templates_to_db.py 重新导入


def downgrade() -> None:
    # 回滚：删除新表，恢复旧表
    op.drop_table('outlines')
    
    op.create_table(
        'outlines',
        sa.Column('id', sa.Integer, primary_key=True, index=True),
        sa.Column('title', sa.String(255), nullable=False, comment='大纲标题'),
        sa.Column('work_id', sa.String(6), sa.ForeignKey('works.id'), nullable=False, index=True, comment='所属作品ID'),
        sa.Column('structure', sa.JSON, nullable=False, comment='大纲结构数据'),
        sa.Column('generation_prompt', sa.Text, comment='生成提示词'),
        sa.Column('generation_context', sa.JSON, server_default='{}', comment='生成上下文数据'),
        sa.Column('outline_extra', sa.JSON, server_default='{}', comment='大纲扩展字段'),
        sa.Column('user_id', sa.Integer, sa.ForeignKey('users.id'), nullable=False, index=True),
        sa.Column('created_at', sa.DateTime, server_default=sa.func.now()),
        sa.Column('updated_at', sa.DateTime, server_default=sa.func.now(), onupdate=sa.func.now()),
    )
    
    # 恢复备份数据
    op.execute("""
        INSERT INTO outlines 
        SELECT * FROM outlines_backup
    """)
    
    op.drop_table('outlines_backup')
