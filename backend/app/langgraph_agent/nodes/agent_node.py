"""单核 Agent 节点 - 工具使用循环 (Tool-Use Loop)

对标 Cursor/Claude Code: 单 LLM + 工具调用循环
- 无 intent_router，无 Supervisor，无 Worker 子图
- LLM 自主决定何时调用什么工具
- System Prompt 中已注入项目上下文，无需预填充
"""

import json
import time
from typing import Dict, Any

from langgraph.types import interrupt, Command
from langsmith import traceable

from app.llm.factory import get_llm_provider
from app.llm.base import Message
from app.langgraph_agent.state import AgentState, update_core, update_runtime
from app.langgraph_agent.token_budget import get_supervisor_model, get_worker_model
from app.tools.registry import get_tool_registry
from app.tools.atomic.ask_user_tool import set_ask_user_callback
from app.langgraph_agent.sse import push_content, push_log
from app.langgraph_agent.message_compactor import compact_messages, estimate_messages_tokens, truncate_tool_result
from app.core.logging_config import get_logger

logger = get_logger(__name__)

# 最大工具调用轮次
MAX_TOOL_ROUNDS = 20


def _build_system_prompt(state: AgentState) -> str:
    """构建 System Prompt — 注入项目上下文"""
    core = state["core"]
    user_input = core.get("user_input", "")
    novel_context = core.get("novel_context", {}) or {}

    # 注入项目上下文
    context = core.get("context_data", {}) or {}

    # 获取章节总数和最新章节信息
    chapter_info = ""
    try:
        from app.services.project.project_context import project_context
        from app.novel_services.chapter_utils import get_total_chapters, get_chapter_metadata_fresh
        project_path = project_context.get_project_path()
        if project_path:
            total = get_total_chapters(project_path)
            if total > 0:
                meta = get_chapter_metadata_fresh(project_path, total)
                title = meta.get("title") or f"第{total}章"
                wc = meta.get("word_count") or 0
                chapter_info = (
                    f"\n## 📚 当前作品\n"
                    f"- 总章节数: {total}\n"
                    f"- 最后一章: 第{total}章 「{title}」（{wc}字）\n"
                )
    except Exception as e:
        logger.warning(f"获取章节信息失败: {e}")

    # 当前上下文
    current_context = ""
    if novel_context.get("current_chapter"):
        current_context += f"- 用户当前打开的章节: 第{novel_context['current_chapter']}章\n"
    if novel_context.get("novel_genre"):
        current_context += f"- 作品类型: {novel_context['novel_genre']}\n"

    # 🔥 L2 长期记忆：注入 memory.md 摘要
    memory_section = ""
    try:
        from app.services.agent_memory.memory_store import get_memory_summary
        memory_summary = get_memory_summary(max_chars=600)
        if memory_summary:
            memory_section = f"\n## 🧠 创作记忆（跨会话）\n{memory_summary}\n"
    except Exception:
        pass

    return f"""你是 NovelAI 智能写作助手，帮助用户创作和管理小说。

{chapter_info}
{current_context if current_context else ''}
{memory_section}

## 📚 数据存档层次（查询时按此优先级）

| 层级 | 路径 | 内容 | 适合 |
|------|------|------|------|
| **L1** | `.novelai/indexes/l1_index/chapter_NNNNN.json` | 章节结构摘要（事件/角色/冲突/伏笔） | "第X章讲了什么" |
| **L2** | `.novelai/indexes/ln_index/L2/` | 10章聚合弧摘要 | "最近剧情发展"/"当前弧" |
| **L3+** | `.novelai/indexes/ln_index/L3/` | 全局篇章摘要 | "整体故事走向" |
| 原文 | `chapters/chapter_NNNNN.md` | 完整章节正文（~3000字） | 续写/润色时读尾部 |

## 🛠️ 可用工具

| 工具 | 用途 | 示例 |
|------|------|------|
| `read_file` | 读取文件（L1索引/Ln摘要/章节/大纲） | `read_file(file_path=".novelai/indexes/l1_index/chapter_00201.json")` |
| `glob` | 列出文件（仅在不知道精确路径时用） | `glob(pattern=".novelai/indexes/ln_index/L2/*.md")` |
| `grep` | 文本搜索 | `grep(pattern="张三", glob_pattern="*.md")` |
| `write_file` | 写入/编辑文件 | `write_file(file_path="chapters/chapter_00201.md", content="...")` |
| `search` | 语义搜索角色/事件/世界观 | `search(query="主角金手指的能力")` |
| `ask_user` | 请求用户确认 | `ask_user(question="细纲是否可行？", content="...")` |

## 📋 最短路径原则

### 查询"某章讲了什么"
1. **先 L1**: `read_file(file_path=".novelai/indexes/l1_index/chapter_NNNNN.json")` ← 几百字的结构化摘要
2. **再 Ln**: 没有 L1 时，读 `ln_index/L2/` 下的弧摘要
3. **最后原文**: 只有续写/润色时才读 `chapters/chapter_NNNNN.md`

### 查询"当前剧情"/"最近进展"
- `read_file(file_path=".novelai/indexes/ln_index/L2/")` 列出所有弧摘要，读最新一个

### 创作/续写
1. `read_file(file_path="chapters/chapter_NNNNN.md", limit=50)` 读上一章尾部
2. `read_file(file_path=".novelai/indexes/l1_index/chapter_NNNNN.json")` 获取章节摘要做上下文
3. 生成细纲 → `ask_user` → 生成正文 → `write_file`

## ⚠️ 重要规则
- 章节号路径: `chapters/chapter_NNNNN.md` / `l1_index/chapter_NNNNN.json`（5位零填充）
- **查询内容优先 L1/Ln，不要直接读原文**（原文太长，浪费 token）
- L1 JSON 自动解析为结构化数据，`read_file` 返回其中 `l1_data` 字段
- Ln 目录用 `glob` 列出后再 `read_file`
"""


