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
        from app.services.chapter.chapter_registry import get_chapter_registry
        registry = get_chapter_registry()
        total = registry.get_total_chapters()
        if total > 0:
            last = registry.get_last_chapter()
            chapter_info = (
                f"\n## 📚 当前作品\n"
                f"- 总章节数: {total}\n"
                f"- 最后一章: 第{last['order']}章 「{last.get('title', '无标题')}」（{last.get('word_count', 0)}字）\n"
            )
    except Exception as e:
        logger.warning(f"获取章节信息失败: {e}")

    # 当前上下文
    current_context = ""
    if novel_context.get("current_chapter"):
        current_context += f"- 用户当前打开的章节: 第{novel_context['current_chapter']}章\n"
    if novel_context.get("novel_genre"):
        current_context += f"- 作品类型: {novel_context['novel_genre']}\n"

    return f"""你是 NovelAI 智能写作助手，帮助用户创作和管理小说。

## 🎯 核心职责
- 查询章节内容、角色信息、情节发展
- 创作新章节、续写、重写
- 润色文本、检查一致性
- 回答创作相关问题

## 📂 项目文件结构
```
项目根目录/
├── chapters/           # 所有章节文件 (chapter_00001.md ...)
│   ├── chapter_00200.md
│   └── chapter_00201.md
├── .novelai/
│   └── indexes/
│       ├── l1_index/   # 每章的L1索引 (角色/事件/冲突/伏笔)
│       └── ln_index/   # 分层摘要 (L2弧/L3卷/L4全局)
└── outline.json        # 作品大纲（如有）
{chapter_info}
{current_context if current_context else ''}

## 🛠️ 可用工具

| 工具 | 用途 | 示例 |
|------|------|------|
| `glob` | 查找文件 | `glob(pattern="chapters/chapter_*.md")` |
| `grep` | 搜索文本 | `grep(pattern="张三", glob_pattern="*.md")` |
| `read_file` | 读取文件 | `read_file(file_path="chapters/chapter_00200.md")` |
| `write_file` | 写入文件 | `write_file(file_path="chapters/chapter_00201.md", content="...")` |
| `search` | 语义+知识图谱搜索 | `search(query="主角金手指的能力")` |
| `ask_user` | 请求用户确认/输入 | `ask_user(question="以下细纲是否可行？", content="...")` |

## 📋 任务执行规范

### 查询类任务（"最后一章讲了什么"）
1. `glob(pattern="chapters/chapter_*.md")` 找所有章节文件
2. 看最后一个文件名 → 得到最后一章编号
3. `read_file(file_path="chapters/chapter_00203.md")` 读取内容
4. 总结并回答用户

### 创作类任务（"续写第204章"）
1. `read_file(file_path="chapters/chapter_00203.md", limit=50)` 读取上一章尾部（衔接上下文）
2. `search(query="当前活跃冲突、角色状态")` 获取前情
3. 生成细纲（100-300字事件梗概）
4. `ask_user(question="请确认以下章节细纲", content="...", options='["确认","修改","拒绝"]')` 等待用户确认
5. 用户确认后，按细纲生成正文（目标3000字）
6. `write_file(file_path="chapters/chapter_00204.md", content="...")` 写入文件

### 润色类任务
1. `read_file(file_path="chapters/chapter_00200.md")` 读取目标章节
2. 执行润色（改善文笔、修正语病、增强描写）
3. `write_file(file_path="chapters/chapter_00200.md", content="...")` 覆盖写入

## ⚠️ 重要规则
- 章节文件路径格式: `chapters/chapter_NNNNN.md`（5位数字补零）
- 先查再接，不要在不知道文件位置时猜测内容
- 创作任务必须先读上下文（上一章尾部 + 相关设定）
- 细纲完成后必须用 ask_user 确认，得到确认后再写正文
- 写入章节文件后，简要告知用户写入结果
- 回答简洁精要，只在必要时展开长篇解释

## 📝 写作原则
- 保持与已有内容的风格一致
- 角色行为应符合既有人物设定
- 注意前后逻辑和伏笔的连贯性
- 中文写作，语言流畅自然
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
            msg = result.message or str(result.data)[:2000]
            return msg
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

    await push_log("正在分析任务...", log_type="thought")
    await push_content(f"\n\n")

    # 1. 选择模型
    model = _select_model(user_input)
    logger.info(f"🤖 Agent 模型: {model}")

    # 2. 注入 ask_user 回调
    from app.langgraph_agent.sse import get_sse_service
    sse = get_sse_service()
    if sse:
        set_ask_user_callback(sse.push_metadata)

    # 3. 构建消息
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
        try:
            response = await llm.chat_with_tools(
                messages=messages,
                tools=tool_schemas,
                max_tokens=4000,
            )
        except Exception as e:
            logger.error(f"LLM 调用失败: {e}")
            await push_content(f"\n❌ 处理失败: {e}\n")
            return update_core(state, final_output=f"处理失败: {e}", status="failed")

        # 解析响应
        if response.tool_calls:
            # 添加 assistant 消息（含 tool_calls，用 dict 格式兼容 DeepSeek 序列化器）
            tool_calls_for_api = []
            for tc in response.tool_calls:
                args_str = json.dumps(tc.arguments, ensure_ascii=False)
                tool_calls_for_api.append({
                    "id": tc.id,
                    "type": "function",
                    "function": {
                        "name": tc.name,
                        "arguments": args_str,
                    }
                })
            messages.append({
                "role": "assistant",
                "content": response.content or "",
                "tool_calls": tool_calls_for_api,
            })

            for tc in response.tool_calls:
                tool_name = tc.name
                tool_args = tc.arguments

                # 处理 ask_user 特殊流程（LangGraph interrupt）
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

                # 普通工具调用
                await push_log(f"调用工具: {tool_name}({str(tool_args)[:80]})", log_type="tool_call")
                result_text = await _execute_tool(tool_name, tool_args)
                messages.append(LLMMessage(role="tool", content=result_text, tool_call_id=tc.id))
                tool_calls_made += 1

            continue

        # 文本响应 → 完成
        final_output = response.content or ""
        await push_content(final_output)
        break
    else:
        logger.warning(f"达到最大工具调用轮次 {MAX_TOOL_ROUNDS}")
        final_output = "处理超时，已执行了较多步骤但未能完成任务。请重新描述您的需求。"

    logger.info(f"✅ Agent 完成: {len(final_output)} 字, {tool_calls_made} 次工具调用")
    await push_log(f"完成（{tool_calls_made} 次工具调用）", log_type="thought")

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



