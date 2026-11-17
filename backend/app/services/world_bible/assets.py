"""世界圣经里「作者资产」的写侧判据 —— 只有一个产地。

要回答的问题只有两个，而且都很窄：
**AI 即将覆盖一个文件，这个文件是不是作者亲手攒的资产？如果是，覆盖之前那一份存在哪里？**
**这次写入有没有把"作者还没打标的条目"写成 agent 自己读得到的？**（`adoption_flip_reason`）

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

import json
from pathlib import Path, PurePosixPath
from typing import Optional

from pydantic import BaseModel

from app.services.summary.storage_config import StorageConfig
from app.services.world_bible.models import (
    ADOPTION_FIELD,
    AdoptionState,
    iter_adoption_entries,
)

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
#:
#: ⚠️ 2026-10-30 作者定名：「**前端角色和后端角色应该统一，不要有歧义**」⇒ `characters` 这一格
#: 从此叫**「角色」**，不再叫「人物」。统一之前仓里是这么散的：后端这一处说"人物"，
#: 前端面板/候选区说"角色"，而 `schemas/work.py` 的 `StepCharacterConfig` **文档串写「人物塑造配置」、
#: 它自己的字段说明写「角色列表」** —— 同一个类里两个词，就是这次统一要的凭据。
#:
#: **两处刻意不动**（统一的是**格名**，不是把全仓"人物"字样扫一遍）：
#: · `core/entitlements.py::FEATURE_PLAN` 里那条「人物关系图谱」是**权益功能名**，指的是 graph 那件事，
#:   不是这一格 —— 顺手改掉等于借统一做一次无关的权益表重构（判据 `test_the_quoted_author_words_stay_verbatim`
#:   与 `test_the_entitlement_feature_name_is_not_swept_in` 各钉一边）。
#: · `readiness.py:36` 那句「设定，人物，矛盾，三者是相互依赖并行设计」是**作者的原话引语**，
#:   一个字不改 —— 改引语等于伪造证据。
#: ⚠️ `services/analytics/decisions.py::BUCKETS` 是它的**下游**：那张统计桶表里
#: 五份资产**各自一格**、名字逐格取自本表（2026-10-30 作者定形：「人设与设定是两个概念……
#: 矛盾和伏笔各自维护」，此前它们并成一桶叫「人设与设定」）⇒ 想改作者看到的格名，
#: 改这里一处；在统计那边再抄一份中文，封条会红。
ASSET_LABELS: dict[str, str] = {
    "outline": "大纲",
    "characters": "角色",
    "conflicts": "矛盾",
    "foreshadowing": "伏笔",
    "worldbuilding": "设定",
}

#: 基线的两种来源，进文件名当坐标的一部分（"这一版是谁写掉的"）。
ORIGIN_AGENT_WRITE = "agent_write"
ORIGIN_USER_SAVE = "user_save"

#: 作者资产在**作品内**的相对落点前缀。这个形状从权威产地推导，不在这里手写
#: `.novelai/world_bible`：喂 `Path(".")` 给 getter 要的是它的路径结构而不是某个具体
#: 项目的位置（`Path(".").parts` 为空，所以 `.relative_to(Path("."))` 得回纯相对形状）。
#: 这条推导由 `test_the_relative_prefix_is_the_real_getters_shape` 钉着 ——
#: StorageConfig 哪天改了锚法，这里当场红，而不是让写侧与投影两侧安静地认成两个地方。
_RELATIVE_WB = StorageConfig.get_world_bible_dir(Path("."), create=False).relative_to(
    Path(".")
)


#: 作者资产的**受保护落点**：圣经目录那一层里，`.json` 只认 `ASSET_MODULES` 那五个，`.md` 全认。
#:
#: 为什么要多这一层而不是往 `ASSET_MODULES` 里塞 md：那个元组同时承担了三件事
#: （有 `load_/save_` 一对、有对作者的中文名 `ASSET_LABELS`、是"覆盖前该留底"的落点），
#: 而 md 只需要第三件。塞进去会连带要求给每份手稿编一个中文名 —— 那是**归属判断**
#: （"这份算不算一份设定"），不是我想替作者定的。拆成两层之后：
#: `ASSET_MODULES` 的语义一个字不动，"留底"这条射程单独走。
#: ⚠️ 这里不再给 `ASSET_MODULES` 起别名（`PROTECTED_JSON_MODULES` 那种）——
#: 一个东西两个名字，就是"一句话几个家"的又一个入口。
PROTECTED_MD_SUFFIX = ".md"
PROTECTED_ASSET_SUFFIXES: tuple[str, ...] = (".json", PROTECTED_MD_SUFFIX)


def _relative_parts(value: object) -> tuple[str, ...]:
    """把"这台机器写出来的相对路径"折成**与机器无关**的那几段。

    ⚠️ 为什么不能直接 `PurePosixPath(str(value))`（这就是它存在的全部理由，
    产地：第六次真跑，Windows runner，后端测试套件 156 failed / 20 errors）：
    Windows 上 `str(Path)` 出来的是 `.novelai\\world_bible\\conflicts.json`，
    而 `PurePosixPath` **不认反斜杠是分隔符** ⇒ 整串变成**一段**，
    于是 `parts[:len(prefix)] != prefix` 恒真 ⇒ 这条防线在这台机器上**每一次都认不出落点**。
    念出来的不是"路径不对"，是一句 `ValueError: 不是受保护的作者资产落点，不该走这条防线: 'conflicts'`
    ——`baseline_before_overwrite` 那条"覆盖前必须留底"的防线在 Windows 上要么炸要么静默，
    而 mac 上跑一万次都是绿的。
    ⇒ 两种分隔符在这里**都当分隔符**。代价说清楚：mac 上一个文件名里真的写了反斜杠
    （`a\\b.json` 这种）会被折成两段而认不出——那是一个不存在的形状（我们从不生产它），
    换掉的是"整个 Windows 用户的作者资产没有基线"。
    生产端也一起改成 `as_posix()`（见下面两处）：这里宽容是**边界**，不是第二套真相。
    """
    return PurePosixPath(str(value).replace("\\", "/")).parts


def target_from_relative_path(relative: str) -> Optional[str]:
    """作品内那条相对路径是不是**受保护的作者资产落点**？是 → **文件名本体**。

    这一条是新的判据本体（上面那段解释了为什么不能复用 `module_from_relative_path`）。
    返回文件名而不是模块名，是因为 `.history` 里的基线必须能区分开
    `outline.json` 与假想的 `outline.md` —— 它们同 stem 不同后缀，
    只认 stem 就会互相冒领，那份"改前的一版"就不可信了。

    认的仍是**精确落点**（这一层、这个后缀集合、名字在这五个里），不做模糊匹配：
    理由与 `module_from_relative_path` 原来那段一样 —— 误报的代价与漏报不同样，
    但同样会让下一次真警报没人信。
    """
    parts = _relative_parts(relative)
    prefix = _RELATIVE_WB.parts
    if parts[: len(prefix)] != prefix:
        return None
    rest = parts[len(prefix):]
    if len(rest) != 1:                    # 只认这一层里的文件，子目录放什么都不进射程
        return None
    name = rest[0]
    suffix = Path(name).suffix
    if suffix not in PROTECTED_ASSET_SUFFIXES:
        return None
    if suffix == PROTECTED_MD_SUFFIX:
        return name                        # 手稿：没有模块名，也没有中文名，落点本身就是身份
    stem = name[: -len(".json")]
    return name if stem in ASSET_MODULES else None


def module_from_relative_path(relative: str) -> Optional[str]:
    """作品内那条相对路径是不是**五个结构化分区之一**？是 → 模块名；不是 → None。

    ⚠️ 现在它是 `target_from_relative_path` 的一个**投影**，不是第二条判据。
    以前这里自己写了一遍"这一层 + `.json` + 名字在五个里"，那是当时唯一的产地；
    射程要扩到 md 的时候如果照原样再写一条，就会出现"基线落了 md 而改动卡不认"
    那种两边各认一个地方的病（`_RELATIVE_WB` 那条老病同族）。投影不会产生分歧。

    它服务的消费方是**按模块名归桶**的那一类（`services/analytics/decisions.py` 那一族：
    只有五个 json 才归得进去，手稿归不进去也就不该归）。
    而"这是不是作者资产、要不要记进改动卡"那个**广义**问题，走的是
    `target_from_relative_path` —— 不是这一条。
    """
    target = target_from_relative_path(relative)
    if target is None or not target.endswith(".json"):
        return None
    return target[: -len(".json")]


def target_from_name(name: str) -> Optional[str]:
    """把「模块名（`outline`）或文件名（`outline.json` / `story_outline.md`）」归一成落点文件名。

    需要它是因为调用方给的是两种不同粒度：五个 `save_*` 手里只有模块名，
    而三个写盘点手里是完整文件名。**归一只做这一处** —— 各自拼 `f"{name}.json"`
    就是"路径判据在几个文件里各认一个地方"那条老病（`_RELATIVE_WB` 同族）。
    认不出的（比如 `outline_notes`、`../x`）一律 None，不在这里放行。
    """
    if not name or "/" in name or "\\" in name:
        return None
    candidate = name if Path(name).suffix else f"{name}.json"
    # `as_posix()` 不是美化：Windows 上 `str(_RELATIVE_WB / candidate)` 出来是反斜杠那一串，
    # 而这条判据的身份是**跨机器的同一个字符串**（与门禁台账键 `repo_relative` 同一条律）。
    return target_from_relative_path((_RELATIVE_WB / candidate).as_posix())


def asset_label(target: str) -> str:
    """对作者/模型说出的名字。**这里也只有一处**。

    五个 json 有中文名（`ASSET_LABELS`）；手稿**没有** —— 我不替它编一个"设定集"或
    "大纲"那种归属名（那需要先回答"这份算不算一份设定"），所以原样报文件名。
    """
    stem = Path(target).stem
    if stem in ASSET_LABELS:
        return ASSET_LABELS[stem]
    return target


def target_for(project_path: Path, resolved: Path) -> Optional[str]:
    """绝对路径入口：换算成作品内相对路径，再走那一条判据本体。

    路径只问不建（`create=False`）—— 一条判据不许顺手建目录，那是 `test_project_structure`
    钉过的旧病。换算失败（这个文件根本不在这个作品里）→ 不是资产。
    """
    wb_dir = StorageConfig.get_world_bible_dir(project_path, create=False)
    try:
        relative = Path(resolved).resolve().relative_to(wb_dir.resolve())
    except ValueError:
        return None
    return target_from_relative_path((_RELATIVE_WB / relative).as_posix())


def asset_module_for(project_path: Path, resolved: Path) -> Optional[str]:
    """绝对路径入口的**模块名**那一档（结构化分区专用；手稿走 `target_for`）。"""
    target = target_for(project_path, resolved)
    if target is None or not target.endswith(".json"):
        return None
    return target[: -len(".json")]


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

    target = target_for(project_path, resolved)
    if target is None:
        return None
    return WorldBibleStorage(project_path).baseline_before_overwrite(
        target, origin=origin
    )


# ==================== 采纳态的写侧防线 ====================

#: 字段名本身**不在这里定**（`models.ADOPTION_FIELD` 是唯一产地）；"哪个文件按哪个模型读"
#: 取的是 `WorldBibleStorage._PARTITION_MODELS` 那张表（它自己的注释写着它是唯一答案），
#: 判据也不另立一份模块 → 模型的映射。两处各抄一遍，迟早有一处认得 A 而另一处认得 B。


def _adoption_state_of(entry: BaseModel) -> Optional[str]:
    """这一条盘上**写没写**采纳态、写的是哪个。

    分三档而不是两档（`pending` / `approved` / 这个键压根不在那份 json 里）是必需的：
    读侧把"没记过"算作已采纳（`models.is_adopted`），写侧要拦的恰恰是
    **把待批的那条抹成"没记过"** —— 它等于自批，只是不写 `approved` 那么显眼。
    """
    if ADOPTION_FIELD not in entry.model_fields_set:
        return None
    return getattr(entry, ADOPTION_FIELD, None)


def _adoption_buckets(cls: type, text: str) -> "Optional[tuple[set, set, set]]":
    """一份文本 → (pending, approved, 没记过) 三堆 id；**读不出来** → None。

    遍历与交付面（作者打标那个端点找条目）共用同一条 `models.iter_adoption_entries`，
    所以"什么算一条有采纳态的条目"在防线与交付面是同一个答案 —— 不会出现
    面板上能打标、写侧却不认那是同一条。
    """
    try:
        raw = json.loads(text)
    except (json.JSONDecodeError, ValueError):
        return None
    if not isinstance(raw, dict):
        return None
    try:
        model = cls(**raw)
    except Exception:                        # ValidationError / TypeError：形状对不上就承认判不了
        return None
    pending: set = set()
    approved: set = set()
    untracked: set = set()
    for position, entry in enumerate(iter_adoption_entries(model)):
        ident = getattr(entry, "id", None)
        if not isinstance(ident, str) or not ident:
            ident = f"<无 id：第 {position} 条>"   # 条目缺 id 也要显形，不许它躲在判据看不见的地方
        state = _adoption_state_of(entry)
        if state == AdoptionState.PENDING:
            pending.add(ident)
        elif state == AdoptionState.APPROVED:
            approved.add(ident)
        else:
            untracked.add(ident)
    return pending, approved, untracked


#: 写给模型的"这一格怎么填"那一句 —— **唯一产地**。
#: 三个通用写盘口（`write_file` / `edit_file` / `json_edit`）的 description 都拼它，
#: 不在各自的文件里再抄一遍中文（与 `ASSET_LABELS` 同一立场：一处改，三处跟着变）。
#: ⚠️ 这句话进的是**工具 schema**（每个请求都带着），不是常驻段 ⇒ 它会加在序列化后的
#: tools 数组里，字数要现算进 `docs/backend-guardrails.md` 那条实测，不许抄旧值。
ASSET_WRITE_NOTE = (
    "那五份作者资产（`.novelai/world_bible/*.json`）里的条目有一格 `adoption`"
    "（作者采纳态；**这一格缺失算作者已定**）：它只能由作者改 —— "
    "别把 `pending` 写成 `approved`，也别抹掉这一格（抹掉就等于你替作者批了）；"
    "你新建的条目请自带 `\"adoption\": \"pending\"`。"
)


def adoption_flip_reason(
    project_path: Path, resolved: Path, old_text: str, new_text: str
) -> Optional[str]:
    """这次写入会不会把"作者还没打标的条目"变成 agent 自己读得到的？会 → 一句实话。

    拦的三种都是同一件事：**agent 给自己发通行证**（2026-10-30 作者定形「agent 要看到
    需要用户手动打标，采纳后才允许agent读」）。

    1. `pending` → `approved`：明着自批。
    2. `pending` → **字段被抹掉**：这条最容易漏。`is_adopted` 里 `None` 等于已采纳
       （盘上现存那 33 条作者条目就是靠它才不被判成待批），所以整份重写时少写一个键
       就能把一条建议偷偷转正 —— 按"新值是不是 pending"判会放过它，必须按堆判。
    3. 盘上原本没有这一条，新写来的条目却不带 `pending`：新建只该走 `edit_world_bible`
       （它在 `fill.create` 里强制落 pending），绕到通用写盘口直接落成"已采纳"，
       与第 1 种是同一个越权，只是换了个入口。

    放行的：`approved` → `pending`（往回收不涉及越权）、`pending` 继续 `pending`、
    以及条目**消失**（删除是另一条线：agent 本就能经 `edit_world_bible` 删已采纳的条目，
    这里再拦一次只会逼它改用整份重写去删，反而更看不见）。

    判不了就不装作判过 —— 但"判不了"这条口子有边界：
    不是那五份资产（`.md` 手稿、`meta.json`、`tracking/**` 都在射程外）⇒ 返回 None 放行。
    ⚠️ **改后那份读不出来时不许直接放行**（2026-10-30 判据实测踩到的两步链）：
    `edit_file` 把 `"adoption": "pending"` 那一行删掉，剩下的尾逗号让整份 json 解析失败 ——
    按"读不出来就承认判不了"的说法这一步是"没判"，可它已经让"谁还待批"这件事永久失去凭据；
    下一次再把文件修好、不带那一格，就顺理成章地"判过了，没问题"。
    所以改成**不对称**：改前那份里**确有**待批条目、而改后读不出来 ⇒ 拒绝（你无法证明自己
    没把它们转正）；改前本来就读不出或没有待批条目 ⇒ 放行，不去扩大对"早就坏着的书"的约束
    （那种文件本来就在第 3 刀的清账范围里，拦在这儿只会让 agent 连修都修不了）。
    """
    module = asset_module_for(project_path, resolved)
    if module is None:
        return None
    from app.services.world_bible.storage import WorldBibleStorage

    cls = WorldBibleStorage._PARTITION_MODELS[module]
    old = _adoption_buckets(cls, old_text) if old_text.strip() else (set(), set(), set())
    new = _adoption_buckets(cls, new_text)
    if old is None:
        return None                      # 改前就读不出：没有"谁待批"的凭据可守，也不假装守住了
    old_pending, old_approved, old_untracked = old
    if new is None:
        if not old_pending:
            return None
        return (
            f"这一格（{module}）里有 {len(old_pending)} 条**还没经作者打标**的条目，"
            "而这次写入会让这份文件读不出来（不是合法 JSON，或结构对不上模型）："
            "文件一读不出来，「哪些还没打标」就再也没人能判 —— "
            "于是下一次把它修好时，那些条目会顺理成章地变成 agent 读得到的。"
            "要改这份资产就交一份**仍然读得出来**的：保留每条的 `adoption`（待批写 pending），"
            "或者走 `edit_world_bible` 只补空格。"
        )
    new_pending, new_approved, new_untracked = new

    self_approved = (old_pending & (new_approved | new_untracked)) | (
        (new_approved | new_untracked) - (old_pending | old_approved | old_untracked)
    )
    if not self_approved:
        return None
    listed = "、".join(sorted(self_approved)[:8])
    more = f" 等 {len(self_approved)} 条" if len(self_approved) > 8 else ""
    return (
        f"这一格（{module}）里有 {len(self_approved)} 条**还没经作者打标**的条目"
        f"被这次写入写成了已采纳（{listed}{more}）："
        "`pending` 只能由作者在面板上改成已采纳，agent 不许自批，也不许抹掉 `adoption` "
        "让它读起来像作者已定 —— 未采纳的条目在抹掉那一格之后就会被当成已采纳。"
        "两条合法的走法：新提的条目请在那一条里自带 `\"adoption\": \"pending\"`（等作者打标），"
        "或者走 `edit_world_bible`（它建的一律落 pending）；"
        "要作者看哪几条建议，直接对作者说，别改盘上的状态。"
    )
