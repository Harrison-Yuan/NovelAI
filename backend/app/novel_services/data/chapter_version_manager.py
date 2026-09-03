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
- **落盘的只有全量快照**。差异（diff）是两份快照的派生值，读时现算，不存第二份事实：
  存了就迟早和真相不一致，而 difflib 一次只要几毫秒（见 read_diff）。
- 可扩展：max_versions 可配置，超出按 FIFO 淘汰
"""

import json
import time
from pathlib import Path
from typing import Optional, Dict

from app.services.chapter.chapter_text import body_of, count_words
from app.services.summary.storage_config import StorageConfig
from app.tools.diff import compute_unified_diff, diff_stats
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
            chapter_id: 规范章节标识，如 "chapter_00202"
            content: 章节**整份文件**内容（含 H1 标题行）
            source: 来源标记，实际取值只有 manual_save / user_edit（保存路径）与
                    pre_write_backup / pre_edit_backup（AI 改写前）
            
        Returns:
            版本信息 dict: {"version": 3, "timestamp": 1707801234, "file": "v003_xxx.md"}
        """
        chapter_dir = self._chapter_dir(chapter_id)
        chapter_dir.mkdir(parents=True, exist_ok=True)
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

        # 构建版本元数据（字数与全系统同一口径：正文去标题，见 chapter_text.count_words。
        # 过去这里是 len(整份文件.strip())，于是版本行显示的字数总比编辑器大一点）
        version_info = {
            "version": new_version,
            "timestamp": timestamp,
            "source": source,
            "word_count": count_words(content),
            "file": version_file,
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
        """读取某版本的完整内容（版本不存在或快照文件缺失 → None）"""
        manifest = self._load_manifest(chapter_id)
        target = next(
            (v for v in manifest.get("versions", []) if v["version"] == version), None
        )
        if target is None:
            return None
        return self._read_version_file(chapter_id, target)
    
    def read_diff(self, chapter_id: str, version: int) -> Optional[Dict]:
        """某版本相对上一版本的差异 —— 两版快照现算，不落任何补丁文件。

        以前这里读的是 `save_version` 顺手写的 `.patch`。那份补丁有三处会失真：
        写入时截到 4000 字符（长章节的差异永远不完整）、生成失败被 `except: pass` 吞掉、
        FIFO 淘汰只删对应那一份而基准那一版的快照也可能已经没了。
        要留一个"迟早和真相不一致"的派生物，就得再写一套对账；而两个快照本来就在盘上，
        现算一次 difflib 只要几毫秒。所以：**差异不存盘，读时现算，算完就是准的。**

        Args:
            chapter_id: 规范章节标识（chapter_00035）
            version: 版本号

        Returns:
            {"diff","version","from_version","reason","stats"}；版本不存在 → None。
            reason 是"为什么没有差异"，None 表示确实有差异可看：
              - initial            这是第 1 版，没有上一版可比
              - baseline_missing   上一版已被 FIFO 淘汰，无从比较
              - unchanged          两版一字不差（重复备份会产生这种版本）
            绝不拿空 diff 冒充"没有变化"：那是三种完全不同的事实。
        """
        manifest = self._load_manifest(chapter_id)
        versions = manifest.get("versions", [])
        target = next((v for v in versions if v["version"] == version), None)
        if target is None:
            return None

        prev = next((v for v in versions if v["version"] == version - 1), None)
        result = {
            "diff": "",
            "version": version,
            "from_version": (version - 1) if prev else None,
            "reason": None,
            "stats": {"added": 0, "removed": 0},
        }
        if version == 1:
            # 真正的首版：它按定义就没有上一版
            return {**result, "reason": "initial"}
        if prev is None:
            # 上一版已被 FIFO 淘汰（不在这份 manifest 里了）——
            # 这和"这是第一版"是两件事，绝不能都报成 initial
            return {**result, "reason": "baseline_missing"}

        old_text = self._read_version_file(chapter_id, prev)
        new_text = self._read_version_file(chapter_id, target)
        if old_text is None or new_text is None:
            return {**result, "from_version": version - 1, "reason": "baseline_missing"}

        diff = compute_unified_diff(old_text, new_text, label=chapter_id)
        if not diff:
            return {**result, "reason": "unchanged"}

        return {
            "diff": diff,
            "version": version,
            "from_version": version - 1,
            "reason": None,
            "stats": diff_stats(diff),
        }

    def diff_against(self, chapter_id: str, version: int, content: str) -> Optional[Dict]:
        """某一版与"手上这份正文"的差异（编辑器里未存/已存但没成版的内容）。

        单独一个入口，是为了让前端不必自己再实现一遍 diff —— 两种算法迟早算出两种结果。
        两边必须是同一种东西：快照是**整份文件**（含 H1），而编辑器递给这里的 content
        一直是**不含 H1 的正文**（`/chapters/save` 与 `GET /chapter` 都是这个口径）。
        直接拿整份文件和正文比，每次都会多出一条"H1 被删了"的假差异，
        所以这里把快照剥成正文再比（切 H1 的规则只在 chapter_text 那一处）。

        返回结构同 read_diff，reason 多一种：same_as_version（正文与那一版一字不差）。
        """
        manifest = self._load_manifest(chapter_id)
        target = next((v for v in manifest.get("versions", []) if v["version"] == version), None)
        if target is None:
            return None

        base = {
            "diff": "", "version": version, "from_version": version,
            "against": "content", "reason": None, "stats": {"added": 0, "removed": 0},
        }
        old_text = self._read_version_file(chapter_id, target)
        if old_text is None:
            return {**base, "reason": "baseline_missing"}

        diff = compute_unified_diff(body_of(old_text), content, label=chapter_id)
        if not diff:
            return {**base, "reason": "same_as_version"}
        return {**base, "diff": diff, "stats": diff_stats(diff)}

    def _read_version_file(self, chapter_id: str, meta: Dict) -> Optional[str]:
        """按 manifest 里那条记录读快照正文；文件不在就返回 None（不猜、不建）"""
        path = self._chapter_dir(chapter_id) / str(meta.get("file", ""))
        if not meta.get("file") or not path.exists():
            return None
        return path.read_text(encoding="utf-8")
    
    def get_latest_version(self, chapter_id: str) -> Optional[int]:
        """获取最新版本号"""
        manifest = self._load_manifest(chapter_id)
        versions = manifest.get("versions", [])
        return versions[-1]["version"] if versions else None
    
    def get_version_count(self, chapter_id: str) -> int:
        """获取版本总数"""
        manifest = self._load_manifest(chapter_id)
        return len(manifest.get("versions", []))
    
    # 去重窗口（秒）：只有落在窗口里的 source 会被跳过，其余一律立即备份。
    # 为什么只有 user_edit 需要窗口：编辑器每 3 秒防抖落盘一次，不去重就会把 10 个
    # 版本名额在几小时内刷满几乎相同的快照。而 manual_save（⌘S）与 AI 改写前的备份
    # 都是"明确动过一次"，必须留痕。
    _DEDUP_THRESHOLDS = {"user_edit": 60}
    
    def should_save_version(self, chapter_id: str, source: str = "") -> bool:
        """判断是否应该保存新版本（见 _DEDUP_THRESHOLDS：比的是最近一版的时间）
        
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
    
    def _chapter_dir(self, chapter_id: str) -> Path:
        """章节版本目录（纯拼接，不建目录）

        读路径一律用它。以前读也会顺手 mkdir，结果是"查一个不存在的章节版本"
        在盘上凭空留下空目录 —— 判定/读取函数不得有写副作用，同一套原则。
        目录只在真正写快照/manifest 时创建。
        """
        return self._versions_dir / chapter_id

    def _load_manifest(self, chapter_id: str) -> dict:
        """加载章节版本 manifest（无目录/无文件 = 还没有版本，不建目录）"""
        manifest_path = self._chapter_dir(chapter_id) / self.MANIFEST_FILE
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
        """保存章节版本 manifest（目录在这里按需创建）"""
        manifest_path = self._chapter_dir(chapter_id) / self.MANIFEST_FILE
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_path.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2),
            encoding="utf-8"
        )
