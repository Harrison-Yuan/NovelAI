"""
LLM整合器

调用LLM对concepts进行整合：
- 合并语义相似的concepts
- 建立层级关系
- 解决矛盾设定

支持分块处理长文本
"""

import json
from pathlib import Path
from typing import List, Dict, Any, Optional

from app.core.logging_config import get_logger
from app.llm.factory import get_llm_provider
from app.llm.base import Message
from app.services.project.project_context import project_context

logger = get_logger(__name__)

# 每块最大字符数（约6000字，留足够空间给prompt和响应）
CHUNK_MAX_CHARS = 6000


INTEGRATION_PROMPT = """你是一个专业的小说世界观整理专家。请对以下从小说中提取的concepts进行整合：

## 整合任务

1. **合并相似项**：语义相近的concepts合并为一个（如"武者等级"和"武者阶位"）
2. **建立层级**：识别并标注父子关系（如"战将"是"武者"的子级）
3. **解决矛盾**：如果有冲突的描述，以后面章节为准
4. **分类优化**：确保category正确（等级体系/势力/世界观/规则/其他）

## 输入数据

{markdown_input}

## 输出要求

请返回JSON数组，每个元素包含：
- name: 名称（必须）
- category: 分类（等级体系/势力/世界观/规则/其他）
- description: 描述（50字内）
- importance: 重要性1-10
- parent_name: 父级名称（如果有层级关系）
- source_chapters: 来源章节数组

**只返回JSON数组，不要其他内容。**
"""


def get_worldbuilding_dir(project_path: Optional[Path] = None) -> Path:
    """获取worldbuilding目录路径（统一配置）"""
    if project_path is None:
        project_path = project_context.get_project_path()
    
    wb_dir = Path(project_path) / ".novelai" / "worldbuilding"
    wb_dir.mkdir(parents=True, exist_ok=True)
    return wb_dir


def split_markdown_into_chunks(markdown_input: str, max_chars: int = CHUNK_MAX_CHARS) -> List[str]:
    """
    将MD按分类分割成多个块
    
    每个块包含完整的分类section
    """
    lines = markdown_input.split('\n')
    chunks = []
    current_chunk = []
    current_size = 0
    
    for line in lines:
        line_size = len(line) + 1  # +1 for newline
        
        # 如果是新的分类标题，检查是否需要开始新块
        if line.startswith('## ') and current_size + line_size > max_chars and current_chunk:
            chunks.append('\n'.join(current_chunk))
            current_chunk = []
            current_size = 0
        
        current_chunk.append(line)
        current_size += line_size
    
    # 添加最后一块
    if current_chunk:
        chunks.append('\n'.join(current_chunk))
    
    # 如果只有一块但仍然太大，强制分割
    if len(chunks) == 1 and len(chunks[0]) > max_chars:
        chunks = _force_split(chunks[0], max_chars)
    
    return chunks


def _force_split(text: str, max_chars: int) -> List[str]:
    """强制按字符数分割，尽量在行边界分割"""
    lines = text.split('\n')
    chunks = []
    current = []
    current_size = 0
    
    for line in lines:
        if current_size + len(line) > max_chars and current:
            chunks.append('\n'.join(current))
            current = []
            current_size = 0
        current.append(line)
        current_size += len(line) + 1
    
    if current:
        chunks.append('\n'.join(current))
    
    return chunks


async def integrate_concepts_chunk(markdown_input: str, model: str = None) -> List[Dict[str, Any]]:
    """
    调用LLM整合单个块的concepts
    """
    llm = get_llm_provider(model)
    
    messages = [
        Message(role="system", content="你是一个专业的小说世界观整理专家，擅长归纳整理设定。只返回JSON数组。"),
        Message(role="user", content=INTEGRATION_PROMPT.format(markdown_input=markdown_input))
    ]
    
    try:
        response = await llm.chat(messages, temperature=0.3, max_tokens=8192)
        content = response.content
        return _parse_json_response(content)
    except Exception as e:
        logger.error(f"❌ LLM整合块失败: {e}")
        raise


async def integrate_concepts(markdown_input: str, model: str = None) -> List[Dict[str, Any]]:
    """
    调用LLM整合concepts（支持分块处理）
    """
    logger.info("🧠 开始LLM整合concepts...")
    
    # 检查是否需要分块
    if len(markdown_input) <= CHUNK_MAX_CHARS:
        # 单块处理
        result = await integrate_concepts_chunk(markdown_input, model)
        logger.info(f"✅ LLM整合完成，返回 {len(result)} 个concepts")
        return result
    
    # 分块处理
    chunks = split_markdown_into_chunks(markdown_input)
    logger.info(f"📦 输入过长 ({len(markdown_input)} 字符)，分成 {len(chunks)} 个块处理")
    
    all_concepts = []
    for i, chunk in enumerate(chunks):
        logger.info(f"  处理块 {i+1}/{len(chunks)} ({len(chunk)} 字符)...")
        try:
            chunk_result = await integrate_concepts_chunk(chunk, model)
            all_concepts.extend(chunk_result)
            logger.info(f"  ✅ 块 {i+1} 返回 {len(chunk_result)} 个concepts")
        except Exception as e:
            logger.error(f"  ❌ 块 {i+1} 处理失败: {e}")
            # 继续处理其他块
    
    # 去重（按name）
    seen = set()
    unique_concepts = []
    for c in all_concepts:
        name = c.get('name', '')
        if name and name not in seen:
            seen.add(name)
            unique_concepts.append(c)
    
    logger.info(f"✅ LLM整合完成，返回 {len(unique_concepts)} 个concepts（去重前 {len(all_concepts)}）")
    return unique_concepts


