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
from app.langgraph_agent.message_compactor import compact_or_handoff, truncate_tool_result, reset_compactor_state, get_compactor_state
from app.core.logging_config import get_logger

logger = get_logger(__name__)

# 最大工具调用轮次
MAX_TOOL_ROUNDS = 20

# 🔥 Prompt Caching: 静态 system prompt（角色规则 + 工具列表 + 路径规则）
# 这段文本每次请求完全相同，DeepSeek 自动命中前缀缓存
# 动态部分（章节/记忆/上下文）剥离到 build_messages_for_deepseek 的 dynamic_user_context
_STATIC_SYSTEM_PROMPT = """你是 NovelAI 智能写作助手，帮助用户创作和管理小说。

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


def _build_dynamic_context(state: AgentState) -> str:
    """构建动态上下文（每次请求变化的部分，放在 user turn 中）

    包含：章节信息 / 当前上下文 / 会话记忆 / 长期记忆
    与 static system prompt 分离，确保 DeepSeek 前缀缓存命中
    """
    from app.langgraph_agent.context_assembler import assemble_context_sections
    novel_context = state["core"].get("novel_context", {}) or {}

    context = assemble_context_sections(novel_context)
    return context if context else ""


def _build_system_prompt(state: AgentState) -> str:
    """构建 System Prompt — 保留向后兼容（返回静态部分）"""
    return _STATIC_SYSTEM_PROMPT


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
    """将已注册的原子工具转为 OpenAI function calling schema（惰性初始化）"""
    registry = get_tool_registry()
    atomic_names = {"glob", "grep", "read_file", "write_file", "search", "ask_user"}
    schemas = []
    for name in atomic_names:
        tool = registry.get(name)
        if tool:
            schemas.append(tool.to_schema())
    return schemas


# 🔥 Prompt Caching: 工具 Schema 预计算（静态，每次请求完全相同）
# stream_chat_with_tools 的 tools 参数也会被 DeepSeek 前缀缓存
_TOOL_SCHEMAS: list = []

def _get_tool_schemas() -> list:
    """获取工具 Schema（首次调用时初始化，后续复用静态缓存）"""
    global _TOOL_SCHEMAS
    if _TOOL_SCHEMAS:
        return _TOOL_SCHEMAS
    _TOOL_SCHEMAS = _tools_to_openai_schema()
    if _TOOL_SCHEMAS:
        logger.info(f"🔧 工具 Schema 已初始化: {len(_TOOL_SCHEMAS)} 个工具")
    return _TOOL_SCHEMAS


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

            # 🔥 结构化 matches（grep/glob 等返回的详细匹配结果）
            matches = data.get("matches")
            if matches and isinstance(matches, list) and len(matches) > 0:
                lines.append("")
                for i, m in enumerate(matches[:20]):
                    if isinstance(m, dict):
                        parts = []
                        if m.get("file"):
                            parts.append(m["file"])
                        if m.get("line"):
                            parts.append(f"L{m['line']}")
                        header = ":".join(parts) if parts else f"#{i+1}"
                        lines.append(f"  {header}: {m.get('content', '')}")
                    else:
                        lines.append(f"  [{i+1}] {m}")

            # 🔥 结构化 results（search 工具返回的结果列表）
            search_results = data.get("results")
            if search_results and isinstance(search_results, list) and len(search_results) > 0:
                lines.append("")
                for i, r in enumerate(search_results[:10]):
                    if isinstance(r, dict):
                        title = r.get("title", r.get("text", ""))
                        score = r.get("score", "")
                        lines.append(f"  [{i+1}] {title} (相关度: {score})")
                    else:
                        lines.append(f"  [{i+1}] {r}")

            content = data.get("content", "")
            if content and isinstance(content, str) and content.strip():
                # 🔥 工具结果截断：防止大文件（如章节全文）撑爆上下文
                lines.append(truncate_tool_result(content))
            return "\n".join(lines)
        else:
            return f"错误: {result.error}"
    except Exception as e:
        return f"工具执行异常: {e}"


# ═══════════════════════════════════════════════════════════
# 工具日志格式化（用户可读的工具调用和结果展示）
# ═══════════════════════════════════════════════════════════

def _format_tool_display(tool_name: str, args: dict) -> str:
    """将工具调用格式化为用户可读的展示文本"""
    displays = {
        "read_file": lambda a: f"📖 读文件: {a.get('file_path', '?')}",
        "write_file": lambda a: f"✏️ 写文件: {a.get('file_path', '?')} ({len(a.get('content', ''))} 字符)",
        "glob": lambda a: f"🔍 查找文件: {a.get('pattern', '?')}",
        "grep": lambda a: f"🔎 搜索文本: \"{_trunc(a.get('pattern', ''), 40)}\"",
        "search": lambda a: f"🧠 语义搜索: \"{_trunc(a.get('query', ''), 50)}\"",
        "ask_user": lambda a: f"💬 请求确认: {_trunc(a.get('question', ''), 40)}",
    }
    fn = displays.get(tool_name)
    return fn(args) if fn else f"🔧 {tool_name}"


def _format_result_summary(result_text: str) -> str:
    """从工具结果中提取一行摘要"""
    if not result_text or result_text.startswith("错误"):
        return ""
    for line in result_text.split("\n"):
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            return _trunc(stripped, 100)
    return ""


def _trunc(s: str, n: int) -> str:
    return s[:n-1] + "…" if len(s) > n else s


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

    # 2. 构建消息（Prompt Caching 优化：静态 system 与动态 context 分离）
    llm = get_llm_provider(model)
    static_system = _STATIC_SYSTEM_PROMPT
    dynamic_context = _build_dynamic_context(state)

    # 🔥 使用 build_messages_for_deepseek: system(static) → user(dynamic_ctx+input) → history
    # DeepSeek 自动对 system 块做前缀缓存，后续请求只需发 user turn
    from app.llm.prompt_cache_utils import build_messages_for_deepseek

    # 🔥 多轮对话：传入上一轮对话历史（2026最佳实践：checkpoint 恢复上下文）
    conversation_history = core.get("conversation_history", [])

    messages: list = build_messages_for_deepseek(
        static_system=static_system,
        dynamic_user_context=dynamic_context,
        user_input=user_input,
        history=conversation_history,
    )

    # 🔥 使用预计算的静态工具 Schema（与 static system 一样进缓存）
    tool_schemas = _get_tool_schemas()

    # 4. 工具使用循环
    final_output = ""
    tool_calls_made = 0

    # 🔥 重置压缩器状态（新会话从零开始）
    reset_compactor_state()

    for round_num in range(MAX_TOOL_ROUNDS):
        # 🔥 上下文预算管理：L1 滑出 + L2 压缩 + 交接检查
        messages, was_handoff = await compact_or_handoff(messages, model, user_input)
        if was_handoff:
            await push_log("� 交接完成：Agent 上下文已重置", log_type="thought")

        # 本轮累积的回答文本（中间回答用 push_log 入时间线，最终回答用 push_content）
        round_content = ""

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
                    round_content += chunk[8:]

            response = llm._stream_result
        except Exception as e:
            logger.error(f"LLM 调用失败: {e}")
            await push_content(f"\n❌ 处理失败: {e}\n")
            return update_core(state, final_output=f"处理失败: {e}", status="failed",
                              conversation_history=list(conversation_history) + [{"role": "user", "content": user_input}])

        # 解析响应
        if response.tool_calls:
            # 🔥 本轮有工具调用 → 将文本回答推入时间线（而非底部内容区）
            if round_content.strip():
                await push_log(round_content.strip(), log_type="answer")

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

                # 🔥 用户可读的工具调用日志（含参数和结果）
                tool_display = _format_tool_display(tool_name, tool_args)
                await push_log(tool_display, log_type="tool_call", tool_name=tool_name)
                result_text = await _execute_tool(tool_name, tool_args)
                result_summary = _format_result_summary(result_text)
                if result_summary:
                    await push_log(f"  → {result_summary}", log_type="thought", tool_name=tool_name)
                messages.append(LLMMessage(role="tool", content=result_text, tool_call_id=tc.id))
                tool_calls_made += 1

            continue

        # 纯文本响应 → 完成，推送最终回答
        if round_content.strip():
            await push_content(round_content.strip(), is_streaming=False, is_final=True)
        final_output = response.content or ""
        break
    else:
        logger.warning(f"达到最大工具调用轮次 {MAX_TOOL_ROUNDS}，强制总结")
        # 🔥 用最后收集的上下文生成总结，而非静默返回
        try:
            summary_prompt = LLMMessage(
                role="user",
                content="你已经完成了上述工具调用。请基于获得的全部信息，给用户一个简洁的最终回答。"
            )
            messages.append(summary_prompt)
            stream = llm.stream_chat_with_tools(
                messages=messages,
                tools=[],  # 不允许再调工具
                max_tokens=2000,
            )
            async for chunk in stream:
                if chunk.startswith("#content"):
                    await push_content(chunk[8:], is_streaming=True)
            response = llm._stream_result
            final_output = response.content if hasattr(response, 'content') else str(response)
        except Exception:
            final_output = "处理超时，已执行了较多步骤但未能完成任务。请重新描述您的需求。"
            await push_content(f"\n{final_output}\n")

    logger.info(f"✅ Agent 完成: {len(final_output)} 字, {tool_calls_made} 次工具调用")

    # 🔥 多轮对话：将本轮对话追加到历史（2026 最佳实践）
    new_history = list(conversation_history)
    # 添加用户输入
    new_history.append({"role": "user", "content": user_input})
    # 添加所有 assistant/tool 消息（跳过 system）
    for msg in messages:
        role = msg.get("role") if isinstance(msg, dict) else getattr(msg, "role", None)
        content = msg.get("content") if isinstance(msg, dict) else getattr(msg, "content", None)
        if role in ("assistant", "tool") and content:
            entry = {"role": role, "content": str(content)[:2000]}
            # 保留 tool_calls 结构（DeepSeek 需要知道调了哪个工具）
            if isinstance(msg, dict) and msg.get("tool_calls"):
                entry["tool_calls"] = msg["tool_calls"]
            if isinstance(msg, dict) and msg.get("tool_call_id"):
                entry["tool_call_id"] = msg["tool_call_id"]
            new_history.append(entry)
    # 最终回答
    if final_output:
        new_history.append({"role": "assistant", "content": final_output[:2000]})

    return update_core(
        state,
        final_output=final_output,
        status="completed",
        current_phase="completed",
        progress_percent=100,
        conversation_history=new_history,
        subagent_results=[{
            "worker": "Agent",
            "success": True,
            "result": final_output,
            "tool_calls": tool_calls_made,
            "summary": final_output[:200],
        }],
    )



