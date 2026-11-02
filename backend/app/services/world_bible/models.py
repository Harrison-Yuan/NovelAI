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
#: —— 类里那个属性名与本常量不一致时，由 `test_the_adoption_field_is_where_the_guard_thinks_it_is` 亮红。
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
    """遍历一份资产，交出其中**真有 `adoption` 这一格**的条目（含嵌套在卷/篇章下面的）。

    为什么以模型树为准，而不是"看 json 里有 id 就算一条"：带 `id` 的对象远不止这十个
    条目类（`Act`、`PlotThread`、`CharacterCategory` 这些子对象也各有 id），按 id 扫会把
    它们一起圈进来 —— 写侧会把"agent 加了一条情节线"误判成"新建了一条未标定的条目"。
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

class PlotPoint(AssetModel):
    """情节点"""
    id: str = Field(..., description="情节点ID")
    title: str = Field(..., description="标题")
    description: str = Field(default="", description="描述")
    arc_id: str = Field(..., description="所属篇章ID")
    chapter_range: str = Field(default="", description="章节范围，如 '1-5'")
    order: int = Field(default=0, description="排序")
    # 元数据
    source: DataSource = Field(default=DataSource.USER, description="数据来源")
    adoption: Optional[AdoptionState] = Field(
        default=None,
        description="作者采纳态：None=历史数据/作者手填（读侧视作已采纳）；pending=待打标（agent 读不到）；approved=已采纳",
    )
    created_at: datetime = Field(default_factory=datetime.now, description="创建时间")
    updated_at: datetime = Field(default_factory=datetime.now, description="更新时间")


class Arc(AssetModel):
    """篇章"""
    id: str = Field(..., description="篇章ID")
    title: str = Field(..., description="标题")
    description: str = Field(default="", description="描述")
    volume_id: str = Field(..., description="所属卷ID")
    order: int = Field(default=0, description="排序")
    plot_points: List[PlotPoint] = Field(default_factory=list, description="情节点列表")
    # 元数据
    source: DataSource = Field(default=DataSource.USER, description="数据来源")
    adoption: Optional[AdoptionState] = Field(
        default=None,
        description="作者采纳态：None=历史数据/作者手填（读侧视作已采纳）；pending=待打标（agent 读不到）；approved=已采纳",
    )
    created_at: datetime = Field(default_factory=datetime.now, description="创建时间")
    updated_at: datetime = Field(default_factory=datetime.now, description="更新时间")


class Volume(AssetModel):
    """卷"""
    id: str = Field(..., description="卷ID")
    title: str = Field(..., description="标题")
    description: str = Field(default="", description="描述")
    order: int = Field(default=0, description="排序")
    arcs: List[Arc] = Field(default_factory=list, description="篇章列表")
    # 元数据
    source: DataSource = Field(default=DataSource.USER, description="数据来源")
    adoption: Optional[AdoptionState] = Field(
        default=None,
        description="作者采纳态：None=历史数据/作者手填（读侧视作已采纳）；pending=待打标（agent 读不到）；approved=已采纳",
    )
    created_at: datetime = Field(default_factory=datetime.now, description="创建时间")
    updated_at: datetime = Field(default_factory=datetime.now, description="更新时间")


# 向后兼容别名
class Act(AssetModel):
    """幕/篇章（兼容旧数据）"""
    id: str = Field(..., description="幕ID")
    act_num: int = Field(..., description="幕序号")
    title: str = Field(..., description="标题")
    chapters: List[int] = Field(default_factory=list, description="包含的章节号")
    summary: str = Field(default="", description="摘要")
    key_events: List[str] = Field(default_factory=list, description="关键事件")
    status: str = Field(default="planning", description="状态")


class PlotThread(AssetModel):
    """情节线（兼容旧数据）"""
    id: str = Field(..., description="情节线ID")
    name: str = Field(..., description="名称")
    type: str = Field(..., description="类型: main/sub/background")
    description: str = Field(default="", description="描述")
    status: str = Field(default="planning", description="状态")
    chapters: List[int] = Field(default_factory=list, description="涉及章节")
    characters: List[str] = Field(default_factory=list, description="涉及角色")
    conflicts: List[str] = Field(default_factory=list, description="相关矛盾")


class Outline(AssetModel):
    """大纲"""
    version: str = Field(default="1.0.0", description="版本")
    updated_at: datetime = Field(default_factory=datetime.now, description="更新时间")
    updated_by: DataSource = Field(default=DataSource.USER, description="更新者")

    # 新结构：卷 → 篇章 → 情节点
    volumes: List[Volume] = Field(default_factory=list, description="卷列表")

    # 旧结构（兼容）
    acts: List[Act] = Field(default_factory=list, description="幕列表（旧）")
    plot_threads: List[PlotThread] = Field(default_factory=list, description="情节线列表（旧）")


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
