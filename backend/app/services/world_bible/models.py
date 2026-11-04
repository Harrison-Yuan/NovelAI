"""
世界圣经数据模型

圣经是**用户资产**：条目只由用户手填或由用户"采纳候选"产生，
提取链路永远不直接写它（见 app/services/world_bible/candidates.py）。
"""

from pydantic import BaseModel, ConfigDict, Field
from typing import List, Optional
from datetime import datetime
from enum import Enum


# ==================== 所有作者资产的共同底座 ====================

class AssetModel(BaseModel):
    """作者资产模型的**唯一**底座。它只做一件事，而且这件事是付过账才来的：

    **`extra='allow'` —— 读不认识的键，不许在写回时吃掉。**

    pydantic 的默认是 `extra='ignore'`：读的时候把模型里没有的键**丢掉**，
    写的时候按丢完的那一份落盘。于是一次再普通不过的编辑会顺手删掉作者的数据，
    而全链路没有任何一处会说这件事。实测（2026-10-29，真书《吞噬星空》副本）：

        改一条 `concepts[0].description` → `save_module("worldbuilding")`
        → 27 条 concepts 的 `properties` 与 `synced_from_l1` **全灭**，净丢 1245 字节。

    那两列是已退役的 `ConceptAggregator` / `POST /worldbuilding/rebuild` 那条线留下的
    （`data-sources.md` §十三 记着"模型没有的键被 pydantic 静默丢掉"）。列本身也许没用 ——
    **但"没用"是读过之后才有资格下的判断，今天这条链连让人读到的机会都没给**，
    而它删掉的东西不可复原（`.history` 里躺着的正是这份被删过的当前版）。

    三条边界，免得这一格被读成"什么都能塞"：

    1. **它不改变判态。** `readiness` 数条目走 `type(model).model_fields`（`read_foundations`
       里那一圈），`model_fields` 不含 extra ⇒ 寄生的键不会把 `empty` 演成 `filled`，
       也不会给常驻段多念一行。实测：加 allow 之后那本书仍是 `filled / concepts: 27`。
    2. **它救不了必填缺失，这正是要的。** 作者真书 `372bf698` 的 `outline.json`
       加了 allow 之后**依旧** 12 处 ValidationError（`volumes[].id/title` 是真缺），
       所以常驻段那句「这份文件我们读不懂」还是真话 —— 不会被翻成「还没有一条内容」这句假话。
    3. **它不是"这些键有语义"的承认。** 只是"我不删我不读的东西"。谁要按这些键做判断，
       得先把它写进 `model_fields`（并按契约 30 交那三件事）。
    """

    model_config = ConfigDict(extra="allow")


# ==================== 枚举类型 ====================

class DataSource(str, Enum):
    """数据来源"""
    USER = "user"                   # 用户手动创建
    AGENT = "agent"                 # Agent 生成
    L1_EXTRACTED = "l1_extracted"   # 由 L1 提取候选经用户采纳写入


#: 条目上"作者批没批"那一格的字段名。**唯一产地**：`fill.SYSTEM_FIELDS`、写侧防线
#: （`assets.adoption_flip_reason`）、交付面都引它，不许各处再拼一遍 `"adoption"` 字面量
#: —— 类里那个属性名与本常量不一致时，由
#: `tests/test_asset_adoption.py::test_the_field_name_the_guard_asks_for_is_the_one_models_declares` 亮红。
ADOPTION_FIELD = "adoption"


class AdoptionState(str, Enum):
    """这一条**作者认不认**。

    ⚠️ 它与 `DataSource` 是**两条正交的轴**，不许并成一个字段：`source` 说"这条哪来的"
    （作者手填 / agent 建的 / L1 提取后经采纳写进来的），`adoption` 说"作者批没批"。
    2026-10-30 作者定形「agent 要看到需要用户手动打标，采纳后才允许 agent 读」⇒
    "批没批"必须能独立表达：并到 `source` 上，要么 agent 建的那条被当成作者已定（冒充），
    要么作者手填的那条被判成待批（他一开面板就空掉）。
    """
    PENDING = "pending"     # 待作者打标 —— agent 读不到这一条
    APPROVED = "approved"   # 作者认了


