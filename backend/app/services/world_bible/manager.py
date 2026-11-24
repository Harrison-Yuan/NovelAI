"""
世界圣经管理器

按项目路径持有世界圣经实例，保证多作品之间数据隔离。
"""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any, Dict, Optional

from app.core.logging_config import get_logger
from .assets import ORIGIN_AGENT_WRITE, ORIGIN_USER_SAVE
from .storage import WorldBibleStorage
from .models import (
    WorldBibleMeta,
    Outline,
    Characters,
    Conflicts,
    ForeshadowingCollection,
    Worldbuilding
)

logger = get_logger(__name__)


class WorldBible:
    """
    世界圣经（一部作品的用户资产）

    每个项目有独立实例，确保数据隔离。六个分区各自懒加载，
    改完哪个就只 save 哪个 —— 整体覆盖是丢数据的经典姿势。

    缓存的规矩只有一条：**内存里那一份必须是盘上内容的投影**。分区每次被读都带上
    盘上的指纹（`storage.fingerprint`），指纹对不上就先重读；保存时再对一次，
    对不上就止步（409）。原因见 `save_module` —— 这条链之前没人守，作者因此丢过整份大纲。

    第二条规矩管这条规矩看不见的那种：读不懂的分区**不带指纹**（见 `_load`），
    而任何一次覆盖之前先问盘（`save_module` 里的 `storage.read_error`）——
    盘上那一份我们读不出来，就不许拿任何东西去换它。

    ## 第三条规矩：一次没落盘的修改，在内存里也不许发生过

    写通路只有一条形状：`getattr(wb, module)` 拿到那份内存 → 改它 → `save_module`。
    而 `save_module` 写的**就是手里这一份**（它没有"新内容"这个参数），所以"改在内存里、
    拦在落盘前"是结构性的：闸门（读不懂 409 / 陈旧副本 409）拦下那次写盘时，改动已经
    发生在缓存里了。后果有两层，第二层才要命：

    · **界面演成一个盘上没有的事实**。`conflicts` 这类 property 只在**指纹变了**时才重读，
      而写盘没成指纹当然没变 ⇒ 它不重读。下一次 GET 就对着盘上活得好好的那一条报
      "已经删掉了"，或者把一条盘上根本没有的矛盾念给作者看。这份假象一路活到重启
      或那文件被别的途径改动。
    · **那颗雷会冒充作者的手**。agent 经 `edit_world_bible` 改一格被 409 拦下（改动留在缓存里）
      → 作者随后在面板改另一格、这次闸门通过 → **整份**写下去，把 AI 那次一起带走，
      归属落成 `user_save` ⇒ 改动卡对作者说"你自己存过一次"。那正是 v1.28 明令禁止的
      "凭空造出来的一次作者动作"。

    所以这里由产地留一份**影子**：`_pristine[module]` 是"我手里这一版依据的那个盘上版本"
    的深拷贝，在 `_load` 交付时登记、在写盘成功后刷新。`save_module` 里**这次提交的全部三步**
    （读不懂闸门 / 陈旧闸门 / 落盘）抛任何异常 ⇒ 把内存退回影子，这次修改就像没发生过一样。
    把闸门也圈进来不是顺手：闸门才是天天走到的那一条（AI 被 409 拦下），只包 `save(...)`
    等于回滚只管"磁盘坏了"那种少见的。

    为什么是产地一处而不是各端点自己 `try/except` 回滚（2026-11-12 我一度这么做过一次，
    在 `conflicts_new.delete_conflict` 里手工记下原样再放回）：
    · `append` / `remove` 还能靠"记下原样"复原，**改字段那一类连原值都没留下来**
      （`update_conflict` 直接 `conflict.name = ...`）—— 回滚对三种形状里的一种根本做不到，
      而"做不到"的端点不会报错，只会安静地留着雷；
    · 30 个调用点各包一层 try，就是 30 份"记得恢复"的纪律。这一族病从来不是某个人写错，
      是**同一条规矩被复制了 30 遍**。判据也认不住：`test_asset_baseline.py` 那条
      "包着 `save_module` 的 try 容器"计数会被这种补丁一路推高，越改越像在加防线。
    """

    def __init__(self, project_path: Path):
        """
        Args:
            project_path: 项目路径（唯一标识）
        """
        self.project_path = Path(project_path) if isinstance(project_path, str) else project_path
        self.storage = WorldBibleStorage(project_path)

        # 数据缓存
        self._meta: Optional[WorldBibleMeta] = None
        self._outline: Optional[Outline] = None
        self._characters: Optional[Characters] = None
        self._conflicts: Optional[Conflicts] = None
        self._foreshadowing: Optional[ForeshadowingCollection] = None
        self._worldbuilding: Optional[Worldbuilding] = None

        #: 分区 → 读进来（或写出去）那一刻盘上的指纹。没有键 = 这个实例没见过那一版。
        self._loaded_from: Dict[str, Optional[tuple]] = {}

        #: 分区 → **手里这一版所依据的那个盘上版本**的深拷贝（类注释里第三条规矩的影子）。
        #: 只在两处变：`_load` 交付时登记、`save_module` 写盘成功后刷新。
        #: 它必须与内存那份**不是同一批对象**，否则一次改动就把依据也弄脏了，恢复无从谈起。
        self._pristine: Dict[str, Any] = {}

        logger.info(f"初始化世界圣经: {project_path}")

    def _disk_changed(self, module: str) -> bool:
        """盘上那一份还是我们手里这一版的来源吗？"""
        return self._loaded_from.get(module) != self.storage.fingerprint(module)

    def _load(self, module: str, loader):
        """懒加载唯一的一次读盘：读进来 + 登记来源（六个 property 共用这一份判据）。

        读不懂 → 记一条 WARNING，交回一份空模型，且**不登记指纹**（`_loaded_from` 里
        没有这个键）。

        ⚠️ 这是**故意的降级**，不是漏网，而它的射程**只到读模型这一侧**：
        2026-11-03 起，作者眼前不再看到这份空模型 —— 大纲的读端点改问
        `services/world_bible/outline_view.py`（读侧投影），盘上有什么就交什么。
        留下的这一支之所以不许跟着删：写侧那道"没读进来就别整份覆盖"的 409 靠的是
        `_loaded_from` 里**没有登记来源**，而它靠的正是这一支（读不懂 ⇒ 不登记）。
        兜住不可逆损失的不是界面，是 `save_module` 里的 `storage.read_error`：它问的是**盘**。
        不登记指纹还有一个好处：下一次读会再试一遍 —— 文件被修好之后界面自己就恢复了，
        不需要重启。

        判据：`tests/test_asset_unreadable.py::test_the_degradation_stops_inside_the_manager`
        （降级要在 manager 里）与
        `tests/test_outline_view.py::test_the_endpoint_stops_serving_the_degraded_empty_model`
        （降级不许漏到作者眼前）—— 两条同时成立才是这一刀的口径，缺一条就回到老病。
        """
        from app.core.exceptions import AuthorAssetUnreadable

        try:
            loaded = loader()
        except AuthorAssetUnreadable as e:
            logger.warning(f"作者资产读不懂，这一侧暂按空处理（写侧另有防线）: {e}")
            self._loaded_from.pop(module, None)
            # 降级那一支**不登记影子**（与不登记指纹同一个理由）：这里交回的空模型不是
            # 任何盘上版本的投影，把它当依据存起来，等于给一次失败的写盘准备了
            # "退回到一份空资产"这条更坏的路。
            self._pristine.pop(module, None)
            return self.storage.empty_partition(module)
        self._loaded_from[module] = self.storage.fingerprint(module)
        self._pristine[module] = copy.deepcopy(loaded)
        return loaded

    # ==================== 懒加载 ====================

    @property
    def meta(self) -> WorldBibleMeta:
        """元数据（懒加载）"""
        if self._meta is None or self._disk_changed("meta"):
            self._meta = self._load("meta", self.storage.load_meta)
        return self._meta

    @property
    def outline(self) -> Outline:
        """大纲（懒加载；盘上被别的途径改过就先重读，见类注释那条缓存规矩）"""
        if self._outline is None or self._disk_changed("outline"):
            self._outline = self._load("outline", self.storage.load_outline)
        return self._outline

    @property
    def characters(self) -> Characters:
        """角色（懒加载）"""
        if self._characters is None or self._disk_changed("characters"):
            self._characters = self._load("characters", self.storage.load_characters)
        return self._characters

    @property
    def conflicts(self) -> Conflicts:
        """矛盾（懒加载）"""
        if self._conflicts is None or self._disk_changed("conflicts"):
            self._conflicts = self._load("conflicts", self.storage.load_conflicts)
        return self._conflicts

    @property
    def foreshadowing(self) -> ForeshadowingCollection:
        """伏笔（懒加载）"""
        if self._foreshadowing is None or self._disk_changed("foreshadowing"):
            self._foreshadowing = self._load(
                "foreshadowing", self.storage.load_foreshadowing
            )
        return self._foreshadowing

    @property
    def worldbuilding(self) -> Worldbuilding:
        """设定（懒加载）"""
        if self._worldbuilding is None or self._disk_changed("worldbuilding"):
            self._worldbuilding = self._load(
                "worldbuilding", self.storage.load_worldbuilding
            )
        return self._worldbuilding

    # ==================== 保存 ====================

    def _rollback(self, module: str) -> None:
        """这次提交没落成 ⇒ 把手里那份退回**它依据的那个盘上版本**。

        影子的不变式是：`_pristine` 里有 `module` 这个键 **⟺** `_loaded_from` 里登记过来源，
        而且影子正是那一版盘上内容的深拷贝。两处登记（`_load`、`save_module` 成功后）
        成对出现，一处退回（`_load` 的降级支）也只 pop 这两个键 —— 破坏这个不变式，
        下面那句"什么都不做"就会变成"该退的没退"。

        没有影子就**什么都不做**，两种情形都会走到这里，两种都轮不到这里说话：
        · 这个实例从没读过该分区（端点整体 PUT 一份新文档那条路）：盘上那一份从没进过内存，
          "退回哪里"无从说起，硬造一份空模型退回去比留着更糟 —— 兜它的是基线那道防线；
        · 最近一次读是读不懂的降级（见 `_load`）：手里那份空模型不是任何盘上版本的投影，
          把它当依据存起来等于给一次失败的写盘准备了"退回到一份空资产"这条更坏的路。
        """
        pristine = self._pristine.get(module)
        if pristine is None:
            return
        setattr(self, f"_{module}", pristine)
        # 影子交还内存之后必须另拷一份留着：否则两者共享同一批对象，下一次改动会连
        # "依据"一起弄脏 —— 这条防线就在此刻静默失效，而且没有任何一条测试会红。
        self._pristine[module] = copy.deepcopy(pristine)
        logger.warning(f"作者资产这次写入没有落盘，内存已退回它所依据的那一版: {module}")

    def save_module(self, module: str, origin: str = ORIGIN_USER_SAVE):
        """保存指定模块（只认已加载的那份，没加载就是没改过，不写盘）。

        ⚠️ `origin` 是**归属**，不是格式：基线文件名里那一段说的就是"这一版是被谁写掉的"。
        五个 `storage.save_*` 硬编码 `ORIGIN_USER_SAVE`（那正是作者点保存那条通路），
        而 agent 的条目入口也走这个方法 —— 不透传的话，AI 改完设定，`.history` 里躺着一条
        `..._user_save.json`，改动卡与统计都会对作者说"你自己存过一次"。**那是凭空造出来的
        一次作者动作**（契约 30 的镜像面：不是冒充默认值，是冒充是人干的事）。
        所以 agent 这一侧：基线由这里按真 origin 落，`storage.save_*` 那份重复动作关掉。

        落盘之前问盘两件事，**顺序有讲究**：

        1. **盘上那一份我们还读得出来吗**（`storage.read_error`）→ 读不懂就止步（409）。
           这一条管的是指纹看不见的那种损失：读不懂时读侧会交回一份空模型
           （`_load` 的故意降级）并且**不登记指纹**，于是"陈旧副本"那条判据根本不会触发 ——
           盘上确实没人动过，是**我们自己没读进来**。作者在这个空态上点一次保存，
           那 17997 字节 / 6 卷就被一个空对象换掉了，而且界面报"保存成功"。
           基线（刀 1）能让这次覆盖可复原，但"可复原"永远不该是一次本来能避免的覆盖的理由。
        2. **盘上那一份还是我们手里这一版的来源吗**（指纹）→ 不是就止步（409）。
           面板拿着改前的大纲点一次保存，Agent 刚重设的那一版就没了，而作者看到的是"保存成功"。

        为什么 1 在前：两条能同时成立的场景是"实例读过一次好的、之后 AI 把文件写坏了"。
        那时 2 会叫作者"刷新后重做"，而刷新拿到的正是那份读不懂的东西（空态），
        重做一次就撞上 1 —— 让作者先绕这一圈不如一次说清楚：**现在别存，先修文件**。

        剩下的盲区：这个实例从没读过该分区（`_loaded_from` 里没有键）**而盘上那一份读得出来** ——
        就没有"我们依据的是哪一版"可比。端点整体 PUT 一份新文档正是这种情形，那份内容不是
        缓存的投影，所以放行（写完之后指纹登记上，下一次起就受保护了）。
        曾经的后端重启会让面板手里那份失去来源记录，这种覆盖只能靠基线兜住。
        """
        savers = {
            "meta": (self._meta, self.storage.save_meta),
            "outline": (self._outline, self.storage.save_outline),
            "characters": (self._characters, self.storage.save_characters),
            "conflicts": (self._conflicts, self.storage.save_conflicts),
            "foreshadowing": (self._foreshadowing, self.storage.save_foreshadowing),
            "worldbuilding": (self._worldbuilding, self.storage.save_worldbuilding),
        }
        if module not in savers:
            logger.warning(f"未知模块: {module}")
            return
        data, save = savers[module]
        if data is None:
            logger.warning(f"模块未加载，跳过保存: {module}")
            return
        baseline: Optional[str] = None
        # 这道 try 罩住的是**这次提交的全部三步**（两道闸门 + 落盘），不只是落盘那一步。
        # 理由在类注释第三条规矩的第二层：闸门拦下的那次写盘，改动**已经**发生在缓存里了 ——
        # 而闸门恰恰是最常走到的那一条（agent 被 409 拦下、作者随后点保存）。只把 try 包在
        # `save(...)` 外面等于回滚只管"磁盘坏了"这种少见的，把常见的那种留在缓存里当雷。
        # 判据：`tests/test_asset_baseline.py::test_the_rollback_covers_every_refusal_in_the_commit`
        try:
            unreadable = self.storage.read_error(module)
            if unreadable is not None:
                from app.core.exceptions import unreadable_refusal
                from .assets import ASSET_LABELS

                raise unreadable_refusal(ASSET_LABELS.get(module, module), unreadable)
            if module in self._loaded_from and self._disk_changed(module):
                from app.core.exceptions import AuthorAssetOutOfDate
                from .assets import ASSET_LABELS

                raise AuthorAssetOutOfDate(ASSET_LABELS.get(module, module))
            if origin == ORIGIN_AGENT_WRITE:
                if module == "meta":
                    raise ValueError("meta 不是作者素材，也没有 agent 写它这条路")
                # 基线由这里按**真 origin** 落，storage 那一侧的重复动作关掉。
                baseline = self.storage.baseline_before_overwrite(module, origin=origin)
                save(data, create_version=False)
            else:
                save(data)
        except Exception:
            # 这次覆盖没换成，手里那份却不该留着改过的样子 —— 类注释里第三条规矩的落点，
            # 也是"30 个调用点不需要各自记得回滚"那句话兑现的地方。
            self._rollback(module)
            raise
        self._loaded_from[module] = self.storage.fingerprint(module)
        # 盘与内存此刻是同一版 ⇒ 影子跟着走。这里必须再拷一份：把 `data` 本身存进
        # `_pristine` 等于影子与内存共享对象，下一次改动会连依据一起弄脏。
        self._pristine[module] = copy.deepcopy(data)
        # 把基线名交给调用方：埋点里那个 `baseline` 就是改动卡的"改前那一版"坐标。
        # 不返回它，工具只能传空串，而空串在 `changes.py::_coordinate_of` 那一档说的是
        # **"没有改前可看"** —— 于是卡会在一份早就存在、刚刚被改过的资产上写一句
        # 「本轮新建」。那是凭空造出来的第二次假话（第一次是 origin 冒充作者）。
        return baseline


