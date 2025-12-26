"""
章节详细信息查询工具
一站式获取章节所有信息，包括基本信息、内容摘要、人物、事件、关系
"""

import json
from typing import Optional
from pathlib import Path
from pydantic import BaseModel, Field, validator

from app.tools.decorators import tool
from app.tools.base import ToolResult
from app.core.logging_config import get_logger
from app.core.paths import PROJECTS_ROOT
from app.services.summary.l1_index_store import L1IndexStore

logger = get_logger(__name__)


class GetChapterDetailInput(BaseModel):
    """章节详情查询参数 Schema"""
    
    work_id: str = Field(
        ...,
        description="作品ID",
        min_length=1
    )
    
    chapter_order: Optional[int] = Field(
        None,
        description="第几章（如 2 表示第二章，与 chapter_id 二选一）",
        ge=1,
        example=2
    )
    
    chapter_id: Optional[str] = Field(
        None,
        description="章节ID（如 'chapter_001'，与 chapter_order 二选一）",
        min_length=1
    )
    
    include_content: bool = Field(
        True,
        description="是否包含内容摘要"
    )
    
    include_entities: bool = Field(
        True,
        description="是否包含人物信息"
    )
    
    include_events: bool = Field(
        True,
        description="是否包含事件序列"
    )
    
    include_relations: bool = Field(
        True,
        description="是否包含关系信息"
    )
    
    @validator('chapter_id')
    def validate_chapter_reference(cls, v, values):
        """验证必须提供 chapter_order 或 chapter_id 之一"""
        chapter_order = values.get('chapter_order')
        
        # 如果两个都没提供，抛出错误
        if not chapter_order and not v:
            raise ValueError('必须提供 chapter_order 或 chapter_id 之一')
        
        # 如果两个都提供了，优先使用 chapter_id
        if chapter_order and v:
            logger.warning(f"同时提供了 chapter_order 和 chapter_id，将使用 chapter_id: {v}")
        
        return v
    
    class Config:
        schema_extra = {
            "examples": [
                {
                    "work_id": "my_novel",
                    "chapter_order": 2,
                    "include_content": True,
                    "include_entities": True,
                    "include_events": True,
                    "include_relations": True
                },
                {
                    "work_id": "my_novel",
                    "chapter_id": "chapter_001",
                    "include_content": True
                }
            ]
        }


