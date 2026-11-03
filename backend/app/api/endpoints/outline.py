"""大纲 API 端点（使用世界圣经）

这一格今天只有**两条写路 + 两条读路**，各管一面：

· 读（作者面）：`GET /api/outline` → 交读侧读数（**全部**条目，带采纳态，他要照着它批）
· 读（agent 面）：不走 HTTP，走常驻注入段 `outline_context_section`（只念已采纳的那几条）
· 写（作者面）：`PUT /api/outline` 整份 PUT
· 写（agent 面）：`edit_world_bible(module="outline", collection="events"/"volumes")`
  —— 条目级、只补空格、新建一律待打标（2026-11-03 作者撤掉了"先不开大纲"的禁令）

外加两列模板只读端点（`/templates`、`/templates/{id}`），它们与 `outline.json` **无关**：
读的是静态 `app/data/outline_templates.json`。

⚠️ 名字撞车这件事在这只文件里发生过三次，读代码的人容易串：
① `app/models/__init__.py::Outline` 是**数据库表 `outlines`** 那个 ORM 类，
   写它的是 `outline_import.py`（那条"写了没人读"的账见 N10）；
② `app/schemas/outline.py` 是另一套零消费者的形状（L0-4 待删）；
③ 这里的 `Outline` 才是 `.novelai/world_bible/outline.json` 那一份。
"""

from typing import Optional
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, status, Query

from app.api.deps import get_current_user, TokenUser
from app.core.entitlements import require_feature
from app.schemas.base import ApiResponse
from app.services.world_bible import WorldBibleManager
from app.services.world_bible.models import Outline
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
            items.append({
                "id": t.get("id"),
                "name": t.get("title", ""),
                "title": t.get("title", ""),
                "category": t.get("category", ""),
                "description": t.get("description") or "",
                "tags": t.get("tags") or [],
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
        data["mindMap"] = data.pop("mindmap", data.pop("mindMap", None))
        data["usageCount"] = data.pop("usage_count", data.get("usageCount", 0))
        
        return ApiResponse(success=True, data=data)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取模板详情失败: {e}")
        raise HTTPException(500, str(e))
