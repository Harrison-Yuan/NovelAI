#!/usr/bin/env python3
"""
项目数据迁移脚本

将现有项目目录中的索引数据、历史数据等移动到 .novelai/ 隐藏文件夹中
保持主目录简洁，只保留 chapters/ 和 README.md 等用户可见文件

目标结构：
项目根目录/
├── chapters/           # 用户可见：章节文件
├── README.md          # 用户可见：说明文档
└── .novelai/          # 隐藏：所有索引和历史数据
    ├── project.json
    ├── settings.json
    ├── indexes/
    │   ├── l1_index/
    │   ├── l2_arcs/
    │   ├── l3_global/
    │   └── ...
    ├── cache/
    ├── backups/
    ├── chat_history/
    ├── tasks/
    ├── kuzu_graph/
    └── index_progress.json
"""

import os
import shutil
from pathlib import Path
from typing import List, Tuple
import json


# 需要迁移到 .novelai/ 的目录和文件列表
MIGRATE_ITEMS = [
    # 索引数据
    "l1_index",
    "l2_arcs", 
    "l2_errors",
    "l2_markdown",
    "l2_raw_data",
    "l3_global",
    
    # 缓存和临时数据
    "cache",
    "backups",
    
    # 历史和会话数据
    "chat_history",
    "tasks",
    
    # 图数据库
    "kuzu_graph",
    "kuzu_graph.wal",
    
    # 配置和进度文件
    "project.json",
    "settings.json",
    "index_progress.json",
]

# 保留在主目录的文件/文件夹
KEEP_IN_ROOT = [
    "chapters",      # 章节内容（用户可见）
    "README.md",     # 说明文档
    ".gitignore",    # Git配置
    ".novelai",      # 隐藏文件夹本身
]


def find_project_dirs(base_path: Path) -> List[Path]:
    """
    查找所有包含 project.json 的项目目录
    
    Args:
        base_path: 搜索起始路径
        
    Returns:
        项目目录列表
    """
    projects = []
    
    # 搜索包含 project.json 的目录
    for root, dirs, files in os.walk(base_path):
        if "project.json" in files:
            projects.append(Path(root))
        
        # 跳过隐藏目录和虚拟环境
        dirs[:] = [d for d in dirs if not d.startswith('.') and d not in ['venv', '.venv', 'node_modules']]
    
    return projects


def migrate_project(project_path: Path, dry_run: bool = True) -> Tuple[int, int]:
    """
    迁移单个项目的数据到 .novelai/ 文件夹
    
    Args:
        project_path: 项目根目录
        dry_run: 是否仅模拟运行（不实际移动文件）
        
    Returns:
        (成功数, 失败数)
    """
    print(f"\n{'[DRY RUN] ' if dry_run else ''}处理项目: {project_path}")
    
    # 创建 .novelai 目录
    novelai_dir = project_path / ".novelai"
    
    if not dry_run:
        novelai_dir.mkdir(exist_ok=True)
    else:
        print(f"  创建目录: {novelai_dir}")
    
    success_count = 0
    fail_count = 0
    
    # 检查并迁移每个项目
    for item_name in MIGRATE_ITEMS:
        source_path = project_path / item_name
        
        # 如果文件/文件夹不存在，跳过
        if not source_path.exists():
            continue
        
        # 如果已经在 .novelai 中，跳过
        if source_path.parent == novelai_dir:
            print(f"  ✓ 已在正确位置: {item_name}")
            continue
        
        # 目标路径
        target_path = novelai_dir / item_name
        
        try:
            # 如果目标已存在，先备份
            if target_path.exists():
                backup_path = novelai_dir / f"{item_name}.backup"
                print(f"  ⚠️  目标已存在，备份到: {backup_path.name}")
                if not dry_run:
                    if backup_path.exists():
                        if backup_path.is_dir():
                            shutil.rmtree(backup_path)
                        else:
                            backup_path.unlink()
                    shutil.move(str(target_path), str(backup_path))
            
            # 移动文件/文件夹
            print(f"  → 移动: {item_name} -> .novelai/{item_name}")
            if not dry_run:
                shutil.move(str(source_path), str(target_path))
            
            success_count += 1
            
        except Exception as e:
            print(f"  ✗ 失败: {item_name} - {e}")
            fail_count += 1
    
    return success_count, fail_count


def main():
    """主函数"""
    import argparse
    
    parser = argparse.ArgumentParser(description="迁移项目数据到 .novelai/ 隐藏文件夹")
    parser.add_argument("project_path", nargs="?", help="项目路径（可选，不提供则搜索）")
    parser.add_argument("--apply", action="store_true", help="实际执行迁移（默认仅模拟）")
    parser.add_argument("--search-path", default="~/myDocument", help="搜索项目的基础路径")
    
    args = parser.parse_args()
    
    dry_run = not args.apply
    
    if dry_run:
        print("=" * 60)
        print("🔍 模拟运行模式 (DRY RUN)")
        print("   不会实际移动文件，仅显示将要执行的操作")
        print("   使用 --apply 参数实际执行迁移")
        print("=" * 60)
    else:
        print("=" * 60)
        print("⚠️  实际执行模式")
        print("   将会移动文件到 .novelai/ 文件夹")
        print("=" * 60)
    
    # 确定要处理的项目列表
    if args.project_path:
        # 使用指定的项目路径
        projects = [Path(args.project_path).expanduser().resolve()]
    else:
        # 搜索项目
        search_path = Path(args.search_path).expanduser().resolve()
        print(f"\n🔍 搜索项目目录: {search_path}")
        projects = find_project_dirs(search_path)
        
        if not projects:
            print(f"❌ 未找到任何项目（包含 project.json 的目录）")
            return
        
        print(f"✅ 找到 {len(projects)} 个项目:")
        for i, p in enumerate(projects, 1):
            print(f"  {i}. {p}")
    
    # 处理每个项目
    total_success = 0
    total_fail = 0
    
    for project_path in projects:
        success, fail = migrate_project(project_path, dry_run)
        total_success += success
        total_fail += fail
    
    # 总结
    print("\n" + "=" * 60)
    print("📊 迁移总结")
    print("=" * 60)
    print(f"  处理项目数: {len(projects)}")
    print(f"  成功迁移: {total_success} 项")
    print(f"  失败: {total_fail} 项")
    
    if dry_run:
        print(f"\n💡 这是模拟运行，未实际移动文件")
        print(f"   确认无误后，使用 --apply 参数实际执行迁移")
    else:
        print(f"\n✅ 迁移完成！")
        print(f"\n建议检查项目目录，确保:")
        print(f"  1. chapters/ 文件夹仍在根目录")
        print(f"  2. .novelai/ 文件夹包含所有索引和历史数据")
        print(f"  3. 根目录保持简洁")


if __name__ == "__main__":
    main()
