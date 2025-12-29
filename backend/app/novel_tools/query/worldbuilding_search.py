"""世界观搜索服务 - 纯业务逻辑，无IO操作"""

from typing import Dict, List, Optional
from sqlalchemy.orm import Session
from app.models import User, WorkWorldBuilding
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class WorldbuildingSearchService:
    """世界观搜索服务
    
    职责：
    - 搜索世界观设定
    - 格式化搜索结果
    - 不直接进行IO操作
    """
    
    def __init__(self, work_id: str, user_id: str):
        """初始化
        
        Args:
            work_id: 作品ID
            user_id: 用户ID
        """
        self.work_id = work_id
        self.user_id = user_id
    
    async def search_worldbuilding(
        self,
        query: str,
        limit: int = 5,
        score_threshold: float = 0.7
    ) -> Dict:
        """搜索世界观设定
        
        Args:
            query: 搜索查询
            limit: 返回结果数量限制
            score_threshold: 相似度阈值
            
        Returns:
            搜索结果
        """
        # TODO: 实现世界观索引服务
        # 目前返回友好提示，等待索引服务实现
        logger.warning("世界观索引服务尚未实现，返回空结果")
        
        return {
            "source": "none",
            "query": query,
            "results": [],
            "total": 0,
            "note": "世界观语义搜索功能尚未实现，请使用 get_worldbuilding_summary 查看世界观设定"
        }
    
    def get_worldbuilding_summary(self, db: Session) -> Dict:
        """获取世界观设定摘要
        
        Args:
            db: 数据库会话
            
        Returns:
            世界观摘要
        """
        # 查询世界观设定
        worldbuilding = db.query(WorkWorldBuilding).filter(
            WorkWorldBuilding.work_id == self.work_id,
            WorkWorldBuilding.user_id == self.user_id
        ).first()
        
        if not worldbuilding:
            return {
                "source": "database",
                "work_id": self.work_id,
                "has_worldbuilding": False
            }
        
        # 分析世界观内容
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
        
        if worldbuilding.social_structure:
            length = len(worldbuilding.social_structure)
            content_lengths["social"] = length
            total_length += length
        
        if worldbuilding.rule_system:
            length = len(worldbuilding.rule_system)
            content_lengths["rules"] = length
            total_length += length
        
        if worldbuilding.historical_background:
            length = len(worldbuilding.historical_background)
            content_lengths["history"] = length
            total_length += length
        
        # 检查简化数据
        simplified_data = None
        if worldbuilding.worldbuilding_extra and "simplified_data" in worldbuilding.worldbuilding_extra:
            simplified_data = worldbuilding.worldbuilding_extra["simplified_data"]
        
        return {
            "source": "database",
            "work_id": self.work_id,
            "worldbuilding_id": worldbuilding.id,
            "has_worldbuilding": True,
            "features": features,
            "content_lengths": content_lengths,
            "total_length": total_length,
            "simplified_data": simplified_data,
            "created_at": worldbuilding.created_at.isoformat(),
            "updated_at": worldbuilding.updated_at.isoformat()
        }
    
    def format_search_results(self, data: Dict) -> str:
        """格式化搜索结果
        
        Args:
            data: 搜索结果数据
            
        Returns:
            格式化的文本
        """
        results = data.get("results", [])
        query = data.get("query", "")
        note = data.get("note", "")
        
        if note:
            return note
        
        if not results:
            return f"未找到与「{query}」相关的世界观设定"
        
        total_results = len(results)
        best_match = results[0]
        
        summary_parts = [f"找到 {total_results} 个相关的世界观设定"]
        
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
        
        return "，".join(summary_parts)
    
    def format_summary_results(self, data: Dict) -> str:
        """格式化摘要结果
        
        Args:
            data: 摘要数据
            
        Returns:
            格式化的文本
        """
        if not data.get("has_worldbuilding"):
            return "该作品还没有世界观设定"
        
        summary_parts = []
        content_lengths = data.get("content_lengths", {})
        
        if "environment" in content_lengths:
            summary_parts.append(f"环境设定({content_lengths['environment']}字)")
        if "social" in content_lengths:
            summary_parts.append(f"社会结构({content_lengths['social']}字)")
        if "rules" in content_lengths:
            summary_parts.append(f"规则体系({content_lengths['rules']}字)")
        if "history" in content_lengths:
            summary_parts.append(f"历史背景({content_lengths['history']}字)")
        
        # 检查简化数据
        simplified_data = data.get("simplified_data")
        if simplified_data and isinstance(simplified_data, dict):
            for key, items in simplified_data.items():
                if isinstance(items, list) and items:
                    non_empty_items = [item for item in items if item.strip()]
                    if non_empty_items:
                        summary_parts.append(f"简化{key}({len(non_empty_items)}项)")
        
        if summary_parts:
            return f"世界观设定包含: {', '.join(summary_parts)}"
        else:
            return "世界观设定为空"
