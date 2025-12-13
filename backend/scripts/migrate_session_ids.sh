#!/bin/bash
# 数据迁移脚本：为空 session_id 的消息生成会话 ID
# 使用 SQLite 直接操作，不依赖 Python 环境

DB_PATH="data/conversation_history.db"
BACKUP_PATH="data/conversation_history.db.backup_$(date +%Y%m%d_%H%M%S)"

echo "============================================================"
echo "会话ID迁移脚本"
echo "============================================================"

# 检查数据库是否存在
if [ ! -f "$DB_PATH" ]; then
    echo "❌ 数据库文件不存在: $DB_PATH"
    exit 1
fi

# 备份数据库
echo "📂 备份数据库..."
cp "$DB_PATH" "$BACKUP_PATH"
echo "✅ 数据库已备份到: $BACKUP_PATH"

# 统计需要迁移的数据
echo ""
echo "📊 统计需要迁移的数据..."
EMPTY_COUNT=$(sqlite3 "$DB_PATH" "SELECT COUNT(*) FROM conversation_messages WHERE session_id IS NULL;")
echo "   找到 $EMPTY_COUNT 条需要迁移的消息"

if [ "$EMPTY_COUNT" -eq 0 ]; then
    echo "✅ 没有需要迁移的数据"
    exit 0
fi

# 获取所有需要迁移的 user_id 和 work_id 组合
echo ""
echo "🔄 开始迁移..."

# 使用 Python 生成 6 位 UUID
python3 -c "
import sqlite3
import sys
sys.path.insert(0, '.')
from app.core.uuid_utils import generate_short_uuid

conn = sqlite3.connect('$DB_PATH')
cursor = conn.cursor()

# 获取所有需要迁移的 user_id + work_id 组合
cursor.execute('''
    SELECT DISTINCT user_id, work_id 
    FROM conversation_messages 
    WHERE session_id IS NULL
''')

groups = cursor.fetchall()

for user_id, work_id in groups:
    # 生成 6 位 session_id
    session_id = generate_short_uuid()
    
    # 更新该组的所有消息
    cursor.execute('''
        UPDATE conversation_messages 
        SET session_id = ? 
        WHERE user_id = ? AND work_id = ? AND session_id IS NULL
    ''', (session_id, user_id, work_id))
    
    print(f'✅ {user_id}:{work_id} -> {session_id}')

conn.commit()
conn.close()
"

# 验证迁移结果
echo ""
echo "🔍 验证迁移结果..."
REMAINING_EMPTY=$(sqlite3 "$DB_PATH" "SELECT COUNT(*) FROM conversation_messages WHERE session_id IS NULL;")
TOTAL_COUNT=$(sqlite3 "$DB_PATH" "SELECT COUNT(*) FROM conversation_messages;")
SESSION_COUNT=$(sqlite3 "$DB_PATH" "SELECT COUNT(DISTINCT session_id) FROM conversation_messages WHERE session_id IS NOT NULL;")

echo "📊 验证结果:"
echo "   - 总消息数: $TOTAL_COUNT"
echo "   - 空 session_id: $REMAINING_EMPTY"
echo "   - 会话数: $SESSION_COUNT"

if [ "$REMAINING_EMPTY" -eq 0 ]; then
    echo "✅ 所有消息都有 session_id"
else
    echo "⚠️  还有 $REMAINING_EMPTY 条消息没有 session_id"
fi

echo ""
echo "============================================================"
echo "迁移完成！"
echo "备份文件: $BACKUP_PATH"
echo "============================================================"
