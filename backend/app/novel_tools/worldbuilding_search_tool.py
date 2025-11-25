"""
世界观搜索工具
基于 Faiss 本地搜索，为 Agent 提供世界观设定的语义搜索功能
"""

from typing import Dict, List, Optional, Any
from sqlalchemy.orm import Session

from app.core.logging_config import get_logger
from app.models import User
from app.novel_tools.base import ToolResult
from app.services.search.worldbuilding_index_service import get_worldbuilding_index_service

logger = get_logger(__name__)


async def search_worldbuilding_tool(
    work_id: str,
    query: str,
    db: Session,
    user: User,
    limit: int = 5,
    score_threshold: float = 0.7
) -> ToolResult:
    """
    搜索世界观设定工具
    
    Args:
        work_id: 作品ID
        query: 搜索查询
        db: 数据库会话
        user: 当前用户
        limit: 返回结果数量限制
        score_threshold: 相似度阈值
    
    Returns:
        ToolResult: 搜索结果
    """
    try:
        logger.info(f"搜索世界观设定: work_id={work_id}, query='{query}', user_id={user.id}")
        
        # 获取世界观索引服务
        index_service = await get_worldbuilding_index_service()
        if not index_service:
            return ToolResult(
                success=False,
                error="世界观索引服务不可用，无法进行语义搜索"
            )
        
        # 执行搜索
        results = await index_service.search_worldbuilding(
            query=query,
            work_id=work_id,
            user_id=user.id,
            limit=limit,
            score_threshold=score_threshold
        )
        
        if not results:
            return ToolResult(
                success=True,
                message=f"未找到与'{query}'相关的世界观设定",
                data={
                    "query": query,
                    "results": [],
                    "total": 0
                }
            )
        
        # 格式化搜索结果
        formatted_results = []
        for result in results:
            metadata = result.get('metadata', {})
            
            # 构建结构化的世界观信息
            worldbuilding_info = {
                "work_id": result['work_id'],
                "worldbuilding_id": metadata.get('worldbuilding_id'),
                "similarity": result['similarity'],
                "excerpt": result['excerpt'],
                "features": {
                    "has_environment": metadata.get('has_environment', False),
                    "has_social": metadata.get('has_social', False),
                    "has_rules": metadata.get('has_rules', False),
                    "has_history": metadata.get('has_history', False),
                    "has_extra": metadata.get('has_extra', False)
                },
                "word_count": metadata.get('word_count', 0),
                "updated_at": metadata.get('updated_at')
            }
            
            formatted_results.append(worldbuilding_info)
        
        # 生成搜索摘要
        total_results = len(formatted_results)
        best_match = formatted_results[0] if formatted_results else None
        
        summary_parts = [f"找到 {total_results} 个相关的世界观设定"]
        
        if best_match:
            similarity_percent = int(best_match['similarity'] * 100)
            summary_parts.append(f"最相关的匹配度为 {similarity_percent}%")
            
            # 分析世界观特征
            features = best_match['features']
            feature_names = []
            if features.get('has_environment'):
                feature_names.append("环境设定")
            if features.get('has_social'):
                feature_names.append("社会结构")
            if features.get('has_rules'):
                feature_names.append("规则体系")
            if features.get('has_history'):
                feature_names.append("历史背景")
            
            if feature_names:
                summary_parts.append(f"包含: {', '.join(feature_names)}")
        
        summary = "，".join(summary_parts)
        
        logger.info(f"世界观搜索完成: 查询='{query}', 结果数={total_results}")
        
        return ToolResult(
            success=True,
            message=summary,
            data={
                "query": query,
                "results": formatted_results,
                "total": total_results,
                "search_metadata": {
                    "score_threshold": score_threshold,
                    "limit": limit,
                    "best_similarity": best_match['similarity'] if best_match else 0
                }
            }
        )
        
    except Exception as e:
        logger.error(f"世界观搜索失败: work_id={work_id}, query='{query}', error={e}")
        return ToolResult(
            success=False,
            error=f"世界观搜索失败: {str(e)}"
        )


async def get_worldbuilding_summary_tool(
    work_id: str,
    db: Session,
    user: User
) -> ToolResult:
    """
    获取世界观设定摘要工具
    
    Args:
        work_id: 作品ID
        db: 数据库会话
        user: 当前用户
    
    Returns:
        ToolResult: 世界观摘要
    """
    try:
        from app.models import WorkWorldBuilding
        
        logger.info(f"获取世界观摘要: work_id={work_id}, user_id={user.id}")
        
        # 查询世界观设定
        worldbuilding = db.query(WorkWorldBuilding).filter(
            WorkWorldBuilding.work_id == work_id,
            WorkWorldBuilding.user_id == user.id
        ).first()
        
        if not worldbuilding:
            return ToolResult(
                success=True,
                message="该作品还没有世界观设定",
                data={
                    "work_id": work_id,
                    "has_worldbuilding": False
                }
            )
        
        # 分析世界观内容
        summary_parts = []
        features = {
            "has_environment": bool(worldbuilding.environment_setting),
            "has_social": bool(worldbuilding.social_structure),
            "has_rules": bool(worldbuilding.rule_system),
            "has_history": bool(worldbuilding.historical_background),
            "has_extra": bool(worldbuilding.worldbuilding_extra)
        }
        
        # 统计内容长度
        content_lengths = {}
        total_length = 0
        
        if worldbuilding.environment_setting:
            length = len(worldbuilding.environment_setting)
            content_lengths["environment"] = length
            total_length += length
            summary_parts.append(f"环境设定({length}字)")
        
        if worldbuilding.social_structure:
            length = len(worldbuilding.social_structure)
            content_lengths["social"] = length
            total_length += length
            summary_parts.append(f"社会结构({length}字)")
        
        if worldbuilding.rule_system:
            length = len(worldbuilding.rule_system)
            content_lengths["rules"] = length
            total_length += length
            summary_parts.append(f"规则体系({length}字)")
        
        if worldbuilding.historical_background:
            length = len(worldbuilding.historical_background)
            content_lengths["history"] = length
            total_length += length
            summary_parts.append(f"历史背景({length}字)")
        
        # 检查简化数据
        simplified_data = None
        if worldbuilding.worldbuilding_extra and "simplified_data" in worldbuilding.worldbuilding_extra:
            simplified_data = worldbuilding.worldbuilding_extra["simplified_data"]
            if isinstance(simplified_data, dict):
                for key, items in simplified_data.items():
                    if isinstance(items, list) and items:
                        non_empty_items = [item for item in items if item.strip()]
                        if non_empty_items:
                            summary_parts.append(f"简化{key}({len(non_empty_items)}项)")
        
        summary = f"世界观设定包含: {', '.join(summary_parts)}" if summary_parts else "世界观设定为空"
        
        return ToolResult(
            success=True,
            message=summary,
            data={
                "work_id": work_id,
                "worldbuilding_id": worldbuilding.id,
                "has_worldbuilding": True,
                "features": features,
                "content_lengths": content_lengths,
                "total_length": total_length,
                "simplified_data": simplified_data,
                "created_at": worldbuilding.created_at.isoformat(),
                "updated_at": worldbuilding.updated_at.isoformat()
            }
        )
        
    except Exception as e:
        logger.error(f"获取世界观摘要失败: work_id={work_id}, error={e}")
        return ToolResult(
            success=False,
            error=f"获取世界观摘要失败: {str(e)}"
        )