def is_adopted(entry: object) -> bool:
    """这一条算不算"作者已采纳" —— **agent 可见性的唯一产地**（契约 40：一条判据一个家）。

    `None` 算已采纳。这不为省事：这个字段 2026-10-30 才存在，盘上作者已有的每一条
    （手填的、采纳链写进来的）**都没有它**，把它们判成待批会让他的面板一开就空掉，
    也会让常驻段说"这个人一条设定都没定" —— 那是把"我们没记过"读成"作者没同意"，
    与契约 30 禁的那类冒充同源，只是方向反过来。

    ⚠️ 只对**条目**调用。容器模型（`Characters` / `Worldbuilding` …）没有这个字段，
    `getattr` 兜住不等于它参与了判断 —— 那种调用是错的，不该由这个函数掩护。
    """
    return getattr(entry, ADOPTION_FIELD, None) is not AdoptionState.PENDING


def iter_adoption_entries(node: object):
    """遍历一份资产，交出其中**真有 `adoption` 这一格**的条目。

    为什么写"按模型树遍历"而不是"按字段名列表"：2026-11-03 之前大纲是三层树
    （卷→篇章→情节点），这一格嵌在两层下面，只能靠遍历；今天大纲是**两条平列**
    （事件队列 + 卷平表），四类可写资产各一条，遍历这一份代码原样还能用，
    而且以后谁再加一层嵌套不用回来改这里。

    为什么以模型树为准，而不是"看 json 里有 id 就算一条"：带 `id` 的对象远不止条目类
    （`CharacterCategory` 这类子对象也有 id，2026-11-03 之前大纲的 `Act`/`PlotThread` 同样），
    按 id 扫会把它们一起圈进来 —— 写侧会把"agent 加了一条情节线"误判成"新建了一条未标定的条目"。
    模型树里哪里有这一格，射程就只到哪里，不多不少。

    这条遍历**只有一份**，两个消费者共用它：
    · `assets.adoption_flip_reason` —— 写侧防线（agent 不许自批）；
    · `api/endpoints/bible_adoption` —— 交付面（作者给某一条打标）。
    """
    if isinstance(node, BaseModel):
        if ADOPTION_FIELD in type(node).model_fields:
            yield node
        for name in type(node).model_fields:
            yield from iter_adoption_entries(getattr(node, name, None))
        for value in (node.model_extra or {}).values():
            yield from iter_adoption_entries(value)
    elif isinstance(node, (list, tuple)):
        for item in node:
            yield from iter_adoption_entries(item)


def find_adoption_entry(model: object, entry_id: str):
    """按 id 找到那一条**带采纳态的条目**；找不到 → None。

    id 在同一格里应当是唯一的（`fill.py` 的 `by_id` 也按这个前提索引）。真出现重名重 id，
    这里取第一个 —— 打标是作者的显式动作，不是我们替他猜哪一条。
    """
    for entry in iter_adoption_entries(model):
        if getattr(entry, "id", None) == entry_id:
            return entry
    return None


class EntityType(str, Enum):
    """实体类型"""
    PERSON = "Person"
    ITEM = "Item"
    LOCATION = "Location"
    ORGANIZATION = "Organization"
    CONCEPT = "Concept"


class ConflictType(str, Enum):
    """冲突类型"""
    INTERNAL = "internal"
    EXTERNAL = "external"
    PERSON_VS_PERSON = "person_vs_person"
    PERSON_VS_SOCIETY = "person_vs_society"
    PERSON_VS_NATURE = "person_vs_nature"
    PERSON_VS_SELF = "person_vs_self"


class ConflictStatus(str, Enum):
    """冲突状态"""
    PLANNING = "planning"
    ONGOING = "ongoing"
    ESCALATING = "escalating"
    RESOLVING = "resolving"
    RESOLVED = "resolved"


