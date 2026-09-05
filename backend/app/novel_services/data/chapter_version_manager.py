"""
章节版本历史管理器 - 独立模块

职责：
- 快照分两档、各用各的保留曲线（作者手改 = 时间衰减；AI 改写前 = 只做溢出淘汰）
- 支持保存版本、给版本写标记与说明、列出版本、读取指定版本内容
  （**把某一版写回正文**这件事不在这里：那是一次保存，得走 ChapterStore.save_content，
    本模块只负责"那一版存在、读得出来"）
- 存储路径通过 StorageConfig.get_chapter_versions_dir() 统一管理

设计原则：
- 每章一个子目录，目录名 = 规范 chapter_id（chapter_00035，见 chapter_identity）。
  用身份而非文件名做目录名，改标题、挪顺序都不会让版本历史成为孤儿。
- manifest.json 记录版本元数据
- **落盘的只有全量快照**。差异（diff）是两份快照的派生值，读时现算，不存第二份事实：
  存了就迟早和真相不一致，而 difflib 一次只要几毫秒（见 read_diff）。
- 两档的保留参数都是构造参数（max_versions / max_milestones），淘汰按档独立进行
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


# 编辑器自己产出的两种快照：作者敲键盘（3 秒防抖落盘）与 ⌘S 手动保存。
_EDITOR_SOURCES = frozenset({"user_edit", "manual_save"})


class ChapterVersionManager:
    """章节版本历史管理器 —— 作者的"退得回去"

    快照按来源分两档，各用各的保留曲线：

      editor     作者手改（user_edit / manual_save）    时间衰减，总量兜底 80 版
      milestone  AI 即将覆盖掉的那一份正文、回滚前的当前稿   只做溢出淘汰，上限 300 版

    为什么两档不能共用一条曲线：以前 10 个名额归一条按时间等权的 FIFO，作者连打十分钟字
    （user_edit 六十秒一版）就能把某次 AI 整章改写前的快照冲掉 —— 而那一版恰恰是
    **唯一能撤销那次改动的东西**。名额混在一起时，最频繁的来源必然挤掉最值钱的来源；
    把 10 提到 100 也只是把这个过程拉长，要分开的是淘汰压力本身。

    为什么手改档不能像过去那样"只留最近 10 版"：写小说的改稿周期是按天、按周算的 ——
    "上周那版更好，退回去再改改"是常态需求，而 10 版 × 60 秒去重 ≈ 只覆盖十几分钟。
    所以这一档改成**按时间衰减**：最近一天全留，一周内每天留最后一版，再往上每周留一版。
    越旧的时段留得越稀，但**永远不会整段消失**。
    """

    # 手改档：这个窗口之内一律全留（作者正在反复改，每一版都可能是他要回去的地方）
    EDITOR_FRESH_WINDOW = 24 * 3600
    # 到这个窗口为止，按"自然日"归并，每天留最后一版；更旧的按周归并
    EDITOR_DAILY_WINDOW = 7 * 24 * 3600
    # 衰减之后仍然超这个总数时，从最旧开始丢 —— 兜住单章的体积，不是主要淘汰手段
    DEFAULT_MAX_VERSIONS = 80
    # 里程碑档不做时间衰减：每一份都对应一次具体的、可能毁掉整章的动作
    DEFAULT_MAX_MILESTONES = 300
    # 作者给一版写的标记与说明的长度上限（见 annotate）
    MAX_LABEL_CHARS = 20
    MAX_NOTE_CHARS = 200
    MANIFEST_FILE = "manifest.json"

    def __init__(
        self,
        project_path: Path,
        max_versions: int = DEFAULT_MAX_VERSIONS,
        max_milestones: int = DEFAULT_MAX_MILESTONES,
    ):
        """
        Args:
            max_versions: 手改档的**总量**上限（衰减之后再套这一层，正常走不到）
            max_milestones: 里程碑档的溢出上限
        """
        self._project_path = Path(project_path)
        self._versions_dir = StorageConfig.get_chapter_versions_dir(self._project_path)
        self._max_versions = max_versions
        self._max_milestones = max_milestones
    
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

        # 按档淘汰（不是全局 FIFO，见类文档）
        existing_versions = self._evict(chapter_dir, existing_versions)

        manifest["versions"] = existing_versions
        manifest["chapter_id"] = chapter_id
        manifest["max_versions"] = self._max_versions
        manifest["max_milestones"] = self._max_milestones
        self._save_manifest(chapter_id, manifest)
        
        logger.info(
            f"💾 保存版本 v{new_version} ({chapter_id})"
            f"，来源: {source or 'unknown'}，{version_info['word_count']} 字"
        )
        
        return version_info
    
    def annotate(
        self,
        chapter_id: str,
        version: int,
        label: Optional[str] = None,
        note: Optional[str] = None,
    ) -> Optional[Dict]:
        """给某一版写上作者给的标记与说明。传 None 表示这个字段不动，传 "" 表示清空。

        为什么要这两个字段：一版只有"时间 + 来源 + 字数"，作者三天后回来看到的是
        二十行"自动保存 14:32 3,102 字"，哪一版是"把人物动机改对了的那版"毫无线索。
        git 用 commit message 解决，这里用 label（"定稿"/"投稿版"，tag 的路子）
        加 note（这一版改了什么）解决。

        **系统一律不代填**：来源标签已经说明这一版是谁产生的，再让机器编一句"改动说明"
        只会造出一堆像是作者写的假话。所以 save_version 不写这两个键，只有作者能写。

        Returns:
            更新后的版本元数据；版本不存在 → None。

        Raises:
            ValueError: 标记或说明超长 —— 超长的东西在列表里会被截成看不懂的半截，
                        不如当场拒掉。
        """
        if label is not None and len(label.strip()) > self.MAX_LABEL_CHARS:
            raise ValueError(
                f"标记最长 {self.MAX_LABEL_CHARS} 个字，当前 {len(label.strip())} 个"
            )
        if note is not None and len(note.strip()) > self.MAX_NOTE_CHARS:
            raise ValueError(
                f"说明最长 {self.MAX_NOTE_CHARS} 个字，当前 {len(note.strip())} 个"
            )

        manifest = self._load_manifest(chapter_id)
        target = next(
            (v for v in manifest.get("versions", []) if v["version"] == version), None
        )
        if target is None:
            return None

        if label is not None:
            target["label"] = label.strip()
        if note is not None:
            target["note"] = note.strip()
        self._save_manifest(chapter_id, manifest)
        return target
    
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
              - baseline_missing   上一版已被淘汰，无从比较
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
            # 上一版已被淘汰（不在这份 manifest 里了）——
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
    # 为什么只有 user_edit 需要窗口：编辑器每 3 秒防抖落盘一次，不去重就会攒出一堆
    # 只差几个字的快照 —— 它们互相之间没有可退的价值，却会把真正有用的那一版挤远。
    # 而 manual_save（⌘S）与 AI 改写前的备份都是"明确动过一次"，必须留痕。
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

    def _tier_of(self, source: str) -> str:
        """这一版快照归哪一档。

        判据刻意取"**不是**编辑器产出的"，而不是列举 AI 的两个 source。反着写会留下
        一个静默失效的口子：将来新增一个写章入口、忘了把它的 source 登记进来，它那份
        唯一可回滚的快照就会被作者的键盘挤掉 —— 正是本模块要修的那个故障，而且换了
        个来源名字再犯一次。按现在的写法，没登记的新来源顶多多占一个里程碑名额
        （看得见、有上限），丢不了稿。
        """
        return "editor" if source in _EDITOR_SOURCES else "milestone"

    def _bucket_of(self, meta: Dict, now: float) -> tuple:
        """这份旧快照归哪个时段桶 —— 同一个桶里只留最新那一版。

        24 小时之内的不走这里（一律全留，见 _decay_doomed）；一周之内按自然日归并，
        更久的按 ISO 周归并。用本地日历而不是秒数整除，是为了让"每天留一版"真的对上
        作者心里的"那一天" —— 跨零点写作时，按 86400 取整会把两天算成一桶。
        """
        ts = meta.get("timestamp", 0) or 0
        if now - ts < self.EDITOR_DAILY_WINDOW:
            return ("day", time.strftime("%Y-%m-%d", time.localtime(ts)))
        stamped = time.localtime(ts)
        return ("week", stamped.tm_year, time.strftime("%W", stamped))

    def _decay_doomed(self, metas: list, now: float) -> list:
        """手改档该丢的那些：先按时间衰减，再套总量兜底。metas 需按版本号升序。"""
        buckets: Dict[tuple, list] = {}
        doomed: list = []
        for meta in metas:
            if now - (meta.get("timestamp", 0) or 0) < self.EDITOR_FRESH_WINDOW:
                continue  # 最近一天：全留
            buckets.setdefault(self._bucket_of(meta, now), []).append(meta)
        # 桶内是升序的，所以每一桶的最后一个就是那一时段最新的一版
        for group in buckets.values():
            doomed.extend(group[:-1])

        # 总量兜底：衰减之后还超上限，才从最旧开始丢（正常写作走不到这一层）
        survivors = {m["version"] for m in metas} - {m["version"] for m in doomed}
        over = len(survivors) - self._max_versions
        if over > 0:
            for meta in metas:
                if over <= 0:
                    break
                if meta["version"] in survivors:
                    doomed.append(meta)
                    survivors.discard(meta["version"])
                    over -= 1
        return doomed

    def _evict(self, chapter_dir: Path, versions: list, now: Optional[float] = None) -> list:
        """分档淘汰，并删掉被淘汰版本的快照文件。

        两档各走各的：手改档按时间衰减（见 _decay_doomed），里程碑档只在超过硬上限时
        从最旧开始丢 —— 它不做衰减，因为每一份都对应一次可能毁掉整章的动作。

        Args:
            versions: 已按版本号升序的元数据列表（含刚追加的那一版）
            now: 判定"多久以前"的基准时刻。默认当前时间；测试里注入才能造出
                 "上周那版该不该被丢"这种场景，而不必真等一周。
        """
        now = time.time() if now is None else now
        by_tier: Dict[str, list] = {"editor": [], "milestone": []}
        for meta in versions:  # 升序，所以每档列表的头部就是本档最旧
            by_tier[self._tier_of(meta["source"])].append(meta)

        doomed = self._decay_doomed(by_tier["editor"], now)
        excess = len(by_tier["milestone"]) - self._max_milestones
        if excess > 0:
            doomed.extend(by_tier["milestone"][:excess])

        if not doomed:
            return versions

        doomed_versions = {meta["version"] for meta in doomed}
        for meta in doomed:
            path = chapter_dir / meta["file"]
            if path.exists():
                path.unlink()
                logger.debug(
                    f"🗑️ 淘汰 {self._tier_of(meta['source'])} 档旧版本: {meta['file']}"
                )
        return [m for m in versions if m["version"] not in doomed_versions]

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
            "max_milestones": self._max_milestones,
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
