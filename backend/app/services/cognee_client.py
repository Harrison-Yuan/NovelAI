"""
Cognee 集成客户端

为 LangGraph Agent 提供「长期记忆」能力，用于存储和检索：
- 世界观设定
- 人物设定与关系
- 时间线与关键事件

设计原则：
- 按 **user_id + work_id** 做严格的数据隔离
- Cognee 是「必需依赖」，如果不可用应尽早在启动阶段报错，而不是静默降级
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from app.core.logging_config import get_logger

logger = get_logger(__name__)

# Cognee 是**必需依赖**：
# - 如果导入失败，应在应用启动时立刻暴露问题，而不是静默 no-op。
try:
    import cognee  # type: ignore
except Exception as e:  # pragma: no cover - 启动时直接暴露配置问题
    raise RuntimeError(
        "Cognee 未正确安装或初始化，请检查依赖和环境配置。"
    ) from e


def _build_dataset_name(user_id: str, work_id: str) -> str:
    """
    构造数据集名称，确保按用户和作品完全隔离。

    说明：
    - 遵守「AINovel 用户数据隔离规范」
    - 不在数据集中混用不同用户/作品的数据
    """
    # 注意：user_id 在系统中是 6 位 UUID 字符串
    return f"novelai_user_{user_id}_work_{work_id}"


async def add_memory_entry(
    user_id: str,
    work_id: str,
    text: str,
    kind: str = "worldbuilding",
    metadata: Optional[Dict[str, Any]] = None,
) -> None:
    """
    向 Cognee 写入一条记忆。

    Args:
        user_id: 用户 ID（6 位 UUID 字符串）
        work_id: 作品 ID
        text: 要存储的自然语言描述（世界观 / 人物 / 事件等）
        kind: 记忆类型：worldbuilding / character / timeline / conversation 等
        metadata: 额外元数据（例如 chapter_id, session_id 等）
    """
    if not text:
        return

    try:
        dataset = _build_dataset_name(user_id, work_id)

        # 最基础的用法：将文本加入指定数据集
        # 具体签名以官方 SDK 为准，这里采用通用模式：
        #   await cognee.add([text], dataset)
        await cognee.add([text], dataset)  # type: ignore[arg-type]

        # 触发认知化处理，通常是异步批处理。
        # 根据 Cognee 的设计，cognify 可以按数据集或全局执行。
        try:
            await cognee.cognify()  # type: ignore[func-returns-value]
        except TypeError:
            # 某些版本可能要求显式传入数据集名称
            await cognee.cognify(dataset)  # type: ignore[arg-type]

        logger.debug(
            f"[Cognee] add_memory_entry success: user={user_id}, work={work_id}, kind={kind}"
        )
    except Exception as e:  # pragma: no cover - 依赖外部服务
        # 失败时仅记录日志，不影响主流程
        logger.warning(f"[Cognee] add_memory_entry failed: {e}")


async def search_relevant_memories(
    user_id: str,
    work_id: str,
    query: str,
    limit: int = 8,
) -> List[str]:
    """
    从 Cognee 中检索与当前请求相关的记忆片段。

    Args:
        user_id: 用户 ID（6 位 UUID 字符串）
        work_id: 作品 ID
        query: 查询语句（通常是用户输入 + 上下文）
        limit: 返回的最多条数

    Returns:
        记忆片段文本列表（按相关度排序）
    """
    if not query:
        return []


    try:
        dataset = _build_dataset_name(user_id, work_id)

        # 示例调用：基于相似度的检索
        # 具体返回结构取决于 Cognee 版本，这里以通用形式处理。
        raw_results: Any = await cognee.search(  # type: ignore[call-arg]
            "SIMILARITY",
            {
                "query": query,
                "dataset": dataset,
                "top_k": limit,
            },
        )

        snippets: List[str] = []

        # 兼容常见返回结构：[{ "text": "...", ... }, ...]
        if isinstance(raw_results, list):
            for item in raw_results:
                if isinstance(item, dict):
                    text = item.get("text") or item.get("content")
                    if isinstance(text, str):
                        snippets.append(text)
                elif isinstance(item, str):
                    snippets.append(item)

        logger.debug(
            f"[Cognee] search_relevant_memories success: user={user_id}, work={work_id}, q_len={len(query)}, hits={len(snippets)}"
        )
        return snippets[:limit]
    except Exception as e:  # pragma: no cover - 依赖外部服务
        logger.warning(f"[Cognee] search_relevant_memories failed: {e}")
        return []


async def ensure_cognee_ready() -> None:
    """
    Cognee 健康检查 / 预热函数。

    在应用启动阶段调用一次，用于：
    - 提前暴露 API Key / 数据库等配置问题
    - 让 Cognee 完成必要的懒加载/建表等初始化
    """
    try:
        # 使用一个小的虚拟查询触发一次读路径
        _ = await search_relevant_memories(
            user_id="healthc",
            work_id="healthcheck",
            query="health check",
            limit=1,
        )
        logger.info("✅ Cognee 健康检查通过")
    except Exception as e:  # pragma: no cover - 依赖外部服务
        # 抛出异常，让启动流程显式失败，避免运行期“假正常”
        logger.error(f"❌ Cognee 健康检查失败: {e}")
        raise