class ForeshadowingStatus(str, Enum):
    """伏笔状态"""
    ACTIVE = "active"
    RESOLVED = "resolved"
    ABANDONED = "abandoned"


# ==================== Meta 元数据 ====================

class WorldBibleMeta(AssetModel):
    """世界圣经元数据

    以前这里存着 project_id（项目的绝对路径）和 project_name（目录名）——
    meta.json 本身就躺在作品目录里，再抄一份"我是哪个作品"纯属冗余，
    而且抄的是会漂的那一份：改了作品名，这里就永远是旧名。
    作品身份与作品名一律现取 project.json。
    """
    version: str = Field(default="1.0.0", description="数据版本")
    created_at: datetime = Field(default_factory=datetime.now, description="创建时间")
    updated_at: datetime = Field(default_factory=datetime.now, description="更新时间")


# ==================== Outline 大纲 ====================

#: 条目采纳态那句话的唯一措辞。每个条目类都要带这一格 —— `iter_adoption_entries` 认的就是
#: 「模型里声明了 `adoption`」这件事：哪里有这一格，写侧防线与作者打标门的射程就到哪里。
_ADOPTION_DESC = (
    "作者采纳态：None=历史数据/作者手填（读侧视作已采纳）；"
    "pending=待打标（agent 读不到这一条）；approved=已采纳"
)


class OutlineEvent(AssetModel):
    """一条**事件** = 这一场戏凭什么好看、可信、让人往下翻。大纲就是这些一行行接起来的队列。

    作者给这一格下的定义是「先写什么、后写什么、各部分如何衔接、因果如何推进」，
    而他 2026-11-04 又补了形状的归宿：「**卷纲管方向和拐点，事件场景层管这一场戏凭什么
    好看、凭什么可信、凭什么让读者往下翻**」。于是这一行是「写」加七样，每格各说一件事，
    不许两格写同一句话：

    · `happen` 写 —— 这一场戏实际发生什么（**唯一必填**：说不出发生什么就不算一场戏）
    · `conflict_shape` 冲突形态 —— 这一场戏的冲突长什么样
    · `choice_cost` 选择代价 —— 主角为这一步要付什么
    · `info_gap` 信息差 —— 谁知道、谁不知道，落差在哪
    · `hook_in` 进钩 —— 读者凭什么被勾进来（从上一步接什么）
    · `hook_out` 出钩 —— 读者凭什么往下翻（离开时留什么）
    · `emotion_beat` 情绪落点 —— 这一场结束读者停在什么情绪
    · `setting_check` 设定校验 —— 这一场有没有违背设定、有没有把设定用上
    · `foreshadow` 伏笔标记 —— 这一场埋了/收了哪条伏笔

    ⚠️ 这七样是从旧的因果五格（接/因/写/果/递）重定形来的：`hook_in`/`hook_out` 就是
    拆开的「接」与「递」（进、出是两个时刻，拆开才分别核对），`conflict_shape` 是更具体的
    「因」，「emotion_beat」是更具体的「果」。`写` 仍唯一必填 —— 它是那七样围绕的"戏"本身。
    ⚠️ `进钩` 要接的是上一场的 `出钩` 留下的钩子（不是接着写"然后"）：队列靠这个钩子
    成因果链，这一格存在的全部理由就是"规定叙事顺序和节奏"，不是章节清单。

    三样刻意**不存**在模型里的东西，每一件都是付过账的：
    · **不存 `order`**：队列的顺序就是列表的顺序。存了就会有一天"字段说 3、位置在 5"，
      那是 N46 刚在时间线上治过的同一形状（**把投影当事实存**）。
    · **不存 `title`**：一行不给短标题，身份就是 `id`。给了 `title`，
      `fill.identity_field` 的顺位（name→title→id）会立刻把身份改成标题 ⇒ 两条事件同名时
      agent 的 fill 找错条、防撞名误判 —— 作者那本书里「清场夜」「坠舰」真的被用过两次
      以上（N46 现场），不在这里重犯一遍。
    · **不存章号，也不存章节区间**：上一刀撤掉 `◀ 当前位置 / ✓ 已完成` 那对标记，理由是
      章号是**显示顺序的投影**（台账第 10 格 ⬛：无 validator、无消费者核对）。这一刀**没有**
      把它接回来 —— 事件要绑的是章**身份**（`chapter_00042`），而"作者写「第3章」时系统怎么
      认到这个身份"是另一件还没定的事。绑章身份留作另案，不塞进这一刀。
    """

    id: str = Field(..., description="这一步的身份，稳定短名（如 ev_003）；agent 建的要作者打标")
    in_volumes: List[str] = Field(
        default_factory=list,
        description="这一步落在哪些卷的 id 上——**标签式：0 个、1 个或多个都行，不设上限**"
                    "（作者定形「不限制可能更好」：两卷讲同一件事、插叙跨卷、番外都不算违规）",
    )
    happen: str = Field(..., description="写：这一场戏实际发生什么（一行只有这格必填）")
    conflict_shape: str = Field(default="", description="冲突形态：这一场戏的冲突长什么样")
    choice_cost: str = Field(default="", description="选择代价：主角为这一步要付什么")
    info_gap: str = Field(default="", description="信息差：谁知道、谁不知道，落差在哪")
    hook_in: str = Field(default="", description="进钩：读者凭什么被勾进来（从上一步接什么）")
    hook_out: str = Field(default="", description="出钩：读者凭什么往下翻（离开时留什么）")
    emotion_beat: str = Field(default="", description="情绪落点：这一场结束读者停在什么情绪")
    setting_check: str = Field(default="", description="设定校验：这一场有没有违背设定、有没有把设定用上")
    foreshadow: str = Field(default="", description="伏笔标记：这一场埋了/收了哪条伏笔")
    # 元数据
    source: DataSource = Field(default=DataSource.USER, description="数据来源")
    adoption: Optional[AdoptionState] = Field(default=None, description=_ADOPTION_DESC)
    created_at: datetime = Field(default_factory=datetime.now, description="创建时间")
    updated_at: datetime = Field(default_factory=datetime.now, description="更新时间")


