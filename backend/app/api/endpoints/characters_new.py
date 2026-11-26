"""
角色 API 端点（世界圣经版）

使用世界圣经文件存储（.novelai/world_bible/characters.json）。
"角色出现在哪些章节"来自条目的 origin_chapters（采纳 L1 候选时写入的出处），
不再另起一套提及扫描。

手填的角色关系也存在角色条目里（char.relationships，有向：本条目 → target）。
它是图谱上 origin=user 的那批边的唯一来源；以前另有一套 SQL 表
（character_relationships）承载同样的事实，图谱读不到它、面板写不进圣经，
两条线各自空转，已整体删除。
"""

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from pydantic import BaseModel
from datetime import datetime
import uuid

from app.api.deps import get_current_user, TokenUser
from app.core.entitlements import require_feature
from app.schemas.base import ApiResponse
from app.services.world_bible import WorldBibleManager
from app.services.world_bible.models import (
    PROPOSED_EDIT_FIELD,
    Character,
    CharacterCategory,
    CharacterRelationship,
    DataSource,
    adopt_on_author_edit,
    author_marks_role,
    proposal_to_api,
    relationship_defects,
)
from app.services.project.project_context import project_context
from app.core.logging_config import get_logger

logger = get_logger(__name__)

router = APIRouter()


# ==================== Request Models ====================

class CharacterCreateRequest(BaseModel):
    """创建角色请求"""
    name: str
    category_id: Optional[str] = None
    description: Optional[str] = None


# ==================== 工具函数 ====================

def _get_wb():
    """获取世界圣经实例（使用当前打开的项目）"""
    project_path = project_context.get_project_path()
    if not project_path:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="未打开项目",
        )
    return WorldBibleManager.get_instance(project_path)


#: 角色身份的四个档位与"至多一个主角"那条不变量同住 `world_bible/models.py`
#: （`CHARACTER_ROLES` / `author_marks_role`）——这条路有两个写口，规则不能只住端点。

#: 状态词汇的旧写法 → 盘上统一的那三个。早期 agent 写 active/inactive/dead，
#: 而面板曾按 Alive/Deceased/Missing 下拉；两套并存时同一个角色在不同入口显示不同答案。
_STATUS_CANON = {
    "Alive": "active",
    "alive": "active",
    "Deceased": "dead",
    "deceased": "dead",
    "Missing": "missing",
    "missing": "missing",
}


def _status_text(value: str) -> str:
    return _STATUS_CANON.get(value or "", value or "")


def _char_to_list_item(char: Character) -> dict:
    """将 Character 转换为列表项格式（匹配 CharacterListItem）"""
    return {
        "id": char.id,
        "name": char.name,
        "category_id": char.category_id,
        "description": char.description,
        "personality": char.personality.description,
        "background": char.background.summary,
        "appearance": char.appearance,
        "other": char.other,
        "role": char.role,
        "character_status": _status_text(char.current_state.status),
        "created_at": char.created_at.isoformat() if char.created_at else None,
        "updated_at": char.updated_at.isoformat() if char.updated_at else None,
        # 采纳态。矛盾/伏笔/设定三格直接把模型 `.dict()` 交出去，这一格是手写的投影 ——
        # 不补这一行就成了"五格里有一格说不出哪几条还没打标"，而面板正是要靠它画那个标记。
        "adoption": char.adoption.value if char.adoption else None,
        # 同一条理由的第二格（v1.28）：这一条上挂着待采纳的改法吗？序列化只有
        # `models.proposal_to_api` 一个家，五格都调它，不各自拼一份。
        PROPOSED_EDIT_FIELD: proposal_to_api(char),
    }


