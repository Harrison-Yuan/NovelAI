"""
工具开发规范

本文档定义了所有工具的统一返回格式和配置规范，确保系统的可维护性和一致性。
"""

from typing import Dict, Any, List, Optional
from enum import Enum


# ==================== 命名规范 ====================

class ExtractableKey(str, Enum):
    """可提取值的标准键名（大写下划线命名）"""
    
    # 章节相关
    CHAPTER_ID = "CHAPTER_ID"
    CHAPTER_ORDER = "CHAPTER_ORDER"
    CHAPTER_TITLE = "CHAPTER_TITLE"
    WORD_COUNT = "WORD_COUNT"
    TOTAL_CHAPTERS = "TOTAL_CHAPTERS"
    FIRST_CHAPTER_ORDER = "FIRST_CHAPTER_ORDER"
    LAST_CHAPTER_ORDER = "LAST_CHAPTER_ORDER"
    
    # 卷相关
    VOLUME_ID = "VOLUME_ID"
    VOLUME_ORDER = "VOLUME_ORDER"
    VOLUME_TITLE = "VOLUME_TITLE"
    TOTAL_VOLUMES = "TOTAL_VOLUMES"
    CHAPTER_COUNT = "CHAPTER_COUNT"
    
    # 作品相关
    WORK_ID = "WORK_ID"
    WORK_TITLE = "WORK_TITLE"
    
    # 角色相关
    CHARACTER_ID = "CHARACTER_ID"
    CHARACTER_NAME = "CHARACTER_NAME"
    
    # 搜索相关
    FOUND_CHAPTER_IDS = "FOUND_CHAPTER_IDS"
    MATCHED_CHAPTER_IDS = "MATCHED_CHAPTER_IDS"
    FIRST_MATCH_ID = "FIRST_MATCH_ID"
    TOTAL_RESULTS = "TOTAL_RESULTS"
    
    # 大纲相关
    OUTLINE_ID = "OUTLINE_ID"
    OUTLINE_TITLE = "OUTLINE_TITLE"
    
    # 素材相关
    MATERIAL_ID = "MATERIAL_ID"
    MATERIAL_NAME = "MATERIAL_NAME"


# ==================== 返回格式规范 ====================

