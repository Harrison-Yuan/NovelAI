#!/usr/bin/env python3
"""
简化的迁移脚本 - 直接从 backend/data/global_index 迁移到项目目录

用法:
    python migrate_simple.py <project_path> <work_id>
"""

import sqlite3
import json
import sys
from pathlib import Path
from datetime import datetime


def migrate_from_backend(project_path: Path, work_id: str):
    """从 backend/data/global_index 迁移数据到项目目录"""
    
    print(f"\n{'='*60}")
    print(f"开始迁移索引数据")
    print(f"项目路径: {project_path}")
    print(f"Work ID: {work_id}")
    print(f"{'='*60}\n")
    
    # 检查项目目录
    if not project_path.exists():
        print(f"❌ 错误: 项目目录不存在: {project_path}")
        return False
    
    novelai_dir = project_path / ".novelai"
    novelai_dir.mkdir(parents=True, exist_ok=True)
    
    # 数据库文件路径
    backend_dir = Path(__file__).parent
    db_dir = backend_dir / "data" / "global_index"
    
    l1_db = db_dir / f"{work_id}_l1.db"
    l3_db = db_dir / f"{work_id}_l3.db"
    
    # 迁移 L1
    l1_count = 0
    if l1_db.exists():
        print(f"📖 迁移 L1 索引: {l1_db}")
        l1_output = novelai_dir / "l1_index"
        l1_output.mkdir(parents=True, exist_ok=True)
        
        conn = sqlite3.connect(l1_db)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute("SELECT * FROM chapter_index_l1 ORDER BY chapter_order")
        rows = cursor.fetchall()
        
        for row in rows:
            chapter_id = row["chapter_id"]
            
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
                "chunk_map": json.loads(row["chunk_map"]) if "chunk_map" in row.keys() and row["chunk_map"] else [],
                "text_hash": row["text_hash"] if "text_hash" in row.keys() and row["text_hash"] else "",
                "extracted_at": row["extracted_at"] if "extracted_at" in row.keys() and row["extracted_at"] else datetime.now().isoformat()
            }
            
            output_file = l1_output / f"{chapter_id}.json"
            with open(output_file, 'w', encoding='utf-8') as f:
                json.dump(l1_data, f, ensure_ascii=False, indent=2)
            
            l1_count += 1
            if l1_count % 100 == 0:
                print(f"   已迁移 {l1_count} 个章节...")
        
        conn.close()
        print(f"   ✅ L1 索引迁移完成: {l1_count} 个章节\n")
    
    # 迁移 L3
    l3_count = 0
    if l3_db.exists():
        print(f"📖 迁移 L3 全局大纲: {l3_db}")
        l3_output = novelai_dir / "l3_global"
        l3_output.mkdir(parents=True, exist_ok=True)
        
        conn = sqlite3.connect(l3_db)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute("SELECT * FROM global_outline_l3 LIMIT 1")
        row = cursor.fetchone()
        
        if row:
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
                "updated_at": row["updated_at"] if "updated_at" in row.keys() and row["updated_at"] else datetime.now().isoformat()
            }
            
            output_file = l3_output / "global_outline.json"
            with open(output_file, 'w', encoding='utf-8') as f:
                json.dump(l3_data, f, ensure_ascii=False, indent=2)
            
            l3_count = 1
            print(f"   ✅ L3 全局大纲迁移完成\n")
        
        conn.close()
    
    print(f"{'='*60}")
    print(f"✅ 迁移完成!")
    print(f"   L1 章节索引: {l1_count} 个")
    print(f"   L3 全局大纲: {l3_count} 个")
    print(f"{'='*60}\n")
    
    return True


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("用法: python migrate_simple.py <project_path> <work_id>")
        print("示例: python migrate_simple.py /path/to/project yfvuqj")
        sys.exit(1)
    
    project_path = Path(sys.argv[1])
    work_id = sys.argv[2]
    
    try:
        success = migrate_from_backend(project_path, work_id)
        sys.exit(0 if success else 1)
    except Exception as e:
        print(f"\n❌ 迁移失败: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