class VolumePlan(AssetModel):
    """**卷平表的一行**。卷不再装着事件——它只是"这几格账"，事件用标签认领它。

    为什么还留着"卷"这一格（作者问过「卷的粒度是否必要，我的初步想法是不要，避免逻辑太复杂」，
    议过一轮之后的结论）：要掉的不是卷的**语义**，是卷的**容器身份**。卷这一层管的是
    **方向和拐点**（作者 2026-11-04 定形），落在单条事件上读不出形状：这一卷要达成什么、
    绕着什么矛盾转、情绪怎么起伏、人物怎么变。所以容器去掉（少一层嵌套、少一套外键、
    增删一条事件不会牵动别人），语义留着（就是这张表），层级换成**标签**。

    四格按作者 2026-11-04 点的做（从「卷表先做两格」扩成四格）：

    · `goal` 目标 —— 这一卷要达成什么（方向）。
    · `core_conflict` 核心矛盾 —— 这一卷绕着什么矛盾转。
    · `emotion_arc` 情绪弧线 —— 这一卷情绪怎么起伏（拐点）。
    · `character_arc` 人物弧线 —— 这一卷人物怎么变（拐点）。

    ⚠️ **不存切点，也不存章节范围**：某一卷覆盖哪几行事件，由 `OutlineEvent.in_volumes`
    那串标签现算（该卷的最后一条事件就是它的切点）。把切点再存一份，就会有一天
    "标签说在第 3—7 行、切点说 1—12 章"两个答案同时在场，而全仓没有一处能判谁对
    —— 与上面那条 `order` 是同一条纪律。

    ⚠️ 这一格**没有软上限**。作者定形「事件数软上限不要」⇒ 这里不判"什么叫一步"、
    不判"多少步算拖"。那种判据要回答"什么叫一步"，而那是内容判断，只有作者能给。
    """

    id: str = Field(..., description="卷的身份（事件的 in_volumes 引它）")
    name: str = Field(..., description="卷名。这一格的条目身份认它 ⇒ 同名两卷会被防撞名拒下")
    goal: str = Field(default="", description="目标：这一卷要达成什么（方向）")
    core_conflict: str = Field(default="", description="核心矛盾：这一卷绕着什么矛盾转")
    emotion_arc: str = Field(default="", description="情绪弧线：这一卷情绪怎么起伏（拐点）")
    character_arc: str = Field(default="", description="人物弧线：这一卷人物怎么变（拐点）")
    # 元数据
    source: DataSource = Field(default=DataSource.USER, description="数据来源")
    adoption: Optional[AdoptionState] = Field(default=None, description=_ADOPTION_DESC)
    created_at: datetime = Field(default_factory=datetime.now, description="创建时间")
    updated_at: datetime = Field(default_factory=datetime.now, description="更新时间")


