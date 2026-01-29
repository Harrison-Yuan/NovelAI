"""
World Bible 上下文工具

提供续写创作所需的 World Bible 上下文信息
"""

from typing import Optional
from app.tools.decorators import tool
from app.tools.base import ToolResult
from app.services.project.project_context import project_context
from app.services.world_bible import WorldBibleStore
from app.core.logging_config import get_logger

logger = get_logger(__name__)


@tool(
    name="get_world_bible_context",
    description="获取 World Bible 续写上下文。包含文风特征、主要人物、活跃伏笔、冲突等信息，用于保持续写的一致性。",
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
            "description": "是否包含主要人物信息",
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
            "description": "是否包含时间线概要",
            "required": False
        },
        {
            "name": "max_characters",
            "type": "integer",
            "description": "返回的主要人物数量上限",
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
    """获取 World Bible 续写上下文"""
    
    try:
        # 检查项目是否打开
        if not project_context.is_project_open():
            return ToolResult(
                success=False,
                error="请先打开一个作品项目"
            )
        
        project_path = project_context.get_project_path()
        work_name = project_context.get_work_name() or project_path.name
        
        logger.info(f"📚 获取 World Bible 上下文: {work_name}")
        
        # 加载 World Bible
        store = WorldBibleStore(str(project_path))
        wb = store.load()
        
        # 构建上下文
        context_parts = []
        data = {}
        
        # 1. 作品基本信息
        context_parts.append(f"## 作品：{work_name}")
        if wb.meta.latest_chapter:
            context_parts.append(f"- 最新章节：第{wb.meta.latest_chapter}章")
        
        # 2. 文风特征
        if include_style and wb.style:
            style = wb.style
            style_lines = ["", "## 文风特征"]
            
            # 🔥 Style 包含嵌套的 features 字段
            features = style.features if hasattr(style, 'features') else style
            
            if hasattr(features, 'pov') and features.pov:
                style_lines.append(f"- 叙事视角：{features.pov}")
            if hasattr(features, 'perspective') and features.perspective:
                style_lines.append(f"- 人称：{features.perspective}")
            if hasattr(features, 'tone') and features.tone:
                style_lines.append(f"- 语气：{features.tone}")
            if hasattr(features, 'pace') and features.pace:
                style_lines.append(f"- 节奏：{features.pace}")
            if hasattr(features, 'focus') and features.focus:
                style_lines.append(f"- 叙事焦点：{', '.join(features.focus) if isinstance(features.focus, list) else features.focus}")
            if hasattr(features, 'sentence_style') and features.sentence_style:
                style_lines.append(f"- 句式风格：{features.sentence_style}")
            
            context_parts.extend(style_lines)
            data["style"] = style.model_dump() if hasattr(style, "model_dump") else {}
        
        # 3. 主要人物
        if include_characters and wb.entities and wb.entities.items:
            # 🔥 修复：使用 wb.entities.items
            persons = [e for e in wb.entities.items if e.type == "Person"]
            sorted_persons = sorted(persons, key=lambda x: x.appearances, reverse=True)
            top_persons = sorted_persons[:max_characters]
            
            if top_persons:
                char_lines = ["", f"## 主要人物（前{len(top_persons)}位）"]
                for p in top_persons:
                    # 🔥 修复：Entity 没有 role 字段
                    char_lines.append(f"- **{p.name}**：{p.description or '无描述'}")
                
                context_parts.extend(char_lines)
                data["characters"] = [p.model_dump() for p in top_persons]
        
        # 4. 活跃伏笔
        if include_hooks and wb.foreshadowing and wb.foreshadowing.items:
            # 🔥 修复：使用 foreshadowing.items 而不是 hooks.open_loops
            active_hooks = [h for h in wb.foreshadowing.items if h.status == "Active"]
            
            if active_hooks:
                hook_lines = ["", f"## 活跃伏笔（{len(active_hooks)}个）"]
                for h in active_hooks[:10]:
                    planted_at = f"第{h.planted_at_chapter}章" if h.planted_at_chapter else "未知"
                    hook_lines.append(f"- {h.desc}（埋于{planted_at}）")
                
                context_parts.extend(hook_lines)
                data["hooks"] = [h.model_dump() for h in active_hooks[:10]]
        
        # 5. 活跃冲突
        if include_conflicts and wb.conflicts and wb.conflicts.items:
            # 🔥 修复：使用 conflicts.items
            active_conflicts = [c for c in wb.conflicts.items if c.status == "Active"]
            
            if active_conflicts:
                conflict_lines = ["", f"## 活跃冲突（{len(active_conflicts)}个）"]
                for c in active_conflicts[:5]:
                    participants = "、".join(c.participants) if c.participants else "未知"
                    conflict_lines.append(f"- [{c.type}] {c.desc}（{participants}）")
                
                context_parts.extend(conflict_lines)
                data["conflicts"] = [c.model_dump() for c in active_conflicts[:5]]
        
        # 6. 时间线概要
        if include_timeline and wb.timeline:
            timeline = wb.timeline
            
            if timeline.book_summary:
                context_parts.append("")
                context_parts.append("## 故事概要")
                context_parts.append(timeline.book_summary[:500])
            
            if timeline.arcs:
                arc_lines = ["", f"## 剧情弧（{len(timeline.arcs)}个）"]
                for arc in timeline.arcs[:5]:
                    arc_lines.append(f"- {arc.name}：{arc.description or '无描述'}")
                context_parts.extend(arc_lines)
                data["arcs"] = [a.model_dump() for a in timeline.arcs[:5]]
        
        # 组装结果
        context_text = "\n".join(context_parts)
        
        logger.info(f"✅ World Bible 上下文生成完成: {len(context_text)} 字符")
        
        return ToolResult(
            success=True,
            data={
                "context": context_text,
                "project_path": str(project_path),
                "work_name": work_name,
                **data
            },
            message=f"📚 获取到 World Bible 上下文（{len(context_text)} 字符）",
            extractable_values={
                "WORLD_BIBLE_CONTEXT": context_text,
                "WORK_NAME": work_name
            }
        )
    
    except Exception as e:
        logger.error(f"❌ 获取 World Bible 上下文失败: {e}", exc_info=True)
        return ToolResult(
            success=False,
            error=f"获取 World Bible 上下文失败: {str(e)}"
        )
