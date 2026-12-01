"""
世界圣经数据模型

圣经是**用户资产**：条目只由用户手填或由用户"采纳候选"产生，
提取链路永远不直接写它（见 app/services/world_bible/candidates.py）。
"""

from pydantic import BaseModel, ConfigDict, Field, field_validator
from typing import Any, Dict, Iterable, List, Mapping, Optional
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


def adopt_on_author_edit(entry: object) -> bool:
    """作者亲手改了这一条 ⇒ 「手改即表态」：`pending` 翻成 `approved`（翻了才返回 True）。

    为什么需要这一格（2026-11-12 作者定形）：面板上的编辑口只写内容那几格，而 `pending`
    那一条 agent 读不到。作者改完名字离开 ⇒ 盘上多出一条**他刚亲手写过、agent 却看不见**的
    条目，他还以为自己在跟 agent 说话。那一格原本要点「采纳」才翻，而他刚做的事比点按钮更强：
    **字是他写的**。

    只翻 `pending` 一种，另外两个态一个都不许动：
    · `None`（没记过）不许写成 `approved` —— 那是把"我们没记过"改写成"作者点过采纳"，
      契约 30 禁的那类冒充；`is_adopted` 本来就把 `None` 算已采纳，不需要多落一个值。
    · 已经是 `approved` 不动：不重复表态，也不给一次编辑多找一个写盘的理由。

    ⚠️ 只对**条目**调用（与 `is_adopted` 同一把尺子）。
    ⚠️ 这里**只改内存**：落盘由调用方走 `save_module` 那一条通路（三道判据与影子都在那儿）。
    ⚠️ 界面那句措辞因此不许说成"你点过采纳" —— 前端产地 `lib/entryAdoption.ts` 的
    `adoptionStateSentence` 说的是"agent 读得到"那个结果，不猜它是哪只手动翻的。
    """
    if getattr(entry, ADOPTION_FIELD, None) is not AdoptionState.PENDING:
        return False
    setattr(entry, ADOPTION_FIELD, AdoptionState.APPROVED)
    return True


#: 角色身份的四个档位。名单只有一个产地：作者面那四枚按钮、写口的校验、
#: 拒答时念给 agent 的那句选项清单，都从这里取——以前它只住在端点里，
#: 于是"界面有哪几档"与"盘上收哪几个值"是两个可能各说一套的地方。
CHARACTER_ROLES = ("主角", "主要", "配角", "龙套")
PROTAGONIST_ROLE = "主角"


def normalize_character_role(role: object) -> str:
    """把交上来的一个身份值收成四档之一；越界值抛 `ValueError`（空串 = 未标注，合法）。"""
    value = str(role or "").strip()
    if value and value not in CHARACTER_ROLES:
        raise ValueError(
            f"角色身份只能是：{' / '.join(CHARACTER_ROLES)}（收到「{value}」）"
        )
    return value


def author_marks_role(characters: list, char: object, role: object) -> None:
    """作者在面板上换身份：标新的，就把旧的那个降成「主要」。

    只给作者面用。降级而不是拒绝，是因为他的意图就是"换成 ta"——拒绝还得让他
    再手动清一次旧的那枚。
    """
    value = normalize_character_role(role)
    if value == PROTAGONIST_ROLE:
        for other in characters:
            if other is not char and getattr(other, "role", "") == PROTAGONIST_ROLE:
                other.role = "主要"
                other.updated_at = datetime.now()
    char.role = value


def protagonist_overload(characters: Iterable[object]) -> str:
    """这一批条目里有两个以上「主角」？是 → 那句拒绝的话；否 → 空串。

    规则住在世界圣经这一层，不住在端点里：这条路**不止一个写口** —— 作者面
    `PATCH /characters/{id}/field`、agent 面 `edit_world_bible` 的 create / fill、
    以及作者采纳一条改法时的 patch。不变量以前只写在端点那一支，实测：
    agent 连 fill 两条 `role=主角` 就落下两个主角，面板上同时亮两枚徽标，
    "与主角的关系"那一行随机挑一个 —— 而 `Character.role` 的注释正写着"至多一个，
    由作者面写口保证"，那句当时是假的。

    agent 这一侧**拒绝而不是替他降级**：换主角是作者的表态，让模型悄悄把已有的
    主角摘下来，等于让 agent 替作者改了这本书的主角是谁（同一条立场见 `fill.py`
    里那句"agent 不许替作者合并或覆盖"）。
    """
    leads = [
        str(getattr(item, "name", "") or "?")
        for item in characters
        if getattr(item, "role", "") == PROTAGONIST_ROLE
    ]
    if len(leads) < 2:
        return ""
    return (
        f"一部书至多一个主角，而这一批改完会有 {len(leads)} 个：{'、'.join(leads[:5])}。"
        "换主角得由作者本人在角色面板上点，agent 不能替他把已有的那个摘下来。"
        "请只保留一个「主角」，其余标成「主要」。"
    )


