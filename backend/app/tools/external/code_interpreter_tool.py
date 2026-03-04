"""
Code Interpreter 工具
使用 E2B 沙箱执行 AI 生成的 Python 代码，用于处理小说创作场景中的复杂数据操作
"""

import os
import json
from typing import Optional, Dict, Any, List
from sqlalchemy.orm import Session

from app.tools.decorators import tool
from app.tools.base import ToolResult
from app.models import Work, Volume, Chapter, User
from app.core.logging_config import get_logger

logger = get_logger(__name__)

# E2B Sandbox 实例管理
_sandbox_instance = None


def get_sandbox():
    """获取或创建 E2B Sandbox 实例（单例模式）"""
    global _sandbox_instance
    
    if _sandbox_instance is None:
        try:
            from e2b_code_interpreter import Sandbox
            
            # 检查 API Key
            api_key = os.getenv("E2B_API_KEY")
            if not api_key:
                raise ValueError(
                    "E2B_API_KEY not found in environment variables. "
                    "Please get your API key from https://e2b.dev/docs"
                )
            
            # 使用 create() 方法创建 Sandbox（不需要传 api_key，从环境变量读取）
            _sandbox_instance = Sandbox.create()
            logger.info("✅ E2B Sandbox initialized successfully")
            
        except Exception as e:
            logger.error(f"Failed to initialize E2B Sandbox: {e}")
            raise
    
    return _sandbox_instance


def close_sandbox():
    """关闭 E2B Sandbox 实例"""
    global _sandbox_instance
    
    if _sandbox_instance is not None:
        try:
            _sandbox_instance.kill()  # 新版 API 使用 kill() 而不是 close()
            _sandbox_instance = None
            logger.info("E2B Sandbox closed")
        except Exception as e:
            logger.error(f"Failed to close E2B Sandbox: {e}")


def build_novel_context(
    work_id: str,
    db: Session,
    user: User
) -> Dict[str, Any]:
    """
    构建小说相关的安全数据访问函数
    
    这些函数会被注入到沙箱中，允许代码安全地访问用户数据
    """
    
    def get_work_info() -> Dict[str, Any]:
        """获取作品基本信息"""
        work = db.query(Work).filter(
            Work.id == work_id,
            Work.user_id == user.id
        ).first()
        
        if not work:
            return None
        
        return {
            "id": work.id,
            "title": work.work_name,
            "genre": work.genre,
            "created_at": work.created_at.isoformat() if work.created_at else None,
        }
    
    def get_volumes() -> List[Dict[str, Any]]:
        """获取所有卷信息"""
        volumes = db.query(Volume).filter(
            Volume.work_id == work_id,
            Volume.user_id == user.id
        ).order_by(Volume.order).all()
        
        return [
            {
                "id": vol.id,
                "title": vol.title,
                "order": vol.order,
            }
            for vol in volumes
        ]
    
    def get_chapters(volume_id: Optional[int] = None) -> List[Dict[str, Any]]:
        """获取章节信息（可选择指定卷）"""
        query = db.query(Chapter).filter(
            Chapter.work_id == work_id,
            Chapter.user_id == user.id
        )
        
        if volume_id is not None:
            query = query.filter(Chapter.volume_id == volume_id)
        
        chapters = query.order_by(Chapter.order).all()
        
        return [
            {
                "id": ch.id,
                "title": ch.title,
                "volume_id": ch.volume_id,
                "order": ch.order,
                "word_count": ch.word_count,
                "has_content": bool(ch.content and len(ch.content) > 0),
                # 不返回完整内容，避免数据过大
            }
            for ch in chapters
        ]
    
    def get_chapter_content(chapter_id: int) -> Optional[str]:
        """获取指定章节的内容"""
        chapter = db.query(Chapter).filter(
            Chapter.id == chapter_id,
            Chapter.work_id == work_id,
            Chapter.user_id == user.id
        ).first()
        
        return chapter.content if chapter else None
    
    def get_statistics() -> Dict[str, Any]:
        """获取作品统计信息"""
        chapters = db.query(Chapter).filter(
            Chapter.work_id == work_id,
            Chapter.user_id == user.id
        ).all()
        
        total_words = sum(ch.word_count or 0 for ch in chapters)
        
        return {
            "total_chapters": len(chapters),
            "total_words": total_words,
            "avg_words_per_chapter": total_words / len(chapters) if chapters else 0,
        }
    
    # 返回所有安全函数
    return {
        "get_work_info": get_work_info,
        "get_volumes": get_volumes,
        "get_chapters": get_chapters,
        "get_chapter_content": get_chapter_content,
        "get_statistics": get_statistics,
    }