class Outline(AssetModel):
    """大纲 = **一条事件队列 + 一张卷的平表**。两样都是列表，没有第三层。

    2026-11-03 换本体。原来那三层 `Volume → Arc → PlotPoint` 连同两个"向后兼容别名"
    （`Act` / `PlotThread`）整条撤掉，**不做兼容**（作者原话「旧大纲清理丢弃，
    不做兼容直接使用新版本」）。撤的依据不是"看着旧"，是现跑：
    · 三层树从来没装过作者真正要记的东西——他那本真书是**扁平 6 卷 + 12 个章行 + 伏笔 11 条**，
      一层 `arcs` 都没有，于是按三层读它的那段代码渲染出 **0 字符**（N47 的现场）；
    · `acts` / `plot_threads` 那两个旧结构：`readiness` 不认它们、`iter_adoption_entries`
      挖不到它们（那两类根本没有 `adoption` 这一格）、REST 里没有任何通路能新建它们
      ⇒ 零读者、零写入方，留着只是让下一个读码人以为还有第二套形状。

    换形之后**读不懂就是读不懂**：旧那份文件（`volumes` 里的行没有 `id`/`name`、顶着一个
    `he_wants`）现在会在 `_read_partition` 当场判 `AuthorAssetUnreadable` 并指名缺哪几格，
    不再像上一刀那样"尽力读出能读的"。上一刀那套"任意形状都能读"的认法表随本体一起撤
    （见 `outline_view.py`）。

    ⚠️ `version` 这一格**没有任何代码读**（现跑：`app/` 里读到 `.version` 的四处全是
    `prompt_registry` 那个同名而无关的类）。留着的唯一理由是它与另外四格资产同构
    （五份 JSON 都有这一格），而"顺手统一五格"不属本刀射程。它不是闸门、不是判据，
    改它不改变任何行为 —— 所以把它当"形状版本"来读的人会被误导，这句话得写在这儿。
    """
    version: str = Field(default="2.0.0", description="形状记号（无人读，理由见类注释）")
    updated_at: datetime = Field(default_factory=datetime.now, description="更新时间")
    updated_by: DataSource = Field(default=DataSource.USER, description="更新者")

    events: List[OutlineEvent] = Field(
        default_factory=list, description="事件队列（**列表顺序就是叙事顺序**）")
    volumes: List[VolumePlan] = Field(
        default_factory=list, description="卷的平表（切点式，不装着事件）")


# ==================== Character 角色 ====================

class BasicInfo(AssetModel):
    """基本信息"""
    age: Optional[int] = Field(default=None, description="年龄")
    gender: Optional[str] = Field(default=None, description="性别")
    race: Optional[str] = Field(default=None, description="种族")
    occupation: Optional[str] = Field(default=None, description="职业")


class Personality(AssetModel):
    """性格"""
    traits: List[str] = Field(default_factory=list, description="性格特征")
    description: str = Field(default="", description="性格描述")


class Background(AssetModel):
    """背景"""
    summary: str = Field(default="", description="背景摘要（前端文本字段）")
    birthplace: Optional[str] = Field(default=None, description="出生地")
    family: Optional[str] = Field(default=None, description="家庭")
    education: Optional[str] = Field(default=None, description="教育")


