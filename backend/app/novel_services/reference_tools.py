"""
参数解析辅助工具

用于解析自然语言引用到数据库 ID
"""

from typing import Optional
from langchain.tools import tool
from app.core.logging_config import get_logger
from app.novel_services.schemas import GetChapterIdByOrderInput, GetEntityIdByNameInput

logger = get_logger(__name__)


def convert_chinese_number(chinese_num: str) -> int:
    """
    转换中文数字到阿拉伯数字
    
    Args:
        chinese_num: 中文数字（如"一"、"二"）或阿拉伯数字
        
    Returns:
        阿拉伯数字
    """
    chinese_to_arabic = {
        "一": 1, "二": 2, "三": 3, "四": 4, "五": 5,
        "六": 6, "七": 7, "八": 8, "九": 9, "十": 10
    }
    
    # 如果已经是数字，直接返回
    if chinese_num.isdigit():
        return int(chinese_num)
    
    # 转换中文数字
    return chinese_to_arabic.get(chinese_num, 1)


@tool(args_schema=GetChapterIdByOrderInput)
async def get_chapter_id_by_order(
    work_id: str,
    chapter_reference: str,
    **kwargs
) -> Optional[str]:
    """
    根据章节引用获取 chapter_id
    
    参考 Cursor: 工具原子化，只负责解析 ID，不负责查询内容
    
    Args:
        work_id: 作品 ID
        chapter_reference: 章节引用（如"第一章"、"第3章"）
        **kwargs: 额外参数（db 等）
    
    Returns:
        chapter_id 或 None
    """
    import re
    
    # 提取序号
    match = re.search(r'第?(\d+|一|二|三|四|五|六|七|八|九|十)章', chapter_reference)
    
    if not match:
        logger.warning(f"无法从 '{chapter_reference}' 提取章节序号")
        return None
    
    order = convert_chinese_number(match.group(1))
    
    # 查询数据库
    db = kwargs.get("db")
    if not db:
        logger.error("缺少 db 参数")
        return None
    
    try:
        result = db.execute(
            """
            SELECT c.chapter_id, c.title
            FROM chapters c
            JOIN volumes v ON c.volume_id = v.volume_id
            WHERE v.work_id = :work_id
            ORDER BY v.volume_index, c.chapter_index
            LIMIT 1 OFFSET :offset
            """,
            {"work_id": work_id, "offset": order - 1}
        ).first()
        
        if result:
            logger.info(f"✅ 章节解析: '{chapter_reference}' → {result.chapter_id} ({result.title})")
            return result.chapter_id
        
        logger.warning(f"❌ 未找到章节: {chapter_reference}")
        return None
        
    except Exception as e:
        logger.error(f"查询章节 ID 失败: {e}")
        return None


@tool(args_schema=GetEntityIdByNameInput)
async def get_entity_id_by_name(
    work_id: str,
    character_name: str,
    **kwargs
) -> Optional[str]:
    """
    根据人物名称获取 entity_id
    
    Args:
        work_id: 作品 ID
        character_name: 人物名称（如"主角"、"罗峰"）
        **kwargs: 额外参数（db 等）
    
    Returns:
        entity_id 或 None
    """
    db = kwargs.get("db")
    if not db:
        logger.error("缺少 db 参数")
        return None
    
    try:
        # 特殊处理：主角
        if character_name in ["主角", "主人公"]:
            # TODO: 查询主角
            # 暂时返回 None
            logger.warning("主角查询暂未实现")
            return None
        
        # 普通查询
        # TODO: 实现实体查询
        logger.warning(f"实体查询暂未实现: {character_name}")
        return None
        
    except Exception as e:
        logger.error(f"查询实体 ID 失败: {e}")
        return None


@tool
async def get_current_work_context(**kwargs) -> Optional[dict]:
    """
    从上下文获取当前作品信息
    
    Returns:
        {
            "work_id": "yfvuqj",
            "work_name": "《吞噬星空》"
        }
    """
    # 从 runtime context 获取
    context = kwargs.get("context", {})
    work_id = context.get("work_id")
    
    if work_id:
        return {
            "work_id": work_id,
            "work_name": context.get("work_name")
        }
    
    # 从数据库获取用户最近打开的作品
    db = kwargs.get("db")
    user_id = context.get("user_id")
    
    if db and user_id:
        try:
            result = db.execute(
                """
                SELECT work_id, title
                FROM works
                WHERE user_id = :user_id
                ORDER BY updated_at DESC
                LIMIT 1
                """,
                {"user_id": user_id}
            ).first()
            
            if result:
                return {
                    "work_id": result.work_id,
                    "work_name": result.title
                }
        except Exception as e:
            logger.error(f"查询最近作品失败: {e}")
    
    return None
