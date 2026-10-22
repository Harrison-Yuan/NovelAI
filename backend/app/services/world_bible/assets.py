"""世界圣经里「作者资产」的写侧判据 —— 只有一个产地。

要回答的问题非常窄：**AI 即将覆盖一个文件，这个文件是不是作者亲手攒的资产？如果是，
覆盖之前那一份存在哪里？**

为什么这一格必须独立成一个文件，而不是散在三个写盘工具里：

- 判据一共有三处写盘点会用到（`write_file` / `edit_file` / `json_edit`）。各写一遍
  "什么算大纲文件"，迟早有一处认得 `outline.json` 而另一处不认得 —— 那种漏法不会报错，
  只会让"AI 改了大纲却连基线都没留"这件事继续静默。
- 射程只圈这五个模块。`tracking/*.md` 是 agent 自己的账本，`indexes/**` 是派生物
  （两者都不许走这里：前者不是作者资产，后者改了就等于伪造事实源），
  `chapters/*.md` 早有它自己的两道防线（审阅闸门 + 版本快照）。
  **不圈住的东西不要假装在射程内**，所以这里既不写"非章节"这种大类，也不做前缀模糊匹配。

`baseline_before_overwrite` 返回的那份拷贝就是这件事的全部产品：一条可复原的落点坐标。
它不存"这是大纲还是设定"这种分类标签（派生量归统计侧现算，与 `nonchapter/write`
事件同一个立场），也不存 diff（差异是两份快照的派生值，谁要看谁现算）。
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

#: 作者资产的五个模块（文件名去掉 `.json` 就是模块名）。
#: 加一个要同时加 `ASSET_LABELS` 与 `WorldBibleStorage` 的 load/save 一对，缺一不可。
ASSET_MODULES: tuple[str, ...] = (
    "outline",
    "characters",
    "conflicts",
    "foreshadowing",
    "worldbuilding",
)

#: 模块 → 作者看得懂的那个名字。**这是它唯一的产地**：保存冲突那句 409、以后的交付卡、
#: 模型侧的报错，都说这个名字，不许在各自的文件里再拼一遍中文。
#: ⚠️ 它与 `services/analytics/decisions.py::BUCKETS` 不是一回事：那张表是**统计桶**
#: （"人设与设定"把 characters/conflicts/... 并成一桶，为了回答"护栏该圈哪几个目录"），
#: 这张表是**对作者说话的名字**（一模块一名）。两者语义不同，别合并。
ASSET_LABELS: dict[str, str] = {
    "outline": "大纲",
    "characters": "人物",
    "conflicts": "矛盾",
    "foreshadowing": "伏笔",
    "worldbuilding": "设定",
}

#: 基线的两种来源，进文件名当坐标的一部分（"这一版是谁写掉的"）。
ORIGIN_AGENT_WRITE = "agent_write"
ORIGIN_USER_SAVE = "user_save"


def asset_module_for(project_path: Path, resolved: Path) -> Optional[str]:
    """这个路径是不是作者资产？是 → 模块名；不是 → None。

    认的是**作品内那条相对路径的精确落点**（`.novelai/world_bible/<module>.json`），
    不做"包含 outline 字样就算"的模糊匹配：`outline_notes.md`、`refs/outline.json`
    这类同名异物一旦被抓进来，作者就会看见一堆根本没有发生的"改动防线"。
    路径只问不建（`create=False`）—— 一条判据不许顺手建目录，
    那是 `test_project_structure` 钉过的旧病；`.history/` 里的副本也不是资产本体。
    """
    from app.services.summary.storage_config import StorageConfig

    wb_dir = StorageConfig.get_world_bible_dir(project_path, create=False).resolve()
    target = Path(resolved).resolve()
    try:
        relative = target.relative_to(wb_dir)
    except ValueError:
        return None
    if relative.parent != Path(".") or relative.suffix != ".json":
        return None          # 只认这一层里的 JSON，子目录里放什么都不进射程
    module = relative.stem
    return module if module in ASSET_MODULES else None


def baseline_before_overwrite(
    project_path: Path, resolved: Path, origin: str
) -> Optional[str]:
    """覆盖之前给作者资产留一份可复原的基线，返回它的文件名（没有旧版可留 → None）。

    两件事是这条防线的全部意义，谁也不许悄悄降级：

    1. **新建文件返回 None**：没有"改前"可言，硬造一份空基线只会让后来人以为有。
    2. **存不下就抛**：调用方必须中止那次覆盖。一份没有基线的作者资产被 AI 整份盖掉，
       是本仓判据第 1 条（不可逆损失）的形状 —— 宁可这次改动失败、模型收到一句实话，
       也不能"写成功了但历史没了"。章节侧对 `save_version` 持同一个立场，这里不另立规矩。
    """
    from app.services.world_bible.storage import WorldBibleStorage

    module = asset_module_for(project_path, resolved)
    if module is None:
        return None
    return WorldBibleStorage(project_path).baseline_before_overwrite(module, origin=origin)