class CharacterCategory(AssetModel):
    """角色分类"""
    id: str = Field(..., description="分类ID")
    name: str = Field(..., description="分类名称")
    order: int = Field(default=0, description="排序")
    created_at: datetime = Field(default_factory=datetime.now, description="创建时间")
    updated_at: datetime = Field(default_factory=datetime.now, description="更新时间")


class CurrentState(AssetModel):
    """当前状态"""
    power_level: Optional[str] = Field(default=None, description="实力等级")
    location: Optional[str] = Field(default=None, description="所在地")
    status: str = Field(default="active", description="状态: active/inactive/dead")
    last_appearance: Optional[int] = Field(default=None, description="最后出场章节")


class CharacterRelationship(AssetModel):
    """角色关系"""
    target: str = Field(..., description="目标角色")
    type: str = Field(..., description="关系类型")
    description: str = Field(default="", description="关系描述")


class CharacterDevelopment(AssetModel):
    """角色发展"""
    chapter: int = Field(..., description="章节号")
    event: str = Field(..., description="事件")
    change: str = Field(..., description="变化")


class Character(AssetModel):
    """角色"""
    id: str = Field(..., description="角色ID")
    name: str = Field(..., description="名称")
    aliases: List[str] = Field(default_factory=list, description="别名")
    
    # 前端兼容字段
    category_id: Optional[str] = Field(default=None, description="分类ID")
    description: Optional[str] = Field(default=None, description="简介")
    appearance: Optional[str] = Field(default=None, description="外貌")
    other: Optional[str] = Field(default=None, description="其他")
    relationship: Optional[str] = Field(default=None, description="与主角的关系")

    basic_info: BasicInfo = Field(default_factory=BasicInfo, description="基本信息")
    personality: Personality = Field(default_factory=Personality, description="性格")
    background: Background = Field(default_factory=Background, description="背景")
    current_state: CurrentState = Field(default_factory=CurrentState, description="当前状态")
    
    relationships: List[CharacterRelationship] = Field(
        default_factory=list,
        description="关系列表"
    )
    
    development: List[CharacterDevelopment] = Field(
        default_factory=list,
        description="发展历程"
    )
    
    # 元数据
    source: DataSource = Field(default=DataSource.USER, description="数据来源")
    adoption: Optional[AdoptionState] = Field(
        default=None,
        description="作者采纳态：None=历史数据/作者手填（读侧视作已采纳）；pending=待打标（agent 读不到）；approved=已采纳",
    )
    created_at: datetime = Field(default_factory=datetime.now, description="创建时间")
    updated_at: datetime = Field(default_factory=datetime.now, description="更新时间")
    origin_chapters: List[int] = Field(
        default_factory=list,
        description="出处章节（不可变 chapter_no）。采纳候选时写入，面板的「提及章节」就是它"
    )


class Characters(AssetModel):
    """角色集合"""
    version: str = Field(default="1.0.0", description="版本")
    updated_at: datetime = Field(default_factory=datetime.now, description="更新时间")
    categories: List[CharacterCategory] = Field(default_factory=list, description="角色分类列表")
    characters: List[Character] = Field(default_factory=list, description="角色列表")


# ==================== Conflict 矛盾 ====================

class ConflictParticipant(AssetModel):
    """冲突参与者"""
    entity: str = Field(..., description="实体名称")
    role: str = Field(..., description="角色: 主角/对手/旁观者")
    stance: str = Field(default="", description="立场")


class ConflictTimeline(AssetModel):
    """冲突时间线"""
    chapter: int = Field(..., description="章节号")
    event: str = Field(..., description="事件")
    action: str = Field(..., description="动作: introduced/escalated/resolved")


# 别名，保持 API 兼容
ConflictTimelineEvent = ConflictTimeline