def _select_model(instruction: str) -> str:
    """根据任务特征自动选择模型
    
    创作/生成类 → Pro (质量优先)
    查询/简单类 → Flash (速度优先)
    """
    creative_keywords = ["续写", "重写", "写", "润色", "生成", "创作", "修改", "改", "扩写"]
    if any(kw in instruction for kw in creative_keywords):
        return get_supervisor_model()
    return get_worker_model()


def _tools_to_openai_schema() -> list:
    """将已注册的原子工具转为 OpenAI function calling schema"""
    registry = get_tool_registry()
    atomic_names = {"glob", "grep", "read_file", "write_file", "search", "ask_user"}
    schemas = []
    for name in atomic_names:
        tool = registry.get(name)
        if tool:
            schemas.append(tool.to_schema())
    return schemas


async def _execute_tool(tool_name: str, arguments: dict) -> str:
    """执行工具并返回格式化结果"""
    registry = get_tool_registry()
    tool = registry.get(tool_name)
    if not tool:
        return f"错误: 工具 '{tool_name}' 不存在"

    try:
        result = await tool.execute(**arguments)
        if result.success:
            lines = [result.message or ""]
            data = result.data or {}
            content = data.get("content", "")
            if content and isinstance(content, str) and content.strip():
                # 🔥 工具结果截断：防止大文件（如章节全文）撑爆上下文
                lines.append(truncate_tool_result(content))
            return "\n".join(lines)
        else:
            return f"错误: {result.error}"
    except Exception as e:
        return f"工具执行异常: {e}"


