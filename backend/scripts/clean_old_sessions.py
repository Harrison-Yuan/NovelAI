#!/usr/bin/env python3
"""
清理旧格式的会话数据

统一使用 .novelai/agent/sessions/{session_id}.json 格式
删除：
1. 旧格式的会话目录（session-xxx/）
2. Markdown 导出文件（*_full.md）
3. chat_history 目录
"""

import sys
from pathlib import Path
import shutil
import json

def clean_old_sessions(project_path: Path):
    """清理旧格式的会话数据"""
    
    print(f"🔍 检查项目: {project_path}")
    
    if not project_path.exists():
        print(f"❌ 项目路径不存在: {project_path}")
        return
    
    novelai_dir = project_path / ".novelai"
    if not novelai_dir.exists():
        print(f"❌ .novelai 目录不存在")
        return
    
    # 统计信息
    stats = {
        "old_dirs": 0,
        "md_files": 0,
        "json_files": 0,
        "chat_history_dir": False
    }
    
    # 1. 清理 agent/sessions 下的旧格式目录
    sessions_dir = novelai_dir / "agent" / "sessions"
    if sessions_dir.exists():
        print(f"\n📂 检查 {sessions_dir}")
        
        for item in sessions_dir.iterdir():
            # 删除旧格式的目录（session-xxx/）
            if item.is_dir():
                print(f"  🗑️  删除旧格式目录: {item.name}")
                shutil.rmtree(item)
                stats["old_dirs"] += 1
            
            # 保留新格式的 JSON 文件（session-xxx.json）
            elif item.is_file() and item.suffix == ".json":
                stats["json_files"] += 1
                print(f"  ✅ 保留: {item.name}")
    
    # 2. 清理 chat_history 目录下的 Markdown 文件
    chat_history_dir = novelai_dir / "chat_history"
    if chat_history_dir.exists():
        print(f"\n📂 检查 {chat_history_dir}")
        
        for item in chat_history_dir.iterdir():
            if item.is_file() and item.name.endswith("_full.md"):
                print(f"  🗑️  删除 Markdown 文件: {item.name}")
                item.unlink()
                stats["md_files"] += 1
        
        # 如果目录为空，删除整个目录
        if not any(chat_history_dir.iterdir()):
            print(f"  🗑️  删除空目录: chat_history")
            chat_history_dir.rmdir()
            stats["chat_history_dir"] = True
    
    # 3. 打印统计信息
    print(f"\n✅ 清理完成:")
    print(f"  - 删除旧格式目录: {stats['old_dirs']} 个")
    print(f"  - 删除 Markdown 文件: {stats['md_files']} 个")
    print(f"  - 保留 JSON 文件: {stats['json_files']} 个")
    if stats["chat_history_dir"]:
        print(f"  - 删除 chat_history 目录")
    
    print(f"\n🎉 统一格式完成！")
    print(f"   所有会话数据现在保存在: {sessions_dir}")
    print(f"   格式: {{session_id}}.json")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: python clean_old_sessions.py <项目路径>")
        print("示例: python clean_old_sessions.py '/Users/harrison/Documents/NovelAI/《吞噬星空》 _qinkan.net'")
        sys.exit(1)
    
    project_path = Path(sys.argv[1])
    
    # 确认操作
    print("⚠️  警告：此操作将删除旧格式的会话数据（目录和 Markdown 文件）")
    print("   新格式的 JSON 文件将被保留")
    print(f"\n项目路径: {project_path}")
    
    confirm = input("\n确认继续？(yes/no): ")
    if confirm.lower() != "yes":
        print("❌ 操作已取消")
        sys.exit(0)
    
    clean_old_sessions(project_path)