@tool(
    name="get_chapter_detail",
    description="""一站式获取章节详细信息（推荐用于\"第X章讲了什么\"类查询）

**核心优势**：
- 一次调用获取所有信息（vs 传统需要5个工具调用）
- 支持按章节顺序查询（\"第2章\"）
- 自动从本地项目目录读取数据
- 使用 L1 索引（tree_data + graph_data）

**包含信息**：
- 📖 章节基本信息（标题、字数等）
- 📝 内容摘要（L1 索引的 detailed_summary）
- 👥 出现人物（L1 索引的 entities）
- ⚡ 主要事件（L1 索引的 events）
- 🔗 人物关系（L1 索引的 relations）

**使用场景**：
- \"第二章讲了什么\"
- \"查看第三章的详细信息\"
- \"第一章有哪些人物和事件\"

**查询方式**（二选一）：
1. chapter_order: 第几章（如 2 表示第二章）
2. chapter_id: 章节ID（如 'chapter_001'）

**示例**：
- get_chapter_detail(work_id=\"my_novel\", chapter_order=2)
- get_chapter_detail(work_id=\"my_novel\", chapter_id=\"chapter_001\", include_content=True, include_entities=False)
""",
    category="chapter"
)
async def get_chapter_detail(
    work_id: str,
    chapter_order: Optional[int] = None,
    chapter_id: Optional[str] = None,
    include_content: bool = True,
    include_entities: bool = True,
    include_events: bool = True,
    include_relations: bool = True,
    **kwargs
) -> ToolResult:
    """
    一站式获取章节详细信息
    
    参数会通过 GetChapterDetailInput 进行 Pydantic 验证
    """
    try:
        # 使用传入的参数
        logger.info(f"📖 get_chapter_detail 调用参数: work_id={work_id}, chapter_order={chapter_order}, chapter_id={chapter_id}")
        
        # Pydantic 验证
        try:
            input_data = GetChapterDetailInput(
                work_id=work_id,
                chapter_order=chapter_order,
                chapter_id=chapter_id,
                include_content=include_content,
                include_entities=include_entities,
                include_events=include_events,
                include_relations=include_relations
            )
        except Exception as e:
            logger.error(f"❌ 参数验证失败: {e}")
            return ToolResult(
                success=False,
                error=f"参数验证失败: {str(e)}"
            )
        
        # 使用验证后的数据
        work_id = input_data.work_id
        chapter_order = input_data.chapter_order
        chapter_id = input_data.chapter_id
        include_content = input_data.include_content
        include_entities = input_data.include_entities
        include_events = input_data.include_events
        include_relations = input_data.include_relations
        
        logger.info(f"✅ 参数验证通过: work_id={work_id}, chapter_order={chapter_order}, chapter_id={chapter_id}")
        
        # 获取项目路径（从 PROJECTS_ROOT）
        project_path = Path(PROJECTS_ROOT) / work_id
        logger.info(f"📂 项目路径: {project_path}")
        
        # 检查项目是否存在
        if not project_path.exists():
            return ToolResult(
                success=False,
                error=f"项目不存在: {project_path}"
            )
        
        # Step 1: 定位章节
        if chapter_order is not None:
            # 通过顺序查询：读取 project.json 获取章节列表
            config_path = project_path / ".novelai" / "project.json"
            if not config_path.exists():
                return ToolResult(
                    success=False,
                    error=f"项目配置文件不存在: {config_path}"
                )
            
            with open(config_path, 'r', encoding='utf-8') as f:
                config = json.load(f)
            
            # 从 volumes 中获取所有章节
            all_chapters = []
            for volume in config.get("volumes", []):
                all_chapters.extend(volume.get("chapters", []))
            
            # 找到第 N 章
            if chapter_order > len(all_chapters):
                return ToolResult(
                    success=False,
                    error=f"未找到第 {chapter_order} 章（作品共 {len(all_chapters)} 章）"
                )
            
            chapter_data = all_chapters[chapter_order - 1]
            chapter_id = chapter_data.get("id")
        
        elif chapter_id:
            # 通过 ID 查询：读取 project.json 验证章节存在
            config_path = project_path / ".novelai" / "project.json"
            if not config_path.exists():
                return ToolResult(
                    success=False,
                    error=f"项目配置文件不存在: {config_path}"
                )
            
            with open(config_path, 'r', encoding='utf-8') as f:
                config = json.load(f)
            
            # 查找章节
            chapter_data = None
            for volume in config.get("volumes", []):
                for ch in volume.get("chapters", []):
                    if ch.get("id") == chapter_id:
                        chapter_data = ch
                        break
                if chapter_data:
                    break
            
            if not chapter_data:
                return ToolResult(
                    success=False,
                    error=f"未找到 ID 为 {chapter_id} 的章节"
                )
        
        else:
            return ToolResult(
                success=False,
                error="必须提供 chapter_order 或 chapter_id 之一"
            )
        
        # Step 2: 读取章节文件（基本信息）
        chapter_file = project_path / "chapters" / f"{chapter_id}.txt"
        if not chapter_file.exists():
            return ToolResult(
                success=False,
                error=f"章节文件不存在: {chapter_file}"
            )
        
        with open(chapter_file, 'r', encoding='utf-8') as f:
            chapter_content = f.read()
        
        word_count = len(chapter_content)
        
        # Step 3: 读取 L1 索引数据
        l1_store = L1IndexStore(project_path)
        l1_data = l1_store.get_l1(chapter_id)
        
        if not l1_data:
            return ToolResult(
                success=False,
                error=f"未找到章节 {chapter_id} 的索引数据，请先运行全局索引"
            )
        
        # 提取数据
        metadata = l1_data.get("metadata", {})
        tree_data = l1_data.get("tree_data", {})
        graph_data = l1_data.get("graph_data", {})
        
        # Step 4: 格式化输出
        output_lines = []
        
        # 标题
        chapter_title = metadata.get("chapter_title", chapter_data.get("title", ""))
        output_lines.append(f"# {chapter_title}")
        output_lines.append("")
        
        # 基本信息
        output_lines.append("## 📖 基本信息")
        output_lines.append("")
        output_lines.append(f"- **章节ID**: {chapter_id}")
        output_lines.append(f"- **章节顺序**: 第 {metadata.get('chapter_num', '?')} 章")
        output_lines.append(f"- **字数**: {word_count:,} 字")
        output_lines.append("")
        
        # 内容摘要
        if include_content:
            output_lines.append("## 📝 内容摘要")
            output_lines.append("")
            
            one_line = tree_data.get("one_line_summary", "")
            if one_line:
                output_lines.append(f"**一句话摘要**: {one_line}")
                output_lines.append("")
            
            detailed = tree_data.get("detailed_summary", "")
            if detailed:
                output_lines.append(f"**详细摘要**:")
                output_lines.append(detailed)
                output_lines.append("")
            
            keywords = tree_data.get("keywords", [])
            if keywords:
                output_lines.append(f"**关键词**: {', '.join(keywords)}")
                output_lines.append("")
        
        # 主要事件
        if include_events:
            events = tree_data.get("events", [])
            if events:
                output_lines.append("## ⚡ 主要事件")
                output_lines.append("")
                
                for i, event in enumerate(events, 1):
                    event_type = event.get("type", "")
                    importance = event.get("importance", 0)
                    summary = event.get("summary", "")
                    participants = event.get("participants", [])
                    
                    output_lines.append(f"**{i}. {summary}**")
                    output_lines.append(f"   - 类型: {event_type}")
                    output_lines.append(f"   - 重要性: {importance}/10")
                    if participants:
                        output_lines.append(f"   - 参与者: {', '.join(participants)}")
                    output_lines.append("")
        
        # 出现人物
        if include_entities:
            entities = graph_data.get("entities", [])
            if entities:
                output_lines.append("## 👥 出现人物")
                output_lines.append("")
                
                for i, entity in enumerate(entities, 1):
                    name = entity.get("name", "")
                    role = entity.get("role", "")
                    importance = entity.get("importance", 0)
                    
                    output_lines.append(f"**{i}. {name}**")
                    if role:
                        output_lines.append(f"   - 角色: {role}")
                    output_lines.append(f"   - 重要性: {importance}/10")
                    output_lines.append("")
        
        # 人物关系
        if include_relations:
            relations = graph_data.get("relations", [])
            if relations:
                output_lines.append("## 🔗 人物关系")
                output_lines.append("")
                
                for i, rel in enumerate(relations, 1):
                    source = rel.get("source", "")
                    target = rel.get("target", "")
                    relation_type = rel.get("relation_type", "")
                    sentiment = rel.get("sentiment", 0)
                    
                    output_lines.append(f"**{i}. {source} → {target}**")
                    output_lines.append(f"   - 关系: {relation_type}")
                    output_lines.append(f"   - 情感倾向: {sentiment:.2f}")
                    output_lines.append("")
        
        formatted_output = "\n".join(output_lines)
        
        logger.info(f"✅ 章节详细信息获取成功: {chapter_title}")
        
        return ToolResult(
            success=True,
            data={
                "chapter_id": chapter_id,
                "title": chapter_title,
                "word_count": word_count,
                "chapter_num": metadata.get("chapter_num"),
                "one_line_summary": tree_data.get("one_line_summary"),
                "detailed_summary": tree_data.get("detailed_summary"),
                "keywords": tree_data.get("keywords", []),
                "events": tree_data.get("events", []),
                "entities": graph_data.get("entities", []),
                "relations": graph_data.get("relations", [])
            },
            message=formatted_output
        )
        
    except Exception as e:
        logger.error(f"获取章节详细信息失败: {e}", exc_info=True)
        return ToolResult(
            success=False,
            error=f"获取章节详细信息失败: {str(e)}"
        )
