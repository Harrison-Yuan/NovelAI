#!/usr/bin/env python3
"""
迁移脚本：从 L1 数据生成 foreshadowing.json 和 conflicts.json

用法：
    python migrate_hooks_to_split.py <project_path>
"""

import json
import sys
import hashlib
from pathlib import Path
from datetime import datetime


def generate_id(prefix: str, chapter_id: str, seq_num: int) -> str:
    """生成全局唯一 ID，与 L1 格式一致：chapter_XXX_prefix_YYY"""
    # 格式：chapter_001_loop_001 / chapter_001_cfl_001
    return f"{chapter_id}_{prefix}_{seq_num:03d}"


# 全局计数器（用于每个章节内的序号）
chapter_seq_counters = {}


def migrate_l1_to_foreshadowing_conflicts(project_path: Path):
    """从 L1 数据生成 foreshadowing.json 和 conflicts.json"""
    
    # 路径配置
    l1_index_dir = project_path / ".novelai" / "indexes" / "l1_index"
    world_bible_dir = project_path / ".novelai" / "world_bible"
    
    if not l1_index_dir.exists():
        print(f"❌ L1 索引目录不存在: {l1_index_dir}")
        return False
    
    # 确保 world_bible 目录存在
    world_bible_dir.mkdir(parents=True, exist_ok=True)
    
    # 收集所有伏笔和冲突
    foreshadowing_items = []  # Hook 列表
    conflicts_items = []      # Conflict 列表
    
    seen_foreshadowing = {}  # desc -> Hook
    seen_conflicts = {}      # desc -> Conflict (use desc for deduplication)
    
    l1_files = sorted(l1_index_dir.glob("*.json"))
    print(f"📚 发现 {len(l1_files)} 个 L1 文件")
    
    for json_file in l1_files:
        chapter_id = json_file.stem
        
        # 从文件名或 metadata 提取章节号
        try:
            with open(json_file, 'r', encoding='utf-8') as f:
                l1_data = json.load(f)
            
            # 优先从 metadata.chapter_num 获取
            metadata = l1_data.get("metadata", {})
            chapter_num = metadata.get("chapter_num", 0)
            
            # 如果没有 metadata，尝试从文件名提取
            if chapter_num == 0:
                import re
                match = re.match(r'chapter_(\d+)', chapter_id)
                if match:
                    chapter_num = int(match.group(1))
        except:
            chapter_num = 0
        
        # 标准化章节 ID：chapter_XXXXX（5位数字，支持上万章）
        standard_chapter_id = f"chapter_{chapter_num:05d}"
        
        # 🔥 章节内的序号计数器（每个章节重置）
        chapter_loop_counter = 0
        chapter_conflict_counter = 0
        
        try:
            # 提取 open_loops → foreshadowing
            tree_data = l1_data.get("tree_data", {})
            open_loops = tree_data.get("open_loops", [])
            
            for loop in open_loops:
                desc = loop.get("desc", "")
                if not desc:
                    continue
                
                if desc in seen_foreshadowing:
                    # 更新状态
                    if loop.get("status") == "Resolved":
                        seen_foreshadowing[desc]["status"] = "Resolved"
                        seen_foreshadowing[desc]["resolved_at_chapter"] = chapter_num
                else:
                    # 新伏笔 - 基于章节内序号生成 ID
                    chapter_loop_counter += 1
                    hook_id = f"{standard_chapter_id}_loop_{chapter_loop_counter:04d}"
                    hook = {
                        "id": hook_id,
                        "desc": desc,
                        "status": loop.get("status", "Active"),
                        "planted_at_chapter": chapter_num,
                        "resolved_at_chapter": None
                    }
                    foreshadowing_items.append(hook)
                    seen_foreshadowing[desc] = hook
            
            # 提取 conflicts
            conflicts = tree_data.get("conflicts", [])
            
            for conflict in conflicts:
                conflict_desc = conflict.get("desc", "")
                
                # 以 desc 去重
                if conflict_desc in seen_conflicts:
                    # 更新状态
                    if conflict.get("status") == "Resolved":
                        seen_conflicts[conflict_desc]["status"] = "Resolved"
                        seen_conflicts[conflict_desc]["resolved_at_chapter"] = chapter_num
                else:
                    # 新冲突 - 基于章节内序号生成 ID
                    chapter_conflict_counter += 1
                    conflict_id = f"{standard_chapter_id}_cfl_{chapter_conflict_counter:04d}"
                    
                    conflict_obj = {
                        "id": conflict_id,
                        "type": conflict.get("type", "Interpersonal"),
                        "desc": conflict.get("desc", ""),
                        "participants": conflict.get("participants", []),
                        "status": conflict.get("status", "Active"),
                        "started_at_chapter": chapter_num,
                        "resolved_at_chapter": None
                    }
                    conflicts_items.append(conflict_obj)
                    seen_conflicts[conflict_desc] = conflict_obj
        
        except Exception as e:
            print(f"⚠️ 读取 {json_file.name} 失败: {e}")
            continue
    
    # 保存 foreshadowing.json
    foreshadowing_file = world_bible_dir / "foreshadowing.json"
    with open(foreshadowing_file, 'w', encoding='utf-8') as f:
        json.dump({
            "items": foreshadowing_items
        }, f, ensure_ascii=False, indent=2)
    print(f"✅ 已保存 foreshadowing.json: {len(foreshadowing_items)} 条伏笔")
    
    # 保存 conflicts.json
    conflicts_file = world_bible_dir / "conflicts.json"
    with open(conflicts_file, 'w', encoding='utf-8') as f:
        json.dump({
            "items": conflicts_items
        }, f, ensure_ascii=False, indent=2)
    print(f"✅ 已保存 conflicts.json: {len(conflicts_items)} 条冲突")
    
    # 统计
    active_foreshadowing = len([h for h in foreshadowing_items if h["status"] == "Active"])
    resolved_foreshadowing = len(foreshadowing_items) - active_foreshadowing
    active_conflicts = len([c for c in conflicts_items if c["status"] == "Active"])
    resolved_conflicts = len(conflicts_items) - active_conflicts
    
    print(f"\n📊 统计:")
    print(f"   伏笔: {len(foreshadowing_items)} 条 (活跃: {active_foreshadowing}, 已解决: {resolved_foreshadowing})")
    print(f"   冲突: {len(conflicts_items)} 条 (活跃: {active_conflicts}, 已解决: {resolved_conflicts})")
    
    return True


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: python migrate_hooks_to_split.py <project_path>")
        sys.exit(1)
    
    project_path = Path(sys.argv[1])
    if not project_path.exists():
        print(f"❌ 项目路径不存在: {project_path}")
        sys.exit(1)
    
    success = migrate_l1_to_foreshadowing_conflicts(project_path)
    sys.exit(0 if success else 1)