def _char_to_detail(char: Character) -> dict:
    """将 Character 转换为详情格式（匹配 CharacterDetail）"""
    return {
        "id": char.id,
        "name": char.name,
        "category_id": char.category_id,
        "description": char.description,
        "personality": char.personality.description,
        "background": char.background.summary,
        "appearance": char.appearance,
        "other": char.other,
        "role": char.role,
        "status": _status_text(char.current_state.status),
        "relationships": [
            {"target": r.target, "type": r.type, "description": r.description}
            for r in char.relationships
        ],
        "created_at": char.created_at.isoformat() if char.created_at else None,
        "updated_at": char.updated_at.isoformat() if char.updated_at else None,
        "adoption": char.adoption.value if char.adoption else None,
        PROPOSED_EDIT_FIELD: proposal_to_api(char),
    }


# ==================== 默认分类（幂等自愈） ====================

# 一本书在还没有任何分类时应当有的默认分类。名字与顺序在这里**只写一份**。
DEFAULT_CHARACTER_CATEGORIES = (
    ("主要角色", 1),
    ("次要角色", 2),
)


def _ensure_default_categories(wb) -> bool:
    """让角色分类满足不变量：**至少两条默认分类，且不出现同名重复**。

    幂等：跑多少次结果都一样；只有真的改动了数据才返回 True（调用方据此决定要不要落盘）。

    为什么这件事归后端：默认分类是"这本书的数据该长什么样"，属于数据不变量，不是界面的事。
    它原先由前端在**读数据的副作用**里补种，于是 React StrictMode 的双挂载（以及当时
    "切走即卸载"的面板重挂载）各补了一对，重复被永久写进 characters.json、再也去不掉。
    同类的设定分类从不出错，正是因为那边后端每次**读时现算**、从不落盘（见 settings.py）。
    角色分类是可编辑的真实数据，所以这里用"读时自愈"而不是"纯投影"：
    补种 + 合并同名，一次跑完就稳定，之后每次都是空操作。
    """
    cats = wb.characters.categories
    changed = False

    # 1) 同名只留最早的一条，把挂在被丢弃 id 上的角色改挂到保留的那条
    keeper_by_name: dict[str, CharacterCategory] = {}
    dropped_to_kept: dict[str, str] = {}
    survivors: List[CharacterCategory] = []
    for cat in sorted(cats, key=lambda c: (c.order, c.created_at)):
        keeper = keeper_by_name.get(cat.name)
        if keeper is None:
            keeper_by_name[cat.name] = cat
            survivors.append(cat)
        else:
            dropped_to_kept[cat.id] = keeper.id

    if dropped_to_kept:
        for char in wb.characters.characters:
            if char.category_id in dropped_to_kept:
                char.category_id = dropped_to_kept[char.category_id]
        changed = True

    # 2) 一条都没有才补默认；id 固定，所以重跑不会长第二份
    if not survivors:
        survivors = [
            CharacterCategory(id=f"cat_default_{order}", name=name, order=order)
            for name, order in DEFAULT_CHARACTER_CATEGORIES
        ]
        changed = True

    if changed:
        wb.characters.categories = survivors
    return changed


# ==================== 分类接口 ====================

