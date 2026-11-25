"""大纲 API 端点（使用世界圣经）

这一格今天的写路是**三条**，各管一面：

· 写（作者面·条目级）：`POST /api/outline/entry` —— 画布上那一次动作落回**那一条那一格**
  （2026-11-03 作者要「可编辑的画布」时补的通路，判据住 `world_bible/outline_edit.py`）
· 写（作者面·整份）：`PUT /api/outline`
· 写（agent 面）：`edit_world_bible(module="outline", collection="events"/"volumes")`
  —— 条目级、只补空格、新建一律待打标（2026-11-03 作者撤掉了"先不开大纲"的禁令）

读路两条：

· 读（作者面）：`GET /api/outline` → 交读侧读数（**全部**条目，带采纳态，他要照着它批）
· 读（agent 面）：不走 HTTP，走常驻注入段 `outline_context_section`（只念已采纳的那几条）

外加模板只读端点（`/templates`、`/templates/{id}`）与一条套用端点
（`POST /templates/{id}/apply`，仅空大纲可写）：前两条读的是静态
`app/data/outline_templates.json`，与 `outline.json` **无关**。

⚠️ 名字撞车这件事在这只文件里发生过三次，读代码的人容易串：
① `app/models/__init__.py::Outline` 是**数据库表 `outlines`** 那个 ORM 类，
   今天没有活写入方（最后一个写它的模板导入端点已随这次改造下线，见 N10）；
② `app/schemas/outline.py` 是另一套零消费者的形状（L0-4 待删）；
③ 这里的 `Outline` 才是 `.novelai/world_bible/outline.json` 那一份。
"""

from typing import Any, Dict, Optional
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, status, Query
from pydantic import BaseModel, Field

from app.api.deps import get_current_user, TokenUser
from app.core.entitlements import require_feature
from app.core.exceptions import AuthorAssetUnreadable, unreadable_refusal
from app.schemas.base import ApiResponse
from app.services.world_bible import WorldBibleManager
from app.services.world_bible.models import Outline, find_adoption_entry
from app.services.world_bible.outline_edit import (
    ENTRY_ACTIONS, OutlineEditError, apply_outline_edit, collections,
)
from app.services.world_bible.outline_view import project_outline, read_outline_view
from app.core.logging_config import get_logger

logger = get_logger(__name__)

router = APIRouter()


# ==================== API Endpoints ====================

@router.get("")
async def get_outline(
    project_path: str = Query(..., description="项目路径"),
    current_user: TokenUser = Depends(get_current_user),
    _: None = Depends(require_feature("大纲管理与模板导入")),
):
    """获取大纲 —— 交的是**读侧读数**（`outline_view`），不是模型 `.dict()`。

    ⚠️ 这里以前是 `wb.outline.dict()`。而 `manager._load` 在读不懂盘上那一份时
    交回的是**一份空模型**（只落一行 warning）⇒ 作者真书实测 `GET /api/outline`
    答 `volumes: []`，而盘上是 6 卷 9136 字符 —— **"我们没读进来"被演成了"作者没写"**，
    面板据此画空态并劝他"点新建篇章开始规划"（N47）。

    现在交的是**作者面**那一面：`events` / `volumes` 两条列表全交，每格带
    `label`（中文名从后端出，前端不许再拼一份）与 `adoption`，所以 agent 建的、
    作者还没采纳的那几条**在这里看得见**（他正是照着这一份去批）。
    另有三格让界面能说真话：`exists` / `parsable` / `unknown_keys` ——
    "没有这份文件"、"有但读不懂（并指名哪一条缺哪一格）"、"有字但系统没格子放"
    从此长得不一样。
    """
    try:
        from app.services.world_bible.outline_view import read_outline_view

        data = read_outline_view(Path(project_path)).to_api()
        return ApiResponse(success=True, data=data)
    except Exception as e:
        logger.error(f"获取大纲失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e),
        )


