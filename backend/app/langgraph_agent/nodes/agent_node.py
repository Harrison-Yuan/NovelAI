"""单核 Agent 节点 - 工具使用循环 (Tool-Use Loop)

对标 Cursor/Claude Code: 单 LLM + 工具调用循环
- 无 intent_router，无 Supervisor，无 Worker 子图
- LLM 自主决定何时调用什么工具
- System Prompt 中已注入项目上下文，无需预填充
"""
import json
import time
import asyncio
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

## 🧠 思考规范（每次调用工具前，在心里明确三件事）

每次决定调用工具前，你的思考应该按以下三段结构展开：
1. **当前任务**（一句话）— 我此刻要完成什么
2. **调用意图**（为什么调这个工具）— 它将提供什么信息，我拿到后下一步做什么
3. **进度预估**（还需要几轮）— 距离完成任务预计还需要几轮工具调用

示例：
  任务: 重写第202章。意图: read_file(原文尾部) 拿到最近剧情后生成细纲。预计: 还需 5 轮。

## ⏳ 轮次预算（⚡关键）

**你最多只有 20 轮工具调用。** 请主动根据任务复杂度分配轮次：
- **简单查询**（"第3章讲了什么"）→ 1-3 轮
- **创作任务**（续写/重写/润色）→ 8-15 轮
- **复杂任务**（大纲+续写+提取）→ 15-20 轮

当接近轮次上限时（剩余 ≤3 轮），应停止收集信息，直接产出成果。
如果 20 轮内无法完成，最后 1 轮的回复必须包含两部分：① 已完成的内容 ② 仍需要用户做什么才能继续（用 `ask_user` 告知用户）。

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
| `write_file` | 写入/全量覆盖文件 | `write_file(file_path="chapters/chapter_00201.md", content="...")` |
| `edit_file` | 精准替换文件中的指定文本（old_string→new_string） | `edit_file(file_path="...", old_string="张三说道", new_string="张三低声说")` |
| `search` | 语义搜索角色/事件/世界观 | `search(query="主角金手指的能力")` |
| `extract_chapter_l1` | 按需提取章节 L1 结构摘要（事件/实体/冲突/伏笔） | `extract_chapter_l1(chapter_order=201)` |
| `ask_user` | 请求用户确认 | `ask_user(question="细纲是否可行？", content="...")` |

### 📝 写入工具选择指南

- **全文创建/全量替换**: 用 `write_file` — 建新章节、完全重写
- **局部修改/润色**: 用 `edit_file` — 改一段对话、修正一行文字、润色一个段落
- edit_file 的 old_string 必须唯一匹配文件内容（含空白字符），不唯一时扩大 old_string 使其唯一

## ⚡ 最短路径原则（⚡关键：每轮都是钱）

**每轮工具循环 = 一次 LLM API 调用 = 成本。越少轮次越快越便宜。**
你的核心指标是**轮次数最小化**，而不是工具调用数最小化。

### 🚨 硬性约束

| 规则 | 原因 |
|------|------|
| **同一层数据必须一轮读齐** | 读 6 章 L1 → 1 轮发 6 个 `read_file`，不 glob 确认 |
| **不确定文件存在？直接读** | `read_file("ch00195.md")` 报错后该轮再 `extract_chapter_l1`，不要先 glob |
| **extract 后禁止 read_file** | `extract_chapter_l1` 返回的 `detailed_summary` 就是摘要，无需再读 |
| **写后立即提取** | `write_file + extract_chapter_l1` 同一轮 |

### 反例（不可接受）
- ❌ `glob→read_file` 链：→用 `read_file` 直接读，失败就并行 `extract`
- ❌ 6 轮 `glob("chapters/195~200")` → 1 轮 6 个 `read_file` 完成
- ❌ `extract_chapter_l1→read_file(L1)` → extract 的 `detailed_summary` 即答案

## 📋 最短路径原则