# ==================== 全局管理器 ====================

class WorldBibleManager:
    """
    按项目路径持有世界圣经实例。

    以前这里还有一整套"项目切换 + mtime 变更检测"的机制
    （switch_project / get_current / list_projects / save_all /
    is_any_module_stale_since / get_latest_module_mtime），
    加上把整部圣经渲染成 prompt 片段的 to_context()——全部零调用方：
    Agent 的上下文里至今只从 outline.json 取过 L0 大纲。
    删掉是为了不再有人以为"圣经已经进上下文了"；重新接的时候连测试一起接。
    """

    _instances: Dict[str, WorldBible] = {}

    @classmethod
    def get_instance(cls, project_path: Path) -> WorldBible:
        """
        获取世界圣经实例（按项目路径缓存）

        Args:
            project_path: 项目路径

        Returns:
            世界圣经实例
        """
        project_key = str(project_path)

        if project_key not in cls._instances:
            cls._instances[project_key] = WorldBible(project_path)
            logger.info(f"创建新的世界圣经实例: {project_key}")

        return cls._instances[project_key]

    @classmethod
    def clear_cache(cls, project_path: Optional[Path] = None):
        """
        清除缓存（项目目录被整体替换、或测试隔离时用）

        Args:
            project_path: 指定项目路径，None 则清除所有
        """
        if project_path:
            project_key = str(project_path)
            if project_key in cls._instances:
                del cls._instances[project_key]
                logger.info(f"清除缓存: {project_key}")
        else:
            cls._instances.clear()
            logger.info("清除所有缓存")