class ToolResultStandard:
    """
    ToolResult 返回格式规范
    
    所有工具必须遵循以下规范：
    
    1. success: bool - 必需，表示执行是否成功
    2. data: dict - 可选，结构化数据（用于程序处理）
    3. message: str - 可选，人类可读的消息（用于显示）
    4. error: str - 可选，错误信息（仅在 success=False 时）
    5. extractable_values: dict - 可选但推荐，可被后续任务提取的值
    
    示例：
    ```python
    return ToolResult(
        success=True,
        data={
            "chapter_id": "chapter_001",
            "title": "序章",
            "word_count": 2500
        },
        message="✅ 成功获取章节《序章》，字数：2500 字",
        extractable_values={
            "CHAPTER_ID": "chapter_001",
            "CHAPTER_ORDER": 1,
            "WORD_COUNT": 2500
        }
    )
    ```
    """
    
    @staticmethod
    def format_success_message(
        emoji: str,
        action: str,
        resource_type: str,
        resource_name: str,
        details: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        格式化成功消息
        
        Args:
            emoji: 表情符号（如 ✅, 📖, 🔍）
            action: 操作动作（如 "成功获取", "已创建", "已更新"）
            resource_type: 资源类型（如 "章节", "角色", "大纲"）
            resource_name: 资源名称
            details: 额外的详细信息
            
        Returns:
            格式化的消息字符串
            
        示例：
            format_success_message("✅", "成功获取", "章节", "序章", {"字数": 2500})
            # 返回: "✅ 成功获取章节《序章》，字数：2500"
        """
        msg = f"{emoji} {action}{resource_type}《{resource_name}》"
        
        if details:
            detail_parts = [f"{k}：{v}" for k, v in details.items()]
            msg += "，" + "，".join(detail_parts)
        
        return msg
    
    @staticmethod
    def format_error_message(
        error_type: str,
        resource_type: str,
        details: str
    ) -> str:
        """
        格式化错误消息
        
        Args:
            error_type: 错误类型（如 "未找到", "权限不足", "参数错误"）
            resource_type: 资源类型
            details: 详细信息
            
        Returns:
            格式化的错误消息
            
        示例：
            format_error_message("未找到", "章节", "chapter_001")
            # 返回: "❌ 未找到章节: chapter_001"
        """
        return f"❌ {error_type}{resource_type}: {details}"


# ==================== 数据结构规范 ====================

class DataStructureStandard:
    """
    data 字段的结构规范
    
    通用原则：
    1. 使用扁平结构，避免深层嵌套
    2. 使用一致的字段命名（snake_case）
    3. 包含资源的完整标识信息（id, title, order 等）
    4. 列表数据使用复数形式（chapters, characters）
    5. 总数使用 total_xxx 格式
    """
    
    # 章节数据结构
    CHAPTER_ITEM = {
        "chapter_id": "str - 章节ID",
        "title": "str - 章节标题",
        "order": "int - 章节序号（全书）",
        "word_count": "int - 字数",
        "volume_id": "str - 所属卷ID",
        "volume_title": "str - 所属卷标题",
        "has_content": "bool - 是否有内容"
    }
    
    # 章节树结构
    CHAPTER_TREE = {
        "work_id": "str - 作品ID",
        "work_title": "str - 作品标题",
        "total_volumes": "int - 卷总数",
        "total_chapters": "int - 章节总数",
        "volumes": "List[VolumeItem] - 卷列表"
    }
    
    # 卷数据结构
    VOLUME_ITEM = {
        "volume_id": "str - 卷ID",
        "title": "str - 卷标题",
        "order": "int - 卷序号",
        "chapter_count": "int - 章节数量",
        "chapters": "List[ChapterItem] - 章节列表"
    }
    
    # 搜索结果结构
    SEARCH_RESULT = {
        "query": "str - 搜索查询",
        "results": "List[SearchItem] - 结果列表",
        "total": "int - 结果总数",
        "matched_chapter_ids": "List[str] - 匹配的章节ID列表"
    }


# ==================== extractable_values 配置 ====================

class ExtractableValuesConfig:
    """
    extractable_values 配置规范
    
    定义每种工具类型应该返回哪些可提取值
    """
    
    # 章节查询工具
    CHAPTER_QUERY = [
        ExtractableKey.CHAPTER_ID,
        ExtractableKey.CHAPTER_ORDER,
        ExtractableKey.CHAPTER_TITLE,
        ExtractableKey.WORD_COUNT,
        ExtractableKey.WORK_ID,
        ExtractableKey.WORK_TITLE
    ]
    
    # 章节树工具
    CHAPTER_TREE = [
        ExtractableKey.TOTAL_CHAPTERS,
        ExtractableKey.LAST_CHAPTER_ORDER,
        ExtractableKey.FIRST_CHAPTER_ORDER,
        ExtractableKey.TOTAL_VOLUMES,
        ExtractableKey.WORK_ID,
        ExtractableKey.WORK_TITLE
    ]
    
    # 章节创建工具
    CHAPTER_CREATE = [
        ExtractableKey.CHAPTER_ID,
        ExtractableKey.CHAPTER_ORDER,
        ExtractableKey.CHAPTER_TITLE
    ]
    
    # 章节更新工具
    CHAPTER_UPDATE = [
        ExtractableKey.CHAPTER_ID,
        ExtractableKey.WORD_COUNT
    ]
    
    # 搜索工具
    SEARCH = [
        ExtractableKey.FOUND_CHAPTER_IDS,
        ExtractableKey.MATCHED_CHAPTER_IDS,
        ExtractableKey.FIRST_MATCH_ID,
        ExtractableKey.TOTAL_RESULTS
    ]
    
    @staticmethod
    def build_extractable_values(
        config_type: List[ExtractableKey],
        data: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        根据配置和数据构建 extractable_values
        
        Args:
            config_type: 配置类型（如 CHAPTER_QUERY）
            data: 工具返回的 data 字典
            
        Returns:
            extractable_values 字典
            
        示例：
            data = {"chapter_id": "ch001", "title": "序章", "order": 1}
            extractable_values = build_extractable_values(
                ExtractableValuesConfig.CHAPTER_QUERY,
                data
            )
            # 返回: {"CHAPTER_ID": "ch001", "CHAPTER_TITLE": "序章", "CHAPTER_ORDER": 1, ...}
        """
        result = {}
        
        # 映射关系：ExtractableKey -> data 中的字段名
        key_mapping = {
            ExtractableKey.CHAPTER_ID: "chapter_id",
            ExtractableKey.CHAPTER_ORDER: "order",
            ExtractableKey.CHAPTER_TITLE: "title",
            ExtractableKey.WORD_COUNT: "word_count",
            ExtractableKey.WORK_ID: "work_id",
            ExtractableKey.WORK_TITLE: "work_title",
            ExtractableKey.TOTAL_CHAPTERS: "total_chapters",
            ExtractableKey.LAST_CHAPTER_ORDER: "last_chapter_order",
            ExtractableKey.FIRST_CHAPTER_ORDER: "first_chapter_order",
            ExtractableKey.TOTAL_VOLUMES: "total_volumes",
            ExtractableKey.FOUND_CHAPTER_IDS: "found_chapter_ids",
            ExtractableKey.MATCHED_CHAPTER_IDS: "matched_chapter_ids",
            ExtractableKey.FIRST_MATCH_ID: "first_match_id",
            ExtractableKey.TOTAL_RESULTS: "total"
        }
        
        for key in config_type:
            data_key = key_mapping.get(key)
            if data_key and data_key in data:
                result[key.value] = data[data_key]
        
        return result


# ==================== 错误处理规范 ====================

class ErrorStandard:
    """错误处理规范"""
    
    # 标准错误类型
    NOT_FOUND = "未找到"
    PERMISSION_DENIED = "权限不足"
    INVALID_PARAMETER = "参数错误"
    OPERATION_FAILED = "操作失败"
    PROJECT_NOT_OPEN = "项目未打开"
    
    @staticmethod
    def not_found(resource_type: str, identifier: str) -> str:
        """资源未找到错误"""
        return f"未找到{resource_type}: {identifier}"
    
    @staticmethod
    def permission_denied(resource_type: str) -> str:
        """权限不足错误"""
        return f"无权访问{resource_type}"
    
    @staticmethod
    def invalid_parameter(param_name: str, reason: str) -> str:
        """参数错误"""
        return f"参数 {param_name} 错误: {reason}"
    
    @staticmethod
    def operation_failed(operation: str, reason: str) -> str:
        """操作失败错误"""
        return f"{operation}失败: {reason}"
    
    @staticmethod
    def project_not_open() -> str:
        """项目未打开错误"""
        return "项目未打开，请先打开一个本地项目"
