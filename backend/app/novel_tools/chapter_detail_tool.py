"""
章节详细信息查询工具
一站式获取章节所有信息，包括基本信息、内容摘要、人物、事件、关系
"""

import json
import re
from typing import Optional
from pathlib import Path
from pydantic import BaseModel, Field, validator

from app.tools.decorators import tool
from app.tools.base import ToolResult
from app.core.logging_config import get_logger
from app.services.project.project_context import project_context
from app.services.summary.l1_index_store import L1IndexStore

logger = get_logger(__name__)


def extract_chapter_number(title: str) -> Optional[int]:
    """
    从章节标题提取序号
    
    支持格式：
    - 第X章
    - 第X话
    - Chapter X
    - X章
    - 序章、楔子等特殊章节返回 0
    
    Args:
        title: 章节标题
        
    Returns:
        章节序号，如果无法提取则返回 None
    """
    if not title:
        return None
    
    # 特殊章节（序章、楔子等）
    special_chapters = ['序章', '楔子', '引子', '序言', '前言', 'prologue']
    for special in special_chapters:
        if special in title.lower():
            return 0
    
    # 正则匹配章节序号
    patterns = [
        r'第(\d+)章',
        r'第(\d+)话',
        r'Chapter\s*(\d+)',
        r'chapter\s*(\d+)',
        r'(\d+)章',
    ]
    
    for pattern in patterns:
        match = re.search(pattern, title, re.IGNORECASE)
        if match:
            return int(match.group(1))
    
    return None



class GetChapterDetailInput(BaseModel):
    """章节详情查询参数 Schema"""
    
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
                    "chapter_order": 2,
                    "include_content": True,
                    "include_entities": True,
                    "include_events": True,
                    "include_relations": True
                },
                {
                    "chapter_id": "chapter_001",
                    "include_content": True
                }
            ]
        }