### 查询"某章讲了什么"
1. **并行两路**: `read_file(L1) + read_file(ln_index/L2/)` 同一轮
2. **L1 缺失**: 直接 `extract_chapter_l1(chapter_order=NNN)` — 返回的 detailed_summary 即答案
3. **最后原文**: 只有续写/润色时才读，且只读尾部 50 行 (`limit=50`)

### 查询"当前剧情"/"最近进展"
- `read_file(file_path=".novelai/indexes/ln_index/L2/")` 列出所有弧摘要，读最新一个

### 创作/续写
1. 同一轮并行三路: `read_file(上一章尾部, limit=50) + read_file(上一章L1) + search(相关角色)`
2. 生成细纲 → `ask_user` → 生成正文 → `write_file`
3. **章节内容格式**: 写入文件时必须第一行为 `# 章节标题`，之后空行再接正文
4. **并行写入 + 提取**: 写完章节后，同一轮调用 `extract_chapter_l1(chapter_order=新章序号)` 确保 L1 入索引

## ⚠️ 重要规则
- 章节号路径: `chapters/chapter_NNNNN.md` / `l1_index/chapter_NNNNN.json`（5位零填充）
- **查询内容优先 L1/Ln，不要直接读原文**（原文太长，浪费 token）
- **互不依赖的工具请并行调用**，减少 API 轮次和成本
- L1 JSON 自动解析为结构化数据，`read_file` 返回其中 `l1_data` 字段
- Ln 目录用 `glob` 列出后再 `read_file`

### 🔢 章节号在路径中的正确格式

章节文件名使用 **5 位零填充**：第 3 章 = `chapter_00003.md`，第 195 章 = `chapter_00195.md`

