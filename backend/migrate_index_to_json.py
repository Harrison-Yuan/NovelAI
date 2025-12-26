#!/usr/bin/env python3
"""
全局索引数据迁移脚本

从 SQLite 数据库迁移到 JSON 文件

用法:
    python migrate_index_to_json.py <project_path>
    
示例:
    python migrate_index_to_json.py /path/to/your/project
"""

import sqlite3
import json
import sys
from pathlib import Path
from datetime import datetime


def migrate_l1_index(db_path: Path, output_dir: Path):
    """迁移 L1 章节索引"""
    print(f"\n📖 开始迁移 L1 索引...")
    print(f"   数据库: {db_path}")
    print(f"   输出目录: {output_dir}")
    
    if not db_path.exists():
        print(f"   ⚠️  数据库文件不存在，跳过")
        return 0
    
    # 创建输出目录
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # 连接数据库
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    # 查询所有章节
    cursor.execute("SELECT * FROM chapter_index_l1 ORDER BY chapter_order")
    rows = cursor.fetchall()
    
    count = 0
    for row in rows:
        chapter_id = row["chapter_id"]
        
        # 构建 JSON 数据
        l1_data = {
            "chapter_id": chapter_id,
            "chapter_order": row["chapter_order"],
            "chapter_title": row["chapter_title"],
            "summary": {
                "core_conflict": row["core_conflict"] or "",
                "plot_flow": row["plot_flow"] or "",
                "keywords": json.loads(row["keywords"]) if row["keywords"] else []
            },
            "key_events_summary": json.loads(row["key_events_summary"]) if row["key_events_summary"] else [],
            "state_updates": json.loads(row["state_updates"]) if row["state_updates"] else [],
            "statistics": {
                "entity_count": row["entity_count"] or 0,
                "event_count": row["event_count"] or 0,
                "relationship_count": row["relationship_count"] or 0
            },
            "chunk_map": json.loads(row["chunk_map"]) if row.get("chunk_map") else [],
            "text_hash": row.get("text_hash") or "",
            "extracted_at": row.get("extracted_at") or datetime.now().isoformat()
        }
        
        # 保存为 JSON 文件
        output_file = output_dir / f"{chapter_id}.json"
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(l1_data, f, ensure_ascii=False, indent=2)
        
        count += 1
        if count % 100 == 0:
            print(f"   已迁移 {count} 个章节...")
    
    conn.close()
    print(f"   ✅ L1 索引迁移完成: {count} 个章节")
    return count


def migrate_l3_global(db_path: Path, output_dir: Path):
    """迁移 L3 全局大纲"""
    print(f"\n📖 开始迁移 L3 全局大纲...")
    print(f"   数据库: {db_path}")
    print(f"   输出目录: {output_dir}")
    
    if not db_path.exists():
        print(f"   ⚠️  数据库文件不存在，跳过")
        return 0
    
    # 创建输出目录
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # 连接数据库
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    # 查询全局大纲
    cursor.execute("SELECT * FROM global_outline_l3 LIMIT 1")
    row = cursor.fetchone()
    
    if not row:
        print(f"   ⚠️  没有找到 L3 数据，跳过")
        conn.close()
        return 0
    
    # 构建 JSON 数据
    l3_data = {
        "work_id": row["work_id"],
        "global_summary": {
            "main_plotline": row["main_plotline"] or "",
            "milestone_events": json.loads(row["milestone_events"]) if row["milestone_events"] else [],
            "major_state_changes": json.loads(row["major_state_changes"]) if row["major_state_changes"] else []
        },
        "statistics": {
            "global_event_count": row["global_event_count"] or 0,
            "core_person_count": row["core_person_count"] or 0
        },
        "updated_at": row.get("updated_at") or datetime.now().isoformat()
    }
    
    # 保存为 JSON 文件
    output_file = output_dir / "global_outline.json"
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(l3_data, f, ensure_ascii=False, indent=2)
    
    conn.close()
    print(f"   ✅ L3 全局大纲迁移完成")
    return 1


def migrate_project(project_path: Path):
    """迁移整个项目的索引数据"""
    print(f"\n{'='*60}")
    print(f"开始迁移项目索引数据")
    print(f"项目路径: {project_path}")
    print(f"{'='*60}")
    
    # 检查项目目录
    if not project_path.exists():
        print(f"❌ 错误: 项目目录不存在: {project_path}")
        return False
    
    novelai_dir = project_path / ".novelai"
    if not novelai_dir.exists():
        print(f"❌ 错误: 不是有效的 NovelAI 项目（缺少 .novelai 目录）")
        return False
    
    # 查找旧的数据库文件
    old_db_dir = Path("data/global_index")
    
    # 迁移 L1 索引
    l1_count = 0
    for l1_db in old_db_dir.glob("*_l1.db"):
        l1_output = novelai_dir / "l1_index"
        l1_count += migrate_l1_index(l1_db, l1_output)
    
    # 迁移 L3 全局大纲
    l3_count = 0
    for l3_db in old_db_dir.glob("*_l3.db"):
        l3_output = novelai_dir / "l3_global"
        l3_count += migrate_l3_global(l3_db, l3_output)
    
    # L2 已经是 JSON 格式，不需要迁移
    print(f"\n{'='*60}")
    print(f"✅ 迁移完成!")
    print(f"   L1 章节索引: {l1_count} 个")
    print(f"   L3 全局大纲: {l3_count} 个")
    print(f"   L2 剧情弧: 已经是 JSON 格式，无需迁移")
    print(f"{'='*60}\n")
    
    return True


def main():
    """主函数"""
    if len(sys.argv) < 2:
        print("用法: python migrate_index_to_json.py <project_path>")
        print("示例: python migrate_index_to_json.py /path/to/your/project")
        sys.exit(1)
    
    project_path = Path(sys.argv[1])
    
    try:
        success = migrate_project(project_path)
        sys.exit(0 if success else 1)
    except Exception as e:
        print(f"\n❌ 迁移失败: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
