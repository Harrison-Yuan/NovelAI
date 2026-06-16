"""
Subagent 基础模块 - 🔥 已重构为子图架构

历史说明：
  此文件原包含 BaseSubagent 抽象类、SubagentRegistry 注册表等。
  在子图架构重构后，这些已不再需要：
  - 每个 Subagent 现在是独立的 LangGraph StateGraph（见 *_subagent.py）
  - 主图通过 graph.py 中的 state-transform 包装器调用子图
  - 注册/路由由 Supervisor 节点 + graph.py 条件边管理

保留内容：
  - SubagentType 枚举（供 Supervisor 决策和日志使用）
"""

from enum import Enum
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class SubagentType(str, Enum):
    """Subagent 类型枚举 - 五个专家系统"""
    ARCHITECT = "architect"           # 结构与大纲专家
    LORE_KEEPER = "lore_keeper"       # 知识管理专家
    GHOSTWRITER = "ghostwriter"       # 剧情写作专家
    POLISHER = "polisher"             # 风格润色专家
    IDE_EDITOR = "ide_editor"         # IDE/文件操作专家
