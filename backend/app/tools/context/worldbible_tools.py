"""
World Bible 上下文工具（重构版）

伏笔/冲突 → NovelContextService 直读 L1（实时、无信息损失）
文风       → WB style.json（仍由 WB 持有）
弧摘要    → NovelContextService Ln Store
"""

from typing import Optional
from app.tools.decorators import tool
from app.tools.base import ToolResult
from app.services.project.project_context import project_context
from app.core.logging_config import get_logger

logger = get_logger(__name__)


@tool(
    name="get_world_bible_context",
    description="获取续写所需的全局上下文。包含文风特征、活跃伏笔、冲突、剧情弧摘要等，用于保持续写的一致性。",
    category="context",
    parameters=[
        {
            "name": "include_style",
            "type": "boolean",
            "description": "是否包含文风特征（POV、语气、节奏等）",
            "required": False
        },
        {
            "name": "include_characters",
            "type": "boolean",
            "description": "是否包含主要人物信息（当前从 L1 聚合）",
            "required": False
        },
        {
            "name": "include_hooks",
            "type": "boolean",
            "description": "是否包含活跃伏笔",
            "required": False
        },
        {
            "name": "include_conflicts",
            "type": "boolean",
            "description": "是否包含活跃冲突",
            "required": False
        },
        {
            "name": "include_timeline",
            "type": "boolean",
            "description": "是否包含剧情弧摘要（来自 Ln Store）",
            "required": False
        },
        {
            "name": "max_characters",
            "type": "integer",
            "description": "返回的主要人物伏笔数量上限",
            "required": False
        }
    ]
)
async def get_world_bible_context_tool(
    include_style: bool = True,
    include_characters: bool = True,
    include_hooks: bool = True,
    include_conflicts: bool = True,
    include_timeline: bool = False,
    max_characters: int = 10,
    **kwargs
) -> ToolResult:
    """获取全局续写上下文（L1/Ln 直查 + WB style）"""

    try:
        if not project_context.is_project_open():
            return ToolResult(success=False, error="请先打开一个作品项目")

        from pathlib import Path
        from app.services.summary.novel_context_service import NovelContextService

        project_path = project_context.get_project_path()
        work_name = project_context.get_work_name() or Path(project_path).name

        logger.info(f"📚 获取全局上下文: {work_name}")

        ctx_service = NovelContextService(Path(project_path))
        context_parts = [f"## 作品：{work_name}"]
        data = {}

        # 1. 文风特征（仍读 WB style.json）
        if include_style:
            style = ctx_service.get_style()
            if style:
                style_lines = ["", "## 文风特征"]
                if style.get("pov"):
                    style_lines.append(f"- 叙事视角：{style['pov']}")
                if style.get("perspective"):
                    style_lines.append(f"- 人称：{style['perspective']}")
                if style.get("tone"):
                    style_lines.append(f"- 语气：{style['tone']}")
                if style.get("pace"):
                    style_lines.append(f"- 节奏：{style['pace']}")
                if style.get("sentence_style"):
                    style_lines.append(f"- 句式：{style['sentence_style']}")
                if len(style_lines) > 1:
                    context_parts.extend(style_lines)
                    data["style"] = style

        # 2. 活跃伏笔（L1 直读聚合，替代旧 WB foreshadowing.items）
        if include_hooks:
            hooks = await ctx_service.get_active_hooks()
            if hooks:
                hook_lines = ["", f"## 活跃伏笔（{len(hooks)} 个）"]
                for h in hooks[:10]:
                    planted = f"第{h.planted_at_chapter}章" if h.planted_at_chapter else "未知"
                    hook_lines.append(f"- {h.desc}（埋于{planted}）")
                context_parts.extend(hook_lines)
                data["hooks"] = [{"id": h.id, "desc": h.desc, "planted_at_chapter": h.planted_at_chapter} for h in hooks[:10]]

        # 3. 活跃冲突（L1 直读聚合，替代旧 WB conflicts.items）
        if include_conflicts:
            conflicts = await ctx_service.get_active_conflicts()
            if conflicts:
                conflict_lines = ["", f"## 活跃冲突（{len(conflicts)} 个）"]
                for c in conflicts[:5]:
                    participants = "、".join(c.participants[:3]) if c.participants else "未知"
                    conflict_lines.append(f"- [{c.type}] {c.desc}（{participants}）")
                context_parts.extend(conflict_lines)
                data["conflicts"] = [
                    {"id": c.id, "type": c.type, "desc": c.desc, "participants": c.participants}
                    for c in conflicts[:5]
                ]

        # 4. 剧情弧摘要（Ln Store 直读，替代旧 WB timeline.arcs）
        if include_timeline:
            arcs = await ctx_service.get_arc_summaries(limit=5)
            if arcs:
                arc_lines = ["", f"## 剧情弧（{len(arcs)} 个）"]
                for arc in arcs:
                    arc_lines.append(
                        f"- 第{arc.chapter_start}-{arc.chapter_end}章：{arc.summary[:100]}"
                    )
                context_parts.extend(arc_lines)
                data["arcs"] = [{"unit_id": a.unit_id, "summary": a.summary} for a in arcs]

        # 5. 从 WorldBibleStorage 补充角色名单 + 力量体系（轻量级摘要）
        try:
            from app.services.world_bible.storage import WorldBibleStorage
            wb_storage = WorldBibleStorage(Path(project_path))
            # 角色姓名列表（仅列名，详细档案由 world_bible_characters 负责）
            chars_data = wb_storage.load_characters()
            if chars_data.characters:
                char_names = "、".join(c.name for c in chars_data.characters[:15])
                context_parts.append(f"\n## 已设定角色（共{len(chars_data.characters)}个）\n{char_names}")
                data["wb_character_count"] = len(chars_data.characters)
            # 力量体系名称（仅列名）
            wb_data = wb_storage.load_worldbuilding()
            if wb_data.power_systems:
                ps_names = "、".join(ps.name for ps in wb_data.power_systems[:5])
                context_parts.append(f"\n## 力量体系\n{ps_names}")
        except Exception as _wb_err:
            logger.debug(f"补充 World Bible 摘要失败（非关键）: {_wb_err}")

        # 组装结果
        context_text = "\n".join(context_parts)
        logger.info(f"✅ 全局上下文生成完成: {len(context_text)} 字符")

        return ToolResult(
            success=True,
            data={"context": context_text, "project_path": str(project_path), "work_name": work_name, **data},
            message=f"📚 获取到全局上下文（{len(context_text)} 字符）",
            extractable_values={"WORLD_BIBLE_CONTEXT": context_text, "WORK_NAME": work_name},
        )

    except Exception as e:
        logger.error(f"❌ 获取全局上下文失败: {e}", exc_info=True)
        return ToolResult(success=False, error=f"获取全局上下文失败: {str(e)}")