@router.put("")
async def update_outline(
    project_path: str = Query(..., description="项目路径"),
    outline_data: dict = ...,
    current_user: TokenUser = Depends(get_current_user),
    _: None = Depends(require_feature("大纲管理与模板导入")),
):
    """整份写大纲（作者面唯一的写口）。形状由 `Outline` 校验，必填缺了就是 400/500。

    ⚠️ 三条边界要说清，免得这一口被读成"谁都能盖写"：
    · 它**不绕过**三道防线 —— 落盘走 `save_module`，读不懂 409、陈旧副本 409、
      覆盖前落基线，都在那一步里（判据 `test_the_guard_asks_the_disk_not_the_instance`
      钉的就是"实例从没读过也要拦"这一种）。
    · 模型外的键这里**不拒**（`extra='allow'`：作者书里已有的键不许被吃掉，那是第 0 刀
      付过账的立场）。不拒 ≠ 无声：下一次 `GET` 会把它们逐格列在 `unknown_keys` 里，
      面板与注入段都念它。**agent 那一条口恰恰相反**，`edit_world_bible` 走
      `_reject_invented_keys` 当场拒收 —— 两面各按各自的信任级校验，不是一条口子两种行为。
    · 请求体没有 pydantic 形状声明（`outline_data: dict`）是**既有事实**，本刀不动它：
      它要能整份盖写，就得收下一份完整的对象再由模型判；把 schema 写在这里等于第二套形状。
    """
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))

        # 更新整个大纲
        wb._outline = Outline(**outline_data)

        # 保存
        wb.save_module("outline")

        logger.info("更新大纲成功")

        return ApiResponse(
            success=True,
            message="更新大纲成功"
        )
    except HTTPException:
        # 陈旧副本那一次拒绝（409）必须原样回到作者面前，不许被下面那条揉成 500 ——
        # "服务器内部错误"会让人以为可以再试一次，而它真正要说的是"先刷新"。
        raise
    except Exception as e:
        logger.error(f"更新大纲失败: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )


# ==================== 作者面·条目级（画布那一次动作的家）====================


class OutlineEntryRequest(BaseModel):
    """对大纲里**某一条**做一件事。形状与 agent 面那条同词汇表
    （`collection` 点名 events/volumes、`action` 点名动作），免得模型与人各学一套。"""

    collection: str = Field(..., description="哪一格：events（事件队列）还是 volumes（卷的平表）")
    action: str = Field(..., description=f"{'、'.join(ENTRY_ACTIONS)}")
    entry_id: Optional[str] = Field(
        default=None, description="哪一条（create 不用给，编号由后端起）")
    fields: Dict[str, Any] = Field(
        default_factory=dict, description="改哪几格、写成什么（只收模型里声明过的格）")
    to_index: Optional[int] = Field(
        default=None,
        description="create=插进队列的第几位；move=挪到第几位。"
                    "**列表位置就是叙事顺序**，这里没有 order 字段可写（见 `outline_edit`）")


@router.post("/entry")
async def edit_outline_entry(
    body: OutlineEntryRequest,
    project_path: str = Query(..., description="项目路径"),
    current_user: TokenUser = Depends(get_current_user),
    _: None = Depends(require_feature("大纲管理与模板导入")),
):
    """作者在画布上动一条大纲条目：新建 / 改格 / 删掉 / 挪位置。

    判据**不住这里**（`services/world_bible/outline_edit.py` 是唯一产地）——
    这一层只做参数形状、落盘通路、把回执说回人话。三条边界与 `bible_adoption.py` 同形：

    · **落盘走 `save_module`**：读不懂 409、陈旧副本 409、覆盖前落基线一道都不在这里实现。
      `AuthorAssetOutOfDate` 直接冒出去（它本身就是 409），揉成 500 会让作者以为可以再点一次。
    · **`adoption` 不归这条路**：那一格只有 `POST /api/bible/entry/adoption` 那一枚按钮能翻。
      这里收到它就报错并指路 —— 两处都能改，「待批」就有了两个家。
    · **展示层的东西进不来**：节点坐标、折叠态、缩放不是模型里的格，`_reject_invented`
      那一族当场拒。这是「别把投影当事实存」的写侧闸门。
    """
    try:
        wb = WorldBibleManager.get_instance(Path(project_path))
        report = apply_outline_edit(
            wb,
            collection=body.collection,
            action=body.action,
            entry_id=body.entry_id,
            fields=body.fields,
            to_index=body.to_index,
        )
    except OutlineEditError as e:
        # 作者看得见的拒绝必须带上是哪一条哪一格（400，不是 500：这不是服务器坏了）
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=e.reason)

    # 落盘（三道防线都在这一步里；异常原样冒出去）
    wb.save_module("outline")

    entry = find_adoption_entry(wb.outline, report.entry_id) if report.entry_id else None
    adoption = getattr(entry, "adoption", None) if entry is not None else None
    logger.info(f"作者改大纲条目: {report.collection}/{report.entry_id} —— {report.summary()}")
    return ApiResponse(
        success=True,
        message=report.summary(),
        data={
            "collection": report.collection,
            "action": report.action,
            "entry_id": report.entry_id,
            "written": report.written,
            "unlinked": report.unlinked,
            "index": report.index,
            "shifted": report.shifted,
            # 这两格以回执为准，前端不许假定"我送什么回来什么"（与打标那条同一立场）
            "adoption": adoption.value if adoption is not None else None,
            "source": getattr(entry, "source", None) if entry is not None else None,
            "collections": sorted(collections()),
        },
    )