def character_names(entry: object) -> set:
    """这个人对外的所有叫法：正名 + 别名（空白与空串都不算一个名字）。

    判据住在世界圣经这一层而不是关系工具里，因为**认名字的不止读侧**：写侧要拦
    "自己当自己的关系对象"，而作者手填的常常是别名 —— 只比正名的闸门会放行
    「陆沉 → 沉兄：师兄」这种自指边（画在图上是一条指向自己的线，读的人只会以为
    书里另有一个叫沉兄的人）。
    """
    names = {str(getattr(entry, "name", "") or "").strip()}
    for alias in (getattr(entry, "aliases", None) or []):
        text = str(alias or "").strip()
        if text:
            names.add(text)
    names.discard("")
    return names


def relationship_defects(owner: object, rows: Iterable[object]) -> List[str]:
    """这个人这份关系表里不合格的那几条，一条一句人话（空表 = 这份能用）。

    为什么只有一个产地：这张表有两条写通路 —— 作者面 `PUT /characters/{id}/relationships`
    整份覆盖，agent 面 `edit_world_bible` 的 create / fill 直接写 `relationships` 那一格。
    规则只写在端点里，agent 那一条就绕过去：实测它能落下 `type=""`（图上标成"关系"
    这个我们替它编的词）、`target` 写成自己的别名、以及同一 (对方, 关系词) 记两遍。

    这里只**判**，不修也不填默认值：`kind or "关系"` 那种"顺手补一个"正是把不合格
    的形状藏进盘上的方式（作者看到的"师徒"其实从没被他写过）。
    """
    own = character_names(owner)
    named = str(getattr(owner, "name", "") or "").strip() or "这个人"
    defects: List[str] = []
    seen: set = set()
    for idx, row in enumerate(rows, start=1):
        target = str(getattr(row, "target", "") or "").strip()
        kind = str(getattr(row, "type", "") or "").strip()
        if not target:
            defects.append(f"第{idx}条：没写「对方是谁」")
        elif target in own:
            via = "" if target == named else f"（「{target}」是他自己的别名）"
            defects.append(f"第{idx}条：{named} 不能是自己的关系对象{via}")
        if not kind:
            who = f"对方「{target}」那条" if target else "这一条"
            defects.append(f"第{idx}条：{who}没写关系词（如 师父 / 姐姐 / 宿敌 / 隶属）")
        if target and kind:
            if (target, kind) in seen:
                defects.append(f"第{idx}条：{target} · {kind} 重复了")
            seen.add((target, kind))
    return defects


def proposal_with_patch(proposal: object) -> Optional["ProposedEdit"]:
    """这一份改法**真的改了格子**吗？是 → 交回它，否 → None（判据本体）。

    判据写成"有 patch 才算有"：那一格在盘上可能是 `null`、可能是 `{}`、
    也可能是 pydantic 给的一个 `patch` 为空的 `ProposedEdit`。把它们分开数，
    常驻段就会在"作者一个字都没被改动"的时候报一句"有一条改法在等你"。
    """
    if proposal is None or not getattr(proposal, "patch", None):
        return None
    return proposal


def pending_edit_on(entry: object) -> Optional["ProposedEdit"]:
    """这一条上挂着**待采纳的改法**吗？挂着就交出那一条，没有 → None（唯一产地）。

    对条目（模型里那一格）与对读数（`outline_view.OutlineRow`）都给同一个答案 ——
    两边各判一次就会长出"面板看得见、注入段数不出"那种裂缝。
    """
    return proposal_with_patch(getattr(entry, PROPOSED_EDIT_FIELD, None))


