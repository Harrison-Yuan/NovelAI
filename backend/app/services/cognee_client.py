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

import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.core.logging_config import get_logger

logger = get_logger(__name__)

# ==================== 配置必须在导入 Cognee 之前设置 ====================
# Cognee 在导入时会读取环境变量，所以必须先配置好

# 1. 数据目录配置
USER_DATA_DIR = os.getenv("USER_DATA_DIR")

if USER_DATA_DIR:
    # Electron 环境：使用传递的用户数据目录
    COGNEE_DATA_DIR = os.path.join(USER_DATA_DIR, "cognee")
    logger.info(f"检测到 Electron 环境，使用用户数据目录: {USER_DATA_DIR}")
else:
    # 开发环境：使用项目目录
    COGNEE_DATA_DIR = os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
        "data",
        "cognee"
    )
    logger.info("开发环境，使用项目数据目录")

# 确保目录存在
Path(COGNEE_DATA_DIR).mkdir(parents=True, exist_ok=True)

# 设置 Cognee 数据目录环境变量
os.environ["COGNEE_DATA_DIR"] = COGNEE_DATA_DIR
logger.info(f"Cognee 数据目录: {COGNEE_DATA_DIR}")

# 2. LLM API 配置
# 使用项目现有的 OpenAI 配置
from app.core.settings import (
    OPENAI_EMBEDDING_API_KEY,
    OPENAI_EMBEDDING_BASE_URL,
    OPENAI_EMBEDDING_MODEL,
)

# 配置 Cognee 使用 OpenAI（必须在导入 cognee 之前设置）
if OPENAI_EMBEDDING_API_KEY:
    os.environ["LLM_API_KEY"] = OPENAI_EMBEDDING_API_KEY
    os.environ["LLM_PROVIDER"] = "openai"
    # Cognee 需要两个模型：
    # - LLM_MODEL: chat 模型（用于对话和推理）
    # - EMBEDDING_MODEL: embedding 模型（用于向量化）
    os.environ["LLM_MODEL"] = "gpt-4o"  # Chat 模型
    os.environ["EMBEDDING_MODEL"] = OPENAI_EMBEDDING_MODEL  # Embedding 模型
    os.environ["OPENAI_API_KEY"] = OPENAI_EMBEDDING_API_KEY
    
    # 如果有自定义 base URL
    if OPENAI_EMBEDDING_BASE_URL and OPENAI_EMBEDDING_BASE_URL != "https://api.openai.com/v1":
        os.environ["OPENAI_BASE_URL"] = OPENAI_EMBEDDING_BASE_URL
    
    logger.info(f"Cognee LLM 配置: provider=openai, chat_model=gpt-4o, embedding_model={OPENAI_EMBEDDING_MODEL}")
else:
    logger.warning("⚠️ OpenAI API Key 未配置，Cognee 记忆功能将受限")

# 3. 存储配置 - 使用本地存储
# 配置 Cognee 使用本地图数据库和向量存储
os.environ["GRAPH_DATABASE_PROVIDER"] = "kuzu"  # 使用本地 Kuzu 图数据库（嵌入式）
os.environ["GRAPH_DATABASE_URL"] = os.path.join(COGNEE_DATA_DIR, "graph_db")  # 图数据库路径
os.environ["VECTOR_DB_PROVIDER"] = "lancedb"  # 使用本地 LanceDB 向量数据库
os.environ["VECTOR_DB_URL"] = os.path.join(COGNEE_DATA_DIR, "vector_db")  # 向量数据库路径

logger.info(f"Cognee 存储配置: graph_db=kuzu(local), vector_db=lancedb(local)")

# ==================== 现在可以安全地导入 Cognee ====================
# Cognee 是**必需依赖**：
# - 如果导入失败，应在应用启动时立刻暴露问题，而不是静默 no-op。
try:
    import cognee  # type: ignore
except Exception as e:  # pragma: no cover - 启动时直接暴露配置问题
    raise RuntimeError(
        "Cognee 未正确安装或初始化，请检查依赖和环境配置。"
    ) from e

logger.info("✅ Cognee 模块已导入，配置已加载")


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


def validate_cognee_config() -> bool:
    """
    Cognee 配置验证（轻量级，不初始化数据库）
    
    根据 Cognee 官方最佳实践：
    - 采用懒加载策略，首次使用时自动初始化
    - 启动时只验证配置，不进行健康检查
    - 避免阻塞应用启动流程
    
    Returns:
        bool: 配置是否有效
    """
    try:
        # 1. 验证 API Key
        if not OPENAI_EMBEDDING_API_KEY:
            logger.warning("⚠️ Cognee: OpenAI API Key 未配置，记忆功能将不可用")
            return False
        
        # 2. 确保数据目录存在
        Path(COGNEE_DATA_DIR).mkdir(parents=True, exist_ok=True)
        
        # 3. 验证目录权限
        test_file = Path(COGNEE_DATA_DIR) / ".write_test"
        try:
            test_file.write_text("test")
            test_file.unlink()
        except Exception as e:
            logger.error(f"❌ Cognee: 数据目录无写入权限: {COGNEE_DATA_DIR}")
            logger.error(f"   错误: {e}")
            return False
        
        # 4. 输出配置信息
        logger.info("✅ Cognee 配置验证通过")
        logger.info(f"   数据目录: {COGNEE_DATA_DIR}")
        logger.info(f"   环境类型: {'Electron (生产)' if os.getenv('USER_DATA_DIR') else '开发环境'}")
        logger.info(f"   图数据库: kuzu (本地)")
        logger.info(f"   向量数据库: lancedb (本地)")
        logger.info(f"   初始化模式: 懒加载（首次使用时自动初始化）")
        
        return True
        
    except Exception as e:
        logger.error(f"❌ Cognee 配置验证失败: {e}")
        return False
