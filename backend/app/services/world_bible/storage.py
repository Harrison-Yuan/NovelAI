"""
世界圣经存储服务

JSON 文件的读写，外加每次覆盖写之前的一份 .history 基线（防线，见下面"版本控制"那一节）。
"""

from pathlib import Path
import json
import shutil
from datetime import datetime
from typing import Any, Dict, Optional

from app.core.clock import unique_stamp
from app.core.exceptions import AuthorAssetUnreadable
from app.core.logging_config import get_logger
from app.services.summary.storage_config import StorageConfig
from .assets import ORIGIN_AGENT_WRITE, ORIGIN_USER_SAVE
from .models import (
    WorldBibleMeta,
    Outline,
    Characters,
    Conflicts,
    ForeshadowingCollection,
    Worldbuilding
)

logger = get_logger(__name__)


class WorldBibleStorage:
    """世界圣经存储服务

    ⚠️ **构造它不等于建目录**。这里曾无条件 `mkdir(wb_dir)` 与 `mkdir(history_dir)`，
    于是每一次"只读"都会改变作品的形状：作者点开改动卡那一格、模型被问"你改了什么"
    而走 `baseline_diff`，都在一部从没被整份盖写过设定的书里凭空建出 `.history/`。
    v5.4 的只读终验抓到的正是这个（`.history` 已存在的那两部真作品让它隐形，
    封条的 fixture 也恰好先写过一次基线 —— 一条没人走的路等于没有那条路）。
    目录改由六个 `save_*` 与 `baseline_before_overwrite` 各自确保：谁落盘谁建，
    与 `get_project_config_path(create=False)` 那条老判据同一条立场。
    """

    def __init__(self, project_path: Path):
        self.project_path = Path(project_path) if isinstance(project_path, str) else project_path
        self.wb_dir = self._get_wb_dir()
        self.history_dir = self.wb_dir / ".history"

    def _ensure_wb_dir(self) -> None:
        """只有真的要往这一层落盘的人才调它。"""
        self.wb_dir.mkdir(parents=True, exist_ok=True)
    
    def _get_wb_dir(self) -> Path:
        """世界圣经目录。

        路径的权威定义只有一处（`StorageConfig.get_world_bible_dir`）；这里曾自己拼
        `storage_dir / "world_bible"`，与 `builtin.py`、`tracking_state.py`、
        `watch_service.py` 各拼各的（`data-sources.md` 早把这一族登记成"早晚会有一处写错"）。
        新增的判据方（`world_bible/assets.py`）也走同一个 getter —— 两边认的路径必须同源，
        否则"AI 改了大纲却没留基线"会以一种谁也看不见的方式发生：判据看着 A 目录，
        写盘写的是 B 目录。
        """
        return StorageConfig.get_world_bible_dir(self.project_path, create=False)
    
    # ==================== 读盘（一份判据，六个分区共用） ====================

    #: 分区 → 模型。**这张表是"哪个文件按哪个模型读"的唯一答案**：
    #: `_read_partition`（真读）与 `read_error`（覆盖前问一句"这份读得出来吗"）共用它。
    #: 两处各写一遍，迟早有一处认得 `outline.json` 而另一处不认得 —— 与
    #: `assets.py::_RELATIVE_WB` 那条老病同族（判据看着 A、写盘写的是 B）。
    _PARTITION_MODELS: Dict[str, type] = {
        "meta": WorldBibleMeta,
        "outline": Outline,
        "characters": Characters,
        "conflicts": Conflicts,
        "foreshadowing": ForeshadowingCollection,
        "worldbuilding": Worldbuilding,
    }

    def _read_partition(self, module: str):
        """盘上那一份 → 模型。**"读不懂"与"没有"是两件事，不许并成一格**。

        三条下落：
        · 文件不存在 → 返回空模型（真的没有，这是合法状态）；
        · 文件在，但读不出来 / 不是合法 JSON / 顶层不是对象 / 必填字段对不上 →
          抛 `AuthorAssetUnreadable`，**不再** `except Exception: return cls()`。
          旧写法把一次解析失败演成一次"这份资产是空的"：实测真实作品里 6 卷大纲
          被读成空对象，面板显示「点新建开始规划」，作者在这个空态上点一次保存就把
          那 6 卷整份覆盖掉（陈旧副本那道 409 拦不住 —— 盘上没人动过，是我们没读进来）。
        · 读成功了也不等于无损：模型里没有的键会被 pydantic 静默丢掉，那是另一条判据
          （见 launch-checklist v5.7 的"无损投影"那一格）。这里不掩盖它。

        `except Exception` 一律不接：未知的错就该冒出去，它不是"这一份读不懂"，
        而是"我们还没见过这种错"—— 后者要比前者更显眼。
        """
        from pydantic import ValidationError

        cls = self._PARTITION_MODELS[module]
        path = self.wb_dir / f"{module}.json"
        if not path.exists():
            return cls()

        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except OSError as e:
            raise AuthorAssetUnreadable(
                module, f"读不出来（{e.strerror or e.__class__.__name__}）", str(path)
            ) from e
        except json.JSONDecodeError as e:
            raise AuthorAssetUnreadable(
                module, f"不是合法的 JSON（第 {e.lineno} 行：{e.msg}）", str(path)
            ) from e

        if not isinstance(raw, dict):
            raise AuthorAssetUnreadable(
                module, f"顶层应该是一个对象，实际是 {type(raw).__name__}", str(path)
            )

        try:
            return cls(**raw)
        except ValidationError as e:
            n = len(e.errors())
            raise AuthorAssetUnreadable(
                module, f"结构对不上（{n} 处必填字段缺失或类型不符）", str(path)
            ) from e

    def read_error(self, module: str) -> Optional[AuthorAssetUnreadable]:
        """覆盖之前问一句：盘上这一份我们读得出来吗？读得出来（含"根本没有"）→ None。

        这一格存在的原因是 `save_module` 的指纹防线有个它自己在 docstring 里承认的盲区：
        **这个实例从没读过该分区，就没有"我们依据的是哪一版"可比** —— 于是放行。
        读不懂的那一份恰好走这条：懒加载交回一个空模型（见 `manager._load`），
        作者在这个空态上点保存，指纹对得上，盘上那 17997 字节就被空对象换掉了。

        所以这里问的是**盘**，不是"这个实例记不记得读过"：后端重启、面板换了实例、
        实例从没碰过这个分区，都照样拦得住。至于拦不拦由调用方决定 —— 存储层只报事实。
        """
        try:
            self._read_partition(module)
        except AuthorAssetUnreadable as e:
            return e
        return None

    def empty_partition(self, module: str):
        """这一份的"空"长什么样（读侧降级时交回的那一份）。

        模型表在存储层，所以"造一份空的"也只有这里能答 —— 缓存层自己再抄一张
        模块 → 模型的表，就是 `assets.py::_RELATIVE_WB` 那条老病（两处表迟早认两个地方）。
        """
        return self._PARTITION_MODELS[module]()

    # ==================== 元数据 ====================

    def load_meta(self) -> WorldBibleMeta:
        """加载元数据（读不懂时抛，不冒充一份空的 —— 见 `_read_partition`）"""
        meta_file = self.wb_dir / "meta.json"

        if not meta_file.exists():
            # 创建默认元数据
            meta = WorldBibleMeta()
            self.save_meta(meta)
            return meta

        return self._read_partition("meta")
    
    def save_meta(self, meta: WorldBibleMeta):
        """保存元数据"""
        meta_file = self.wb_dir / "meta.json"
        self._ensure_wb_dir()
        
        try:
            meta.updated_at = datetime.now()
            
            with open(meta_file, "w", encoding="utf-8") as f:
                json.dump(meta.dict(), f, ensure_ascii=False, indent=2, default=str)
            
            logger.info(f"保存元数据成功: {meta_file}")
        except Exception as e:
            logger.error(f"保存元数据失败: {e}")
            raise
    
    # ==================== 大纲 ====================
    
    def load_outline(self) -> Outline:
        """加载大纲（读不懂时抛，不冒充一份空的 —— 见 `_read_partition`）"""
        return self._read_partition("outline")
    
    def save_outline(self, outline: Outline, create_version: bool = True):
        """保存大纲"""
        outline_file = self.wb_dir / "outline.json"
        self._ensure_wb_dir()
        
        try:
            # 覆盖之前先落基线（存不下就中止这次保存，见下面"版本控制"那一节）
            if create_version:
                self.baseline_before_overwrite("outline", origin=ORIGIN_USER_SAVE)
            
            outline.updated_at = datetime.now()
            
            with open(outline_file, "w", encoding="utf-8") as f:
                json.dump(outline.dict(), f, ensure_ascii=False, indent=2, default=str)
            
            logger.info(f"保存大纲成功: {outline_file}")
        except Exception as e:
            logger.error(f"保存大纲失败: {e}")
            raise
    
    # ==================== 角色 ====================
    
    def load_characters(self) -> Characters:
        """加载角色（读不懂时抛，不冒充一份空的 —— 见 `_read_partition`）"""
        return self._read_partition("characters")
    
    def save_characters(self, characters: Characters, create_version: bool = True):
        """保存角色
        """
        characters_file = self.wb_dir / "characters.json"
        self._ensure_wb_dir()
        
        try:
            # 覆盖之前先落基线（存不下就中止这次保存，见下面"版本控制"那一节）
            if create_version:
                self.baseline_before_overwrite("characters", origin=ORIGIN_USER_SAVE)
            
            characters.updated_at = datetime.now()
            
            with open(characters_file, "w", encoding="utf-8") as f:
                json.dump(characters.dict(), f, ensure_ascii=False, indent=2, default=str)

            logger.info(f"保存角色成功: {characters_file}")
        except Exception as e:
            logger.error(f"保存角色失败: {e}")
            raise
    
    # ==================== 矛盾 ====================
    
    def load_conflicts(self) -> Conflicts:
        """加载矛盾（读不懂时抛，不冒充一份空的 —— 见 `_read_partition`）"""
        return self._read_partition("conflicts")
    
    def save_conflicts(self, conflicts: Conflicts, create_version: bool = True):
        """保存矛盾
        """
        conflicts_file = self.wb_dir / "conflicts.json"
        self._ensure_wb_dir()
        
        try:
            # 覆盖之前先落基线（存不下就中止这次保存，见下面"版本控制"那一节）
            if create_version:
                self.baseline_before_overwrite("conflicts", origin=ORIGIN_USER_SAVE)
            
            conflicts.updated_at = datetime.now()
            
            with open(conflicts_file, "w", encoding="utf-8") as f:
                json.dump(conflicts.dict(), f, ensure_ascii=False, indent=2, default=str)

            logger.info(f"保存矛盾成功: {conflicts_file}")
        except Exception as e:
            logger.error(f"保存矛盾失败: {e}")
            raise
    
    # ==================== 伏笔 ====================
    
    def load_foreshadowing(self) -> ForeshadowingCollection:
        """加载伏笔（读不懂时抛，不冒充一份空的 —— 见 `_read_partition`）"""
        return self._read_partition("foreshadowing")
    
    def save_foreshadowing(self, foreshadowing: ForeshadowingCollection, create_version: bool = True):
        """保存伏笔
        """
        foreshadowing_file = self.wb_dir / "foreshadowing.json"
        self._ensure_wb_dir()
        
        try:
            # 覆盖之前先落基线（存不下就中止这次保存，见下面"版本控制"那一节）
            if create_version:
                self.baseline_before_overwrite("foreshadowing", origin=ORIGIN_USER_SAVE)
            
            foreshadowing.updated_at = datetime.now()
            
            with open(foreshadowing_file, "w", encoding="utf-8") as f:
                json.dump(foreshadowing.dict(), f, ensure_ascii=False, indent=2, default=str)

            logger.info(f"保存伏笔成功: {foreshadowing_file}")
        except Exception as e:
            logger.error(f"保存伏笔失败: {e}")
            raise
    
    # ==================== 设定 ====================
    
    def load_worldbuilding(self) -> Worldbuilding:
        """加载设定（读不懂时抛，不冒充一份空的 —— 见 `_read_partition`）"""
        return self._read_partition("worldbuilding")
    
    def save_worldbuilding(self, worldbuilding: Worldbuilding, create_version: bool = True):
        """保存设定
        """
        worldbuilding_file = self.wb_dir / "worldbuilding.json"
        self._ensure_wb_dir()
        
        try:
            # 覆盖之前先落基线（存不下就中止这次保存，见下面"版本控制"那一节）
            if create_version:
                self.baseline_before_overwrite("worldbuilding", origin=ORIGIN_USER_SAVE)
            
            worldbuilding.updated_at = datetime.now()
            
            with open(worldbuilding_file, "w", encoding="utf-8") as f:
                json.dump(worldbuilding.dict(), f, ensure_ascii=False, indent=2, default=str)

            logger.info(f"保存设定成功: {worldbuilding_file}")
        except Exception as e:
            logger.error(f"保存设定失败: {e}")
            raise
    
    # ==================== 版本控制 ====================
    #
    # 每一次覆盖写之前，盘上那一份先变成一个**有坐标的基线**。
    #
    # 这一节以前叫"只写不读的手工救命稻草"（`list_versions/rollback/backup/restore`
    # 四个方法因零调用方被删）。它升格成防线的原因在 launch-checklist 的 L0-8：
    # AI 用 `write_file` 整份盖掉 `outline.json` 时，改前那份**从来没有被存过**，
    # 于是"作者不知道新的大纲是什么、也退不回去"是全链路无解的——不是 UI 少一个按钮。
    #
    # 这里只提供**一条**读回入口：`baseline_diff`。它的读者是作者资产改动卡（界面）与
    # 模型侧的 `read_asset_version_diff`（同一份判据、同一个取数口）。
    # "列版本 / 读某一版的原文"仍不提供：那要等它们的读者（历史面板）一起进来
    # （本仓的老账：`conversation_history` 那四个视图就是"读者只有自己的测试"而被撤的）。

    def fingerprint(self, module: str) -> Optional[tuple]:
        """盘上这一版的身高体重（size, mtime_ns）。文件不存在 → None。

        它是"内存里那份是从哪一版盘上内容读来的"的唯一证据（`manager.py` 拿它做
        陈旧判定），所以**不许**在这上面加缓存：一次调用一次 `stat`，
        2000 章的书在这里也只是几次 stat（与 `l1_coverage` 同一把尺子）。
        """
        target = self.wb_dir / f"{module}.json"
        try:
            stat = target.stat()
        except OSError:
            return None
        return (stat.st_size, stat.st_mtime_ns)

    def baseline_before_overwrite(self, target: str, origin: str) -> Optional[str]:
        """把盘上那一份存成基线，返回它的文件名；文件不存在（新建）返回 None。

        `target` 可以是模块名（五个 `save_*` 传的 `outline`）或文件名
        （三个写盘点传的 `story_outline.md`）—— 归一只在 `assets.target_from_name` 做，
        这里不自己拼 `f"{name}.json"`。

        存不下就抛 —— 让调用方中止这次覆盖。"写成功但历史没了"正是这条防线要防的事，
        所以它不许降级成 warning（`_create_version` 当年就是吞在 except 里，
        于是"有备份"这件事在失败的时候与成功的时候长得一模一样）。
        """
        from .assets import target_from_name

        resolved_target = target_from_name(target)
        if resolved_target is None:
            # 不在射程里的名字**不静默返回 None**：那会让"这个文件被覆盖了但没留底"
            # 与"这是份新文件，本来没有改前可比"长得一模一样（上面那段讲的就是这个坑）。
            raise ValueError(f"不是受保护的作者资产落点，不该走这条防线: {target!r}")
        source_file = self.wb_dir / resolved_target
        if not source_file.exists():
            return None

        stem, suffix = Path(resolved_target).stem, Path(resolved_target).suffix
        self.history_dir.mkdir(parents=True, exist_ok=True)
        stamp = unique_stamp("%Y%m%d_%H%M%S_%f")
        version_file = self.history_dir / f"{stem}_{stamp}_{origin}{suffix}"
        # 同微秒再撞名就加序号：基线被同名覆盖 = 这一份历史静默消失，
        # 而这次覆盖照样成功 —— 那正是我们要杜绝的形状。
        # ⚠️ 序号补零到三位：下游（`_cleanup_old_versions`、`baseline_diff`）排的是**文件名的
        # 字典序**，不补零时 `_10 < _9`，同一 tick 内的第 10 份会排到第 9 份前面 ⇒
        # "读最近那一版的 diff" 与"保留最近 10 份"都会取错。
        # `unique_stamp` 之后这条在本进程内已经打不到（第七次真跑：Windows 上撞名长出
        # `_1` 后缀，`test_pruning_never_touches_a_backup…` 数出 1 份而不是 10 份），
        # 留着它是因为**跨进程**仍然可能同微秒（桌面端多窗口各发各的号）。
        serial = 1
        while version_file.exists():
            version_file = self.history_dir / f"{stem}_{stamp}_{origin}_{serial:03d}{suffix}"
            serial += 1

        shutil.copy2(source_file, version_file)      # 连原始 mtime 一起留下（那一版是什么时候写的）
        self._cleanup_old_versions(resolved_target, keep=10)
        logger.debug(f"作者资产基线: {version_file.name}")
        return version_file.name

    def baseline_diff(self, target: str, name: Optional[str] = None) -> Dict[str, Any]:
        """某一版基线与盘上当前那一份，**现算** unified diff。差异从不落盘。

        `target` 收模块名也收文件名（`outline` / `story_outline.md`），归一在
        `assets.target_from_name` 一处做。**读侧必须与写侧认同一个落点** ——
        写侧给手稿留了底而这里不认，就成了"有备份，但那份备份没人能读回来"，
        比没留更难查（至少没留的时候没人以为它有）。

        `name=None` 取**最近落下的那一份**（按文件名 = 按落下的先后）——模型侧被作者问
        "你改了什么"时手上通常只有那个文件，没有坐标，这一档让它免猜就能答。

        `reason` 各族说的是**不同的事实**，混成一格就是骗（章侧 `read_diff` 同一条纪律）：
        · `unknown_module`  —— 这个名字不在作者资产的射程里（判据产地：`assets.py`）；
        · `no_baselines`    —— 这套机制没给这个模块落过任何基线。**只说机制之内的事**：
          基线是刀 1 才开始落的，作者书里更早的改动本来就没有档，所以这句不等于"它从没被改过"
          （v5.4 只读终验：真实作品 8/8 条资产写入都早于这套机制）。
        · `baseline_missing`—— 指名那一份读不回来：被 10 个名额淘汰了，或名字不成形；
        · `current_missing` —— 资产本体不在盘上了（外部删的；今天没有删资产的工具）。
        两份一字不差时 `reason=unchanged`，与"没有可比的那一版"绝不共用一句话。
        """
        from .assets import asset_label, target_from_name

        resolved_target = target_from_name(target)
        if resolved_target is None:
            return {"reason": "unknown_module", "module": target}
        label = asset_label(resolved_target)
        stem, suffix = Path(resolved_target).stem, Path(resolved_target).suffix

        candidates = sorted(
            (f for f in self.history_dir.glob(f"{stem}_*{suffix}")
             if self._ours(f.name, resolved_target)),
            key=lambda f: f.name,
            reverse=True,
        )
        if name is None:
            if not candidates:
                return {"reason": "no_baselines", "module": resolved_target}
            baseline_file = candidates[0]
        else:
            # 名字必须是这套机制自己落的形状，且在 `.history` 这一层里：
            # 事件流是盘上数据，一条被改坏/伪造的 `baseline` 不该让这个读口走到别处去。
            if Path(name).name != name or not self._ours(name, resolved_target):
                return {"reason": "baseline_missing", "module": resolved_target,
                        "baseline": name}
            baseline_file = self.history_dir / name
            if not baseline_file.is_file():
                return {"reason": "baseline_missing", "module": resolved_target,
                        "baseline": name}

        current_file = self.wb_dir / resolved_target
        if not current_file.is_file():
            return {"reason": "current_missing", "module": resolved_target,
                    "baseline": baseline_file.name}

        old_text = baseline_file.read_text(encoding="utf-8", errors="replace")
        new_text = current_file.read_text(encoding="utf-8", errors="replace")
        if old_text == new_text:
            return {"reason": "unchanged", "module": resolved_target,
                    "baseline": baseline_file.name}

        from app.tools.diff import compute_unified_diff, diff_stats

        diff = compute_unified_diff(old_text, new_text, label=f"{label}")
        return {
            "module": resolved_target,
            "baseline": baseline_file.name,
            "diff": diff,
            "stats": diff_stats(diff),
        }

    def _cleanup_old_versions(self, target: str, keep: int = 10):
        """清理旧基线：**只清这套机制自己落下的那些**，按文件名排。

        `target` 是落点**文件名**，所以 glob 带真后缀 —— `.json` 与 `.md` 各自一座名额。
        这条不是洁癖：同 stem 的两份（假想的 `outline.json` 与 `outline.md`）若共用一个
        glob，删手稿的旧版就会去数大纲的基线名额，反过来也一样，两边都会莫名其妙少几版。

        两个方向各有一条实测理由：
        · **按 `st_mtime` 排是错的** —— `copy2` 会把来源文件的 mtime 一起带过来，于是排的是
          "那一版内容是什么时候被编辑的"，不是"基线是什么时候落的"。作者从外部恢复一份旧版
          那一次，刚落的基线排在最旧、被删掉，而覆盖照样成功。
        · **把旧格式的备份算进射程同样是错的** —— 真实作品的 `.history` 里躺着
          `characters_20260907_103226.json` 这种没有 origin 的旧文件（2026-10-22 只读终验：
          一部作品 8 个 characters + 2 个 foreshadowing，另一部 6 个 characters）。
          这道防线从今天起每次 AI 覆盖都会落一份，名额很快就会轮到它们 ⇒
          **这条防线不许成为"删掉作者既有历史"的起因**（它防的正是不可逆损失）。
          旧格式不再有新的产地，留在盘上就是一份有限的存量，不占这个名额。
        """
        stem, suffix = Path(target).stem, Path(target).suffix
        try:
            version_files = sorted(
                (f for f in self.history_dir.glob(f"{stem}_*{suffix}")
                 if self._ours(f.name, target)),
                key=lambda f: f.name,
                reverse=True,
            )
            for old_file in version_files[keep:]:
                old_file.unlink()
                logger.debug(f"删除旧版本: {old_file}")
        except Exception as e:
            logger.warning(f"清理旧版本失败: {e}")

    @staticmethod
    def _ours(name: str, target: str) -> bool:
        """这份基线是 `baseline_before_overwrite` 落的吗？（认 stem + 真后缀 + 名字里的 origin，不做模糊匹配）

        后缀必须一起认：只认 `startswith(stem_)` 的话，`outline.md` 那一份会被
        `outline.json` 的清理误认领，两个落点就共用了一份不该共用的名额
        （实测见 `test_pruning_a_json_never_eats_the_manuscript_with_the_same_stem`）。
        """
        stem, suffix = Path(target).stem, Path(target).suffix
        if not name.startswith(f"{stem}_") or not name.endswith(suffix):
            return False
        middle = name[len(stem) + 1: -len(suffix)]
        return any(f"_{origin}" in middle
                   for origin in (ORIGIN_AGENT_WRITE, ORIGIN_USER_SAVE))