class Conflict(AssetModel):
    """矛盾"""
    id: str = Field(..., description="矛盾ID")
    name: str = Field(..., description="名称")
    type: ConflictType = Field(..., description="类型")
    
    description: str = Field(..., description="描述")
    
    participants: List[ConflictParticipant] = Field(
        default_factory=list,
        description="参与者"
    )
    
    status: ConflictStatus = Field(default=ConflictStatus.PLANNING, description="状态")
    intensity: int = Field(default=5, ge=1, le=10, description="强度 [1-10]")
    
    timeline: List[ConflictTimeline] = Field(
        default_factory=list,
        description="时间线"
    )
    
    related_threads: List[str] = Field(
        default_factory=list,
        description="相关情节线"
    )
    
    # 元数据
    source: DataSource = Field(default=DataSource.USER, description="数据来源")
    adoption: Optional[AdoptionState] = Field(
        default=None,
        description="作者采纳态：None=历史数据/作者手填（读侧视作已采纳）；pending=待打标（agent 读不到）；approved=已采纳",
    )
    created_at: datetime = Field(default_factory=datetime.now, description="创建时间")
    updated_at: datetime = Field(default_factory=datetime.now, description="更新时间")
    origin_chapters: List[int] = Field(
        default_factory=list,
        description="出处章节（不可变 chapter_no）"
    )


class Conflicts(AssetModel):
    """矛盾集合"""
    version: str = Field(default="1.0.0", description="版本")
    updated_at: datetime = Field(default_factory=datetime.now, description="更新时间")
    conflicts: List[Conflict] = Field(default_factory=list, description="矛盾列表")


# ==================== Foreshadowing 伏笔 ====================

class ForeshadowingHint(AssetModel):
    """伏笔提示"""
    chapter: int = Field(..., description="章节号")
    content: str = Field(..., description="内容")


class Foreshadowing(AssetModel):
    """伏笔"""
    id: str = Field(..., description="伏笔ID")
    title: str = Field(..., description="标题")
    description: str = Field(..., description="描述")
    
    planted_at: int = Field(..., description="埋下章节")
    planted_context: str = Field(default="", description="埋下时的上下文")
    
    status: ForeshadowingStatus = Field(default=ForeshadowingStatus.ACTIVE, description="状态")
    importance: int = Field(default=5, ge=1, le=10, description="重要性 [1-10]")
    
    hints: List[ForeshadowingHint] = Field(
        default_factory=list,
        description="提示列表"
    )
    
    resolution: Optional[str] = Field(default=None, description="解决方式")
    resolved_at: Optional[int] = Field(default=None, description="解决章节")
    
    related_characters: List[str] = Field(
        default_factory=list,
        description="相关角色"
    )
    
    related_conflicts: List[str] = Field(
        default_factory=list,
        description="相关矛盾"
    )
    
    # 元数据
    source: DataSource = Field(default=DataSource.USER, description="数据来源")
    adoption: Optional[AdoptionState] = Field(
        default=None,
        description="作者采纳态：None=历史数据/作者手填（读侧视作已采纳）；pending=待打标（agent 读不到）；approved=已采纳",
    )
    created_at: datetime = Field(default_factory=datetime.now, description="创建时间")
    updated_at: datetime = Field(default_factory=datetime.now, description="更新时间")
    origin_chapters: List[int] = Field(
        default_factory=list,
        description="出处章节（不可变 chapter_no）"
    )


class ForeshadowingCollection(AssetModel):
    """伏笔集合"""
    version: str = Field(default="1.0.0", description="版本")
    updated_at: datetime = Field(default_factory=datetime.now, description="更新时间")
    foreshadowing: List[Foreshadowing] = Field(default_factory=list, description="伏笔列表")


# ==================== Worldbuilding 设定 ====================

class PowerLevel(AssetModel):
    """力量等级"""
    name: str = Field(..., description="等级名称")
    description: str = Field(default="", description="描述")
    requirements: str = Field(default="", description="要求")


