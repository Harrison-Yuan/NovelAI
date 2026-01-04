"""
LLM整合器

调用LLM对concepts进行整合：
- 合并语义相似的concepts
- 建立层级关系
- 解决矛盾设定
"""

import json
from typing import List, Dict, Any

from app.core.logging_config import get_logger
from app.llm.factory import get_llm_provider
from app.llm.base import Message

logger = get_logger(__name__)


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


async def integrate_concepts(markdown_input: str, model: str = None) -> List[Dict[str, Any]]:
    """
    调用LLM整合concepts
    
    Args:
        markdown_input: 聚合器生成的MD格式输入
        model: 使用的模型
        
    Returns:
        整合后的concepts列表（JSON格式）
    """
    logger.info("🧠 开始LLM整合concepts...")
    
    llm = get_llm_provider(model)
    
    messages = [
        Message(role="system", content="你是一个专业的小说世界观整理专家，擅长归纳整理设定。"),
        Message(role="user", content=INTEGRATION_PROMPT.format(markdown_input=markdown_input))
    ]
    
    try:
        # 非流式调用，增加max_tokens防止截断
        response = await llm.chat(messages, temperature=0.3, max_tokens=16384)
        content = response.content
        
        # 解析JSON
        result = _parse_json_response(content)
        
        logger.info(f"✅ LLM整合完成，返回 {len(result)} 个concepts")
        return result
        
    except Exception as e:
        logger.error(f"❌ LLM整合失败: {e}")
        raise


def _parse_json_response(content: str) -> List[Dict[str, Any]]:
    """解析LLM返回的JSON"""
    import re
    
    # 清理内容
    content = content.strip()
    
    # 尝试直接解析
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        pass
    
    # 尝试从代码块中提取（优先处理```json块）
    code_block_match = re.search(r'```(?:json)?\s*([\s\S]*?)```', content)
    if code_block_match:
        json_str = code_block_match.group(1).strip()
        try:
            return json.loads(json_str)
        except json.JSONDecodeError:
            # 可能被截断，尝试修复
            fixed = _try_fix_truncated_json(json_str)
            if fixed:
                return fixed
    
    # 尝试提取JSON数组
    json_match = re.search(r'\[[\s\S]*\]', content)
    if json_match:
        try:
            return json.loads(json_match.group())
        except json.JSONDecodeError:
            # 可能被截断，尝试修复
            fixed = _try_fix_truncated_json(json_match.group())
            if fixed:
                return fixed
    
    logger.error(f"无法解析LLM响应: {content[:500]}")
    raise ValueError("无法解析LLM响应为JSON")


def _try_fix_truncated_json(json_str: str) -> List[Dict[str, Any]]:
    """尝试修复被截断的JSON数组"""
    # 找到最后一个完整的对象
    import re
    
    # 找所有完整的对象 {...}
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
    - worldbuilding.md: 最终生成的MD视图（保存在.novelai/下）
    
    Returns:
        插入的concept数量
    """
    from pathlib import Path
    from app.services.worldbuilding.aggregator import ConceptAggregator
    from app.services.worldbuilding.db import WorldbuildingDB
    from app.services.worldbuilding.md_generator import generate_worldbuilding_markdown
    from app.services.project.project_context import project_context
    
    logger.info("🔄 开始重建Worldbuilding...")
    
    # 获取项目路径
    if project_path is None:
        project_path = project_context.get_project_path()
    
    # 创建worldbuilding目录
    wb_dir = Path(project_path) / ".novelai" / "worldbuilding"
    wb_dir.mkdir(parents=True, exist_ok=True)
    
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
    logger.info(f"📄 已保存聚合数据: {aggregated_path}")
    
    # 2. LLM整合
    integrated_concepts = await integrate_concepts(markdown_input)
    
    # 保存LLM输出的JSON
    llm_output_path = wb_dir / "concepts_llm_output.json"
    with open(llm_output_path, 'w', encoding='utf-8') as f:
        json.dump(integrated_concepts, f, ensure_ascii=False, indent=2)
    logger.info(f"📄 已保存LLM输出: {llm_output_path}")
    
    # 3. 入库
    db = WorldbuildingDB(project_path)
    db.clear_all()  # 清空旧数据
    count = db.bulk_insert(integrated_concepts)
    
    # 4. 生成MD视图
    all_concepts = db.get_all()
    generate_worldbuilding_markdown(all_concepts, project_path)
    
    logger.info(f"✅ Worldbuilding重建完成，共 {count} 个concepts")
    logger.info(f"📂 文件保存在: {wb_dir}")
    return count

