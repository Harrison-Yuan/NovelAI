"""
编辑器 API 调用工具

Agent 通过这个工具调用所有编辑器 API，而不是重复实现逻辑
"""

import httpx
from typing import Optional, Dict, Any
from app.tools.decorators import tool
from app.tools.base import ToolResult
from app.core.logging_config import get_logger

logger = get_logger(__name__)


def extract_values_from_response(response: Dict[str, Any]) -> Dict[str, Any]:
    """从 API 响应中提取 extractable_values"""
    extractable = {}
    
    # 如果响应中有 chapter 信息
    if "chapter" in response:
        chapter = response["chapter"]
        if "id" in chapter:
            extractable["CHAPTER_ID"] = chapter["id"]
        if "title" in chapter:
            extractable["CHAPTER_TITLE"] = chapter["title"]
        if "order" in chapter:
            extractable["CHAPTER_ORDER"] = chapter["order"]
        if "word_count" in chapter:
            extractable["WORD_COUNT"] = chapter["word_count"]
    
    # 如果响应中有 volume 信息
    if "volume" in response:
        volume = response["volume"]
        if "id" in volume:
            extractable["VOLUME_ID"] = volume["id"]
        if "title" in volume:
            extractable["VOLUME_TITLE"] = volume["title"]
    
    # 如果响应中有 chapters 列表
    if "chapters" in response:
        chapters = response["chapters"]
        if chapters:
            extractable["TOTAL_CHAPTERS"] = len(chapters)
            extractable["FIRST_CHAPTER_ID"] = chapters[0].get("id")
            extractable["LAST_CHAPTER_ID"] = chapters[-1].get("id")
    
    return extractable


@tool(
    name="editor_api",
    description="""调用编辑器 API 执行操作。

**支持的操作**：
- 创建章节：POST /api/project/chapters/create
- 删除章节：DELETE /api/project/chapters/{chapter_id}
- 重命名章节：PUT /api/project/chapters/rename
- 保存章节：POST /api/project/chapters/save
- 创建卷：POST /api/project/volumes/create
- 删除卷：DELETE /api/project/volumes/{volume_id}

**使用示例**：
- 创建章节：endpoint="/api/project/chapters/create", method="POST", data={"title": "第50章"}
- 删除章节：endpoint="/api/project/chapters/chapter_050", method="DELETE"
""",
    category="editor",
    parameters=[
        {
            "name": "endpoint",
            "type": "string",
            "description": "API 端点路径，如 /api/project/chapters/create",
            "required": True
        },
        {
            "name": "method",
            "type": "string",
            "description": "HTTP 方法：GET, POST, PUT, DELETE",
            "required": True
        },
        {
            "name": "data",
            "type": "object",
            "description": "请求数据（POST/PUT 时需要）",
            "required": False
        }
    ],
    require_extractable=True
)
async def editor_api_tool(
    endpoint: str,
    method: str,
    data: Optional[Dict[str, Any]] = None,
    **kwargs
) -> ToolResult:
    """
    调用编辑器 API
    
    Args:
        endpoint: API 端点路径
        method: HTTP 方法
        data: 请求数据
        
    Returns:
        ToolResult 包含 API 响应和 extractable_values
    """
    try:
        logger.info(f"调用编辑器 API: {method} {endpoint}")
        
        # 内部 HTTP 调用（本地）
        async with httpx.AsyncClient(base_url="http://localhost:8000") as client:
            if method.upper() == "GET":
                response = await client.get(endpoint)
            elif method.upper() == "POST":
                response = await client.post(endpoint, json=data or {})
            elif method.upper() == "PUT":
                response = await client.put(endpoint, json=data or {})
            elif method.upper() == "DELETE":
                response = await client.delete(endpoint)
            else:
                return ToolResult(
                    success=False,
                    error=f"不支持的 HTTP 方法: {method}"
                )
            
            # 检查响应状态
            if response.status_code >= 400:
                error_detail = response.json().get("detail", "未知错误")
                return ToolResult(
                    success=False,
                    error=f"API 调用失败 ({response.status_code}): {error_detail}"
                )
            
            result = response.json()
            
            # 提取 extractable_values
            extractable_values = extract_values_from_response(result)
            
            # 构建消息
            message = result.get("message", "操作成功")
            
            logger.info(f"API 调用成功: {endpoint}")
            
            return ToolResult(
                success=True,
                data=result,
                message=message,
                extractable_values=extractable_values
            )
    
    except httpx.HTTPError as e:
        logger.error(f"HTTP 错误: {e}")
        return ToolResult(
            success=False,
            error=f"HTTP 请求失败: {str(e)}"
        )
    except Exception as e:
        logger.error(f"API 调用失败: {e}", exc_info=True)
        return ToolResult(
            success=False,
            error=f"API 调用失败: {str(e)}"
        )