@router.get("/categories/list")
async def list_categories(
    current_user: TokenUser = Depends(get_current_user),
    _: None = Depends(require_feature("角色与设定管理")),
):
    """获取角色分类列表（读时自愈：补齐默认分类、合并同名重复）"""
    try:
        wb = _get_wb()
        if _ensure_default_categories(wb):
            wb.save_module("characters")
        cats = wb.characters.categories
        return ApiResponse(
            success=True,
            data=[
                {
                    "id": c.id,
                    "name": c.name,
                    "order": c.order,
                    "created_at": c.created_at.isoformat() if c.created_at else None,
                    "updated_at": c.updated_at.isoformat() if c.updated_at else None,
                }
                for c in sorted(cats, key=lambda x: x.order)
            ]
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取分类列表失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/categories/create")
async def create_category(
    name: str = Query(...),
    order: Optional[int] = Query(None),
    current_user: TokenUser = Depends(get_current_user),
    _: None = Depends(require_feature("角色与设定管理")),
):
    """创建角色分类（同名幂等：已存在则原样返回，不产生第二条）"""
    try:
        wb = _get_wb()
        if _ensure_default_categories(wb):
            wb.save_module("characters")
        cats = wb.characters.categories
        existing = next((c for c in cats if c.name == name), None)
        if existing is not None:
            return ApiResponse(
                success=True,
                message="该分类已存在",
                data={"id": existing.id, "name": existing.name, "order": existing.order},
            )
        new_order = order if order is not None else (len(cats) + 1)
        cat = CharacterCategory(
            id=f"cat_{uuid.uuid4().hex[:8]}",
            name=name,
            order=new_order,
            created_at=datetime.now(),
            updated_at=datetime.now(),
        )
        cats.append(cat)
        wb.save_module("characters")
        return ApiResponse(
            success=True,
            message="创建分类成功",
            data={"id": cat.id, "name": cat.name, "order": cat.order}
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"创建分类失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/categories/{category_id}")
async def update_category(
    category_id: str,
    name: str = Query(...),
    current_user: TokenUser = Depends(get_current_user),
    _: None = Depends(require_feature("角色与设定管理")),
):
    """更新角色分类名称"""
    try:
        wb = _get_wb()
        cat = next((c for c in wb.characters.categories if c.id == category_id), None)
        if not cat:
            raise HTTPException(status_code=404, detail="分类不存在")
        cat.name = name
        cat.updated_at = datetime.now()
        wb.save_module("characters")
        return ApiResponse(success=True, message="更新分类成功")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新分类失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/categories/{category_id}")
async def delete_category(
    category_id: str,
    current_user: TokenUser = Depends(get_current_user),
    _: None = Depends(require_feature("角色与设定管理")),
):
    """删除角色分类"""
    try:
        wb = _get_wb()
        cat = next((c for c in wb.characters.categories if c.id == category_id), None)
        if not cat:
            raise HTTPException(status_code=404, detail="分类不存在")
        wb.characters.categories.remove(cat)
        wb.save_module("characters")
        return ApiResponse(success=True, message="删除分类成功")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除分类失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ==================== 角色接口 ====================

@router.get("/list")
async def list_characters(
    current_user: TokenUser = Depends(get_current_user),
    _: None = Depends(require_feature("角色与设定管理")),
):
    """获取角色列表

    ⚠️ 分区读不懂时不交一份空列表了事：`WorldBibleManager` 对 `AuthorAssetUnreadable`
    的处置是"给一个空模型"，于是坏掉的 characters.json 与"这本书还没有角色"在数字上
    完全一样，面板会理直气壮地念出"还没有创建角色"。数据是安全的（写侧 `save_module`
    会 409 拦住），但那一句话是假的，而且要等作者自己动手才暴露。
    判据只有一个产地：`storage.read_error`（与常驻地基段 `readiness.py` 同一个）。
    """
    try:
        wb = _get_wb()
        chars = wb.characters.characters
        unreadable = wb.storage.read_error("characters")
        return ApiResponse(
            success=True,
            data={
                "items": [_char_to_list_item(c) for c in chars],
                "total": len(chars),
                "unreadable": unreadable.reason if unreadable else "",
            }
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取角色列表失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/create")
async def create_character(
    request: CharacterCreateRequest,
    current_user: TokenUser = Depends(get_current_user),
    _: None = Depends(require_feature("角色与设定管理")),
):
    """创建角色"""
    try:
        wb = _get_wb()

        char = Character(
            id=f"char_{uuid.uuid4().hex[:8]}",
            name=request.name,
            category_id=request.category_id,
            description=request.description,
            source=DataSource.USER,
            created_at=datetime.now(),
            updated_at=datetime.now(),
        )
        wb.characters.characters.append(char)
        wb.save_module("characters")

        logger.info(f"创建角色成功: {request.name}")
        return ApiResponse(
            success=True,
            message="创建角色成功",
            data={"id": char.id, "name": char.name}
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"创建角色失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


#: 状态那一格的两个别名（前端叫 `status`，盘上与旧接口叫 `character_status`）。
#: 名单只在这里写一次：`_character_cell` 与"要不要过 `_STATUS_CANON`"都读它。
_STATUS_FIELDS = ("status", "character_status")


def _adoption_text(char: Character) -> Optional[str]:
    """这一条的采纳态（与 `_char_to_list_item` 交出去的那一格同一个形状）。"""
    return char.adoption.value if char.adoption else None


def _character_cell(char: Character, siblings: list, field: str):
    """作者面这一格**现在是什么**、**新的往哪儿写**：`(现在, 写入)`；不认得的字段 → None。

    读与写必须来自同一张表：这个端点要先问一句"这次真的改了字吗"（空保存不许落盘、
    也不许翻采纳态），若"读哪一格"另写一支 if/elif，两支迟早有一支漏掉某个字段名 ——
    漏的方向是"没改也当成改了"，也就是凭空替作者表态。

    `role` 的写入是 `author_marks_role`：四档名单与"至多一个主角"那条不变量都不住在
    这里（见 `models.py`）。这条路有两个写口（作者面 / agent 面），规则只写在一支等于没守。
    """
    if field == "name":
        return char.name, lambda v: setattr(char, "name", v)
    if field == "description":
        return char.description, lambda v: setattr(char, "description", v)
    if field == "personality":
        return char.personality.description, lambda v: setattr(char.personality, "description", v)
    if field == "background":
        return char.background.summary, lambda v: setattr(char.background, "summary", v)
    if field == "appearance":
        return char.appearance, lambda v: setattr(char, "appearance", v)
    if field == "other":
        return char.other, lambda v: setattr(char, "other", v)
    if field == "role":
        return char.role, lambda v: author_marks_role(siblings, char, v)
    if field in _STATUS_FIELDS:
        return char.current_state.status, lambda v: setattr(char.current_state, "status", v)
    return None


@router.patch("/{character_id}/field")
async def update_character_field(
    character_id: str,
    field: str = Query(...),
    value: str = Query(...),
    current_user: TokenUser = Depends(get_current_user),
    _: None = Depends(require_feature("角色与设定管理")),
):
    """更新角色单个字段（自动保存）"""
    try:
        wb = _get_wb()
        char = next((c for c in wb.characters.characters if c.id == character_id), None)
        if not char:
            raise HTTPException(status_code=404, detail="角色不存在")

        cell = _character_cell(char, wb.characters.characters, field)
        if cell is None:
            logger.warning(f"未知字段: {field}")
            raise HTTPException(
                status_code=400,
                detail=f"角色没有「{field}」这一格，面板能改的是：名称 / 简介 / 性格 / "
                       "背景 / 外貌 / 其他 / 身份 / 状态")

        now, write = cell
        want = _STATUS_CANON.get(value, value) if field in _STATUS_FIELDS else value
        if want == now:
            # 一个字没变 ⇒ 不落盘、也不表态。详情里那几格是**失焦即存**，
            # 作者点一下输入框再走开就会发一次空保存：放行等于凭空多落一份基线、
            # 多一个版本，并替他翻一次采纳态（`conflicts_new` 同一格理由）。
            return ApiResponse(
                success=True,
                message="没有需要保存的改动",
                data={"adoption": _adoption_text(char), "flipped": False, "notice": ""},
            )

        try:
            write(want)
        except ValueError as e:
            # 名单越界（`models.normalize_character_role` 抛的那句，里面已列着四档）
            raise HTTPException(status_code=400, detail=str(e))

        # 手改即表态（判据本体 `models.adopt_on_author_edit`）：这一条如果正躺在
        # `pending`（agent 读不到），作者刚亲手写的这些字就是他的表态。
        flipped = adopt_on_author_edit(char)
        char.updated_at = datetime.now()

        # 改名**不会**把别人写给 ta 的关系一起换掉：那一格里存的是一个名字字符串，
        # 旧名字当场变成一个没档案的 ghost（对方那一页还挂着这条关系，
        # `read_relationships` 却查不到这个人）。这里刻意不自动改：全链没有一处能确定
        # 旧名字在别人嘴里指的是谁（同名、别名、正文里的称呼都会跟着错），替他改
        # 就是替他编设定 —— 但这件事必须说出来，面板上那句"会自动更新提及关系"是假话。
        notice = ""
        if field == "name":
            orphaned = sum(1 for other in wb.characters.characters if other is not char
                           for r in other.relationships if (r.target or "").strip() == now)
            if orphaned:
                notice = (f"另有 {orphaned} 条别人写的关系还指着「{now}」，"
                          "那些不会跟着改名，要去对方那一页的关系表里自己改。")

        wb.save_module("characters")

        message = "保存成功"
        if flipped:
            # 不说这一句，作者改完看见行上还挂着「待批」，而盘上已经是已采纳 ——
            # 界面与盘各说一套（同 `conflicts_new` 里那一处）。
            message = "保存成功：这一条你亲手改过，已按你的改动采纳，agent 读得到它"
        if notice:
            message = f"{message}。{notice}"
        return ApiResponse(
            success=True,
            message=message,
            data={"adoption": _adoption_text(char), "flipped": flipped, "notice": notice},
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新字段失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ==================== 手填角色关系 ====================

class RelationshipItem(BaseModel):
    """一条角色关系：对方名字 + 关系词 + 说明。

    关系词直接写中文（师徒 / 知己 / 敌对），图上就照这个字面标注。
    以前 SQL 表把它拆成"英文类型 + 中文标签"两栏，两栏不一致时没人说得清
    该信哪个，现在只留一个词。
    """
    target: str
    type: str
    description: str = ""


class RelationshipsRequest(BaseModel):
    """整份覆盖某个角色的关系列表（面板就是"改完这张表再存"的用法）"""
    items: List[RelationshipItem]


@router.get("/relationships/list")
async def list_relationships(
    current_user: TokenUser = Depends(get_current_user),
    _: None = Depends(require_feature("角色与设定管理")),
):
    """全书手填的角色关系（一张平表：谁 → 谁 · 关系词）。

    边挂在"拥有这条关系的角色"上，所以 source 给 id + 名字；
    target 只是一个名字（与写入时的字段同名）—— 对方可以还没建档
    （"陆沉的姐姐是白砚"），那种关系照样是设定事实。

    ⚠️ 登记一句实话：**全仓今天零读者**。关系图谱界面已随 `a527207d0` 下线
    （"graph 上 origin=user 的那批边"这个读者随之消失），投影现在直接读角色条目
    （`relationship_tools._user_edges`），角色面板读的是单条 `GET /characters/{id}`。
    留着它是因为这是这张表**唯一的整表读口**（与那个整表写口成对），删掉等于
    让下一个要列表的人自己去拼 N 次单条读。要真删，先删配对的测试。
    """
    try:
        wb = _get_wb()
        items = [
            {
                "source_id": char.id,
                "source_name": char.name,
                "target": rel.target,
                "type": rel.type,
                "description": rel.description,
            }
            for char in wb.characters.characters
            for rel in char.relationships
        ]
        return ApiResponse(success=True, data={"items": items, "total": len(items)})
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取角色关系列表失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/{character_id}/relationships")
async def save_character_relationships(
    character_id: str,
    request: RelationshipsRequest,
    current_user: TokenUser = Depends(get_current_user),
    _: None = Depends(require_feature("角色与设定管理")),
):
    """整份覆盖一个角色的手填关系（自动保存）

    四条判据（没写对方 / 自己当自己的关系对象 / 没写关系词 / 重复）不住在这里，
    住在 `models.relationship_defects` —— 这张表还有一个写口是 agent 的
    `edit_world_bible`（`fill.py` 里那道闸），规则只写在端点这一支等于没守。
    """
    try:
        wb = _get_wb()
        char = next((c for c in wb.characters.characters if c.id == character_id), None)
        if not char:
            raise HTTPException(status_code=404, detail="角色不存在")

        items = [
            CharacterRelationship(
                target=rel.target.strip(),
                # 这里**不**再补一个 `or "关系"`：那个词不是作者写的，
                # 补上去就成了盘上多出一条从没发生过的设定（图上会标成"关系"）。
                type=rel.type.strip(),
                description=rel.description.strip(),
            )
            for rel in request.items
        ]
        defects = relationship_defects(char, items)
        if defects:
            raise HTTPException(status_code=400, detail="；".join(defects))

        shape = [(r.target, r.type, r.description) for r in items]
        if [(r.target, r.type, r.description) for r in char.relationships] == shape:
            # 整份覆盖 = 一次 PUT，内容一字没变时它不是一次改动：
            # 放行会多落一份基线、多一个版本，并凭空翻一次采纳态（同 `update_character_field`）。
            return ApiResponse(
                success=True,
                message="没有需要保存的改动",
                data={"total": len(items), "adoption": _adoption_text(char), "flipped": False},
            )

        char.relationships = items
        char.updated_at = datetime.now()
        # 手改即表态：关系表是作者一格一格敲出来的，这一条如果还躺在 `pending`，
        # 那些字就是他的表态（判据本体 `models.adopt_on_author_edit`）。
        flipped = adopt_on_author_edit(char)
        wb.save_module("characters")

        logger.info(
            f"✅ 角色 {char.name} 的手填关系已保存：{len(items)} 条"
            + (" 手改即表态：pending → approved" if flipped else "")
        )
        message = "角色关系已保存"
        if flipped:
            message = "角色关系已保存：这一条你亲手改过，已按你的改动采纳，agent 读得到它"
        return ApiResponse(
            success=True,
            message=message,
            data={"total": len(items), "adoption": _adoption_text(char), "flipped": flipped},
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"保存角色关系失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{character_id}/chapters")
async def get_character_chapters(
    character_id: str,
    current_user: TokenUser = Depends(get_current_user),
    _: None = Depends(require_feature("角色与设定管理")),
):
    """角色出现的章节：直接读条目的 origin_chapters（采纳候选时写入的出处）。

    章节被删掉时按身份取不到就跳过，不编造条目。
    """
    try:
        wb = _get_wb()
        char = next((c for c in wb.characters.characters if c.id == character_id), None)
        if not char:
            raise HTTPException(status_code=404, detail="角色不存在")

        from app.services.chapter.chapter_index import ChapterIndex

        index = ChapterIndex(project_context.get_project_path())
        items = []
        for chapter_no in sorted(char.origin_chapters):
            entry = index.by_no(chapter_no)
            if entry is None:
                continue
            items.append({"id": entry.chapter_id, "title": entry.title, "order": entry.order})

        return ApiResponse(success=True, data={"items": items, "total": len(items)})
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取角色提及章节失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{character_id}")
async def get_character(
    character_id: str,
    current_user: TokenUser = Depends(get_current_user),
    _: None = Depends(require_feature("角色与设定管理")),
):
    """获取角色详情"""
    try:
        wb = _get_wb()
        char = next((c for c in wb.characters.characters if c.id == character_id), None)
        if not char:
            raise HTTPException(status_code=404, detail="角色不存在")
        return ApiResponse(success=True, data=_char_to_detail(char))
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取角色详情失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/{character_id}")
async def delete_character(
    character_id: str,
    current_user: TokenUser = Depends(get_current_user),
    _: None = Depends(require_feature("角色与设定管理")),
):
    """删除角色"""
    try:
        wb = _get_wb()
        char = next((c for c in wb.characters.characters if c.id == character_id), None)
        if not char:
            raise HTTPException(status_code=404, detail="角色不存在")
        wb.characters.characters.remove(char)
        wb.save_module("characters")
        logger.info(f"删除角色成功: {char.name}")
        return ApiResponse(success=True, message="删除角色成功")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除角色失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))
