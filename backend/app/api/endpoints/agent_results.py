"""
Agent Result API 端点

读取 ResultMaterializer 物化的中间结果：
- GET /api/agent/results/{result_id} - 获取完整结果
- GET /api/agent/results/session/{session_id} - 列出会话所有结果
"""

from fastapi import APIRouter, HTTPException, Depends, Query

from app.core.logging_config import get_logger
from app.langgraph_agent.result_materializer import ResultMaterializer
from app.api.deps import get_current_user, TokenUser

logger = get_logger(__name__)

router = APIRouter(prefix="/agent/results", tags=["agent-results"])


@router.get("/{result_id}")
async def get_result(
    result_id: str,
    session_id: str = Query(..., description="会话ID"),
    current_user: TokenUser = Depends(get_current_user)
):
    """获取完整结果内容"""
    try:
        materializer = ResultMaterializer()
        
        # 🔥 Debug: log the resolved path
        results_dir = materializer._get_results_dir(session_id)
        expected_file = results_dir / f"result_{result_id}.md"
        logger.info(f"📄 查找结果: result_id={result_id}, session_id={session_id}")
        logger.info(f"   目录: {results_dir}")
        logger.info(f"   文件: {expected_file}, 存在: {expected_file.exists()}")
        
        content = materializer.get_result(result_id, session_id)
        
        if content is None:
            # 不把服务器绝对路径回给客户端：那是环境信息泄露，对前端也没有任何用处
            logger.warning(f"⚠️ 结果未命中: result_id={result_id}, file={expected_file}")
            raise HTTPException(status_code=404, detail=f"结果不存在或已过期: {result_id}")
        
        meta = materializer.get_result_meta(result_id, session_id)
        
        return {
            "success": True,
            "content": content,
            "meta": meta.to_dict() if meta else None
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取结果失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/session/{session_id}")
async def list_session_results(
    session_id: str,
    current_user: TokenUser = Depends(get_current_user)
):
    """列出会话所有结果"""
    try:
        materializer = ResultMaterializer()
        results = materializer.list_results(session_id)
        
        return {
            "success": True,
            "results": [r.to_dict() for r in results],
            "total": len(results)
        }
    except Exception as e:
        logger.error(f"列出结果失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))
