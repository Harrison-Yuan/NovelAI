"""
章节版本历史管理器 - 独立模块

职责：
- 每个章节维护最新 N 个版本（默认 10），FIFO 淘汰
- 支持保存版本、回滚、列出版本、读取指定版本内容
- 存储路径通过 StorageConfig.get_chapter_versions_dir() 统一管理

设计原则：
- 每章一个子目录，目录名 = 规范 chapter_id（chapter_00035，见 chapter_identity）。
  用身份而非文件名做目录名，改标题、挪顺序都不会让版本历史成为孤儿。
- manifest.json 记录版本元数据
- 可扩展：max_versions 可配置，支持未来 diff/压缩等
"""

import json
import time
from pathlib import Path
from typing import Optional, Dict

from app.services.summary.storage_config import StorageConfig
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class ChapterVersionManager:
    """章节版本历史管理器
    
    每章保留最新 max_versions 个版本，超出时 FIFO 淘汰最旧版本。
    """
    
    DEFAULT_MAX_VERSIONS = 10
    MANIFEST_FILE = "manifest.json"
    
    def __init__(self, project_path: Path, max_versions: int = DEFAULT_MAX_VERSIONS):
        self._project_path = Path(project_path)
        self._versions_dir = StorageConfig.get_chapter_versions_dir(self._project_path)
        self._max_versions = max_versions
    
    # ==================== 核心接口 ====================
    
    def save_version(self, chapter_id: str, content: str, source: str = "") -> dict:
        """保存当前内容为新版本
        
        Args:
            chapter_id: 章节ID，如 "chapter_00202"
            content: 章节完整内容
            source: 来源标记，如 "ghostwriter_rewrite"、"user_edit"
            
        Returns:
            版本信息 dict: {"version": 3, "timestamp": 1707801234, "file": "v003_xxx.md"}
        """
        chapter_dir = self._get_chapter_dir(chapter_id)
        manifest = self._load_manifest(chapter_id)
        
        # 计算新版本号
        existing_versions = manifest.get("versions", [])
        new_version = (existing_versions[-1]["version"] + 1) if existing_versions else 1
        
        # 生成版本文件
        timestamp = int(time.time())
        version_file = f"v{new_version:03d}_{timestamp}.md"
        version_path = chapter_dir / version_file
        
        # 写入内容
        version_path.write_text(content, encoding="utf-8")

        # 🔥 增量补丁（对齐 harness diff 回放）：相对上一版本的 unified diff，供审计/增量查看。
        # 恢复仍用全量快照（patch 仅作差异展示，不参与恢复，避免截断导致不可用）。
        patch_file: Optional[str] = None
        if existing_versions:
            prev_path = chapter_dir / existing_versions[-1]["file"]
            if prev_path.exists():
                try:
                    from app.tools.diff import compute_unified_diff
                    prev_content = prev_path.read_text(encoding="utf-8")
                    diff = compute_unified_diff(prev_content, content, label=chapter_id)
                    if diff:
                        patch_file = f"v{new_version:03d}_{timestamp}.patch"
                        (chapter_dir / patch_file).write_text(diff, encoding="utf-8")
                except Exception:  # noqa: BLE001
                    pass  # 补丁生成失败不影响版本保存
        
        # 构建版本元数据
        version_info = {
            "version": new_version,
            "timestamp": timestamp,
            "source": source,
            "word_count": len(content.strip()),
            "file": version_file,
            "patch": patch_file,
        }
        
        # 更新 manifest
        existing_versions.append(version_info)
        
        # FIFO 淘汰
        while len(existing_versions) > self._max_versions:
            oldest = existing_versions.pop(0)
            oldest_path = chapter_dir / oldest["file"]
            if oldest_path.exists():
                oldest_path.unlink()
                logger.debug(f"🗑️ 淘汰旧版本: {oldest['file']}")
            # 同步清理增量补丁
            oldest_patch = oldest.get("patch")
            if oldest_patch:
                patch_path = chapter_dir / oldest_patch
                if patch_path.exists():
                    patch_path.unlink()
        
        manifest["versions"] = existing_versions
        manifest["chapter_id"] = chapter_id
        manifest["max_versions"] = self._max_versions
        self._save_manifest(chapter_id, manifest)
        
        logger.info(
            f"💾 保存版本 v{new_version} ({chapter_id})"
            f"，来源: {source or 'unknown'}，{version_info['word_count']} 字"
        )
        
        return version_info
    
    def rollback(self, chapter_id: str, version: Optional[int] = None) -> Optional[str]:
        """回滚到指定版本
        
        Args:
            chapter_id: 章节ID
            version: 目标版本号，None 表示回滚到上一个版本
            
        Returns:
            恢复的内容字符串，或 None（版本不存在时）
        """
        manifest = self._load_manifest(chapter_id)
        versions = manifest.get("versions", [])
        
        if not versions:
            logger.warning(f"⚠️ {chapter_id} 没有历史版本")
            return None
        
        if version is None:
            # 回滚到上一个版本（倒数第二个）
            if len(versions) < 2:
                # 只有一个版本，回滚到这个版本本身
                target = versions[0]
            else:
                target = versions[-2]
        else:
            # 查找指定版本
            target = next((v for v in versions if v["version"] == version), None)
            if target is None:
                logger.warning(f"⚠️ {chapter_id} 版本 v{version} 不存在")
                return None
        
        # 读取版本内容
        content = self.get_version_content(chapter_id, target["version"])
        if content is None:
            logger.error(f"❌ 无法读取 {chapter_id} 版本 v{target['version']} 的内容")
            return None
        
        logger.info(f"⏪ 回滚 {chapter_id} 至 v{target['version']}")
        return content
    
    def list_versions(self, chapter_id: str) -> list:
        """列出某章节所有版本元数据
        
        Returns:
            版本列表，按版本号升序排列
        """
        manifest = self._load_manifest(chapter_id)
        return manifest.get("versions", [])
    
    def get_version_content(self, chapter_id: str, version: int) -> Optional[str]:
        """读取某版本的完整内容"""
        manifest = self._load_manifest(chapter_id)
        versions = manifest.get("versions", [])
        
        target = next((v for v in versions if v["version"] == version), None)
        if target is None:
            return None
        
        version_path = self._get_chapter_dir(chapter_id) / target["file"]
        if not version_path.exists():
            logger.warning(f"⚠️ 版本文件不存在: {version_path}")
            return None
        
        return version_path.read_text(encoding="utf-8")
    
    def read_diff(self, chapter_id: str, version: int) -> Optional[Dict]:
        """读取某版本相对上一版本的增量差异（R3 消费端：统一入口读 .patch）

        Args:
            chapter_id: 章节ID
            version: 版本号

        Returns:
            {"diff": str, "version": int, "from_version": int|None, "present": bool}
            - version=1 或该版本无 patch → diff 为空串、from_version=None
            - 版本不存在 → None
        """
        manifest = self._load_manifest(chapter_id)
        versions = manifest.get("versions", [])
        target = next((v for v in versions if v["version"] == version), None)
        if target is None:
            return None

        from_version = version - 1 if version > 1 else None
        patch = target.get("patch")
        if not patch:
            return {"diff": "", "version": version, "from_version": from_version, "present": False}

        patch_path = self._get_chapter_dir(chapter_id) / patch
        if not patch_path.exists():
            return {"diff": "", "version": version, "from_version": from_version, "present": False}

        return {
            "diff": patch_path.read_text(encoding="utf-8"),
            "version": version,
            "from_version": from_version,
            "present": True,
        }
    
    def get_latest_version(self, chapter_id: str) -> Optional[int]:
        """获取最新版本号"""
        manifest = self._load_manifest(chapter_id)
        versions = manifest.get("versions", [])
        return versions[-1]["version"] if versions else None
    
    def get_version_count(self, chapter_id: str) -> int:
        """获取版本总数"""
        manifest = self._load_manifest(chapter_id)
        return len(manifest.get("versions", []))
    
    # 🔥 去重阈值（秒），按 source 分类
    _DEDUP_THRESHOLDS = {
        "user_edit": 60,         # 用户编辑：1 分钟内不重复备份（防3秒自动保存刷屏）
        "pre_write_backup": 0,   # AI 写入前：始终备份
        "pre_rollback": 0,       # 回滚前：始终备份
        "pre_polish": 0,         # 润色前：始终备份
    }
    
    def should_save_version(self, chapter_id: str, source: str = "") -> bool:
        """判断是否应该保存新版本（去重逻辑）
        
        - user_edit: 5 分钟内已有同 source 的版本则跳过
        - 其他 source: 始终保存
        
        Returns:
            True 表示应该保存
        """
        threshold = self._DEDUP_THRESHOLDS.get(source, 0)
        if threshold <= 0:
            return True
        
        manifest = self._load_manifest(chapter_id)
        versions = manifest.get("versions", [])
        
        if not versions:
            return True
        
        # 检查最近一个版本的时间
        latest = versions[-1]
        elapsed = int(time.time()) - latest.get("timestamp", 0)
        
        if elapsed < threshold:
            logger.debug(
                f"⏭️ 跳过版本备份: {chapter_id} ({source})，"
                f"距上次仅 {elapsed}s < {threshold}s"
            )
            return False
        
        return True
    
    # ==================== 内部方法 ====================
    
    def _get_chapter_dir(self, chapter_id: str) -> Path:
        """获取章节版本目录（自动创建）"""
        chapter_dir = self._versions_dir / chapter_id
        chapter_dir.mkdir(parents=True, exist_ok=True)
        return chapter_dir
    
    def _load_manifest(self, chapter_id: str) -> dict:
        """加载章节版本 manifest"""
        manifest_path = self._get_chapter_dir(chapter_id) / self.MANIFEST_FILE
        if manifest_path.exists():
            try:
                return json.loads(manifest_path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, Exception) as e:
                logger.warning(f"⚠️ manifest 读取失败: {e}，将重新创建")
        
        return {
            "chapter_id": chapter_id,
            "max_versions": self._max_versions,
            "versions": [],
        }
    
    def _save_manifest(self, chapter_id: str, manifest: dict) -> None:
        """保存章节版本 manifest"""
        manifest_path = self._get_chapter_dir(chapter_id) / self.MANIFEST_FILE
        manifest_path.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2),
            encoding="utf-8"
        )