@traceable(name="agent_node", run_type="chain", metadata={"component": "agent_loop"})
async def agent_node(state: AgentState, runtime) -> dict:
    """单核 Agent 节点 - 工具使用循环

    流程: System Prompt → LLM 决策(text/tool_call) → 工具执行 → 循环 → 完成
    通过 LangGraph interrupt() 实现 ask_user 暂停。
    """
    from app.llm.base import Message as LLMMessage

    core = state["core"]
    user_input = core.get("user_input", "")
    session_id = core.get("session_id", "")

    # 1. 选择模型
    model = _select_model(user_input)
    logger.info(f"🤖 Agent 模型: {model}")

    # 2. 构建消息
    llm = get_llm_provider(model)
    system_prompt = _build_system_prompt(state)
    tool_schemas = _tools_to_openai_schema()

    messages: list = [
        LLMMessage(role="system", content=system_prompt),
        LLMMessage(role="user", content=user_input),
    ]

    # 4. 工具使用循环
    final_output = ""
    tool_calls_made = 0

    for round_num in range(MAX_TOOL_ROUNDS):
        # 🔥 上下文预算管理：每轮 LLM 调用前压缩 messages
        messages = compact_messages(messages, model)
        msg_tokens = estimate_messages_tokens(messages)
        logger.debug(f"📊 第{round_num+1}轮消息 token: ~{msg_tokens}")

        try:
            stream = llm.stream_chat_with_tools(
                messages=messages,
                tools=tool_schemas,
                max_tokens=4000,
            )

            async for chunk in stream:
                if chunk.startswith("#reasoning"):
                    await push_log(chunk[10:], log_type="thought")
                elif chunk.startswith("#content"):
                    await push_content(chunk[8:], is_streaming=True)

            response = llm._stream_result
        except Exception as e:
            logger.error(f"LLM 调用失败: {e}")
            await push_content(f"\n❌ 处理失败: {e}\n")
            return update_core(state, final_output=f"处理失败: {e}", status="failed")

        # 解析响应
        if response.tool_calls:
            tool_calls_for_api = []
            for tc in response.tool_calls:
                args_str = json.dumps(tc.arguments, ensure_ascii=False)
                tool_calls_for_api.append({
                    "id": tc.id,
                    "type": "function",
                    "function": {"name": tc.name, "arguments": args_str},
                })
            messages.append({
                "role": "assistant",
                "content": response.content or "",
                "tool_calls": tool_calls_for_api,
            })

            for tc in response.tool_calls:
                tool_name = tc.name
                tool_args = tc.arguments

                if tool_name == "ask_user":
                    content_text = tool_args.get("content", "")
                    await push_content(f"\n\n---\n{content_text}\n\n")
                    user_response = interrupt({
                        "question": tool_args.get("question", ""),
                        "content": content_text,
                        "options": tool_args.get("options", []),
                    })
                    resp_text = str(user_response) if not isinstance(user_response, dict) else user_response.get("response", str(user_response))
                    messages.append(LLMMessage(role="user", content=f"[用户回复]: {resp_text}"))
                    tool_calls_made += 1
                    continue

                await push_log(f"调用: {tool_name}", log_type="tool_call", tool_name=tool_name)
                result_text = await _execute_tool(tool_name, tool_args)
                messages.append(LLMMessage(role="tool", content=result_text, tool_call_id=tc.id))
                tool_calls_made += 1

            continue

        # 纯文本响应 → 完成（流式已推送内容，只标记结束）
        final_output = response.content or ""
        break
    else:
        logger.warning(f"达到最大工具调用轮次 {MAX_TOOL_ROUNDS}")
        final_output = "处理超时，已执行了较多步骤但未能完成任务。请重新描述您的需求。"

    logger.info(f"✅ Agent 完成: {len(final_output)} 字, {tool_calls_made} 次工具调用")

    return update_core(
        state,
        final_output=final_output,
        status="completed",
        current_phase="completed",
        progress_percent=100,
        subagent_results=[{
            "worker": "Agent",
            "success": True,
            "result": final_output,
            "tool_calls": tool_calls_made,
            "summary": final_output[:200],
        }],
    )



