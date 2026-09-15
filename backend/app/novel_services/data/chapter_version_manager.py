"""
章节版本历史管理器 - 独立模块

职责：
- 快照分两档、各用各的保留曲线（作者手改 = 时间衰减；AI 改写前 = 只做溢出淘汰）
- 支持保存版本、给版本写标记与说明、把某一版钉住（定稿）、列出版本、读取指定版本内容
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

# 需要跨模块比对的两个来源值，登记在这里是因为**这里就是 source 的注册表**
# （见 save_version 的 docstring 那份清单）。它们被别处读：
#   created        `change_task` 靠它区分"删掉整章"还是"恢复这一版" —— 两种语义相反，
#                  字面量各写一份、改了一处，新章就会静默地退不掉
#   pre_rollback   撤回前存的那份保护版；`change_task` 判交叠时要把"留快照但没改正文"
#                  的几种来源排除掉，用名字来排就得同源
SOURCE_CREATED = "created"
SOURCE_PRE_ROLLBACK = "pre_rollback"


class PinnedLimitReached(Exception):
    """这一章钉住（定稿）的版本已经到上限。

    单独一个类型，是为了让接口能原样回一句人话（"本章已有 30 个定稿，先取消一个"），
    而不是把它混进 ValueError 里靠字符串猜。调用方**必须**把它回给用户 —— 静默不钉
    等于告诉作者"你定稿了"而实际上没有。
    """

    def __init__(self, chapter_id: str, limit: int):
        self.chapter_id = chapter_id
        self.limit = limit
        super().__init__(f"{chapter_id} 已钉住 {limit} 个版本，无法再定稿")


class ChapterVersionManager:
    """章节版本历史管理器 —— 作者的"退得回去"

    快照按来源分两档，各用各的保留曲线：

      editor     作者手改（user_edit / manual_save）    时间衰减，总量兜底 80 版
      milestone  AI 即将覆盖掉的那一份正文、回滚前的当前稿   只做溢出淘汰，上限 300 版

    为什么两档不能共用一条曲线：以前 10 个名额归一条按时间等权的 FIFO，作者连打十分钟字
    （user_edit 六十秒一版）就能把某次 AI 整章改写前的快照冲掉 —— 而那一版恰恰是
    **唯一能撤销那次改动的东西**。名额混在一起时，最频繁的来源必然挤掉最值钱的来源；
    把 10 提到 100 也只是把这个过程拉长，要分开的是淘汰压力本身。

    除此之外还有一层**钉住（定稿）**：作者点过"定稿"的那些版本完全不进上面两条曲线，
    每章最多 PINNED_MAX 个，到顶是拒绝新增而不是挤掉旧的（见 _require_pinned_room）。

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
    # 每章允许钉住（定稿）多少个版本。到顶是**拒绝并说明**，绝不自动丢一个 ——
    # 静默丢定稿等于骗作者"我替你保护过了"，那是这套机制里唯一不可原谅的失败。
    # 一章连载不会定稿三十次；30 × 整份正文（数 KB）≈ 每章 <200KB。
    PINNED_MAX = 30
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
    
    def save_version(
        self,
        chapter_id: str,
        content: str,
        source: str = "",
        pinned: bool = False,
        session_id: Optional[str] = None,
        turn_seq: Optional[int] = None,
    ) -> dict:
        """保存当前内容为新版本

        Args:
            chapter_id: 规范章节标识，如 "chapter_00202"
            content: 章节**整份文件**内容（含 H1 标题行）
            source: 为什么留这一版。全部取值（档位由 _tier_of 判，不在 _EDITOR_SOURCES
                里的一律算里程碑档、不随时间衰减）：

                  user_edit         编辑器 3 秒防抖自动保存      手改档
                  manual_save       ⌘S 手动保存                  手改档
                  created           新建这一章时的那一版          里程碑
                  rename            改标题之前那一版              里程碑
                  pre_write_backup  AI 整章重写要覆盖掉的那一版   里程碑
                  pre_edit_backup   AI 局部改写要覆盖掉的那一版   里程碑
                  pre_accept        采纳 AI 改动之前那一版        里程碑
                  pre_rollback      退回某一版之前手上的那一版    里程碑
                  finalized         作者定稿                      里程碑

                留空 = 未知来源，按里程碑处理（宁可多占一个不衰减的名额，也不能让
                一个新写盘入口的快照被作者的键盘挤掉 —— 见 _tier_of）。
            pinned: 钉住这一版（定稿）。钉住的**不参与任何淘汰**，见 _evict。
            session_id / turn_seq: 这一版是**哪条会话的第几轮 AI 任务**要覆盖掉的。
                归属由调用方传入，本模块不现读：作者手动保存不在任何轮次之内，
                而采纳提案时那次轮次早就结束了 —— 那一刻现读只会读到别人的轮次。
                两者为 None 表示"没有归属"（作者手改就是这种情况），
                不许折成 0：那会把"不知道谁改的"伪装成"第 0 轮改的"。

        Returns:
            版本信息 dict: {"version": 3, "timestamp": 1707801234, "file": "v003_xxx.md",
            "source":..., "word_count":...}；pinned 为真时多一个 "pinned": True，
            有归属时多 "session_id" / "turn_seq"。
        """
        chapter_dir = self._chapter_dir(chapter_id)
        chapter_dir.mkdir(parents=True, exist_ok=True)
        manifest = self._load_manifest(chapter_id)
        
        # 计算新版本号
        existing_versions = manifest.get("versions", [])
        new_version = (existing_versions[-1]["version"] + 1) if existing_versions else 1

        # 名额在**动盘之前**检查：钉不住却已经把快照写出来，会留下一版"看着像定稿"的孤儿
        if pinned:
            self._require_pinned_room(chapter_id, existing_versions)
        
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
        # 只在为真时写这个键：给每一条快照都补一个 "pinned": false 是纯噪声，
        # 也让旧 manifest 无需迁移（读侧一律用 meta.get("pinned")）
        if pinned:
            version_info["pinned"] = True
        # 归属同理：有值才写键。旧 manifest 缺这两个键 = 无归属，
        # 撤回时会把它当"无法归属到任务的历史改动"如实报出来，而不是猜一个轮次
        if session_id:
            version_info["session_id"] = session_id
        if turn_seq is not None:
            version_info["turn_seq"] = turn_seq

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

    def finalize(self, chapter_id: str, content: str, label: str = "") -> Dict:
        """把"此刻这一份正文"钉成定稿。

        Args:
            chapter_id: 规范章节标识
            content: 章节**整份文件**内容（含 H1），由调用方从盘上读
            label: 作者给的标记（"投稿版"）。留空 = 不写，前端按钉住序号显示"定稿 #N"

        Returns:
            {"version": int, "reused": bool, "pinned_count": int}
            reused=True 表示没有新建快照，只是把已有的最新一版钉住了。

        为什么**不走 ChapterStore.save_content**：那条路的 `_backup` 存的是
        "被这次写入覆盖掉的旧文本"，而定稿要保的恰恰是"现在这一份"。走 save_content
        等于把定稿钉在上一稿上 —— 差一版，且看不出来。

        为什么先跟最新一版比：作者刚刚 ⌘S 过、或防抖刚存过版，这一版正文盘上已经有了。
        再存一份一字不差的快照并钉住，会用掉两个名额装同一份正文，还让"定稿 #N"的序号
        凭空跳一号。逐字相同（比整份文件，不比正文哈希 —— 口径与 read_diff 一致）就只钉。

        一个副作用要知道（真数据实测）：新建那一版会照常触发一次淘汰，所以定稿这一下
        可能顺手把**没被钉住的**旧快照归并掉。它保护的是"这一版"，不是"整条历史" ——
        想让哪一版永远留着，就去钉它（版本列表里那一行的钉住钮）。
        """
        clean_label = self._clean_label(label)
        manifest = self._load_manifest(chapter_id)
        versions = manifest.get("versions", [])
        latest = versions[-1] if versions else None

        if latest is not None and self._read_version_file(chapter_id, latest) == content:
            if not latest.get("pinned"):
                self._require_pinned_room(chapter_id, versions)
                latest["pinned"] = True
            if clean_label:
                latest["label"] = clean_label
            self._save_manifest(chapter_id, manifest)
            return {
                "version": latest["version"],
                "reused": True,
                "pinned_count": self._count_pinned(versions),
            }

        meta = self.save_version(chapter_id, content, source="finalized", pinned=True)
        if clean_label:
            self.annotate(chapter_id, meta["version"], label=clean_label)
        return {
            "version": meta["version"],
            "reused": False,
            "pinned_count": self.pinned_count(chapter_id),
        }

    def annotate(
        self,
        chapter_id: str,
        version: int,
        label: Optional[str] = None,
        note: Optional[str] = None,
        pinned: Optional[bool] = None,
    ) -> Optional[Dict]:
        """给某一版写作者给的标记与说明，或者钉住 / 解钉它。

        传 None 表示这个字段不动，传 "" 表示清空（pinned 没有"不动"以外的第三种）。

        为什么要这两个字段：一版只有"时间 + 来源 + 字数"，作者三天后回来看到的是
        二十行"自动保存 14:32 3,102 字"，哪一版是"把人物动机改对了的那版"毫无线索。
        git 用 commit message 解决，这里用 label（"定稿"/"投稿版"，tag 的路子）
        加 note（这一版改了什么）解决。

        为什么 pinned 不复用 label：label 是自由文本，钉住是"这一版不许被淘汰"。
        把定稿做成"label 非空"，等于让保护挂在一个可有可无的字符串上 —— 作者改个名字
        顺手就把保护解除了，而且不会察觉。两者各自独立、各自可空。

        **系统一律不代填**：来源标签已经说明这一版是谁产生的，再让机器编一句"改动说明"
        只会造出一堆像是作者写的假话。所以 save_version 不写这两个键，只有作者能写。

        Returns:
            更新后的版本元数据；版本不存在 → None。

        Raises:
            ValueError: 标记或说明超长 —— 超长的东西在列表里会被截成看不懂的半截，
                        不如当场拒掉。
            PinnedLimitReached: 要把这一版钉住，但本章钉住的版本已达 PINNED_MAX。
                                解钉永远允许，不受这个限制。
        """
        if label is not None:
            label = self._clean_label(label)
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
            target["label"] = label
        if note is not None:
            target["note"] = note.strip()
        if pinned is not None:
            if pinned:
                # 已经钉着的不占新名额（作者可能只是顺手又点了保存标记）；解钉永不限制
                if not target.get("pinned"):
                    self._require_pinned_room(chapter_id, manifest.get("versions", []))
                target["pinned"] = True
            else:
                # 不留 "pinned": false —— 与 save_version 同规矩，读侧一律 .get("pinned")
                target.pop("pinned", None)
        self._save_manifest(chapter_id, manifest)
        return target

    def list_versions(self, chapter_id: str) -> list:
        """列出某章节所有版本元数据
        
        Returns:
            版本列表，按版本号升序排列
        """
        manifest = self._load_manifest(chapter_id)
        return manifest.get("versions", [])

    def chapter_ids_with_history(self) -> list:
        """有版本目录的那些章的 chapter_id（升序）。只数目录，不读任何 manifest。

        给"按任务查改动"这类要遍历历史的读路径用（见 `services/chapter/change_task.py`）：
        一次任务往往只碰十几章，而按章节列表遍历意味着为了找这十几章，
        把整本书每一章的正文都解析一遍标题与字数。真源是"哪些章有过历史"，
        那个答案就写在这些目录名上，不必绕道文件系统之外去猜。
        """
        if not self._versions_dir.is_dir():
            return []
        from app.services.chapter.chapter_identity import parse_id

        return sorted(
            path.name
            for path in self._versions_dir.iterdir()
            if path.is_dir() and parse_id(path.name) is not None
        )
    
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

    def pinned_count(self, chapter_id: str) -> int:
        """这一章钉住（定稿）了多少版 —— 用来显示"定稿 N"和还剩几个名额"""
        return self._count_pinned(self._load_manifest(chapter_id).get("versions", []))
    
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

    def _clean_label(self, label: str) -> str:
        """去空白 + 长度把关（annotate 与 finalize 共用一条规则，别写两遍）"""
        stripped = (label or "").strip()
        if len(stripped) > self.MAX_LABEL_CHARS:
            raise ValueError(
                f"标记最长 {self.MAX_LABEL_CHARS} 个字，当前 {len(stripped)} 个"
            )
        return stripped

    def _count_pinned(self, versions: list) -> int:
        return sum(1 for meta in versions if meta.get("pinned"))

    def _require_pinned_room(self, chapter_id: str, versions: list) -> None:
        """钉新版前查名额。到顶就抛，**不自动解钉任何一个**。

        为什么宁可报错也不"丢最旧那个定稿"：定稿的全部意义是"作者说这一版不许丢"。
        悄悄替他丢一版，他三天后回来找不到，会以为这套东西不可信 —— 而这一次他是对的。
        30 个名额写在这里，是让人看得见边界的。
        """
        used = self._count_pinned(versions)
        if used >= self.PINNED_MAX:
            raise PinnedLimitReached(chapter_id, self.PINNED_MAX)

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

        **钉住的版本（定稿）完全不进这两条曲线**。它们各自有上限（PINNED_MAX），到顶是
        在写入侧拒绝，而不是在这里挤掉谁。

        Args:
            versions: 已按版本号升序的元数据列表（含刚追加的那一版）
            now: 判定"多久以前"的基准时刻。默认当前时间；测试里注入才能造出
                 "上周那版该不该被丢"这种场景，而不必真等一周。
        """
        now = time.time() if now is None else now
        # 先挑掉钉住的：衰减看的是来源与时间，它不知道"作者说过这版不许丢"这件事
        candidates = [m for m in versions if not m.get("pinned")]
        by_tier: Dict[str, list] = {"editor": [], "milestone": []}
        for meta in candidates:  # 升序，所以每档列表的头部就是本档最旧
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