# ==================== 篇章 / 情节点子路由：**已整条撤除**（2026-11-03）====================
#
# 这里原来有六条路由（`POST/PUT/DELETE /arcs`、`POST/PUT/DELETE /plot-points`）与
# 四个请求模型，服务的是三层树 `Volume → Arc → PlotPoint`。本体换成「一条事件队列 +
# 一张卷的平表」之后 `arcs` / `plot_points` 两个键在盘上根本不存在，这六条无从落笔
# ⇒ 整条撤，**不留兼容壳**（作者定形「旧大纲清理丢弃，不做兼容直接使用新版本」）。
#
# 撤之前先量过谁因此在失去东西（§二十二 那条律）：
# · 前端 `world-bible.api.ts` 里对应的六只方法**实测零读者**（全仓调 `outlineApi` 的
#   只有 `OutlinePanel` 的 `getOutline`）⇒ 那六只一并摘掉，不留指向不存在通路的壳；
# · agent 从来不走 HTTP 这条路 —— 它写这一格走 `edit_world_bible`（同一刀刚为大纲开门）；
# · ⚠️ 顺带说一句旧形状的真话：`POST /arcs` 要求 `volume_id` 指向一卷已存在的卷，
#   而 REST **从来没有建卷端点** ⇒ 一本 `volumes: []` 的书只能经"整份 PUT"起笔。
#   这条不对称当时没有任何判据抓住、也没人报 —— 这就是"六条路由里五条半是半死的"的形状。
#
# 为什么**不**顺手做条目级 REST（`POST /events` 之类）：面板这一刀仍是只读，
# 先做出六条没人调的写路由，长出来的就是今天这批零读者影子 —— 那不是功能，是下一口的债。
# 等作者在面板上要逐条改事件时，那一条路连同它的判据一起补，别提前铺。
#
# ⚠️ **同日稍后这段话兑现了**：作者定形「展示层面…以灵活的画布或者类似可编辑的思维导图形式展示」
# ⇒ 面板要逐条改事件了，于是那条路（上面 `POST /api/outline/entry`）**连同它的判据
# （`world_bible/outline_edit.py` + `tests/test_outline_entry_edit.py`）一起补上**，
# 而不是提前铺。⚠️ 但补的是**一条**条目级通路、不是当年那六条三层子路由的形状：
# 它按 `collection` 点名 events/volumes（与 agent 面同一套词汇），没有 `arcs`/`plot-points`
# 那种"层级当路径"的复活。原话留在这儿是因为它记的是**次序纪律**（先有人调，再铺路），
# 不是"永远不许铺"。


# ==================== 模板管理 ====================

@router.get("/templates")
async def get_outline_templates(
    category: Optional[str] = Query(None, description="分类过滤"),
    _: None = Depends(require_feature("大纲管理与模板导入")),
):
    """获取大纲模板列表"""
    try:
        from app.services.local_template_service import LocalTemplateService
        
        service = LocalTemplateService()
        templates = service.get_all_templates(category=category)
        
        # 只返回前端需要的摘要字段
        items = []
        for t in templates:
            canvas = t.get("canvas")
            items.append({
                "id": t.get("id"),
                "name": t.get("title", ""),
                "title": t.get("title", ""),
                "category": t.get("category", ""),
                "description": t.get("description") or "",
                "tags": t.get("tags") or [],
                # 有没有推导好的画布数据：列表据此说"可套用"，而不是让作者点进去才发现是空的
                "hasCanvas": bool(canvas),
                "eventCount": len((canvas or {}).get("events") or []),
            })
        
        return ApiResponse(success=True, data={"items": items, "total": len(items)})
    except Exception as e:
        logger.error(f"获取模板列表失败: {e}")
        raise HTTPException(500, str(e))


@router.get("/templates/{template_id}")
async def get_outline_template_detail(
    template_id: str,
    _: None = Depends(require_feature("大纲管理与模板导入")),
):
    """获取单个大纲模板详情"""
    try:
        from app.services.local_template_service import LocalTemplateService
        
        service = LocalTemplateService()
        template = service.get_template_by_id(template_id)
        
        if not template:
            raise HTTPException(404, f"模板不存在: {template_id}")
        
        # 🔥 前端期望 camelCase 字段名（JSON 文件是 snake_case）
        data = dict(template)
        data["name"] = data.get("title", "")
        data["usageCount"] = data.pop("usage_count", data.get("usageCount", 0))

        # 画布模板：`canvas` 是模型形状（套用时原样写进 outline.json），
        # `view` 是同一份数据的只读投影（界面直接照着画，不另拼格子名）。
        canvas = template.get("canvas")
        data["hasCanvas"] = bool(canvas)
        if canvas:
            data["canvas"] = canvas
            data["view"] = project_outline(canvas).to_api()

        return ApiResponse(success=True, data=data)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取模板详情失败: {e}")
        raise HTTPException(500, str(e))