@tool(
    name="code_interpreter",
    description="""Execute Python code in a secure sandbox for complex data processing tasks.

Use this tool when you need to:
- Perform statistical analysis on chapters (word count distribution, averages, etc.)
- Filter and sort data with complex logic
- Process large amounts of data without sending it to the LLM
- Perform calculations or data transformations

Available functions in the sandbox:
- get_work_info() -> dict: Get basic work information
- get_volumes() -> list: Get all volumes
- get_chapters(volume_id=None) -> list: Get chapters (optionally filtered by volume)
- get_chapter_content(chapter_id) -> str: Get specific chapter content
- get_statistics() -> dict: Get work statistics

Example usage:
```python
# Get all chapters and find the shortest ones
chapters = get_chapters()
shortest = sorted(chapters, key=lambda c: c['word_count'])[:5]
print([c['title'] for c in shortest])
```

IMPORTANT: Only use this for data processing. Do NOT use for:
- Creating/updating/deleting data (use specific tools instead)
- Generating content (use generate_content tool instead)
- Simple queries (use specific tools instead)
""",
    category="system",
    parameters=[
        {
            "name": "code",
            "type": "string",
            "description": "Python code to execute. The code should use the available functions and print the result.",
            "required": True
        },
        {
            "name": "work_id",
            "type": "string",
            "description": "Work ID (auto-injected from context)",
            "required": False
        }
    ]
)
async def code_interpreter_tool(
    code: str,
    work_id: Optional[str] = None,
    db: Session = None,
    user: User = None,
    **kwargs
) -> ToolResult:
    """
    Code Interpreter 工具
    
    在安全的 E2B 沙箱中执行 Python 代码，用于处理小说相关的数据
    """
    try:
        # 验证必需参数
        if not db or not user:
            return ToolResult(
                success=False,
                error="缺少数据库会话或用户信息"
            )
        
        if not work_id:
            return ToolResult(
                success=False,
                error="缺少 work_id 参数"
            )
        
        logger.info(f"Executing code in sandbox: work_id={work_id}, user_id={user.id}")
        logger.debug(f"Code to execute:\n{code}")
        
        # 验证作品所有权
        work = db.query(Work).filter(
            Work.id == work_id,
            Work.user_id == user.id
        ).first()
        
        if not work:
            return ToolResult(
                success=False,
                error="作品不存在或无权访问"
            )
        
        # 构建小说上下文数据
        context_functions = build_novel_context(work_id, db, user)
        
        # 执行所有数据访问函数，获取结果（只保留数据，不保留函数）
        context_data = {}
        for func_name, func in context_functions.items():
            try:
                # 跳过需要参数的函数（如 get_chapter_content）
                if func_name == "get_chapter_content":
                    continue
                
                # 无参数函数直接执行并缓存结果
                result = func()
                context_data[func_name] = result
            except Exception as e:
                logger.warning(f"Failed to execute {func_name}: {e}")
                context_data[func_name] = None
        
        # 构建注入代码
        # 使用 base64 编码数据，避免特殊字符和语法问题
        import base64
        import pickle
        
        # 序列化数据
        pickled_data = pickle.dumps(context_data)
        encoded_data = base64.b64encode(pickled_data).decode('ascii')
        
        injected_code = f"""
import base64
import pickle

# Auto-injected data (read-only)
_encoded = '{encoded_data}'
_context_data = pickle.loads(base64.b64decode(_encoded))

# Helper functions
def get_work_info():
    return _context_data.get('get_work_info')

def get_volumes():
    return _context_data.get('get_volumes')

def get_chapters(volume_id=None):
    chapters = _context_data.get('get_chapters')
    if volume_id is not None:
        return [c for c in chapters if c['volume_id'] == volume_id]
    return chapters

def get_statistics():
    return _context_data.get('get_statistics')

# Note: get_chapter_content is not available in sandbox for security reasons
# Use get_chapters() to get chapter metadata instead

# User code starts here
{code}
"""
        
        # 获取沙箱实例
        sandbox = get_sandbox()
        
        # 执行代码
        execution = sandbox.run_code(injected_code)
        
        # 检查执行结果
        if execution.error:
            logger.error(f"Code execution failed: {execution.error}")
            return ToolResult(
                success=False,
                error=f"代码执行失败: {execution.error}"
            )
        
        # 获取输出
        output = ""
        if hasattr(execution, 'logs') and execution.logs:
            if execution.logs.stdout:
                output = "".join(execution.logs.stdout).strip()
        
        # 检查是否有结果（图表、数据等）
        results = execution.results if hasattr(execution, 'results') else []
        
        logger.info(f"Code executed successfully. Output length: {len(output)}")
        logger.debug(f"Full output:\n{output}")
        
        # 构建返回结果
        result_data = {
            "output": output,
        }
        
        if results:
            result_data["results"] = results
        
        return ToolResult(
            success=True,
            data=result_data,
            message=f"代码执行成功，输出 {len(output)} 字符"
        )
        
    except Exception as e:
        logger.error(f"Code interpreter tool failed: {e}", exc_info=True)
        return ToolResult(
            success=False,
            error=f"Code Interpreter 执行失败: {str(e)}"
        )


# 清理函数（在应用关闭时调用）
def cleanup_sandbox():
    """清理 E2B Sandbox 资源"""
    close_sandbox()