def _parse_json_response(content: str) -> List[Dict[str, Any]]:
    """解析LLM返回的JSON"""
    import re
    
    content = content.strip()
    
    # 尝试直接解析
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        pass
    
    # 尝试从代码块中提取
    code_block_match = re.search(r'```(?:json)?\s*([\s\S]*?)```', content)
    if code_block_match:
        json_str = code_block_match.group(1).strip()
        try:
            return json.loads(json_str)
        except json.JSONDecodeError:
            fixed = _try_fix_truncated_json(json_str)
            if fixed:
                return fixed
    
    # 尝试提取JSON数组
    json_match = re.search(r'\[[\s\S]*\]', content)
    if json_match:
        try:
            return json.loads(json_match.group())
        except json.JSONDecodeError:
            fixed = _try_fix_truncated_json(json_match.group())
            if fixed:
                return fixed
    
    logger.error(f"无法解析LLM响应: {content[:500]}")
    raise ValueError("无法解析LLM响应为JSON")


def _try_fix_truncated_json(json_str: str) -> List[Dict[str, Any]]:
    """尝试修复被截断的JSON数组"""
    objects = []
    depth = 0
    start = None
    
    for i, char in enumerate(json_str):
        if char == '{':
            if depth == 0:
                start = i
            depth += 1
        elif char == '}':
            depth -= 1
            if depth == 0 and start is not None:
                try:
                    obj = json.loads(json_str[start:i+1])
                    objects.append(obj)
                except:
                    pass
                start = None
    
    if objects:
        logger.warning(f"⚠️ JSON被截断，成功解析 {len(objects)} 个完整对象")
        return objects
    
    return None


async def rebuild_worldbuilding(project_path=None) -> int:
    """
    完整重建worldbuilding
    
    保存以下文件到 .novelai/worldbuilding/:
    - concepts_aggregated.md: 聚合后的输入
    - concepts_llm_output.json: LLM整合后的输出
    - worldbuilding.md: 最终生成的MD视图
    
    Returns:
        插入的concept数量
    """
    from app.services.worldbuilding.aggregator import ConceptAggregator
    from app.services.worldbuilding.db import WorldbuildingDB
    from app.services.worldbuilding.md_generator import generate_worldbuilding_markdown
    
    logger.info("🔄 开始重建Worldbuilding...")
    
    # 获取项目路径
    if project_path is None:
        project_path = project_context.get_project_path()
    
    # 使用统一的目录配置
    wb_dir = get_worldbuilding_dir(project_path)
    
    # 1. 聚合L1 concepts
    aggregator = ConceptAggregator(project_path)
    markdown_input = aggregator.run()
    
    if not markdown_input or len(markdown_input) < 50:
        logger.warning("⚠️ 没有收集到足够的concepts")
        return 0
    
    # 保存聚合后的MD输入
    aggregated_path = wb_dir / "concepts_aggregated.md"
    with open(aggregated_path, 'w', encoding='utf-8') as f:
        f.write(markdown_input)
    logger.info(f"📄 已保存聚合数据: {aggregated_path} ({len(markdown_input)} 字符)")
    
    # 2. LLM整合（支持分块）
    integrated_concepts = await integrate_concepts(markdown_input)
    
    # 保存LLM输出的JSON
    llm_output_path = wb_dir / "concepts_llm_output.json"
    with open(llm_output_path, 'w', encoding='utf-8') as f:
        json.dump(integrated_concepts, f, ensure_ascii=False, indent=2)
    logger.info(f"📄 已保存LLM输出: {llm_output_path}")
    
    # 3. 入库
    db = WorldbuildingDB(project_path)
    db.clear_all()
    count = db.bulk_insert(integrated_concepts)
    
    # 4. 生成MD视图（保存在worldbuilding目录下）
    all_concepts = db.get_all()
    md_content = generate_worldbuilding_markdown(all_concepts, project_path)
    
    # 同时保存一份到worldbuilding目录
    md_path = wb_dir / "worldbuilding.md"
    with open(md_path, 'w', encoding='utf-8') as f:
        f.write(md_content)
    
    logger.info(f"✅ Worldbuilding重建完成，共 {count} 个concepts")
    logger.info(f"📂 文件保存在: {wb_dir}")
    return count