@router.post("/templates/{template_id}/apply")
async def apply_outline_template(
    template_id: str,
    project_path: str = Query(..., description="项目路径"),
    replace_structure: bool = Query(
        False,
        description="没有事件、只剩分组/线时是否允许替换这套骨架；有事件时永远拒绝",
    ),
    current_user: TokenUser = Depends(get_current_user),
    _: None = Depends(require_feature("大纲管理与模板导入")),
):
    """把模板的画布数据套进当前作品的大纲。

    两道边界：

    · **有事件就永远不写** —— 事件是作者的故事内容，一次"顺手套个模板"整份盖掉，
      是这一格最贵的失败。
    · **没有事件、但有分组/线**（例如刚套过一个结构模板又删光了事件）时，
      必须由调用方显式 `replace_structure=true` 才写；否则 409 并把还剩什么说清楚。
      模板套用是整份替换，不是合并 —— 不确认就替换，等于替作者删掉他的分组/线。

    写入照旧走 `save_module` —— 读不懂 409、陈旧副本 409、覆盖前落基线都在那一步里。
    """
    try:
        from app.services.local_template_service import LocalTemplateService

        template = LocalTemplateService().get_template_by_id(template_id)
        if not template:
            raise HTTPException(404, f"模板不存在: {template_id}")

        canvas = template.get("canvas")
        if not canvas:
            raise HTTPException(
                status_code=400,
                detail="这个模板还没有画布数据（目前只对开头/细纲两类做了推导），不能套用。",
            )

        wb = WorldBibleManager.get_instance(Path(project_path))
        try:
            current = wb.outline
        except AuthorAssetUnreadable as e:
            # 读不懂就不许写：拿一份模板盖掉一份我们没读懂的文件，等于替作者清空它
            raise unreadable_refusal("outline", e)

        # 判据取**读侧那一份投影**，不取 `current` 那四张列表：`Outline` 是 `extra='allow'`，
        # 盘上只有"模型没格子放"的内容（旧那本的 `volumes`/`logline`/`theme`、agent 自创的形状）
        # 时四张列表全空 —— 按列表判"空"会把那份内容整份盖掉，而画布头部此刻正对作者念
        # "它们确实写在盘上、一个字都没被改"。`has_anything` 就是为了不许演空而立的。
        #
        # ⚠️ 这里**不另立一道"读不懂就不许写"**：那一档的事实只有一个产地
        # （`world_bible/storage.py` 记下 read_error），拒绝的话也只有一个产地
        # （`manager.save_module` 走 `unreadable_refusal`）。这一格读到投影只为判"空不空"，
        # 读到读不懂时由下面那次 `save_module` 当场拦下（与本函数 docstring 那句一致）。
        view = read_outline_view(Path(project_path))

        if current.events:
            raise HTTPException(
                status_code=409,
                detail=f"《{template.get('title', '')}》没有套用：这本书还有 "
                       f"{len(current.events)} 场事件。模板只会用在一份还没有事件的大纲上，"
                       "已有故事内容不会被覆盖。",
            )

        leftover = (
            f"{len(current.groups)} 个分组、{len(current.threads)} 条线"
            f"、{len(current.edges)} 条边"
        )
        if view.unknown_keys:
            names = "、".join(key for key, _ in view.unknown_keys[:6])
            leftover += f"，另有 {len(view.unknown_keys)} 处系统里没有格子放的内容（{names}）"
        if view.has_anything and not replace_structure:
            raise HTTPException(
                status_code=409,
                detail=f"《{template.get('title', '')}》没有套用：这本书已经没有事件，"
                       f"但还留着 {leftover}。套用模板会把这套骨架整份替换掉；"
                       "确认要替换就重试（replace_structure=true）。",
            )

        wb._outline = Outline(**canvas)
        wb.save_module("outline")

        logger.info(f"已套用大纲模板: {template_id} -> {project_path}")
        return ApiResponse(
            success=True,
            message=f"已套用《{template.get('title', '')}》",
            data={
                "event_count": len(canvas.get("events") or []),
                "group_count": len(canvas.get("groups") or []),
                "thread_count": len(canvas.get("threads") or []),
            },
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"套用模板失败: {e}")
        raise HTTPException(500, f"套用模板失败: {e}")