class PowerSystem(AssetModel):
    """力量体系"""
    id: str = Field(..., description="体系ID")
    name: str = Field(..., description="名称")
    type: str = Field(..., description="类型")
    
    levels: List[PowerLevel] = Field(default_factory=list, description="等级列表")
    
    # 元数据
    source: DataSource = Field(default=DataSource.USER, description="数据来源")
    adoption: Optional[AdoptionState] = Field(
        default=None,
        description="作者采纳态：None=历史数据/作者手填（读侧视作已采纳）；pending=待打标（agent 读不到）；approved=已采纳",
    )
    created_at: datetime = Field(default_factory=datetime.now, description="创建时间")
    updated_at: datetime = Field(default_factory=datetime.now, description="更新时间")


class Geography(AssetModel):
    """地理信息"""
    region: Optional[str] = Field(default=None, description="地区")
    climate: Optional[str] = Field(default=None, description="气候")
    terrain: Optional[str] = Field(default=None, description="地形")


class Location(AssetModel):
    """地点"""
    id: str = Field(..., description="地点ID")
    name: str = Field(..., description="名称")
    type: str = Field(..., description="类型")
    
    description: str = Field(default="", description="描述")
    
    geography: Geography = Field(default_factory=Geography, description="地理信息")
    
    population: Optional[str] = Field(default=None, description="人口")
    
    notable_places: List[str] = Field(
        default_factory=list,
        description="著名地点"
    )
    
    # 元数据
    source: DataSource = Field(default=DataSource.USER, description="数据来源")
    adoption: Optional[AdoptionState] = Field(
        default=None,
        description="作者采纳态：None=历史数据/作者手填（读侧视作已采纳）；pending=待打标（agent 读不到）；approved=已采纳",
    )
    created_at: datetime = Field(default_factory=datetime.now, description="创建时间")
    updated_at: datetime = Field(default_factory=datetime.now, description="更新时间")


class Organization(AssetModel):
    """组织"""
    id: str = Field(..., description="组织ID")
    name: str = Field(..., description="名称")
    type: str = Field(..., description="类型")
    
    description: str = Field(default="", description="描述")
    
    leader: Optional[str] = Field(default=None, description="领导者")
    members: List[str] = Field(default_factory=list, description="成员")
    
    hierarchy: List[str] = Field(default_factory=list, description="层级结构")
    
    # 元数据
    source: DataSource = Field(default=DataSource.USER, description="数据来源")
    adoption: Optional[AdoptionState] = Field(
        default=None,
        description="作者采纳态：None=历史数据/作者手填（读侧视作已采纳）；pending=待打标（agent 读不到）；approved=已采纳",
    )
    created_at: datetime = Field(default_factory=datetime.now, description="创建时间")
    updated_at: datetime = Field(default_factory=datetime.now, description="更新时间")


class Concept(AssetModel):
    """概念（前端「设定」面板的数据源）"""
    id: str = Field(..., description="概念ID")
    name: str = Field(..., description="名称")
    category: str = Field(..., description="类别")
    
    description: str = Field(..., description="描述")

    importance: int = Field(default=5, ge=1, le=10, description="重要性 [1-10]")
    
    # 元数据
    source: DataSource = Field(default=DataSource.USER, description="数据来源")
    adoption: Optional[AdoptionState] = Field(
        default=None,
        description="作者采纳态：None=历史数据/作者手填（读侧视作已采纳）；pending=待打标（agent 读不到）；approved=已采纳",
    )
    created_at: datetime = Field(default_factory=datetime.now, description="创建时间")
    updated_at: datetime = Field(default_factory=datetime.now, description="更新时间")
    origin_chapters: List[int] = Field(
        default_factory=list,
        description="出处章节（不可变 chapter_no）"
    )


class Worldbuilding(AssetModel):
    """世界设定"""
    version: str = Field(default="1.0.0", description="版本")
    updated_at: datetime = Field(default_factory=datetime.now, description="更新时间")
    
    power_systems: List[PowerSystem] = Field(
        default_factory=list,
        description="力量体系"
    )
    
    locations: List[Location] = Field(
        default_factory=list,
        description="地点"
    )
    
    organizations: List[Organization] = Field(
        default_factory=list,
        description="组织"
    )
    
    concepts: List[Concept] = Field(
        default_factory=list,
        description="概念"
    )