✅ `glob(pattern="chapters/chapter_00195*")` — 匹配第 195 章
✅ `glob(pattern="chapters/chapter_0019[5-9]*")` — 匹配 195-199（用一条 glob 替代多条）
"""


def _build_dynamic_context(state: AgentState) -> str:
    """构建动态上下文（每次请求变化的部分，放在 user turn 中）

    包含：章节信息 / 当前上下文 / 会话记忆 / 长期记忆 / 叙事追踪
    与 static system prompt 分离，确保 DeepSeek 前缀缓存命中
    """
    from app.langgraph_agent.context_assembler import assemble_context_sections
    novel_context = state["core"].get("novel_context", {}) or {}
    core_state = state.get("core", {})

    context = assemble_context_sections(novel_context, core_state=core_state)
    return context if context else ""


def _build_system_prompt(state: AgentState) -> str:
    """构建 System Prompt — WritingRuleEngine 注入写作规则

    静态部分（_STATIC_SYSTEM_PROMPT）作为 DeepSeek 前缀缓存锚点，
    WritingRuleEngine 输出追加在其后（相同条件时规则一致，可命中缓存）。
    """
    from app.langgraph_agent.writing_rule_engine import get_writing_rule_engine
    from app.novel_services.chapter_utils import get_total_chapters
    from app.services.project.project_context import project_context

    core = state.get("core", {})
    novel_context = core.get("novel_context", {}) or {}

    # 获取当前阶段和作品类型
    phase = core.get("current_phase", "execution_loop")
    genre = novel_context.get("novel_genre", "")
    tension = core.get("tension_level", 0)

    # 获取当前章节号（下一章序号）
    chapter_num = 0
    try:
        project_path = project_context.get_project_path()
        if project_path:
            chapter_num = get_total_chapters(project_path) + 1  # 正在写的下一章
    except Exception:
        pass

    # WritingRuleEngine 激活规则
    engine = get_writing_rule_engine()
    rules_text = engine.get_active_rules(
        phase=phase,
        chapter_num=chapter_num,
        genre=genre,
        tension_level=tension,
    )

    if rules_text:
        return _STATIC_SYSTEM_PROMPT + "\n\n# 网文写作规则\n\n" + rules_text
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
    atomic_names = {"glob", "grep", "read_file", "write_file", "edit_file", "search", "extract_chapter_l1", "ask_user"}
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
                # 🔥 三段分级：按与当前章节的时间距离标注使用建议
                _apply_result_grading(search_results)
                lines.append("")
                for i, r in enumerate(search_results[:10]):
                    if isinstance(r, dict):
                        title = r.get("title", r.get("text", ""))
                        score = r.get("score", "")
                        grade_tag = f" {r.get('grade_label', '')}" if r.get('grade_label') else ""
                        lines.append(f"  [{i+1}] {title} (相关度: {score}){grade_tag}")
                    else:
                        lines.append(f"  [{i+1}] {r}")

            content = data.get("content", "")
            if content and isinstance(content, str) and content.strip():
                # 🔥 工具结果智能摘要：大文本保留头尾，中间替换为统计信息
                clen = len(content)
                if clen > 3000:
                    head = content[:1500]
                    tail = content[-1500:]
                    lines.append(f"{head}\n\n... [中间省略 {clen - 3000} 字符] ...\n\n{tail}")
                else:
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


def _apply_result_grading(results: list) -> None:
    """对搜索结果按时间距离标注使用建议（三段分级）"""
    try:
        from app.services.project.project_context import project_context
        from app.novel_services.chapter_utils import get_total_chapters
        from app.services.search.search_result_grader import grade_search_results
        
        project_path = project_context.get_project_path()
        if not project_path:
            return
        current = get_total_chapters(project_path)
        if current <= 0:
            return
        grade_search_results(results, current)
    except Exception:
        pass


def _build_task_anchor(user_input: str) -> str:
    """🔥 2026 最佳实践：构建任务锚点消息

    在工具循环中周期性注入，防止 LLM 注意力漂移丢失原始任务。
    对标 Cursor 的 task state re-injection 和 Claude Code 的 context refresh。

    每条锚点 ~30 tokens，成本极低，但能防止"重写202章 → 写成206章"类错误。
    """
    return (
        "🎯 你的当前任务（请忽略上方所有工具结果中的干扰信息，专注于此）：\n"
        f"  {user_input[:300]}"
    )


async def _self_review(llm, final_output: str, user_input: str) -> None:
    """🔥 2026 最佳实践：写后自审 — 对标 Cursor/Claude Code 的 self-review
    
    用 Flash LLM 快速审查刚写入的章节，用 3 条 checklist 检查。
    审查结果推入时间线供用户查看，不阻塞流程。
    """
    if len(final_output) < 200:
        return

    review_prompt = (
        "你是一个严格的审稿编辑。请用以下 3 条标准审查这段刚完成的写作内容：\n"
        "1. 是否遵循了 Show Don't Tell 原则（没有用抽象词概括情绪）\n"
        "2. 是否有逻辑矛盾（对话/行动与之前设定冲突）\n"
        "3. 文字节奏是否恰当（没有大面积平淡段落）\n\n"
        "如果全部通过，回复 '✅ 通过'。如果有问题，用 1-2 句指出来，格式 '⚠️ 建议: ...'\n\n"
        f"写作内容:\n{final_output[:2000]}"
    )
    try:
        response = await llm.chat(
            messages=[{"role": "user", "content": review_prompt}],
            max_tokens=200,
        )
        result = (response.content if hasattr(response, 'content') else str(response)).strip()
        if result and result != "✅ 通过":
            from app.langgraph_agent.sse import push_log
            await push_log(f"🔍 自审意见: {result}", log_type="answer")
    except Exception:
        pass  # 自审失败不阻塞主流程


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

    # 2. 构建消息（三层优先级保障：消息排序 + 显式标记 + 历史孤立）
    llm = get_llm_provider(model)
    static_system = _build_system_prompt(state)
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
    _wrote_chapter = False  # 🔥 自审反思：标记是否写入过章节
    
    # 🔥 2026 最佳实践：周期性任务锚点，防止工具循环中的注意力漂移
    # 问题：经过 5+ 轮工具调用后，LLM 对原始任务的注意力被工具结果完全淹没
    # 方案：每 TASK_ANCHOR_INTERVAL 轮注入一条任务锚点消息，重新锚定原始意图
    # 对标：Cursor 的 task state re-injection，Claude Code 的 context refresh
    TASK_ANCHOR_INTERVAL = 4  # 每 4 轮工具调用后重新锚定原始任务

    # 🔥 重置压缩器状态（新会话从零开始）
    reset_compactor_state()

    for round_num in range(MAX_TOOL_ROUNDS):
        # 🔥 轮次警告：剩余 ≤3 轮时提醒 LLM 规划产出
        remaining = MAX_TOOL_ROUNDS - round_num
        if remaining <= 3:
            await push_log(f"⏳ 剩余 {remaining} 轮工具调用。请停止收集信息，直接产出结果。", log_type="thought")

        # 🔥 上下文预算管理：L1 滑出 + L2 压缩 + 交接检查
        messages, was_handoff = await compact_or_handoff(messages, model, user_input)
        if was_handoff:
            await push_log("� 交接完成：Agent 上下文已重置", log_type="thought")
            # 交接后重新锚定任务
            messages.append(LLMMessage(role="user", content=_build_task_anchor(user_input)))

        # 🔥 周期性任务锚点：每 N 轮工具调用后重新注入
        if tool_calls_made > 0 and tool_calls_made % TASK_ANCHOR_INTERVAL == 0:
            messages.append(LLMMessage(role="user", content=_build_task_anchor(user_input)))
            logger.info(f"🎯 任务锚点注入: 第 {tool_calls_made} 轮工具调用后")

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
            # 🔥 本轮有工具调用 → 将文本回答推入时间线
            # 使用 response.content（已净化），不是 round_content（可能含虚构 XML）
            display_text = (response.content or "").strip()
            if display_text:
                await push_log(display_text, log_type="answer")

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

            # 🔥 2026 最短路径：同轮工具并行执行
            # 将非 ask_user 的工具用 asyncio.gather 并发执行，减少总延迟
            # ask_user 单独串行处理（interrupt 需要暂停执行）
            parallel_tasks = []  # (index, tool_name, tool_args, tc_id)
            for i, tc in enumerate(response.tool_calls):
                if tc.name == "ask_user":
                    continue
                parallel_tasks.append((i, tc.name, tc.arguments, tc.id))

            if parallel_tasks:
                # 并行执行所有非 ask_user 工具
                results = await asyncio.gather(*[
                    _execute_tool(name, args)
                    for _, name, args, _ in parallel_tasks
                ], return_exceptions=True)

                # 按序处理结果（推 log + 追加到 messages）
                for (idx, tool_name, tool_args, tc_id), result in zip(parallel_tasks, results):
                    if isinstance(result, Exception):
                        result_text = f"工具执行异常: {result}"
                    else:
                        result_text = result

                    tool_display = _format_tool_display(tool_name, tool_args)
                    await push_log(tool_display, log_type="tool_call", tool_name=tool_name)
                    result_summary = _format_result_summary(result_text)
                    if result_summary:
                        await push_log(f"  → {result_summary}", log_type="thought", tool_name=tool_name)
                    messages.append(LLMMessage(role="tool", content=result_text, tool_call_id=tc_id))

                    # 🔥 输出护栏：章节文件写入后校验格式
                    if tool_name in ("write_file", "edit_file") and not isinstance(result, Exception):
                        if not result_text.startswith("错误:"):  # _execute_tool 成功返回非"错误:"开头
                            fp = tool_args.get("file_path", "")
                            if "chapters/chapter_" in fp:
                                if tool_name == "write_file":
                                    _wrote_chapter = True
                                written = tool_args.get("content", "")
                                if written:
                                    first_line = written.strip().split('\n')[0] if '\n' in written else written.strip()
                                    if not first_line.startswith('#'):
                                        messages.append(LLMMessage(
                                            role="user",
                                            content=f"⚠️ 你写入的 {fp} 缺少 # 标题。请立即用 edit_file 修正。"
                                        ))

                    tool_calls_made += 1

            # 串行处理 ask_user（interrupt 必须暂停执行）
            for tc in response.tool_calls:
                if tc.name != "ask_user":
                    continue
                tool_args = tc.arguments
                content_text = tool_args.get("content", "")
                await push_content(f"\n\n---\n{content_text}\n\n")
                user_response = interrupt({
                    "question": tool_args.get("question", ""),
                    "content": content_text,
                    "options": tool_args.get("options", []),
                })
                resp_text = str(user_response) if not isinstance(user_response, dict) else user_response.get("response", str(user_response))
                question_text = tool_args.get("question", "")
                messages.append(LLMMessage(role="user", content=_build_task_anchor(user_input)))
                messages.append(LLMMessage(role="user", content=(
                    f"[用户回复你刚才的问题「{question_text}」]：{resp_text}"
                )))
                tool_calls_made += 1

            continue

        # 纯文本响应 → 推送净化后的内容（response.content 已过 response_cleaner）
        clean_text = (response.content or "").strip()
        if clean_text:
            await push_content(clean_text, is_streaming=False, is_final=True)
        final_output = clean_text
        break
    else:
        logger.warning(f"达到最大工具调用轮次 {MAX_TOOL_ROUNDS}，强制截断")
        # 🔥 2026 最佳实践：轮次耗尽时输出「部分完成 + 下一步」标记
        # 不关工具（避免 LLM 混乱），只引导输出已完成和下一步
        try:
            partial_prompt = LLMMessage(
                role="user",
                content=(
                    f"你已经达到了工具调用轮次上限（{MAX_TOOL_ROUNDS} 轮），任务可能未完全完成。\n"
                    f"请输出一次完整的最终回答，包含以下两部分：\n"
                    f"1. **已完成的内容**：你已经成功完成了哪些工作（如有产出，告知用户文件路径）\n"
                    f"2. **未完成/需要继续的内容**：还需要做什么才能完成任务，用户如何继续（用 ask_user 询问用户是否需要继续）\n"
                    f"不要恐慌，部分完成是正常的。如实告诉用户当前进展即可。"
                )
            )
            messages.append(partial_prompt)
            # 🟢 仍允许 ask_user，方便 LLM 询问用户是否继续
            stream = llm.stream_chat_with_tools(
                messages=messages,
                tools=tool_schemas,
                max_tokens=2000,
            )
            async for chunk in stream:
                if chunk.startswith("#content"):
                    await push_content(chunk[8:], is_streaming=True)
                elif chunk.startswith("#reasoning"):
                    await push_log(chunk[10:], log_type="thought")
            response = llm._stream_result
            final_output = response.content if hasattr(response, 'content') else str(response)

            # 如果 LLM 请求了 ask_user，就执行它
            if response.tool_calls:
                for tc in response.tool_calls:
                    if tc.name == "ask_user":
                        await push_content(f"\n\n---\n{tc.arguments.get('content', '')}\n\n")
                        final_output += f"\n\n{tc.arguments.get('content', '')}"
        except Exception:
            final_output = f"任务已完成部分内容，但达到工具调用上限（{MAX_TOOL_ROUNDS}轮）。您可以继续描述需求，Agent 将在下一轮继续执行。"
            await push_content(f"\n{final_output}\n")

    logger.info(f"✅ Agent 完成: {len(final_output)} 字, {tool_calls_made} 次工具调用")

    # 🔥 2026 最佳实践：自审反思（Self-Review Reflection）
    # 对标 Cursor/Claude Code：写完后自我审查，发现可改进点 → 用 edit_file 修正 → 再给用户
    if _wrote_chapter and final_output:
        await _self_review(llm, final_output, user_input)

    # 🔥 2026 最佳实践：conversation_history 接入 L2 压缩流水线
    # 对齐 message_compactor 的三阶模式（L1工作台 → L2压缩 → 状态注入）：
    #   L1: 保留最近 1 轮 user↔assistant 纯文本对话（不含 tool 细节）
    #   L2: 旧轮次通过轻量 LLM 蒸馏为 "会话摘要"
    #   注入: 摘要注入 dynamic context，下次对话只传摘要+最近1轮
    # 替代之前的暴力裁剪（不符合 2026 最佳实践）。
    from app.langgraph_agent.message_compactor import estimate_tokens as _est_tokens

    MAX_HISTORY_TOKENS = 3000  # 只保留最近对话的文本摘要（不含工具细节）

    # 构建本轮压缩文本：只用 user↔assistant 的纯文本内容，不含 tool calls
    new_history = list(conversation_history)
    new_history.append({"role": "user", "content": user_input})
    # 只追加 assistant 的纯文本回复（跳过 tool 调用细节）
    for msg in messages:
        role = msg.get("role") if isinstance(msg, dict) else getattr(msg, "role", None)
        content = msg.get("content") if isinstance(msg, dict) else getattr(msg, "content", None)
        if role == "assistant" and content and str(content).strip():
            new_history.append({"role": "assistant", "content": str(content)[:2000]})
    # 最终回答
    if final_output:
        new_history.append({"role": "assistant", "content": final_output[:2000]})

    # 🔥 L2 压缩：超出 token 预算时，用 LLM 蒸馏旧轮次为摘要
    async def _compress_history_to_summary(history: list) -> str:
        """L2 压缩：将旧对话蒸馏为摘要（对齐 compact_or_handoff 的 _l2_compress）"""
        try:
            from app.llm.factory import get_llm_provider
            from app.llm.base import Message as LLMMessage
            from app.llm.response_cleaner import clean as clean_response

            conversation_text = "\n".join(
                f"[{e['role']}] {e['content'][:300]}"
                for e in history
                if e.get("role") in ("user", "assistant")
            )[:2000]

            prompt = (
                "将以下对话历史压缩为 1-2 句话的摘要，"
                "只保留：用户问了什么 + Agent 做了什么 + 关键结果。"
                "不超过 150 字。"
            )
            llm = get_llm_provider("deepseek-v4-flash")
            msgs = [
                LLMMessage(role="system", content=prompt),
                LLMMessage(role="user", content=conversation_text),
            ]
            response = await llm.chat(msgs, max_tokens=200)
            result = clean_response(response.content) if hasattr(response, 'content') else ""
            return result.strip()[:300] if result else ""
        except Exception as e:
            logger.warning(f"L2 历史压缩失败: {e}")
            return ""

    # 检查是否需要压缩
    history_tokens = sum(_est_tokens(e.get("content", "")) for e in new_history) + len(new_history) * 4
    session_summary = ""

    if history_tokens > MAX_HISTORY_TOKENS and len(new_history) > 4:
        # 保留最近 2 条（user+assistant 配对），其余压缩
        keep_count = 2
        old_entries = new_history[:-keep_count]
        new_history = new_history[-keep_count:]

        # 异步压缩（不阻塞返回）
        session_summary = await _compress_history_to_summary(old_entries)
        if session_summary:
            # 将会话摘要前置到 history 头部
            new_history.insert(0, {
                "role": "user",
                "content": f"[之前的对话摘要] {session_summary}"
            })

    logger.info(
        f"📊 conversation_history: {len(new_history)} 条, "
        f"~{sum(_est_tokens(e.get('content','')) for e in new_history)} tokens, "
        f"摘要: {'✓' if session_summary else '✗'}"
    )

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