@tool(
    name="get_chapter_detail",
    description="""一站式获取章节详细信息（推荐用于"第X章讲了什么"类查询）

**核心优势**：
- 一次调用获取所有信息
- 支持按章节顺序查询（"第2章"）
- 自动使用当前打开的项目
- 使用 L1 索引（tree_data + graph_data）

**包含信息**：
- 📖 章节基本信息（标题、字数等）
- 📝 内容摘要（L1 索引的 detailed_summary）
- 👥 出现人物（L1 索引的 entities）
- ⚡ 主要事件（L1 索引的 events）
- 🔗 人物关系（L1 索引的 relations）

**使用场景**：
- "第二章讲了什么"
- "查看第三章的详细信息"
- "第一章有哪些人物和事件"

**查询方式**（二选一）：
1. chapter_order: 第几章（如 2 表示第二章）
2. chapter_id: 章节ID（如 'chapter_001'）

**示例**：
- get_chapter_detail(chapter_order=2)
- get_chapter_detail(chapter_id="chapter_001", include_content=True, include_entities=False)
""",
    category="chapter",
    require_extractable=True  # 🔥 强制要求返回 extractable_values
)
async def get_chapter_detail(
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
    
    自动使用当前打开的项目，参数会通过 GetChapterDetailInput 进行 Pydantic 验证
    """
    try:
        # 使用传入的参数
        logger.info(f"📖 get_chapter_detail 调用参数: chapter_order={chapter_order}, chapter_id={chapter_id}")
        
        # Pydantic 验证
        try:
            input_data = GetChapterDetailInput(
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
        
        # 检查项目是否打开
        if not project_context.is_project_open():
            logger.error("❌ 项目未打开")
            return ToolResult(
                success=False,
                error="未打开项目。请先打开一个项目，然后再查询章节信息。"
            )
        
        # 使用验证后的数据
        chapter_order = input_data.chapter_order
        chapter_id = input_data.chapter_id
        include_content = input_data.include_content
        include_entities = input_data.include_entities
        include_events = input_data.include_events
        include_relations = input_data.include_relations
        
        logger.info(f"✅ 参数验证通过: chapter_order={chapter_order}, chapter_id={chapter_id}")
        
        # 检查项目是否打开（添加详细日志）
        logger.info(f"🔍 检查项目状态...")
        logger.info(f"   project_context 对象: {project_context}")
        logger.info(f"   is_project_open(): {project_context.is_project_open()}")
        
        if not project_context.is_project_open():
            logger.error("❌ 项目未打开")
            logger.error(f"   当前 project_path: {project_context.get_project_path()}")
            logger.error(f"   当前 work_id: {project_context.get_work_id()}")
            return ToolResult(
                success=False,
                error="未打开项目。请先打开一个项目，然后再查询章节信息。"
            )
        
        # 获取当前打开的项目路径
        project_path = project_context.get_project_path()
        work_id = project_context.get_work_id()
        work_name = project_context.get_work_name()
        
        logger.info(f"📂 当前项目: {work_name} (work_id={work_id})")
        logger.info(f"📂 项目路径: {project_path}")
        
        # Step 1: 定位章节
        if chapter_order is not None:
            # 🔥 修改：始终基于章节文件本身排序，不依赖 volumes
            # 直接扫描 chapters/ 目录
            chapters_dir = project_path / "chapters"
            if not chapters_dir.exists():
                return ToolResult(
                    success=False,
                    error=f"章节目录不存在: {chapters_dir}"
                )
            
            # 扫描所有 chapter_*.md 文件
            chapter_files = list(chapters_dir.glob("chapter_*.md"))
            logger.info(f"📁 发现 {len(chapter_files)} 个章节文件")
            
            if not chapter_files:
                return ToolResult(
                    success=False,
                    error="章节目录为空，没有找到任何章节文件"
                )
            
            # 读取所有章节并提取文件名中的序号
            all_chapters = []
            for chapter_file in chapter_files:
                file_id = chapter_file.stem  # 例如: chapter_001
                
                try:
                    # 从文件名提取序号（chapter_001 -> 1）
                    import re
                    match = re.search(r'chapter_(\d+)', file_id)
                    if match:
                        file_num = int(match.group(1))
                    else:
                        # 如果文件名不符合规范，尝试从标题提取
                        with open(chapter_file, 'r', encoding='utf-8') as f:
                            first_line = f.readline().strip()
                            title = first_line[2:].strip() if first_line.startswith('# ') else file_id
                        file_num = extract_chapter_number(title) or 999999
                    
                    # 读取标题
                    with open(chapter_file, 'r', encoding='utf-8') as f:
                        first_line = f.readline().strip()
                        title = first_line[2:].strip() if first_line.startswith('# ') else file_id
                    
                    all_chapters.append({
                        "id": file_id,
                        "title": title,
                        "file_number": file_num  # 🔥 使用文件名序号，不是标题序号
                    })
                except Exception as e:
                    logger.error(f"读取章节文件失败: {chapter_file}, {e}")
                    continue
            
            # 🔥 按文件名序号排序（chapter_001, chapter_002, ...）
            all_chapters.sort(key=lambda x: x["file_number"])
            
            logger.info(f"📋 章节排序结果（前5个）:")
            for i, ch in enumerate(all_chapters[:5], 1):
                logger.info(f"   {i}. {ch['id']} (file_number={ch['file_number']}) - {ch['title']}")
            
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
        # 🔥 支持 .md 和 .txt 两种格式
        chapter_file_md = project_path / "chapters" / f"{chapter_id}.md"
        chapter_file_txt = project_path / "chapters" / f"{chapter_id}.txt"
        
        if chapter_file_md.exists():
            chapter_file = chapter_file_md
        elif chapter_file_txt.exists():
            chapter_file = chapter_file_txt
        else:
            return ToolResult(
                success=False,
                error=f"章节文件不存在: {chapter_file_md} 或 {chapter_file_txt}"
            )
        
        with open(chapter_file, 'r', encoding='utf-8') as f:
            chapter_content = f.read()
        
        word_count = len(chapter_content)
        
        # Step 3: 读取 L1 索引数据
        l1_store = L1IndexStore(project_path)
        l1_data = l1_store.get_l1(chapter_id)
        
        # 🔥 兜底逻辑：如果没有索引，自动进行 L1 提取
        if not l1_data:
            logger.warning(f"⚠️ 未找到章节 {chapter_id} 的索引数据，开始自动提取...")
            
            try:
                # 导入提取器
                from app.services.summary.unified_index_extractor import UnifiedIndexExtractor
                
                # 创建提取器实例
                extractor = UnifiedIndexExtractor(project_path)
                
                # 初始化提取器
                await extractor.initialize()
                
                # 提取章节标题（从文件第一行）
                first_line = chapter_content.split('\n')[0]
                chapter_title = first_line[2:].strip() if first_line.startswith('# ') else chapter_data.get("title", "")
                
                # 从文件名提取章节序号
                import re
                match = re.search(r'chapter_(\d+)', chapter_id)
                chapter_order = int(match.group(1)) if match else 1
                
                logger.info(f"📝 开始提取章节 L1 索引: {chapter_title} (order={chapter_order})")
                
                # 执行 L1 提取（会自动保存到本地）
                l1_data = await extractor.extract_chapter_l1(
                    chapter_id=chapter_id,
                    chapter_text=chapter_content,
                    chapter_title=chapter_title,
                    chapter_order=chapter_order
                )
                
                logger.info(f"✅ L1 索引提取完成并已保存: {chapter_id}")
                
            except Exception as e:
                logger.error(f"❌ L1 索引自动提取失败: {e}", exc_info=True)
                return ToolResult(
                    success=False,
                    error=f"未找到章节 {chapter_id} 的索引数据，且自动提取失败: {str(e)}"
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
        output_lines.append(f"- **作品**: {work_name}")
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
                "work_name": work_name,
                "work_id": work_id,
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
            message=formatted_output,
            extractable_values={
                # 🔥 标注可被后续任务提取的值
                "CHAPTER_ID": chapter_id,
                "CHAPTER_ORDER": metadata.get("chapter_num"),
                "CHAPTER_TITLE": chapter_title,
                "WORD_COUNT": word_count,
                "WORK_ID": work_id,
                "WORK_TITLE": work_name
            }
        )
        
    except Exception as e:
        logger.error(f"获取章节详细信息失败: {e}", exc_info=True)
        return ToolResult(
            success=False,
            error=f"获取章节详细信息失败: {str(e)}"
        )