def _field_label(entry: object, key: str) -> Optional[str]:
    """这一格对作者叫什么 —— 取模型字段自己带的那句中文（`Field(description=...)`）。

    为什么不在前端另拼一份中英对照：`description=` 这一格已经是中文（"描述" / "背景摘要…"），
    再抄一张表就是两个家，而加字段的人只会更新其中一个 —— 于是界面上会出现
    "改法动的是 `basic_info`"这种作者看不懂的话。
    取第一个短句（"作者采纳态：None=…" 只留"作者采纳态"）。
    """
    field = type(entry).model_fields.get(key)
    text = (field.description if field is not None else "") or ""
    for stop in ("：", ":", "（", "("):
        text = text.split(stop)[0]
    text = text.strip()
    return text or None


def proposal_to_api(
    entry: object, labels: "Optional[Mapping[str, str]]" = None
) -> Optional[Dict[str, Any]]:
    """把某一条上的改法交给**作者面**的形状；没有待采纳的改法 → None。

    交出去的是 `cells`（`key` + 作者看得懂的名字 + 想改成的值）而不是裸 `patch`：
    作者点头之前必须看得见"改的是哪一格、改成什么"，而字段名不是给人读的东西。
    名字的产地有两条、都是权威：`labels`（调用方手上那份显示名，比如大纲那一格
    的 `EVENT_ROW_CELLS`）优先，没有就取模型字段自带的中文说明。

    键名与 `ProposedEdit` 的字段逐字一致（`note/by/session_id/turn_seq/at`）：
    五个面板照同一份渲染，而"哪五格各拼一遍自己的形状"正是本仓反复清点的病
    （`settings.py` 那一格漏过采纳态就是这么漏的）。所以序列化也只有这一个家。
    """
    found = pending_edit_on(entry)
    if found is None:
        return None
    cells = [
        {"key": key, "label": (labels or {}).get(key) or _field_label(entry, key) or key,
         "value": value}
        for key, value in sorted(dict(found.patch).items())
    ]
    return {
        "cells": cells,
        "note": found.note,
        "by": found.by,
        "session_id": found.session_id,
        "turn_seq": found.turn_seq,
        "at": found.at.isoformat(timespec="seconds") if found.at else "",
    }


def entry_to_api(entry: BaseModel) -> Dict[str, Any]:
    """条目 → 作者面那份 dict：整条交出去，只把 `proposed_edit` 换成作者面那一份形状。

    矛盾与伏笔这两格一直是把模型 `.dict()` 直接交出去的（`adoption` 那格因此天然在场）。
    改法那一格不能这么交：裸的 `ProposedEdit` 带着 `patch`（字段名 → 值），而作者面要的是
    `cells`（**作者看得懂的那一格的名字** → 值）—— 让前端自己认字段名，等于把后端 schema
    的英文键摆给作者，也正是"序列化只有一个家"要防的那种第二份手抄。
    所以这里仍调 `proposal_to_api`，只是把它接进 `.dict()` 那条路。
    """
    dump = entry.dict()
    dump[PROPOSED_EDIT_FIELD] = proposal_to_api(entry)
    return dump


def iter_adoption_slots(node: object):
    """遍历一份资产，对**真有 `adoption` 这一格**的条目交出 `(换回去的方法, 条目)`。

    这是本体，`iter_adoption_entries` 是它的投影（只把条目那一半念给不需要替换的人听）。
    为什么要能替换而不是只 `setattr`：条目级动作（采纳一条改法、丢弃一条改法）交回的是
    **重新构造过的那一条** —— 重建才会走 pydantic 的 schema 校验，而 `setattr` 直接改已加载
    的对象不校验（`fill.py` 的 fill / propose 走的就是 `entry_cls(**merged)` 这条路）。
    拿着旧对象 setattr，等于作者点一下采纳就绕过了一次 schema 把关。
    """
    if isinstance(node, BaseModel):
        for name in type(node).model_fields:
            value = getattr(node, name, None)
            if isinstance(value, BaseModel) and ADOPTION_FIELD in type(value).model_fields:
                def replace(new: BaseModel, _parent: BaseModel = node, _name: str = name) -> None:
                    setattr(_parent, _name, new)

                yield replace, value
            yield from iter_adoption_slots(value)
        for value in (node.model_extra or {}).values():
            yield from iter_adoption_slots(value)
    elif isinstance(node, (list, tuple)):
        for index, item in enumerate(node):
            if isinstance(item, BaseModel) and ADOPTION_FIELD in type(item).model_fields:
                def replace(new: BaseModel, _items: list = node, _i: int = index) -> None:
                    _items[_i] = new

                yield replace, item
            else:
                yield from iter_adoption_slots(item)


