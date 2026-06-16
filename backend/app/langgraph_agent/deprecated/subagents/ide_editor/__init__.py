"""
IDEEditor Subagent - IDE/文件操作专家

职责：接收「已定稿的纯文本内容 + 目标章节元数据」，
     将其精准写入项目文件，并完成自闭环错误恢复。

与内容生成 Agent（Ghostwriter/Polisher）严格解耦：
- 本子图不做任何文本创作
- 内容生成 Agent 不关心文件路径、写入状态
"""

from app.langgraph_agent.subagents.ide_editor.graph import (
    create_ide_editor_graph,
    get_ide_editor_graph,
)

__all__ = ["create_ide_editor_graph", "get_ide_editor_graph"]
