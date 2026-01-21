#!/usr/bin/env python3
"""
.novelai 目录结构迁移脚本

将旧的目录结构迁移到新的规范结构：
- config/: project.json, settings.json
- indexes/: l1, faiss, kuzu, progress.json
- agent/: sessions, plans, tasks, memory.md
- cache/, backups/, world_bible/
"""

import json
import shutil
import argparse
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Tuple


class StorageMigration:
    """存储目录迁移工具"""
    
    def __init__(self, project_path: Path, dry_run: bool = False, backup: bool = True):
        self.project_path = Path(project_path)
        self.novelai_dir = self.project_path / ".novelai"
        self.dry_run = dry_run
        self.backup = backup
        self.migrations: List[Tuple[Path, Path]] = []
        
    def log(self, message: str, level: str = "INFO"):
        """打印日志"""
        prefix = f"[{level}]"
        if self.dry_run and level == "INFO":
            prefix = "[DRY-RUN]"
        print(f"{prefix} {message}")
    
    def validate_project(self) -> bool:
        """验证项目目录"""
        if not self.project_path.exists():
            self.log(f"项目目录不存在: {self.project_path}", "ERROR")
            return False
        
        if not self.novelai_dir.exists():
            self.log(f".novelai 目录不存在: {self.novelai_dir}", "ERROR")
            return False
        
        return True
    
    def detect_old_structure(self) -> bool:
        """检测是否需要迁移"""
        old_paths = [
            self.novelai_dir / "project.json",
            self.novelai_dir / "settings.json",
            self.novelai_dir / "index_progress.json",
            self.novelai_dir / "chat_history",
            self.novelai_dir / "tasks",
            self.novelai_dir / "world_bible" / "kuzu_graph"
        ]
        
        has_old = any(p.exists() for p in old_paths)
        
        if has_old:
            self.log("检测到旧目录结构，需要迁移")
            return True
        else:
            self.log("未检测到旧目录结构，无需迁移")
            return False
    
    def create_backup(self):
        """创建备份"""
        if not self.backup or self.dry_run:
            return
        
        backup_dir = self.project_path / ".novelai_backup"
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_path = backup_dir / f"backup_{timestamp}"
        
        self.log(f"创建备份: {backup_path}")
        backup_path.mkdir(parents=True, exist_ok=True)
        
        # 复制整个 .novelai 目录
        shutil.copytree(
            self.novelai_dir,
            backup_path / ".novelai",
            ignore=shutil.ignore_patterns('*.pyc', '__pycache__')
        )
        
        self.log(f"✅ 备份完成: {backup_path}")
    
    def plan_migrations(self):
        """规划迁移操作"""
        self.migrations = []
        
        # 1. 配置文件迁移到 config/
        config_migrations = [
            (self.novelai_dir / "project.json", self.novelai_dir / "config" / "project.json"),
            (self.novelai_dir / "settings.json", self.novelai_dir / "config" / "settings.json"),
        ]
        
        for src, dst in config_migrations:
            if src.exists() and not dst.exists():
                self.migrations.append((src, dst))
        
        # 2. 索引进度文件迁移到 indexes/
        progress_src = self.novelai_dir / "index_progress.json"
        progress_dst = self.novelai_dir / "indexes" / "progress.json"
        if progress_src.exists() and not progress_dst.exists():
            self.migrations.append((progress_src, progress_dst))
        
        # 3. 聊天历史迁移到 agent/sessions/
        chat_src = self.novelai_dir / "chat_history"
        chat_dst = self.novelai_dir / "agent" / "sessions"
        if chat_src.exists() and not chat_dst.exists():
            self.migrations.append((chat_src, chat_dst))
        
        # 4. 任务目录迁移到 agent/tasks/
        tasks_src = self.novelai_dir / "tasks"
        tasks_dst = self.novelai_dir / "agent" / "tasks"
        if tasks_src.exists() and not tasks_dst.exists():
            self.migrations.append((tasks_src, tasks_dst))
        
        # 5. Kuzu 图数据库迁移到 indexes/kuzu/
        kuzu_src = self.novelai_dir / "world_bible" / "kuzu_graph"
        kuzu_dst = self.novelai_dir / "indexes" / "kuzu"
        if kuzu_src.exists() and not kuzu_dst.exists():
            self.migrations.append((kuzu_src, kuzu_dst))
    
    def execute_migrations(self):
        """执行迁移"""
        if not self.migrations:
            self.log("没有需要迁移的文件")
            return
        
        self.log(f"计划迁移 {len(self.migrations)} 个项目:")
        for src, dst in self.migrations:
            self.log(f"  {src.relative_to(self.novelai_dir)} -> {dst.relative_to(self.novelai_dir)}")
        
        if self.dry_run:
            self.log("DRY-RUN 模式，不执行实际迁移")
            return
        
        for src, dst in self.migrations:
            try:
                # 确保目标目录存在
                dst.parent.mkdir(parents=True, exist_ok=True)
                
                if src.is_file():
                    # 移动文件
                    self.log(f"移动文件: {src.name}")
                    shutil.move(str(src), str(dst))
                elif src.is_dir():
                    # 移动目录
                    self.log(f"移动目录: {src.name}")
                    shutil.move(str(src), str(dst))
                
                self.log(f"✅ 已迁移: {src.name}")
            except Exception as e:
                self.log(f"❌ 迁移失败: {src.name} - {e}", "ERROR")
    
    def verify_migration(self) -> bool:
        """验证迁移结果"""
        if self.dry_run:
            return True
        
        self.log("验证迁移结果...")
        
        required_paths = [
            self.novelai_dir / "config" / "project.json",
        ]
        
        all_exist = True
        for path in required_paths:
            if not path.exists():
                self.log(f"❌ 必需文件不存在: {path.relative_to(self.novelai_dir)}", "ERROR")
                all_exist = False
        
        if all_exist:
            self.log("✅ 迁移验证通过")
        else:
            self.log("❌ 迁移验证失败", "ERROR")
        
        return all_exist
    
    def cleanup_legacy_files(self):
        """清理旧文件（可选）"""
        if self.dry_run:
            self.log("DRY-RUN: 跳过清理旧文件")
            return
        
        # 注意：这里不自动删除旧文件，需要用户手动确认
        self.log("迁移完成。旧文件已保留，您可以手动删除备份。")
    
    def run(self) -> bool:
        """执行完整迁移流程"""
        self.log("=" * 60)
        self.log("开始 .novelai 目录结构迁移")
        self.log("=" * 60)
        
        # 1. 验证项目
        if not self.validate_project():
            return False
        
        # 2. 检测是否需要迁移
        if not self.detect_old_structure():
            self.log("项目已经是新结构，无需迁移")
            return True
        
        # 3. 创建备份
        if self.backup:
            self.create_backup()
        
        # 4. 规划迁移
        self.plan_migrations()
        
        # 5. 执行迁移
        self.execute_migrations()
        
        # 6. 验证结果
        if not self.verify_migration():
            return False
        
        # 7. 清理
        self.cleanup_legacy_files()
        
        self.log("=" * 60)
        self.log("✅ 迁移完成")
        self.log("=" * 60)
        
        return True


def main():
    parser = argparse.ArgumentParser(
        description="迁移 .novelai 目录结构到新规范"
    )
    parser.add_argument(
        "--project",
        type=str,
        required=True,
        help="项目路径"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="试运行模式，不执行实际迁移"
    )
    parser.add_argument(
        "--no-backup",
        action="store_true",
        help="不创建备份"
    )
    
    args = parser.parse_args()
    
    migration = StorageMigration(
        project_path=Path(args.project),
        dry_run=args.dry_run,
        backup=not args.no_backup
    )
    
    success = migration.run()
    exit(0 if success else 1)


if __name__ == "__main__":
    main()