def iter_adoption_entries(node: object):
    """遍历一份资产，交出其中**真有 `adoption` 这一格**的条目。

    为什么以模型树为准，而不是"看 json 里有 id 就算一条"：带 `id` 的对象远不止条目类
    （`CharacterCategory` 这类子对象也有 id，2026-11-03 之前大纲的 `Act`/`PlotThread` 同样），
    按 id 扫会把它们一起圈进来 —— 写侧会把"agent 加了一条情节线"误判成"新建了一条未标定的条目"。
    模型树里哪里有这一格，射程就只到哪里，不多不少。

    射程的那条判据（`ADOPTION_FIELD in model_fields`）住在上面的 `iter_adoption_slots`，
    这里只是把它投影成"只要条目、不要坐标"，所以两条永远不会各认一个地方。

    这条遍历**只有一份**，两个消费者共用它：
    · `assets.adoption_flip_reason` —— 写侧防线（agent 不许自批）；
    · `api/endpoints/bible_adoption` —— 交付面（作者给某一条打标 / 定夺一条改法）。
    """
    for _replace, entry in iter_adoption_slots(node):
        yield entry


def find_adoption_entry(model: object, entry_id: str):
    """按 id 找到那一条**带采纳态的条目**；找不到 → None。

    id 在同一格里应当是唯一的（`fill.py` 的 `by_id` 也按这个前提索引）。真出现重名重 id，
    这里取第一个 —— 打标是作者的显式动作，不是我们替他猜哪一条。
    """
    found = find_adoption_slot(model, entry_id)
    return found[1] if found else None


def find_adoption_slot(model: object, entry_id: str):
    """同上，但交出 `(换回去的方法, 条目)` —— 需要把整条替换掉的动作用它。"""
    for replace, entry in iter_adoption_slots(model):
        if getattr(entry, "id", None) == entry_id:
            return replace, entry
    return None


# ==================== 「待采纳的改法」（作者点头之前不算数） ====================

#: 条目上"AI 提了一条改法、作者还没点头"那一格的字段名。**唯一产地**同 `ADOPTION_FIELD`：
#: `fill.SYSTEM_FIELDS`（agent 从条目级入口传这一格算没传）、作者那扇门（套用/丢弃）、
#: 界面读侧都引它，不许各处再拼一遍 `"proposed_edit"` 字面量。
PROPOSED_EDIT_FIELD = "proposed_edit"


class ProposedEdit(AssetModel):
    """一条**待采纳的改法**：AI 想改作者已经填过的那几格，先把改法寄存在条目上。

    三条形状是要它的全部理由，少一条就不该存在：

    · **原文照常生效。** 这一格不改条目本身，作者与 agent 读到的仍是作者那一版；
      只有作者点「采纳这一改法」，`patch` 才被套进条目、这一格随之清空。
      ⇒ 「作者不采纳就是无效设定」在这一格上是**结构性的**，不靠任何一处记得去过滤它。
    · **它有轮次坐标。** `session_id` + `turn_seq` 是这一格与 `adoption` 唯一的实质差别：
      设定层以前答不出"这是哪一轮提的"，所以也答不出"这一轮提的要不要一起丢掉"
      （`docs/creation-scenarios.md` §6.9 把撤回往后放，缺的就是这把坐标）。
    · **它是建议，不是第二条内容。** `patch` 只装字段名 → 想改成的值；
      身份字段与系统登记的字段进不来（判据在 `fill.py`），所以它**永远不可能**
      把一条待批的条目变成已采纳 —— 那是自批的后门，与这一格存在的前提相反。
    """

    patch: Dict[str, Any] = Field(default_factory=dict, description="字段名 → 想改成的值")
    note: str = Field(default="", description="为什么提这一改法（给作者看的一句话）")
    by: str = Field(default="agent", description="谁提的（今天只有 agent 这条路会写它）")
    session_id: Optional[str] = Field(default=None, description="哪一次会话提的")
    turn_seq: Optional[int] = Field(default=None, description="会话里第几轮提的")
    at: datetime = Field(default_factory=datetime.now, description="提出时刻")

    def display(self) -> str:
        """给界面与回执用的那句人话：改哪几格。"""
        return "、".join(sorted(self.patch)) if self.patch else "（空的改法）"


_PROPOSED_EDIT_DESC = (
    "待采纳的改法（AI 提的）：None=没人提过；有值=作者还没点头，"
    "点头之前条目内容一个字都没变、agent 读到的仍是作者那一版"
)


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
    · **卡片名存 `label`，不存 `title`**：身份仍然是 `id`（`fill.identity_field` 的顺位是
      name→title→id，多一个 `title` 就等于把身份改成标题 ⇒ 两条事件同名时 agent 的 fill
      找错条、防撞名误判 —— 作者那本书里「清场夜」「坠舰」真的被用过两次以上）。
      `label` 只是一个**显示名**，空着由界面给一句"未命名"占位 —— **不回落成 `id`**：
      `ev_003` 这种号只有代码用，作者拿它做不了任何事，还会把"这一场讲什么"挤掉。
      它改得动、也不动身份。
    · **不存章号，也不存章节区间**：章号是**显示顺序的投影**（台账第 10 格 ⬛：无 validator、
      无消费者核对）。绑章那一案 2026-11-24 落地时也只绑**身份**：`chapters` 存
      `chapter_00042` 这种规范标识（0 / 1 / N 个），"第几章"永远由 `chapters.json` 的
      顺序现算，不在这里落一格。
    """

    id: str = Field(..., description="这一步的身份，稳定短名（如 ev_003）；agent 建的要作者打标")
    label: str = Field(
        default="",
        description="卡片名：作者自己起的短标题（空着界面上画「未命名」占位，不拿 id 顶替）",
    )
    chapters: List[str] = Field(
        default_factory=list,
        description="写进哪几章：标签式 0/1/N 个，元素必须是规范章身份（chapter_00042）。"
                    "空 = 没有记录（老书没标过），**不等于还没写**；不存「第3章」这种显示号",
    )
    groups: List[str] = Field(
        default_factory=list,
        description="这场戏属于哪几个分组（阶段/卷）——**标签式：0 个、1 个或多个都行**",
    )
    threads: List[str] = Field(
        default_factory=list,
        description="这场戏落在哪几条线上（人物弧/矛盾/伏笔）——**标签式：0 个、1 个或多个都行**",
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

    @field_validator("chapters")
    @classmethod
    def _canonical_chapters(cls, values: List[str]) -> List[str]:
        """章节引用只收**规范身份**。写「第3章」或 `chapter_3` 一律拒。

        为什么不在这里"顺手归一"：顺序号（第3章）与身份号（chapter_00042）在删过章的书里
        不相等（实测《第九条》：作者嘴里的"第3章"是 `chapter_00014`）。猜一次的代价是
        把这一场挂到一个**这本里不存在**的章上，而且读起来完全正常。
        显示名由消费方拿 `chapters.json` 现算，存储里不出现。
        """
        from app.services.chapter.chapter_identity import format_id, parse_id

        out: List[str] = []
        for raw in values:
            text = str(raw or "").strip()
            if not text:
                continue
            no = parse_id(text)
            if no is None or format_id(no) != text:
                raise ValueError(
                    f"章节引用要用规范身份（如 chapter_00042），收到 {text!r}；"
                    "不要写「第3章」这种显示号，也不要写 chapter_3"
                )
            if text not in out:
                out.append(text)
        return out

    # 元数据
    source: DataSource = Field(default=DataSource.USER, description="数据来源")
    adoption: Optional[AdoptionState] = Field(default=None, description=_ADOPTION_DESC)
    proposed_edit: Optional[ProposedEdit] = Field(
        default=None, description=_PROPOSED_EDIT_DESC)
    created_at: datetime = Field(default_factory=datetime.now, description="创建时间")
    updated_at: datetime = Field(default_factory=datetime.now, description="更新时间")


class Group(AssetModel):
    """一个**分组**（阶段 / 卷）：作者自定义的命名归类，带一格方向（目标）与一格欠条（押）。

    「第一卷」「高潮部分」「主线」都是分组，作者自己起名 —— 卷只是分组的一种用法。
    分组**不改变事件的排布**（不是容器、不是泳道），只是贴在节点上的一个色签。

    相比 v2 的卷，这里刻意**砍掉**了「核心矛盾 / 情绪弧线 / 人物弧线」三格 ——
    它们本质是「跨节点的轨迹」，v3 里是一等实体 `Thread`（线），不再是分组的格子。

    · `goal` 目标 —— 这一卷/阶段要达成什么（方向）。
    · `bet` 押 —— 这一段**读者在等什么**（欠条的正面，spec §十三 业务单元的公因子）。

    为什么是这两格而不是"押 / 爆 / 果"三格：六型（玄幻·悬疑·权谋·女频·无限流·都市）拆完
    之后「押·爆·果」全同，但**「爆」与「果」能从成员场现算**（哪场标了爽感、那场的 `happen`
    就是果），只有「押」是**这一段自己许下的诺**，盘上任何一处都没有它。所以 §十三 定形
    「本体总账先只加 1 格」；将来真要加，是在这两格**旁边再挂一格**，不是推翻这套形状。
    ⚠️ 「果」不许顺手补成第三格 —— 加了它就得维护它与成员场的一致性，那是把投影当事实存。

    ⚠️ `bet` **不会被搬去线**（与当初被搬走的「核心矛盾 / 情绪弧线 / 人物弧线」不同）：
    那三样是跨段的轨迹，而「押」是这一段自己的属性 —— 搬走它，段就没有账可对，
    P6 那三条对账边（`emotion_beat`↔`core_emotion` 等）当场失去左边。
    「债」因此**不建第五张表**：它是 `Group.bet` + 事件的 `hook_out`/`foreshadow` +
    账本 `story_state.foreshadowing` 三处的**投影读法**（§十三 红线）。

    ⚠️ 分组**没有软上限**，也没有"必须恰好属于一个"的约束 —— 作者定形「不限制可能更好」。
    """

    id: str = Field(..., description="分组的身份（事件的 groups 引它）")
    name: str = Field(..., description="分组名。这一格的条目身份认它 ⇒ 同名两个分组会被防撞名拒下")
    color: Optional[str] = Field(default=None, description="分组的颜色（画布色签；null = 自动分配）")
    goal: str = Field(default="", description="目标：这一卷/阶段要达成什么（方向）")
    bet: str = Field(default="", description="押：这一段读者在等什么（欠条正面；「果」不加格，理由见类注释）")
    # 元数据
    source: DataSource = Field(default=DataSource.USER, description="数据来源")
    adoption: Optional[AdoptionState] = Field(default=None, description=_ADOPTION_DESC)
    proposed_edit: Optional[ProposedEdit] = Field(
        default=None, description=_PROPOSED_EDIT_DESC)
    created_at: datetime = Field(default_factory=datetime.now, description="创建时间")
    updated_at: datetime = Field(default_factory=datetime.now, description="更新时间")


class Thread(AssetModel):
    """一条**线**：跨节点的变化轨迹（人物弧线 / 剧情弧线 / 情绪弧线 / 核心矛盾 / 伏笔）。

    线的本质是「某样东西随主线推进如何变化」，它**贯穿若干事件**（`OutlineEvent.threads`
    标签式归属），而**不存自己的顺序** —— 线的先后就是这些事件在主线上的先后。

    人物弧线、核心矛盾、伏笔，区别只是名字和颜色，数据结构一样 —— 这正是一等公民
    该有的形状：让作者自己命名，语义作者定。
    """

    id: str = Field(..., description="线的身份（事件的 threads 引它）")
    name: str = Field(..., description="线名（主角弧线 / 主线矛盾 / 伏笔A / 任何）")
    color: Optional[str] = Field(default=None, description="线的颜色（画布弧线；null = 自动分配）")
    # 元数据
    source: DataSource = Field(default=DataSource.USER, description="数据来源")
    adoption: Optional[AdoptionState] = Field(default=None, description=_ADOPTION_DESC)
    proposed_edit: Optional[ProposedEdit] = Field(
        default=None, description=_PROPOSED_EDIT_DESC)
    created_at: datetime = Field(default_factory=datetime.now, description="创建时间")
    updated_at: datetime = Field(default_factory=datetime.now, description="更新时间")


class Edge(AssetModel):
    """一条**因果边**：`from_id` 这场戏引出 / 导致了 `to_id` 那场戏。

    允许**分叉**（一场戏多条出边）和**合入**（多场戏指向同一场），但图必须**无环**（DAG）。

    · `main` —— 这条边是不是**主线**（读者读的顺序）。`main: true` 的边整体要构成
      **单一路径**（每个事件至多一个主线后继 / 前驱），这样主线顺序唯一确定；
      支线边自由分叉 / 合入。这一条是网文「读者只能按顺序读」的约束落点。
    """

    id: str = Field(..., description="边的身份，稳定短名（如 e_001）")
    from_id: str = Field(..., description="起点事件 id（这场戏）")
    to_id: str = Field(..., description="终点事件 id（被引出的那场戏）")
    main: bool = Field(default=False, description="是不是主线边（主线边整体构成单一路径）")
    # 元数据
    source: DataSource = Field(default=DataSource.USER, description="数据来源")
    created_at: datetime = Field(default_factory=datetime.now, description="创建时间")
    updated_at: datetime = Field(default_factory=datetime.now, description="更新时间")


class Outline(AssetModel):
    """大纲 = **一张因果图（events + edges）+ 分组（groups）+ 线（threads）**。四张列表。

    2026-11-04 第 3 刀换本体（v3）。v2 是「一条事件队列 + 一张卷平表」，叙事顺序 = 列表顺序、
    归属 = 卷标签；作者要的是**自由图**（分叉 / 合入 / 树形分支）+ **自定义分组**（不是泳道，
    卷只是分组的一种）。四层：
    · `events` 节点 = 一场戏（九格内容不变）；
    · `edges` 边 = 因果（`from_id` 引出 `to_id`），`main` 边构成**主线单一路径**（读者读的顺序）；
    · `groups` 分组 = 阶段/卷（作者自定义命名 + 目标），贴色签、不排布；
    · `threads` 线 = 人物弧/矛盾/伏笔等跨节点的轨迹，顺序 = 主线顺序。
    设计见 `docs/outline-v3-spec.md`。

    2026-11-03 第 2 刀换过一次本体：原来三层 `Volume → Arc → PlotPoint` 连同两个别名
    （`Act` / `PlotThread`）整条撤掉、不做兼容。那次的依据和"读不懂就指名"的纪律
    仍然成立，只是形状又前进了一版。

    换形之后**读不懂就是读不懂**：对不上 schema 的旧文件会在 `_read_partition` 当场判
    `AuthorAssetUnreadable` 并指名缺哪几格，不"尽力读出能读的"（见 `outline_view.py`）。

    ⚠️ `version` 这一格**没有任何代码读**（现跑：`app/` 里读到 `.version` 的四处全是
    `prompt_registry` 那个同名而无关的类）。留着的唯一理由是它与另外四格资产同构
    （五份 JSON 都有这一格），而"顺手统一五格"不属本刀射程。它不是闸门、不是判据，
    改它不改变任何行为 —— 所以把它当"形状版本"来读的人会被误导，这句话得写在这儿。
    """
    version: str = Field(default="3.0.0", description="形状记号（无人读，理由见类注释）")
    updated_at: datetime = Field(default_factory=datetime.now, description="更新时间")
    updated_by: DataSource = Field(default=DataSource.USER, description="更新者")

    events: List[OutlineEvent] = Field(
        default_factory=list, description="事件节点（一场戏；叙事顺序由 edges 的主线边决定，不再是列表顺序）")
    edges: List[Edge] = Field(
        default_factory=list, description="因果边（from_id 引出 to_id；main 边构成主线单一路径）")
    groups: List[Group] = Field(
        default_factory=list, description="分组（阶段/卷；作者自定义命名 + 目标）")
    threads: List[Thread] = Field(
        default_factory=list, description="线（人物弧/矛盾/伏笔等跨节点的轨迹）")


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
    role: str = Field(
        default="",
        description="角色身份：主角 / 主要 / 配角 / 龙套。空 = 未标注。"
        "一本书至多一个「主角」——那条不变量由 `author_marks_role`（作者面）与"
        "`protagonist_overload`（agent 面）一起守，两个写口都读这一份名单",
    )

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
    proposed_edit: Optional[ProposedEdit] = Field(
        default=None, description=_PROPOSED_EDIT_DESC)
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
    proposed_edit: Optional[ProposedEdit] = Field(
        default=None, description=_PROPOSED_EDIT_DESC)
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
    proposed_edit: Optional[ProposedEdit] = Field(
        default=None, description=_PROPOSED_EDIT_DESC)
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
    proposed_edit: Optional[ProposedEdit] = Field(
        default=None, description=_PROPOSED_EDIT_DESC)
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
    proposed_edit: Optional[ProposedEdit] = Field(
        default=None, description=_PROPOSED_EDIT_DESC)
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
    proposed_edit: Optional[ProposedEdit] = Field(
        default=None, description=_PROPOSED_EDIT_DESC)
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
    proposed_edit: Optional[ProposedEdit] = Field(
        default=None, description=_PROPOSED_EDIT_DESC)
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
