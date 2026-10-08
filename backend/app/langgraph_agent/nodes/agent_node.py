"""单核 Agent 节点 - 工具使用循环 (Tool-Use Loop)

对标 Cursor/Claude Code: 单 LLM + 工具调用循环
- 无 intent_router，无 Supervisor，无 Worker 子图
- LLM 自主决定何时调用什么工具
- System Prompt 中已注入项目上下文，无需预填充
"""
import json
import asyncio
from typing import Dict, Any, Optional, List

import httpx

from app.llm.factory import get_llm_provider
from app.llm.base import ContextOverflowError, StreamResult
from app.langgraph_agent.state import AgentState, update_core
from app.langgraph_agent.token_budget import get_worker_model, get_agent_max_output_tokens
from app.langgraph_agent.sse import push_content, push_notice, push_thought
from app.langgraph_agent.message_compactor import (
    bound_tool_result,
    compact_after_overflow,
    compact_or_handoff,
)
from app.langgraph_agent.cancellation_manager import get_cancellation_manager
from app.langgraph_agent.event_log import set_current_event_log
from app.langgraph_agent.run_context import current_project_path, get_run_context
from app.tools.loop_guard import set_current_guard, LoopGuardState
from app.langgraph_agent.tool_schemas import get_tool_schemas
from app.langgraph_agent.tool_runner import sanitize_messages_for_api
from app.core.logging_config import get_logger

logger = get_logger(__name__)

# 最大工具调用轮次（安全网，非主出口——主出口是 task_done 显式完成 / 最终回答）
#
# 为什么从 20 抬到 80：harness（deepseek-harness）的 tool loop 直接写成 `while (true)`，
# 源码里没有任何步数常量，README 把它明列为已知限制（"No built-in turn budget"），
# 退出完全由数据驱动 —— 模型不再发 tool_call，或工具结果带 concludesTurn。
# 我们不敢照抄"没有上限"，因为这是桌面端、烧的是用户自己的 API key，必须留一根兜底。
# 但 20 根本不叫安全网，它是**常态出口**：一次都没读原文、没做跨章核对的整章创作
# 能在 20 轮里塞下，而"读三章旧文再动笔"的正常流程立刻就撞墙。
#
# 收口交给下面两根更准的闸（成本熔断 + 上下文压缩阈值），它们才分得清
# "这任务真需要这么多步"和"这循环跑偏了"。
MAX_TOOL_ROUNDS = 80

# 🔥 会话成本熔断（单位：**人民币元**）。
#
# 为什么不再是"累计 token 500,000"：原先的口径是 prompt_tokens + completion_tokens，
# 而 prompt_tokens 里绝大部分是**缓存命中**——DeepSeek 命中 0.02 元/M、未命中 1.0 元/M，
# 差 50 倍。长任务每轮重发的都是同一段前缀，于是旧口径在**惩罚最便宜的那件事**：
# 一次 20 轮、每轮 150K 上下文（80% 命中）的重活实际花费约 0.77 元，
# 却会在第 4 轮就撞掉 500K 的帽（此时真实花费不到一毛）。
#
# 现在按 llm_config.estimate_cost_rmb 的三档价换算成钱，帽设 3 元；到 80% 先注入一次
# 收尾指令。两道都**只是注入提示、不中断循环**（与 harness 的 advisory 立场一致）：
# 硬停会把已经烧掉的钱和已经写了一半的正文一起作废，那比让用户多等一轮糟。
COST_BUDGET_RMB = 3.0
COST_WARN_RATIO = 0.8

# 🔥 上下文溢出后的恢复次数（每轮最多压一次重发；任何一次成功响应即清零）。
#
# 这条常量是"质量信任长度"那个争论的答案 —— 我们**不**预先设一个 `min(窗口, 128K)`
# 的信任上限，理由三条：
#   1. DeepSeek 自己的 harness 给 deepseek-v4-flash 配的就是 DEFAULT_CONTEXT_WINDOW
#      = 1_000_000，且出厂 bundle 里没有任何 modelPolicies / thresholdRatio 覆盖 ——
#      官方用法就是 0.8 × 1M 打在长上下文上。这是能拿到的最权威依据。
#   2. 当年那条 128K 硬上限写的理由其实是**可达性**论证（"0.85×1M=850K 才触发交接，
#      实际交接永远不会触达"），不是质量测量。它是在用一条长度上限解一个"阈值够不着"的
#      问题，而那个问题这次已经从别处解掉了（删交接的轮数条件 + 抬轮次帽）。
#   3. 压力估算器实测不低估中文：tiktoken 就绪时 1.22 token/字，降级路径也已改成偏保守。
#
# 但"没有实测依据"这件事是真的 —— 所以对策不是猜一个信任长度（那是预防性猜测，猜小了就
# 白白丢上下文），而是**信错了也能自愈**：provider 明确回 400 超长时强制压缩重发一次。
# 上限取 1，对齐 harness 的 maxOverflowRetries 默认值：压一次还装不下，说明超重的是
# 头部本身（system + 工具定义），那不是重试能解决的。
MAX_OVERFLOW_RECOVERIES = 1

# 🔥 空转防护上限：本次任务内允许注入引导语的次数（仅在无可见进展时累加）。
# 超过后自动终止（Loop Engineering 分层退出：无进展检测 > 硬性轮次上限）。
NO_PROGRESS_LIMIT = 2

# 🔥 输出截断单独处置上限：finish_reason == "length" 表示模型把输出预算花完、
# 正文与工具调用都来不及产生（thinking=enabled 下思考与正文共享同一份 max_tokens）。
# 它与"模型真的无话可说"是两种故障，必须分账：混计会把截断误判为空转，
# 并向用户输出"请重新描述需求"这类把系统缺陷转嫁给用户的误导文案。
# 依据：Anthropic 对 stop_reason=max_tokens 的处置是"抬预算或续写"，不是重新引导；
# openai-agents-python #4513 亦将 length+空输出 与 stop+空输出 区别对待。
# 🔥 处置是"有限次切小动作的续写引导"，不是"抬预算重试"：预算已由
# token_budget.get_agent_max_output_tokens() 一次给宽（见该处理由），
# 撞顶因此是真正的异常而非常态，不需要恢复策略；需要的是如实上报（见 turn_truncated）。
TRUNCATION_RETRY_LIMIT = 2

# 🔥 System Prompt 由 Prompt Registry 统一管理
# 模板位置: prompt_registry/prompts/agent/agent_system.json
# 内容: 角色定义 + 工具描述 + 路径规则（写作规则由模型按需 read_file 拉取，见 §5.3）
# 动态上下文（章节/记忆/剧情阶段）通过 _build_dynamic_context 注入 user turn
# 实现前缀缓存与集中管理的平衡


def _build_dynamic_context(state: AgentState) -> str:
    """构建动态上下文（每次请求变化的部分，放在 user turn 中）

    常驻的是"续写不可缺、模型又不会自己去查"的四样（§6.5 T4，翻案此前
    "只注入最小锚点"的决定——那条纪律对齐了 coding agent 的干净上下文，
    但写续写的模型与查代码的模型不一样：它不知道自己没读过第 7 章，
    于是不会去查，只会编。骨架类信息必须喂到嘴边）：

    · current_context —— 用户此刻在操作哪一章（定位锚）
    · story_so_far    —— 全书骨架（顶层 Ln）+ 最近弧摘要（预算固定且小）
    · recent_summaries—— 最近 3 章的 L1 摘要（衔接段的直接依据）
    · character_state —— 本章相关角色的当前状态（交集筛选，不是全量档案）
    · outline_context —— 大纲与当前位置（写偏了模型能看见自己偏了）

    其余（原文、完整账本、伏笔清单、写作规则）一律按需读取；
    index_coverage 是"能力缺口"提示而非业务状态，无缺口时零 token。
    """
    from app.prompt_registry import build_context_sections

    optional = [
        "current_context",
        "story_so_far",
        "recent_summaries",
        "character_state",
        "outline_context",
        "index_coverage",
    ]

    context_text, _section_map, _dropped = build_context_sections(
        state=state,
        optional_sections=optional,
    )
    context_text = context_text or ""

    # 📌 外部环境变化（对齐 harness file-change notice）：WatchService 检测到的
    # 章节/追踪/世界观变化注入下一轮上下文，让 agent 主动感知外部修改。
    try:
        from app.langgraph_agent.notices import (
            mark_consumed,
            read_unconsumed_notices,
            render_notices,
        )

        project = current_project_path()
        if project is not None:
            records = read_unconsumed_notices(project)
            if records:
                notice_text = render_notices(records)
                if context_text:
                    context_text += "\n\n" + notice_text
                else:
                    context_text = notice_text
                mark_consumed(project, records[-1]["seq"])
    except Exception:  # noqa: BLE001
        pass  # notice 注入失败不影响主流程

    return context_text


async def _understanding_gate() -> None:
    """理解覆盖度闸门（§6.5 T5）：有缺口 ⇒ 排一轮对账 + 当着作者的面说一句。

    补排这一轮是第五个触发点：open/import/保存/删章（T3）都是"书变了"触发，
    而此刻是"作者在等结果"——上一轮构建失败留下的缺口，没有这次就没人补，
    作者只能干等一份永远不会自己好的理解。排了任务，措辞里的"正在补齐"才是真话。

    尺子是 `understanding.get_coverage`（与 index_coverage 段同一个产地）；
    算不出来就当没有缺口放行——闸门不许把自己的故障变成续写被卡。
    """
    from app.services.summary import understanding

    project = current_project_path()
    if project is None:
        return
    try:
        cov = await asyncio.to_thread(understanding.get_coverage, project)
    except Exception as e:  # noqa: BLE001
        logger.debug(f"理解闸门读数失败（本轮放行）: {e}")
        return
    if cov.complete:
        return
    understanding.ensure_understanding(project, reason="run_gate", delay_s=0)
    await push_notice(cov.author_line(), kind="info")


def _build_system_prompt(state: AgentState) -> str:
    """构建 System Prompt — 通过 Prompt Registry 渲染

    使用 PromptRegistry.render("agent.system", state) 生成完整 system prompt。
    Registry 负责：
    1. 从 templates/prompts/agent/agent_system.yaml 加载模板
    2. 按 ContextPolicy 注入上下文段（写作规则/参考改为 LLM 按需 read_file 拉取）

    🔥 缓存策略：agent_system.yaml 不含动态上下文段，
    因此 rendered.content 在相同条件下可命中 DeepSeek 前缀缓存。
    """
    from app.prompt_registry import get_prompt_registry

    # 子运行（被 spawn_subagent 派出去的那一轮）换模板的另一支：面向作者的对话准则
    # 对它全是误导。旗标由 subagent.run_subagent_once 打进 context_data。
    # 主 Agent 这条路径上 delegated 恒为 False，渲染结果与改动前逐字一致 ——
    # 这个模板刻意保持静态就是为了命中 DeepSeek 前缀缓存，多一个分支不能动到它。
    delegated = bool((state.get("core") or {}).get("context_data", {}).get("delegated"))

    try:
        registry = get_prompt_registry()
        result = registry.render("agent.system", state, extra_vars={"delegated": delegated})
        if result.warnings:
            logger.debug(f"System Prompt 渲染警告: {result.warnings}")
        return result.content
    except KeyError as e:
        logger.warning(f"PromptAsset 未注册，使用回退 prompt: {e}")
        return _fallback_system_prompt(state)
    except Exception as e:
        logger.error(f"System Prompt 渲染失败: {e}")
        return _fallback_system_prompt(state)


def _fallback_system_prompt(state: AgentState) -> str:
    """回退 System Prompt（当 Registry 不可用时）

    保持与原有 _STATIC_SYSTEM_PROMPT 相同的内容，
    确保升级过程中不中断服务。
    """
    static = (
        "你是一个写网文的 AI 助手。核心原则：把任务真的做完，而不是尽快收尾。\n\n"
        "[思考] 调用工具前想三件事(控制在80字内): 当前任务/调哪个工具为什么/还缺哪些信息。\n\n"
        "[节奏] 轮次不是考核指标。互相独立的查询在同一轮并行发出；"
        "但不要为了少用几轮把多个问题合并成一次模糊查询——返工比多花一轮贵。"
        "信息没齐就别收尾，也别用\"要不要我继续\"把活儿推回给用户。\n\n"
        "[工具]\n"
        "- read_file(path, offset, limit): 读文件。L1 JSON 自动解析为摘要\n"
        "- write_file(path, content): 全量覆盖写入\n"
        "- edit_file(path, old_string, new_string): 精准替换(old_string必须唯一匹配)\n"
        "- glob(pattern, path): 按模式查找文件（不要凭章节号猜章节文件名，文件名由后端生成且会变）\n"
        "- grep(pattern, glob_pattern): 文本搜索\n"
        "- search_chapters(query, limit): 按关键词逐章检索正文（默认凑满 5 章就停手，"
        "停手时「没有更多」不成立；精确匹配，不是语义搜索）\n"
        "- extract_chapter_l1(chapter_id): 提取章节 L1 摘要\n"
        "- deslop_chapter(chapter_id): AI 味自检清单(疑似AI味用词/弱化副词/章末总结体/书面语)\n"
        "- reverse_import(chapter_range): 逆向导入已有章节\n"
        "- scan_market(...): 扫榜分析市场趋势\n"
        "- write_short_story(...): 触发短篇写作流程\n"
        "- analyze_structure(chapter_range): 跨章节聚合分析\n"
        "- task_done(summary): 完成后调用,宣告本轮结束\n\n"
        "[数据优先级] L1 > L2 > 原文。创作/续写才读原文,且只读尾部。\n\n"
        "[输出约束] 禁止在回复中使用任何表情符号、emoji、颜文字。仅使用纯文本表达。\n\n"
        "[推荐流程]\n"
        "新书: read_file(refs/writing-workflow.md) → Phase1→5\n"
        "续写: read_file(tracking/context.md)+角色状态 → 正文 → deslop_chapter → edit修复\n"
        "大修: read原文 → deslop_chapter → edit逐个修复 → 再自审\n"
        "写作规则/参考: 按需 read_file(rules/xxx.json) / read_file(refs/xxx.md)\n"
        "写完后必须: deslop_chapter自检 + write_file+extract_chapter_l1同一轮"
    )

    return static


def _result_spill_root():
    """超长工具结果的落盘根目录 = 本次运行的作品根。

    没开作品就没有可写的相对目录，返回 None，bound_tool_result 退回纯截断
    （不报错、不丢结果）。
    """
    try:
        return current_project_path()
    except Exception:  # noqa: BLE001
        return None


# ═══════════════════════════════════════════════════════════
# 工具 Schema / 执行 / 消息净化已迁移（2026 重构）：
#   - app.langgraph_agent.tool_schemas  → get_tool_schemas（签名缓存 + Skill 过滤）
#   - app.langgraph_agent.tool_runner   → execute_tool / sanitize_messages_for_api
# agent_node 仅从两模块导入使用，保持核心执行链单一职责。
# ═══════════════════════════════════════════════════════════


def _get_session_event_log(session_id: str):
    """惰性获取会话事件流（基于当前项目路径；未打开项目时返回 None）

    🔥 事件流是会话的唯一事实源（对齐 dsh「模型可见即已记录」）：
    LLM 请求/响应、工具调用、对话消息、轮次边界全部追加到
    events/{session_id}.jsonl，conversation_history / trajectory 均为派生视图。
    """
    try:
        from app.langgraph_agent.event_log import open_session_event_log

        pp = current_project_path()
        if not pp:
            return None
        return open_session_event_log(pp, session_id)
    except Exception as e:
        logger.debug(f"会话事件流初始化失败: {e}")
        return None


def _record_assistant_answer(
    event_log, session_id: str, text: str, model: Optional[str] = None
) -> None:
    """本轮交付的答案写进事件流 —— **由产生它的人写**，不由传输层反推。

    这条 `assistant/message` 以前是 `ws_agent` 从 SSE 帧里折出来的：把带 round 的
    content chunk 拼成"每轮阶段回复"，再取"最后一个非空的轮次"当最终回复。那是
    第四份折叠，也是最脆的一份 —— 它的正确性依赖推送时机、`round` 缺省值
    （前端 `?? 0`、后端 `or 1`，同一个字段两套解释，P2 的成因），以及"模型这轮
    到底有没有把话说完"。而写入方手上本来就攥着这轮交付的那段正文
    （`answer_text`，见它的定义处为什么不是 `final_output`），中间绕一趟网络
    序列化只会丢信息。

    token 记账也一并由这里算：`build_turn_metadata` 是全仓唯一的换算处，
    与传输层收尾那帧 stats 同源（同一函数、同一份 `SessionTokenStats`）。
    """
    if event_log is None or not (text or "").strip():
        return
    try:
        from app.llm.token_tracker import build_turn_metadata, get_token_tracker

        stats = get_token_tracker().get_stats(session_id)
        event_log.record_chat_message(
            "assistant", text, metadata=build_turn_metadata(stats, model)
        )
    except Exception as e:
        # 写失败不能掀翻收尾：正文已经流式推给用户了，这里丢的是"下一轮的记性"。
        # 但它必须留下声音 —— 静默丢的结果是作者觉得 agent 失忆，查不到原因。
        logger.error(f"❌ assistant/message 写入失败（本轮答案不会进入下轮上下文）: {e}")


async def _execute_tool(
    tool_name: str, arguments: dict, on_result=None, call_id=None, argument_error=""
) -> str:
    """执行工具并返回格式化结果

    🔥 已迁移到 app.langgraph_agent.tool_runner.execute_tool（统一执行入口，
    含审批/追踪/E3 Skill 过滤）。此处保留薄包装避免散落调用点重复 import。

    on_result 透传给 tool_runner：拿回结构化工具结果（见其 docstring）。
    call_id 透传：模型铸造的 tool_call id 要一路带到事件流，同轮并发调用的
    call/result 配对靠它，不靠数组下标。
    argument_error 透传：参数没解析成字典时（多半是流里被截），不进工具本体，
    直接把解析层的诊断回给模型 —— 让它看见"收到 3484 字符"，而不是一句"你漏传了"。
    """
    from app.langgraph_agent.tool_runner import execute_tool as _run

    return await _run(
        tool_name, arguments, on_result, call_id=call_id, argument_error=argument_error
    )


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
        "search_chapters": lambda a: f"🔍 检索正文: \"{_trunc(a.get('query', ''), 50)}\"",
        "task_done": lambda a: "🏁 任务完成",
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


def _get_written_chapter_files(tool_calls_log: list) -> list:
    """从工具调用日志中提取本轮写入/编辑过的章节文件（相对路径，去重）

    判据用 chapter_identity.chapter_no_from_path（父目录必须是 chapters/ 且文件名
    能反解出编号），不再用 `"chapters/chapter_" in fp` 这种字符串包含——后者会把
    `mychapters/chapter_x.md`、`chapters/chapter_backup/…` 也当成章节去校验。
    """
    from app.services.chapter.chapter_identity import chapter_no_from_path

    files = []
    for tc in tool_calls_log:
        if tc.get("name") not in ("write_file", "edit_file"):
            continue
        fp = tc.get("args", {}).get("file_path", "")
        if not fp or chapter_no_from_path(fp) is None:
            continue
        if fp not in files:
            files.append(fp)
    return files


def summarize_turn_writes(tool_calls_log: list) -> dict:
    """这一轮 AI 说的话里，有几处真的落到了盘上、有几处只停在待审。

    为什么单独一个判据：`task_done` 的产物校验只看"章节文件存在且非空"，而**提案根本不
    写盘** —— 文件当然存在且非空。于是"整轮改动全被闸门扣住"照样能通过校验，模型可以
    理直气壮地宣布任务完成，而作者的稿子一个字没变。这不是模型在撒谎，是校验放它过了。

    判据取工具自己申报的 `gated` 旗标（结构化），不去解析回执文案 —— 让结论依赖
    读一句人话，等于把结论重新变成散文解析。
    """
    gated = written = 0
    for tc in tool_calls_log:
        if tc.get("name") not in ("write_file", "edit_file", "create_chapter"):
            continue
        if not tc.get("success", True):
            continue  # 失败的那一次既没写盘也没提提案，两种下落都不算
        if tc.get("gated"):
            gated += 1
        else:
            written += 1
    return {"gated": gated, "written": written}


# 一句系统补记，而不是替模型重写它的话：作者看见的仍是模型自己的结论，
# 只是底下多了一行署着名的实话。措辞刻意硬 —— 这一行存在的唯一理由就是
# 阻止"完成"这两个字在稿子没变的情况下被单独读到的那一次。
_PENDING_ONLY_NOTE = (
    "（系统补记：本轮 {gated} 次写入**全部停在待审**，磁盘上的正文一个字都没有改变。"
    "请逐处确认或放弃，那之后才算完成。）"
)


def _verify_chapter_files(files: list) -> list:
    """校验章节文件是否存在且非空，返回未通过校验的文件列表"""
    from pathlib import Path

    pp = current_project_path()
    if not pp:
        return files
    project_root = Path(pp).resolve()
    missing = []
    for fp in files:
        resolved = (project_root / fp).resolve()
        try:
            resolved.relative_to(project_root)
        except ValueError:
            missing.append(fp)
            continue
        if not resolved.exists() or not resolved.read_text(encoding="utf-8").strip():
            missing.append(fp)
    return missing


def _read_written_body(tool_args: dict) -> str:
    """本轮工具"写了哪一段正文"—— write_file 直接给 content，
    edit_file 给的是 old_string/new_string，取新串。

    审计与格式护栏都吃这个值。以前只取 content，于是 edit_file 的局部改写
    永远走不进质量闭环——而改稿恰恰是 AI 味最容易被留下的地方。
    """
    return tool_args.get("content") or tool_args.get("new_string") or ""


def _h1_missing_for(tool_name: str, content: str) -> bool:
    """这一次写入是否漏了 H1 标题行 —— 只对 write_file 有意义。

    write_file 是唯一以"整份文件"为写入单位的工具，它的 content 本该带 # 标题。
    另外两个写章工具递到这里的是完全不同的东西：

      edit_file      → new_string，正文中间某一段的片段，本来就不可能以 # 开头
      create_chapter → content 按契约**必须不含** H1（标题由工具自己 render 出来，
                       开头带 # 会被直接拒收）

    所以"首行是不是 #"这个问题，对这两者永远回答"不是"。护栏原先不分工具地一律
    校验，于是每一次局部改写都会注入一条假的"⚠️ 缺少 # 标题，请立即用 edit_file
    修正"——模型真照着补，就把第二个 H1 插进了段落中间。

    空内容返回 False：没什么可校验的，也不该为此催模型去补一个标题。
    """
    if tool_name != "write_file":
        return False
    if not content or not content.strip():
        return False
    return not content.strip().split("\n")[0].lstrip().startswith("#")


# 会改动章节正文的工具名单。注意判据不是这张名单，而是工具自己声明的 chapter_no
# （见 _chapter_write_effect）；名单只回答"这一类工具算不算在写正文"。
CHAPTER_WRITE_TOOLS = ("write_file", "edit_file", "create_chapter")


def _chapter_write_effect(tool_name: str, data: dict) -> Optional[int]:
    """这一轮工具是否真的改掉了某一章的正文？是则返回 chapter_no，否则 None。

    为什么不再从入参反推：旧写法是 `chapter_no_from_path(tool_args["file_path"])`，
    而 create_chapter 压根没有 file_path 参数 —— 反推得 None，于是"通知前端重拉列表"
    和"质量审计"整块静默跳过。结果是 AI 回报"章节已生成"、盘上数据全对，
    作者却刷新半天也看不见。这类"编排层替工具猜它改了什么"的猜错没有任何一处会发现，
    因为工具名会一直加、名单不会有人回头核对。

    现在读工具回传的 data：三个写章工具都带 chapter_no，将来新增的写章工具
    只需在名单里署个名，效果不必再被猜第二遍。

    审阅模式下的提案**不算写盘**：它一个字都没写，出参却同样带着 chapter_no，
    必须用 proposal_id 把它择出去 —— 否则前端会在改动尚未生效时就去重读正文。
    """
    if tool_name not in CHAPTER_WRITE_TOOLS:
        return None
    if data.get("proposal_id"):
        return None
    no = data.get("chapter_no")
    return no if isinstance(no, int) else None


async def _on_chapter_written(chapter_no: int) -> None:
    """章节写完之后：通知前端刷新 + 更新追踪文件（零 LLM 调用）。

    一切以 chapter_no 为入口，标题/字数/位置全部现读现算。旧实现在这里用
    `Path(fp).stem` 当章节标识推给前端、再用正则从文件名里抠一个数字当"第几章"
    写进追踪文件——推给前端的不是身份，写进文件的既不是编号也不是真实顺序。
    """
    from app.novel_services import chapter_utils
    from app.services.chapter.chapter_identity import format_id
    from app.langgraph_agent.tracking_state import get_tracker

    pp = current_project_path()
    entry = chapter_utils.get_chapter(pp, chapter_no) if pp else None
    if entry is None:
        logger.warning(f"⚠️ 章节 {format_id(chapter_no)} 写盘后未在清单里，跳过追踪更新")
        return

    await push_content(
        "",
        actions=[{
            "type": "chapter_saved",
            "chapter_id": entry.chapter_id,
            "chapter_no": str(entry.chapter_no),
        }],
    )
    logger.info(f"📡 SSE 推送章节写入: {entry.chapter_id}（第{entry.order}章）")

    if not pp:
        return
    tracker = get_tracker(pp)
    tracker.update_context(
        chapter_no=chapter_no,
        summary=f"已写入（{entry.word_count}字）",
        recent_ops=f"[Agent写入] {entry.chapter_id}",
    )
    tracker.append_timeline(
        chapter_no=chapter_no,
        chapter_title=entry.title,
        word_count=entry.word_count,
        core_event=f"[Agent写入] {entry.chapter_id}",
    )


async def _on_chapter_proposed(file_path: str) -> None:
    """改动进了待审队列之后通知前端：这一章有待审项。

    与 _on_chapter_written 的根本区别是**这里什么都不更新**：追踪账本、时间线、
    字数摘要写的都是"已发生的改动"，而提案尚未生效。记进去就等于往账本里写假账，
    下一轮上下文恢复时模型会以为自己已经改过这一章。
    """
    from app.services.chapter.chapter_identity import chapter_no_from_path, format_id
    from app.services.chapter.chapter_proposal import ChapterProposalStore

    chapter_no = chapter_no_from_path(file_path)
    pp = current_project_path()
    if chapter_no is None or not pp:
        return

    chapter_id = format_id(chapter_no)
    pending = ChapterProposalStore(pp).count_pending_by_chapter().get(chapter_id, 0)
    await push_content("", actions=[{
        "type": "proposal_pending",
        "chapter_id": chapter_id,
        "chapter_no": str(chapter_no),
        "pending": str(pending),
    }])
    logger.info(f"📡 SSE 推送待审提案: {chapter_id}（累计 {pending} 份）")


def _build_tool_reflection(tool_name: str, error_text: str) -> str:
    """构建工具失败反思消息（对齐 trae-agent 的 REFLECTING 步骤）

    以 ⚠️[reflection] 前缀标记，注入为 user 角色（见调用处注释）：
    _build_conversation_history 只保留 user 的原始输入与 assistant 实质性回答，
    因此反思只作用于当前工具循环，不污染跨轮对话历史。
    """
    first_line = (error_text or "").strip().split('\n')[0][:200]
    return (
        f"⚠️[reflection] 工具 {tool_name} 执行失败：{first_line}\n"
        "请分析失败原因后选择修正动作：\n"
        "1. 参数问题 → 修正参数后重试\n"
        "2. 资源不存在 → 先用 read_file/glob 确认正确路径\n"
        "3. 状态冲突 → 读取目标文件确认当前内容后再操作\n"
        "不要重复完全相同的失败调用。"
    )


def _is_substantive(text: str) -> bool:
    """🔥 判断 assistant 消息是否有实质性内容，过滤中间态过渡性噪声

    工具循环中的 intermediate assistant 消息常包含：
    - 过渡性文本："让我先看看..."、"好的，我来查一下"、"根据你的要求..."
    - 无信息量的短句："好的"、"明白了"、"等一下"

    这些文本对后续对话历史无价值，反而污染上下文窗口，应过滤掉。

    Args:
        text: assistant 消息的文本内容

    Returns:
        True 表示有实质内容，应保留；False 表示过渡性噪声，应丢弃
    """
    t = text.strip()
    if not t or len(t) < 8:
        # 极短文本（< 8 字）无实质信息
        return False

    # 过渡性关键词匹配（短文本 + 特定句式 = 过渡性文本）
    transitional_starters = [
        "让我", "我先", "好的", "我来",
        "让我看看", "让我分析", "让我查",
        "我来看", "我来查", "我理解",
        "正在", "开始", "首先",
        "根据你的", "根据您", "按照你",
        "明白了", "知道了", "等一下",
    ]
    if len(t) < 50 and any(t.startswith(p) for p in transitional_starters):
        return False

    # 纯过渡性短句（快速结束语）
    quick_endings = ["好的", "明白", "收到", "OK", "ok", "好~", "好的~"]
    if t in quick_endings or t.rstrip("～~。.!！") in quick_endings:
        return False

    return True


async def _self_review(llm, final_output: str, user_input: str) -> None:
    """🔥 多视角审查：规则覆盖4个维度（对标 oh-story 审查系统）

    维度1: AI 味自检 (规则，免费)
    维度2: 逻辑一致度 (LLM，100 tokens)
    维度3: 结构完整性 (规则，免费)  ← P8新增
    维度4: 节奏检测 (规则，免费)    ← P8新增
    """
    if len(final_output) < 200:
        return

    issues_found = []
    try:
        # ─── 维度1: AI 味自检 (已有) ───
        from app.tools.knowledge.deslop_tool import _scan_ai_patterns
        scan = _scan_ai_patterns(final_output)
        if scan["total_issues"] > 0:
            high = scan["severity_counts"]["high"]
            if high > 0:
                issues_found.append(f"AI味: {scan['summary']}")

        # ─── 维度3: 结构完整性 (规则, 免费) ───
        body = final_output.strip()
        # 去掉标题行
        if body.startswith('#'):
            nl = body.find('\n\n')
            if nl > 0:
                body = body[nl+2:]

        # 3a. 检查开头有钩子（非天气/风景/日常开头）
        first_100 = body[:100].strip()
        boring_openings = ["天", "阳光", "风", "雨", "清晨", "傍晚", "街", "房", "窗", "在"]
        has_boring_open = any(first_100.startswith(w) for w in boring_openings)
        if has_boring_open and "一" not in first_100[:3]:  # "一声枪响" = 不是无聊开头
            pass  # 仅记录，不阻断

        # 3b. 检查章尾不是总结式结尾
        last_100 = body[-150:].strip()
        summary_endings = ["终于明白", "终于理解", "一切尽在", "人生就是", "注定", "命运",
                          "这一夜", "这一刻", "从今以后", "他不知道", "更大的风暴"]
        for pattern in summary_endings:
            if pattern in last_100:
                issues_found.append(f"结构: 章尾疑似总结体「{pattern}...」")
                break

        # 3c. 检查对话密度
        total_lines = body.count('\n') + 1
        dialog_lines = sum(1 for line in body.split('\n') if line.strip().startswith(('"', '"', '「', '「')))
        dialog_ratio = (dialog_lines / max(total_lines, 1)) * 100
        if dialog_ratio < 30 and total_lines > 20:
            pass  # 仅记录
        if dialog_ratio > 75 and total_lines > 20:
            issues_found.append(f"结构: 对话密度 {dialog_ratio:.0f}%（>75%可能碎片化）")

        # ─── 维度4: 节奏检测 (规则, 免费) ───
        # 4a. 连续长句检测
        sentences = [s.strip() for s in body.replace('！', '。').replace('？', '。').split('。') if s.strip()]
        long_seq = 0
        max_long_seq = 0
        for s in sentences:
            if len(s) > 25:
                long_seq += 1
                max_long_seq = max(max_long_seq, long_seq)
            else:
                long_seq = 0
        if max_long_seq > 5:
            issues_found.append(f"节奏: 连续 {max_long_seq} 句长句(>25字)，建议插入短句/对话换气")

        # 4b. 连续无对话段落
        lines = body.split('\n')
        no_dialog_seq = 0
        max_no_dialog = 0
        for line in lines:
            stripped = line.strip()
            if stripped and not stripped.startswith(('"', '"', '「', '「')) and '说' not in stripped and '问' not in stripped:
                no_dialog_seq += 1
                max_no_dialog = max(max_no_dialog, no_dialog_seq)
            else:
                no_dialog_seq = 0
        if max_no_dialog > 8:
            issues_found.append(f"节奏: 连续 {max_no_dialog} 行无对话/动作")

        # ─── 汇总规则结果 ───
        if issues_found:
            await push_notice(
                f"🔍 结构/节奏审查: {'; '.join(issues_found[:3])}", kind="quality",
            )

        # ─── 维度2: LLM 兜底 (核心一致度) ───
        review_prompt = (
            "用1句话评估这段内容的逻辑一致性(角色行为/时间线/因果链):\n"
            f"{final_output[:1000]}"
        )
        try:
            response = await llm.chat(
                messages=[{"role": "user", "content": review_prompt}],
                # 🔥 关思考：一句话判定属抽取型任务，不需要推理链。V4 默认 thinking=enabled，
                # 而思考与正文共享 max_tokens——100 的预算会被 reasoning_content 吃满，
                # 返回 finish_reason=length + content 空，这条审查静默失效（外层 pass 吞掉了原因）。
                # 与本仓既有约定同源（unified_index_extractor / ln_recursive_builder 的
                # "JSON 提取必须关思考模式"）。
                # temperature 必须显式给：思考模式下它被 API 忽略，关掉后 0.7 的默认值会突然生效
                # 造成行为漂移，这里对齐仓内抽取类任务的 0.3。
                temperature=0.3,
                thinking={"type": "disabled"},
                max_tokens=200,
            )
            result = (response.content if hasattr(response, 'content') else str(response)).strip()
            if result and "无问题" not in result and "一致" not in result:
                await push_notice(f"🔍 逻辑审查: {result}", kind="quality")
        except Exception as e:
            # 只降级不阻断主流程，但必须留痕：外层静默 pass 会把"预算不足导致空返回"
            # 伪装成"模型认为没问题"，是本仓反复踩过的排查黑洞。
            logger.info(f"逻辑审查跳过（不影响主流程）: {e}")
    except Exception:
        pass


# ═══════════════════════════════════════════════════════════
# conversation_history 构建
# ═══════════════════════════════════════════════════════════

def _normalize_message(msg) -> dict:
    """将消息统一转为可序列化的 dict"""
    if isinstance(msg, dict):
        return msg
    if hasattr(msg, 'model_dump'):
        d = msg.model_dump(exclude_none=True)
        if hasattr(msg, 'tool_calls') and msg.tool_calls:
            d['tool_calls'] = msg.tool_calls
        return d
    return {"role": getattr(msg, 'role', 'user'), "content": getattr(msg, 'content', '')}


def _build_conversation_history(
    conversation_history: list,
    user_input: str,
    this_turn_messages: list,
    tool_calls_log: Optional[list] = None,
) -> list:
    """构建对话历史：用户输入 + 实质 assistant 回答 + 工具执行摘要

    🔥 2026 最佳实践（对齐 Claude Code）——根治"工具结果污染对话历史"：
    - 工具轮次的中间消息（assistant 的思考+tool_calls / tool 完整结果 / 过渡文本）
      **不进入历史**：reasoning 与调用格式对下一轮对话无语义价值，且占大量 token，
      稀释关键对话信息 → 答非所问。剥离后消息链无 tool_calls → 无 DeepSeek 400 风险。
    - 工具执行痕迹用一行摘要替代（工具名 + 结果摘要），保留"本轮做了什么"的关键信息；
      工具细节按需重读（对齐 refs/rules 按需读取原则），不全文驻留历史。
    - 仅保留：user 输入 + assistant 实质性回答（_is_substantive 过滤过渡文本）。
    """
    new_history = list(conversation_history)
    new_history.append({"role": "user", "content": user_input})

    for msg in this_turn_messages:
        if isinstance(msg, dict):
            role = msg.get("role", "user")
            content = msg.get("content", "")
            has_tool_calls = bool(msg.get("tool_calls"))
        else:
            role = getattr(msg, "role", "user")
            content = getattr(msg, "content", "")
            has_tool_calls = bool(getattr(msg, "tool_calls", None))
        # 仅保留 assistant 实质性回答（无 tool_calls、内容非过渡性、非反思信号）
        if role == "assistant" and not has_tool_calls and _is_substantive(content):
            if content.startswith("⚠️[reflection]"):
                continue  # 反思消息是工具循环内部信号，不进跨轮历史
            new_history.append(_normalize_message(msg))
        # user / tool / assistant(工具轮+思考) / 过渡文本 → 不进入历史

    # 工具执行摘要（保留"做了什么"的关键痕迹）
    if tool_calls_log:
        for tc in tool_calls_log:
            summary = (tc.get("summary") or "执行完成")[:120]
            new_history.append({
                "role": "assistant",
                "content": f"⚙️ 工具 {tc.get('name', '?')}: {summary}",
            })

    return new_history


async def agent_node(state: AgentState, runtime,
                     initial_messages: Optional[List] = None) -> dict:
    """单核 Agent 节点 - 工具使用循环

    流程: System Prompt → LLM 决策(text/tool_call) → 工具执行 → 循环 → 完成
    2026 最佳实践（对齐 Claude Code/Cursor）：
    - 无中断机制——agent 需向用户确认时直接输出问题文本作为最终回答
      （进入 conversation_history），用户下轮回复后自然继续。
    - 多轮上下文由 conversation_history 承载，checkpoint 持久化。

    Args:
        state: Agent 状态
        runtime: Runtime 实例（暂未使用）
        initial_messages: 保留参数（兼容），不再使用。
    """
    from app.langgraph_agent.message_store import MessageStore

    core = state["core"]
    user_input = core.get("user_input", "")
    session_id = core.get("session_id", "")

    logger.info(f"🆕 agent_node 执行: input='{user_input[:50]}'")

    conversation_history = core.get("conversation_history", [])

    # 🔥 空转防护计数（无工具、无正文、且非截断的轮数；取得可见进展即归零）
    guard_count = 0
    # 🔥 输出截断计数（finish_reason=length；与 guard_count 分账，同样按进展归零）
    truncation_count = 0
    # 🔥 截断是**粘性**的：本 turn 内只要有任何一轮撞到输出上限，
    # 后续轮次正常完成也不得把 turn 结果降级回"完整"。
    # 对齐 harness agent-loop 的 max-tokens sticky 规则（agent.ts:292-297）。
    # 用途只有一个：如实上报。不做任何抬预算/重试决策。
    turn_truncated = False
    # 🔥 分层退出是否被真正触发（空转超限 / 截断超限 / 轮次上限）。
    # 触发了就不是"正常完成"，turn/end 不能继续记 completed——
    # 事故会话里被空转防护误杀的那一轮记的就是 completed，事后无从区分。
    auto_stopped = False

    # 🔥 不做意图/延续识别，统一使用 Flash 模型——完整对话历史已让 LLM
    # 自己理解任务（对齐 Cursor/Claude Code：完整消息链 + LLM 自主判断）。
    model = get_worker_model()
    logger.info(f"🤖 Agent 模型: {model}")
    llm = get_llm_provider(model)

    # 🔥 会话运行上下文（统一生命周期，对齐 dsh Context）：
    # 优先复用 runtime 传入的 RunContext（event_log/loop_guard 已绑定 contextvar）；
    # 独立调用（测试 / 未来 subagent 直调）时自建并手动清理。
    # LLM 交互（llm/request + llm/response）由 LLM 客户端层统一埋点，
    # 工具执行（tool/call + tool/result）由 registry.execute 统一埋点，
    # 本节点记录轮次生命周期（turn/start）并在收尾写 assistant/message；
    # user/message 由 ws_agent 写（"这句话到达过"只有传输层知道）。
    # 轨迹（trajectory）作为事件流的派生视图，不再维护独立轨迹文件。
    ctx = get_run_context()
    _owns_ctx = False
    if ctx is not None:
        event_log = ctx.event_log
        # loop_guard 已由 RunContext.__aenter__ 绑定，无需重复设置
    else:
        event_log = _get_session_event_log(session_id)
        set_current_event_log(event_log)
        set_current_guard(LoopGuardState())
        _owns_ctx = True

    if event_log:
        event_log.record_turn_start(user_input, model=model)

    # §6.5 T5 闸门：理解没跟上就当作者的面说一句。
    # 拦的不是"写"，是"静默"——story_so_far 缺骨架时是整段缺席的，模型不知道自己
    # 少了什么；作者若没人提醒，会把"这轮没引用第 7 章"当成"AI 忘了第 7 章"。
    # 一行 notice（车道=事件流，留痕、出流、可回看），不是弹窗、不出选择题：
    # 提交请求就是选了"现在写"，取消走原有的停止键。委派子运行不重复播——
    # 父轮已经说过一次，每个子再喊一遍是噪音（§1：不添认知负担）。
    if not (core.get("context_data") or {}).get("delegated"):
        await _understanding_gate()

    # 构建消息
    static_system = _build_system_prompt(state)
    # 动态上下文全量加载（位于 history 之后，不破坏前缀缓存）
    dynamic_context = _build_dynamic_context(state)

    # 🔥 统一消息构建：conversation_history 承载多轮上下文（含 agent 上轮的
    # 文本提问），用户回复作为 🔴 当前指令注入 → 动态上下文/锚点实时刷新。
    from app.llm.prompt_cache_utils import build_messages_for_deepseek

    messages = build_messages_for_deepseek(
        static_system=static_system,
        dynamic_user_context=dynamic_context,
        user_input=user_input,
        history=conversation_history,
    )

    # 🔥 使用预计算的静态工具 Schema（与 static system 一样进缓存）
    tool_schemas = get_tool_schemas()

    # 🔥 跨轮目标注入（对齐 harness goal）：从事件流 fold 出 active goal，
    # 作为动态上下文追加（位于 🔴 当前指令之前，不破坏 system+history 前缀缓存）。
    try:
        from app.langgraph_agent.goal import get_active_goal, goal_to_prompt
        active_goal = get_active_goal(event_log)
        if active_goal:
            messages = messages[:-1] + [
                {"role": "user", "content": f"## 当前目标\n{goal_to_prompt(active_goal)}"},
                messages[-1],
            ]
            logger.info(f"🎯 注入跨轮目标: {active_goal.title[:40]}")
    except Exception as e:
        logger.debug(f"目标注入失败: {e}")

    # 🔥 消息链下沉：MessageStore 统一管理（统一 dict + 配对原子化，防链断裂）。
    # 循环内不再散落 append，链完整性由 store 的原子方法保证。
    store = MessageStore()
    store.reset(messages)

    # 4. 工具使用循环
    final_output = ""
    # 🔥 交付给作者的那段正文 —— 与 final_output 不是一回事，别合并。
    # `final_output` 是**累计视图**：每轮的过渡语（"我先看一眼原文"）也进它，
    # 供图状态、审计和 turn/end 使用。而 `assistant/message` 记的是"这一轮最终
    # 说了什么"，即最后一个没有工具调用的那一轮（规格 §7.2 的答案锚点定义）。
    # 过渡语有它自己的车道（`assistant/attempt`），塞进答案里就是让作者把同一句
    # 话读两遍 —— 一遍在正文区，一遍在过程区。
    # 每个"正文轮尘埃落定"的地方都要赋值，最后写进去的那条就是答案。
    answer_text = ""
    tool_calls_made = 0
    _wrote_chapter = False  # 🔥 自审反思：标记是否写入过章节
    budget_exhausted = False  # 🔥 成本触顶标志（触顶指令只注入一次，之后不再判成本）
    cost_warned = False       # 🔥 接近上限的软提醒标志（80% 处一次，不影响是否继续跑）
    overflow_recoveries = 0   # 🔥 本轮上下文的溢出恢复次数（成功响应即清零）
    # 🔥 用户中途取消：走的是协作式 break（不是 CancelledError），循环正常退出，
    # 所以收尾必须知道自己是被取消退出的 —— 否则那一轮的 turn_status 会写成
    # completed，而"completed 却没有答案"在投影里就是数据在撒谎。
    turn_cancelled = False
    
    # 🔥 工具调用日志（用于注入摘要到 conversation_history，不展示给用户）
    tool_calls_log: List[Dict[str, Any]] = []

    # 压缩器状态由 AgentRunContext 持有并绑定（一个 turn 一份）。
    # 独立调用（测试 / 未来子运行直调）没有 RunContext 时，get_compactor_state()
    # 会就地开一份。

    # 🔥 记录本轮消息起始位置，用于提取原始 assistant/tool 消息
    msg_count_before = len(store)

    # 🔥 混合记账基线：上次 LLM API 响应时的消息数（首轮 None → 全量估算）。
    # 每轮 LLM 调用前更新为当前消息数，下一轮 compact_or_handoff 用它做
    # "权威 prompt_tokens + 新增消息估算"（对齐 Codex，避免每轮全量重算）。
    api_baseline_msg_count = None

    for round_num in range(MAX_TOOL_ROUNDS):
        logger.info(f"🔄 Tool loop round {round_num + 1}/{MAX_TOOL_ROUNDS}, messages={len(store)}")
        # 🔥 轮次坐标交给事件流，本轮内派发的 tool/call + tool/result 据此归轮。
        # 值与推给前端的 round 是同一个数（round_num + 1），两边不会各记一套。
        if event_log:
            event_log.set_round(round_num + 1)
        # 🔥 轮次警告：剩余 ≤3 轮时提醒 LLM 规划产出
        remaining = MAX_TOOL_ROUNDS - round_num
        if remaining <= 3:
            await push_notice(
                f"⏳ 剩余 {remaining} 轮工具调用。请停止收集信息，直接产出结果。",
                kind="limit",
            )

        # 🔥 上下文预算管理：L1 滑出 + L2 压缩 + 交接检查（对全量视图操作）
        messages = store.get_all()
        messages, was_handoff = await compact_or_handoff(
            messages, model, user_input, baseline_msg_count=api_baseline_msg_count
        )
        # 🔥 消息链合法性防御：清理孤儿 tool / 空 tool_call_id / 未配对 tool_calls（防 DeepSeek 400）
        messages = sanitize_messages_for_api(messages)
        # 压缩 / 净化结果回写 → store 始终持有"当前链"
        store.reset(messages)
        if was_handoff:
            # 交接重置了消息链 → 基线失效，下一轮全量估算重建
            api_baseline_msg_count = None
            await push_notice("🔄 交接完成：Agent 上下文已重置", kind="handoff")

        # 🔥 成本熔断：按**人民币**判，不再按累计 token（口径依据见 COST_BUDGET_RMB 的说明）。
        # 两档都只注入提示、不中断循环：硬停会把已经烧掉的钱和写了一半的正文一起作废。
        # 80% 那一档不 continue —— 为一句话白花一轮请求才是真的浪费。
        if session_id and not budget_exhausted:
            from app.llm.token_tracker import get_token_tracker
            spent = get_token_tracker().get_stats(session_id).cost_rmb(model)

            if spent >= COST_BUDGET_RMB:
                budget_exhausted = True
                logger.warning(f"⏰ 会话成本触顶: session={session_id}, spent=¥{spent:.2f}")
                await push_notice(
                    "⏰ 本次会话的成本上限已用完，请停止工具调用，直接产出结果。",
                    kind="budget",
                )
                store.append({
                    "role": "user",
                    "content": (
                        f"⚠️ 本次会话已花费约 ¥{spent:.2f}，达到成本上限 ¥{COST_BUDGET_RMB}。"
                        "请停止调用工具，直接输出最终结果；若任务已完成，调用 task_done 收尾，"
                        "并如实说明哪些部分还没做完。"
                    ),
                })
                continue

            if not cost_warned and spent >= COST_BUDGET_RMB * COST_WARN_RATIO:
                cost_warned = True
                logger.info(f"⏳ 会话成本接近上限: session={session_id}, spent=¥{spent:.2f}")
                store.append({
                    "role": "user",
                    "content": (
                        f"提示：本次会话已花费约 ¥{spent:.2f}（上限 ¥{COST_BUDGET_RMB}）。"
                        "不必现在就停，但请把手头这一步做完就交付，别再开新的信息收集；"
                        "确实还剩较多工作时，把已完成的部分先交出来并说明剩下的是什么。"
                    ),
                })

        # 🔥 推理文本缓冲区：整段累积，超长或 content 开始时 flush。
        # 阈值 100 字：兼顾流式实时性与思考卡片不碎片化。
        reasoning_buffer = ""
        REASONING_FLUSH_CHARS = 100

        try:
            logger.info(f"🤖 Calling LLM round {round_num + 1}...")
            # 🔥 混合记账基线：本次请求的消息数（LLM 响应后由 token_tracker
            # 记录权威 prompt_tokens，下一轮以它为基线估算新增部分）。
            api_baseline_msg_count = len(store)
            # 结果槽位按轮创建：Provider 实例按模型缓存复用，把响应存在实例上
            # 会让并发调用互相覆盖（见 llm.base.StreamResult）。
            stream_result = StreamResult()
            stream = llm.stream_chat_with_tools(
                messages=store.get_all(),
                tools=tool_schemas,
                # 🔥 单一宽预算，不按轮分档：max_tokens 按实际生成计费、不预扣，
                # 压小它既不省钱也不省延迟，只会把正文截成空 content。
                # 取值与理由见 token_budget.get_agent_max_output_tokens()。
                max_tokens=get_agent_max_output_tokens(),
                # 🔥 固定 high = DeepSeek 官方默认档，也是 harness 的默认档
                # （llm-deepseek/src/adapter.ts:417-428）。harness 里没有任何
                # "按任务复杂度自动升降 effort"的代码路径，档位只由入口/用户显式决议；
                # 本项目沿用该立场——预算不再是稀缺资源后，自动抬档只剩下"多花钱买思考"
                # 这一个效果，而那应该由人决定，不该由一次截断替用户决定。
                reasoning_effort="high",
                thinking={"type": "enabled"},
                result=stream_result,
            )

            async for chunk in stream:
                # 🔥 应用层取消检查：每 chunk 检测，提前终止 LLM 流（配合 task.cancel 传输层）
                if get_cancellation_manager().is_cancelled(session_id):
                    logger.info(f"⏹️ LLM 流取消: session={session_id}, round={round_num + 1}")
                    await stream.aclose()
                    response = stream_result.response
                    break

                if chunk.startswith("#reasoning"):
                    reasoning_text = chunk[10:]
                    reasoning_buffer += reasoning_text
                    # 仅当累积到较大阈值时 flush（保证流式实时性，同时避免碎片化）
                    if len(reasoning_buffer) >= REASONING_FLUSH_CHARS:
                        await push_thought(reasoning_buffer, is_streaming=True)
                        reasoning_buffer = ""
                elif chunk.startswith("#content"):
                    # content 开始 → flush 剩余推理文本（独立 thought 通道）
                    if reasoning_buffer:
                        await push_thought(reasoning_buffer, is_streaming=True)
                        reasoning_buffer = ""
                    # 🔥 流式推送正文 chunk（此前攒到 round_content 不推 → 非流式）。
                    # 工具轮次的过渡文本与最终回答均实时逐字推送（对齐 Claude Code）。
                    # round 归属到本轮思考步骤：前端可展示「思考 → 阶段回复」交错节奏。
                    await push_content(chunk[8:], is_streaming=True)

            if get_cancellation_manager().is_cancelled(session_id):
                logger.info(f"⏹️ 本轮已取消: session={session_id}")
                turn_cancelled = True
                # 🔥 已经流出去的半段正文得留在事实源里（P9 的解）。
                # 取消是"作者叫停"，不是"这段话说过了就算没说"：不留痕的话，
                # 刷新后那段文字凭空消失，而它当时明明一个字一个字显示在屏幕上。
                # 用 stream_result 而不是 response —— 后者要到下面才赋值，
                # 从这里取会踩到未定义（流跑完才发现已取消那条路径）。
                partial = (getattr(stream_result.response, "content", "") or "").strip()
                if partial:
                    answer_text = partial
                break

            # 🔥 轮末 flush：流结束后残留的推理文本（< 阈值未触发流式、或最后一段）
            # 必须补发，否则短推理的工具轮在界面上完全没有思考卡片（思考轮次缺失根因）
            if reasoning_buffer:
                await push_thought(reasoning_buffer, is_streaming=True)
                reasoning_buffer = ""

            response = stream_result.response

            # 🔥 粘性记录：本轮只要撞到输出上限，整个 turn 的结果就不再算作"完整"。
            # 放在轮末统一判定而不是空输出的分诊分支里——后者会漏掉
            # "正文写了一半被截"和"tool_calls 被截断丢弃"两类轮次。
            # 对齐 harness agent-loop 的 max-tokens sticky 规则（agent.ts:292-297）。
            if (response.finish_reason or "").lower() == "length":
                turn_truncated = True
                logger.warning(
                    f"⚠️ 第 {round_num + 1} 轮撞到输出上限"
                    f"（正文 {len((response.content or '').strip())} 字 / "
                    f"工具调用 {len(response.tool_calls or [])} 个），turn 标记为 truncated"
                )

            # 拿到响应就说明这条链在当前模型上发得出去，溢出恢复计数归零
            # （对齐 harness：任何一次成功的 assistant 响应都重新开始一轮恢复预算）
            overflow_recoveries = 0

        except Exception as e:
            # 🔥 上下文超长是唯一一类"改小一点再发"就能救的 provider 失败。
            # 不恢复的话它的表现就是任务在最需要上下文的时候整体失败，还给不出原因——
            # 一句 "API 返回错误: 400: {...}" 摊在用户面前。判据与恢复策略见
            # message_compactor.compact_after_overflow。
            if (
                isinstance(e, ContextOverflowError)
                and overflow_recoveries < MAX_OVERFLOW_RECOVERIES
            ):
                recovered, changed = compact_after_overflow(store.get_all())
                if changed:
                    overflow_recoveries += 1
                    store.reset(recovered)
                    # 链已被改写，上一轮的权威基线不再描述它 → 下一轮全量估算重建
                    api_baseline_msg_count = None
                    await push_notice(
                        "📉 上下文超出模型窗口，已压缩历史后重试本轮。", kind="overflow",
                    )
                    logger.warning(
                        f"🩹 溢出恢复重试: session={session_id}, 第 {overflow_recoveries} 次"
                    )
                    continue

            logger.error(f"LLM 调用失败: {e}")
            # 🔥 透传 API 响应体（400 根因定位：孤儿 tool / 空 tool_call_id / 上下文超限）。
            # 单独兜底：这行曾用 e.response.text 直接取流式响应体，抛 ResponseNotRead
            # 把整个 except 打断——用户提示、turn 收尾、failed 返回全被连带跳过，
            # 外在表现是"任务安静地停在上一句阶段结论"。诊断可以失败，故障处理不行。
            try:
                if isinstance(e, httpx.HTTPStatusError):
                    logger.error(f"   API 响应: {(e.response.text or '')[:500]}")
            except Exception as diag_err:
                logger.warning(f"   API 响应体不可读（不影响收尾）: {diag_err}")
            # 收尾动作各自兜底，任一环失败都不能吞掉最终那次 status=failed 返回
            #
            # 🔥 失败轮也要留下一份完整答案：把"已经流出去的那半段正文"和失败原因
            # 合成一条 assistant/message。以前这里的 turn/end 只写错误句、正文由
            # ws_agent 从 SSE 帧反推，于是"这一轮到底说了什么"有两份且互相不认识 ——
            # 而下一轮恢复上下文时读的是事件流，缺了这份就等于模型忘了自己失败过。
            failed_answer = (
                f"{final_output}\n\n处理失败: {e}".strip()
                if final_output else f"处理失败: {e}"
            )
            try:
                await push_notice(f"❌ 处理失败: {e}", kind="failure")
                _record_assistant_answer(event_log, session_id, failed_answer, model)
                if event_log:
                    event_log.record_turn_end(status="failed", final_output=failed_answer)
            except Exception as inner:
                logger.warning(f"⚠️ 失败收尾异常（已忽略）: {inner}")
            if _owns_ctx:
                # 独立调用自建上下文 → 手动清理；RunContext 模式由 __aexit__ 统一清理
                set_current_event_log(None)
                set_current_guard(None)
            return update_core(state, final_output=failed_answer, status="failed",
                              conversation_history=list(conversation_history) + [{"role": "user", "content": user_input}])

        # 解析响应
        if response.tool_calls:
            # 🔥 task_done 显式完成信号（对齐 trae-agent 的 TaskDoneTool）：
            # 任务完成 = LLM 主动声明，而非隐式"无工具调用即完成"。
            if any(tc.name == "task_done" for tc in response.tool_calls):
                clean_text = (response.content or "").strip()
                if not clean_text:
                    for tc in response.tool_calls:
                        if tc.name == "task_done":
                            clean_text = (tc.arguments.get("summary") or "").strip()
                            break

                # 🔥 产物校验（对齐 trae-agent _is_task_completed）：task_done 声明完成时，
                # 若本轮写过章节，必须校验章节文件实际落盘且非空——防止"声称完成但文件未写入"。
                written_files = _get_written_chapter_files(tool_calls_log)
                if written_files:
                    missing = _verify_chapter_files(written_files)
                    if missing:
                        logger.warning(f"⚠️ task_done 产物校验未通过: {missing}")
                        store.append({
                            "role": "user",
                            "content": (
                                f"⚠️ 你声明任务完成，但以下章节文件不存在或内容为空：{', '.join(missing)}\n"
                                "请先重新写入这些章节文件（write_file），确认落盘成功后再调用 task_done。"
                            ),
                        })
                        continue  # 不 break，继续工具循环修正

                # 🔥 审阅闸门下的"完成"是假完成：改动全停在待审，磁盘一个字没动。
                # 上面的产物校验放过了它（文件确实存在且非空 —— 因为压根没被写过）。
                # 这里不替模型重写它的话，只在底下补一行署着名的实话。
                turns_writes = summarize_turn_writes(tool_calls_log)
                if turns_writes["gated"] and not turns_writes["written"]:
                    note = _PENDING_ONLY_NOTE.format(gated=turns_writes["gated"])
                    clean_text = (clean_text + "\n\n" + note).strip() if clean_text else note
                    logger.warning(
                        f"⚠️ task_done 时 {turns_writes['gated']} 次写入全部待审，已补记"
                    )

                if clean_text:
                    final_output = (final_output + "\n\n" + clean_text).strip() if final_output else clean_text
                    store.append({"role": "assistant", "content": clean_text})
                    answer_text = clean_text
                logger.info(f"✅ task_done 显式完成: round={round_num + 1}, 输出={len(clean_text)}字")
                break

            # 🔥 正文已流式推送（主循环每 chunk push_content）。
            # 此处仅累计 final_output——用 response.content（净化版）供历史/审计，
            # 避免流式原始 chunk 的虚构 XML 污染。
            display_text = (response.content or "").strip()
            if display_text:
                final_output = (final_output + "\n\n" + display_text).strip() if final_output else display_text

            tool_calls_for_api = []
            for tc in response.tool_calls:
                # task_done 不进消息链（无配对 tool 消息，避免孤儿 tool_call）
                if tc.name == "task_done":
                    continue
                # 参数解析失败时**回放原文**，不回放伪造出来的 `{}`：这条消息是模型
                # 下一轮唯一的记忆，写 `{}` 等于告诉它"你刚才确实什么都没传"。
                args_str = (
                    tc.arguments_raw
                    if getattr(tc, "arguments_error", "") and tc.arguments_raw
                    else json.dumps(tc.arguments, ensure_ascii=False)
                )
                tool_calls_for_api.append({
                    "id": tc.id,
                    "type": "function",
                    "function": {"name": tc.name, "arguments": args_str},
                })
            assistant_content = response.content or ""
            reasoning_content = getattr(response, "reasoning_content", "") or ""
            # 🔥 原子化配对：assistant 声明 tool_calls（含 reasoning_content 回传）
            store.append_assistant_tool_round(
                assistant_content,
                tool_calls_for_api,
                reasoning_content,
            )
            # 🔥 本轮"说了什么 + 想了什么"进事件流（过程正文的事实源）。
            # 以前这些字只活在 assistant/message 的 reasoning_steps 副块里，
            # 与 tool/* 事件描述同一轮却各写一次 —— 那份不一致就是 §2.1 的病根。
            if event_log:
                event_log.record_attempt(assistant_content, reasoning_content)

            # 🔥 2026 最短路径：同轮工具并行执行（asyncio.gather 减少总延迟）
            parallel_tasks = []  # (index, tool_name, tool_args, tc_id, arguments_error)
            for i, tc in enumerate(response.tool_calls):
                # getattr 而非直接取：response 也允许是鸭子类型的假响应（测试与子代理
                # 用的 SimpleNamespace 只带它们要喂的那几个字段）。缺这个字段就是
                # "没有解析故障"，不是"字段还没加上"，所以缺省取空串是对的。
                parallel_tasks.append(
                    (i, tc.name, tc.arguments, tc.id, getattr(tc, "arguments_error", ""))
                )

            if parallel_tasks:
                # 🔥 取消检查：取消后不再执行工具（避免残留副作用）
                if get_cancellation_manager().is_cancelled(session_id):
                    logger.info(f"⏹️ 取消后跳过工具执行: session={session_id}")
                    turn_cancelled = True
                    # 同上（P9）：这一轮的过渡语已经逐字流出去了，叫停不能把它擦掉
                    if display_text:
                        answer_text = display_text
                    break

                # 🔥 工具声明的效果（tc_id → ToolResult.data）：格式化给 LLM 的字符串
                # 会丢掉 data，而下面"改了哪一章"的判断恰恰要靠它。
                tool_effects: Dict[str, dict] = {}

                # 并行执行所有工具（asyncio.gather 减少总延迟）
                # ⚠️ tc_id 必须传进去：三条工具并发跑，事件流里的 call/result 靠
                # call_id 配对。少了它，展示层只能退回按下标配 —— 而并发下
                # "哪个结果对应哪次调用"从数组顺序里根本读不出来。
                results = await asyncio.gather(*[
                    _execute_tool(
                        name,
                        args,
                        lambda r, tcid=tc_id: tool_effects.__setitem__(
                            tcid, dict(r.data or {})
                        ),
                        call_id=tc_id,
                        argument_error=arg_err,
                    )
                    for _, name, args, tc_id, arg_err in parallel_tasks
                ], return_exceptions=True)

                # 🔥 本轮工具结果之后的注入消息（反思/警告）统一收集，全部 tool 响应
                # 追加完毕后再 extend——严禁插入在 tool 消息之间！
                # DeepSeek 要求 assistant(tool_calls) 块后必须紧跟其全部 tool 响应，
                # 中间插入其他角色消息会破坏配对，导致下一轮 400。
                round_injections: List[Any] = []
                # 🔥 本轮有没有真的推进过（供下面的无进展计数归零用）。
                # 这里曾经是一份"本轮工具清单"，攒完整轮再塞进 content 事件推给前端 ——
                # 那份清单是 tool/call + tool/result 的第五种表示，已随投影切换删除。
                round_had_progress = False

                # 按序处理结果（推 log + 追加到 messages）
                # ⚠️ 元组几宽就得解包几个：1177 那行加字段时这里必须跟着改，
                # 否则 ValueError 会把整轮工具判成异常，界面上是一圈红色而原因藏在日志里。
                for (idx, tool_name, tool_args, tc_id, _arg_err), result in zip(
                    parallel_tasks, results
                ):
                    if isinstance(result, Exception):
                        result_text = f"工具执行异常: {result}"
                    else:
                        result_text = result

                    # 🔥 工具结果入链前统一收口（对齐 Codex Output Truncation + harness
                    # spill-policy）：装得下原样进；装不下留头尾，并把**全文另存到作品目录**
                    # 且把可续读的路径回给模型。旧行为是中间那段永久消失，而 grep /
                    # search_chapters / analyze_structure 都没有分页参数，模型再调一次
                    # 只会拿到同一刀截断。阈值与豁免规则见 bound_tool_result。
                    # 下面两处 _format_result_summary 都在这一步**之后**算：推给前端的摘要
                    # 必须与模型真正看到的那段一致，不能拿收口前的全文去概括。
                    result_text = bound_tool_result(_result_spill_root(), tool_name, result_text)
                    # 🔥 原子化配对：tool 响应（tool_call_id 匹配上一条 assistant 声明）
                    store.append_tool_result(tc_id, result_text)

                    # 🔥 工具失败反思（对齐 trae-agent REFLECTING 状态）：失败时注入
                    # 反思消息（失败原因 + 修正方向），引导下一轮 LLM 修正而非盲目重试。
                    # role=user：这是"对模型说的话"，不是模型自己说过的话。同文件另两处
                    # 引导注入（截断引导、空转引导）都用 user，唯独这里曾用 assistant，
                    # 于是反思成了消息链尾部的 assistant —— DeepSeek 会把它当作待续写的
                    # 预填轮次。两次线上 400 的样本与此完全同构：有工具失败→注入 N 条
                    # assistant→下一轮 400；无工具失败的对照样本无反思、无 400。
                    # （400 响应体因上面那行取证代码崩溃而从未拿到，属强相关推断。）
                    # ⚠️[reflection] 前缀保留：便于日志识别，且不进跨轮历史。
                    if isinstance(result, Exception) or result_text.startswith(("错误:", "工具执行异常")):
                        round_injections.append({
                            "role": "user",
                            "content": _build_tool_reflection(tool_name, result_text),
                        })

                    # 🔥 写盘之后的三件事：通知前端 / 标题护栏 / 质量审计。
                    # 判据是**工具自己声明**的 chapter_no，不再从入参反推文件路径 ——
                    # 见 _chapter_write_effect，create_chapter 正是栽在那种反推上。
                    effect = tool_effects.get(tc_id) or {}
                    from app.services.chapter.chapter_proposal import PROPOSAL_MARKER

                    # 闸门命中 = 这一刀没落到盘上，只进了待审提案。
                    # 这里判**一次**，下面的分流与 tool_calls_log 里的旗标消费同一个值；
                    # 各判各的迟早出现"日志说没扣、行为说扣了"的分歧。
                    gated = bool(
                        not isinstance(result, Exception)
                        and (effect.get("proposal_id")
                             or result_text.startswith(PROPOSAL_MARKER))
                    )
                    if not isinstance(result, Exception):
                        if gated:
                            # 审阅模式：磁盘一个字都没动。"已写入"那一整套后续动作必须整块跳过 ——
                            # 推 chapter_saved 会让前端去重读一份没变的正文；质量审计会去评**原文**
                            # 并据此警告模型"你写的内容有 AI 味"（它写的内容还没落地）；
                            # 追踪账本则会记下一次根本没有发生的改动。
                            await _on_chapter_proposed(tool_args.get("file_path", ""))
                        else:
                            chapter_no = _chapter_write_effect(tool_name, effect)
                            if chapter_no is not None:
                                # 整章级写入（覆盖全章 / 新建带正文）才算"本回合产出了正文"，
                                # 它管着回合末的最终审计要不要跑（edit_file 只改片段，不算）
                                if tool_name in ("write_file", "create_chapter"):
                                    _wrote_chapter = True
                                await _on_chapter_written(chapter_no)

                                written = _read_written_body(tool_args)

                                # 🔥 H1 护栏：判据自己会按工具甄别（见 _h1_missing_for）
                                if _h1_missing_for(tool_name, written):
                                    round_injections.append({
                                        "role": "user",
                                        "content": (
                                            f"⚠️ 你写入的 {tool_args.get('file_path', '')} "
                                            "缺少 # 标题。请立即用 edit_file 修正。"
                                        ),
                                    })

                                # 🔥 质量闭环：自动审计已写入的章节正文
                                try:
                                    from app.services.quality import audit_text, record_debt

                                    audit = await audit_text(
                                        written,
                                        llm_provider=llm,
                                        skip_logical=(tool_calls_made % 3 != 0),  # 每3次工具调用做1次LLM逻辑检查
                                    )
                                    if not audit.passed and audit.high_issues:
                                        # 有高风险问题 → 推送警告 + 记录债务
                                        await push_notice(
                                            f"🔍 质量审计: {audit.summary}", kind="quality",
                                        )
                                        debt_project = current_project_path()
                                        for issue in audit.high_issues[:3]:
                                            await push_notice(
                                                f"⚠️ [{issue.dimension.value}] {issue.summary}",
                                                kind="quality",
                                            )
                                            if debt_project:
                                                record_debt(debt_project, chapter_no, issue)
                                except Exception as e:
                                    logger.debug(f"质量审计失败: {e}")

                    # 🔥 记录工具调用日志（用于 conversation_history 摘要）
                    # 这份是**给模型看的**摘要：入参只留 4 个键、结果只留一行 ——
                    # 它是上下文预算的一部分，不是呈现。呈现走投影的 ToolNode，
                    # 那里 args 全量、结果带截断申报（P6/P7 的解在投影那侧）。
                    content_preview = ""
                    if tool_name in ("write_file", "edit_file") and tool_args.get("content"):
                        raw = tool_args["content"]
                        fc = raw.strip().split('\n')[0] if raw else ""
                        content_preview = fc.lstrip('#').strip()[:60]
                    tool_calls_log.append({
                        "name": tool_name,
                        "args": {k: v for k, v in tool_args.items()
                                 if k in ("file_path", "question", "query", "chapter_id")},
                        "success": not isinstance(result, Exception),
                        # 结构化旗标，不是给模型读的一句话：`summarize_turn_writes` 靠它
                        # 判断"这一轮到底有没有东西真的落盘"。摘要文案里那句"已提交待审"
                        # 是给人看的，拿它当判据等于重新做散文解析。
                        "gated": gated,
                        "summary": _format_result_summary(result_text),
                        "content_preview": content_preview,
                    })
                    tool_calls_made += 1
                    if not isinstance(result, Exception):
                        round_had_progress = True

            # 🔥 本轮全部 tool 响应已追加完毕 → 统一注入反思/警告（严禁插入 tool 消息之间）
            if round_injections:
                store.extend(round_injections)

            # 🔥 可见进展 → 重置无进展计数。语义是"连续无进展"，不是
            # "整个任务只允许失败 2 次"；不归零会让早年的截断轮在几十轮后仍
            # 被记账并误杀正常任务。
            # 这里原本还有一句"把本轮工具清单攒成 called_tools 塞进 content 事件
            # 补发给前端"。删掉，不要补回来：那份清单是 tool/call + tool/result
            # 的第五份表示，而它只有前 100 字、只有 4 个入参键（P6/P7），
            # 投影的 ToolNode 带的比它多且不用人记得推。
            if round_had_progress:
                guard_count = 0
                truncation_count = 0

            # 🔥 工具执行完 → 继续下一轮 LLM 决策（无中断机制，agent 确认问题
            # 通过文本回答进入对话流，用户下轮回复后自然继续）
            continue

        # 纯文本响应（无 tool_calls）→ 内容已流式推送（主循环每 chunk push_content）。
        clean_text = (response.content or "").strip()

        # 🔥 空转防护：LLM 无工具调用且无内容输出时，不允许静默结束
        # （否则表现为 "Agent 完成: 0 字"）。引导 LLM 输出或调用 task_done 显式完成，
        # guard_count 上限防死循环（对齐 trae 的显式完成 + Loop Engineering 分层退出）。
        if not clean_text:
            # 🔥 先分诊：finish_reason=length 是"输出预算被用完"，不是"无话可说"。
            # 此时模型往往已经把整份预算花在思考上（本仓实测：单 turn completion
            # 30991 token，而 11 轮可见正文合计仅 706 字），正文来不及落笔。
            # 按空转引导会促使它想得更细 → 更容易撞顶，形成截断复利恶化。
            if (response.finish_reason or "").lower() == "length":
                truncation_count += 1
                if truncation_count > TRUNCATION_RETRY_LIMIT:
                    clean_text = (
                        f"⚠️ 已自动停止：本次任务内 {truncation_count} 次回复的输出预算"
                        "（含思考过程）都用完了，正文还没落笔就被截断。"
                        "这不是你的需求有问题——请让我继续，或把任务缩小到一个场景。"
                    )
                    await push_notice(clean_text, kind="limit")
                    store.append({"role": "assistant", "content": clean_text})
                    final_output = clean_text
                    answer_text = clean_text
                    auto_stopped = True
                    break
                store.append({
                    "role": "user",
                    "content": (
                        f"⚠️ 你上一条回复在产出任何可见内容之前就被长度限制截断了"
                        f"（第 {truncation_count} 次）。不要致歉、不要复述已有结论，"
                        "直接从中断处继续，并且本次只做一件小事：\n"
                        "1. 还需要素材 → 只调用 1 个工具\n"
                        "2. 要写正文 → 只写一个场景（≤500 字），写完就停，等下一步指令\n"
                        "3. 任务已完成 → 输出结果并调用 task_done"
                    ),
                })
                continue
            guard_count += 1
            if guard_count > NO_PROGRESS_LIMIT:
                clean_text = (
                    f"⚠️ 已自动停止：{guard_count} 次回复未产生可见输出（既无工具调用也无正文）。"
                    "这不是你的需求有问题——也可能是单次回复撞到输出上限被截断，"
                    "或我卡在了某一步。你可以让我继续，或把任务缩小到单章、单一步骤。"
                )
                await push_notice(clean_text, kind="limit")
                store.append({"role": "assistant", "content": clean_text})
                final_output = clean_text
                answer_text = clean_text
                auto_stopped = True
                break
            store.append({
                "role": "user",
                "content": (
                    "⚠️ 你上一轮的回复没有产生任何可见输出（无工具调用、无正文），"
                    "很可能是单次回复的输出预算被思考过程用完。请把动作切小，"
                    "不要在一条回复里规划整章：\n"
                    "1. 若需要更多信息 → 只调用 1-2 个工具，或只输出一小段结论 + 下一步\n"
                    "2. 若任务已完成 → 输出结果，并调用 task_done 声明完成\n"
                    "3. 若无法继续 → 说明卡在哪一步，交回用户"
                ),
            })
            continue

        # 正常最终回答：累计 final_output + 进历史（供下一轮指代绑定）
        final_output = (final_output + "\n\n" + clean_text).strip() if final_output else clean_text
        store.append({"role": "assistant", "content": clean_text})
        answer_text = clean_text
        break
    else:
        logger.warning(f"达到最大工具调用轮次 {MAX_TOOL_ROUNDS}，强制截断")
        # 🔥 轮次安全网触发即"非正常完成"：即便兜底总结产出了像样的回答，
        # 任务也是被上限切断的，turn/end 不能记 completed。
        auto_stopped = True
        # 🔥 2026 最佳实践：轮次耗尽时输出「部分完成 + 下一步」标记
        # 不关工具（避免 LLM 混乱），只引导输出已完成和下一步
        try:
            store.append({
                "role": "user",
                "content": (
                    f"你已经达到了工具调用轮次上限（{MAX_TOOL_ROUNDS} 轮），任务可能未完全完成。\n"
                    f"请输出一次完整的最终回答，包含以下两部分：\n"
                    f"1. **已完成的内容**：你已经成功完成了哪些工作（如有产出，告知用户文件路径）\n"
                    f"2. **未完成/需要继续的内容**：还需要做什么才能完成任务，以及用户如何继续（如需用户决策，直接以文本提问）\n"
                    f"不要恐慌，部分完成是正常的。如实告诉用户当前进展即可。"
                ),
            })
            # 🟢 允许 LLM 以文本提问方式请用户决定是否继续（无 ask_user 工具）
            fallback_result = StreamResult()
            stream = llm.stream_chat_with_tools(
                messages=store.get_all(),
                tools=tool_schemas,
                # 🔥 兜底总结是"汇报已有进展"，不需要重新推理 → 思考降到 low
                #（思考 token 按实际生成计费，这里省的是真钱）。
                # 原先 max_tokens=2000 + reasoning_effort=max 是主循环同一 bug 的第二现场：
                # 思考与正文共享预算，2000 往往连思考都不够填，兜底本身就会截成空输出，
                # 最终只剩 except 分支那句硬编码文案。
                max_tokens=get_agent_max_output_tokens(),
                reasoning_effort="low",
                thinking={"type": "enabled"},
                result=fallback_result,
            )
            # 🔥 这一轮在 for-else 里，循环体的 set_round 不会再跑；不在这儿设一次，
            # 兜底总结的思考与正文就会被盖上最后一轮工具轮的 step（同一个数两处来源）。
            if event_log:
                event_log.set_round(MAX_TOOL_ROUNDS + 1)
            _reasoning_buf = ""
            async for chunk in stream:
                if chunk.startswith("#content"):
                    if _reasoning_buf:
                        await push_thought(_reasoning_buf)
                        _reasoning_buf = ""
                    await push_content(chunk[8:], is_streaming=True)
                elif chunk.startswith("#reasoning"):
                    _reasoning_buf += chunk[10:]
                    if len(_reasoning_buf) >= REASONING_FLUSH_CHARS:
                        await push_thought(_reasoning_buf)
                        _reasoning_buf = ""
            if _reasoning_buf:
                await push_thought(_reasoning_buf)
            response = fallback_result.response
            # 🔥 兜底总结自己也被截断时，同样要留下痕迹（这条路径原先会静默返回空正文，
            # 然后落到 except 那句硬编码文案，用户完全不知道真实原因）
            if (getattr(response, "finish_reason", "") or "").lower() == "length":
                turn_truncated = True
                logger.warning("⚠️ 轮次耗尽的兜底总结同样撞到输出上限，turn 标记为 truncated")
            final_output = response.content if hasattr(response, 'content') else str(response)
            # 🔥 轮次耗尽响应同样 append → 进入 conversation_history，
            # 否则下一轮 LLM 看不到自己提议的"下一步"（如"需要我继续执行 reverse_import 吗"）。
            if final_output and final_output.strip():
                store.append({"role": "assistant", "content": final_output})
                answer_text = final_output
        except Exception:
            final_output = f"任务已完成部分内容，但达到工具调用上限（{MAX_TOOL_ROUNDS}轮）。您可以继续描述需求，Agent 将在下一轮继续执行。"
            answer_text = final_output
            await push_notice(final_output, kind="limit")

    # 🔥 turn 结果四态（粘性，优先级 interrupted > truncated > failed > completed）：
    #   interrupted —— 用户中途取消（答案只写了一半，谈不上成功）
    #   truncated   —— 任一轮撞到输出上限（正文或工具调用被截，结果不可信为"完整"）
    #   failed      —— 分层退出被真正触发（空转超限 / 截断超限 / 轮次安全网）
    #   completed   —— 走主出口（task_done 或正常最终回答）
    # 此前事件流与图状态都恒记 completed，事故会话里被空转防护误杀的那一轮
    # 与真正成功的轮次在数据上完全无法区分。
    turn_status = (
        "interrupted" if turn_cancelled
        else "truncated" if turn_truncated
        else "failed" if auto_stopped
        else "completed"
    )

    logger.info(
        f"✅ Agent 收尾: {len(final_output)} 字, {tool_calls_made} 次工具调用, 状态={turn_status}"
    )

    # 🔥 质量闭环：最终输出审计（代替旧的 _self_review）
    if _wrote_chapter and final_output:
        try:
            from app.services.quality import audit_text
            final_audit = await audit_text(
                final_output,
                llm_provider=llm,
                skip_logical=False,
            )
            if not final_audit.passed:
                audit_line = f"🔍 最终审计: {final_audit.summary}"
                await push_notice(audit_line, kind="quality")
                # 🔥 审计结果进入消息链 → 下一轮 LLM 可关联（用户"修复这两个低级问题"
                # 等指代）。只推给前端不 append 的话，锚点提取不到 → 答非所问。
                store.append({"role": "assistant", "content": audit_line})
                for issue in final_audit.high_issues[:2]:
                    issue_line = f"⚠️ [{issue.dimension.value}] {issue.summary}"
                    await push_notice(issue_line, kind="quality")
                    store.append({"role": "assistant", "content": issue_line})
            elif final_audit.issues:
                audit_line = f"✅ 质量检查: {final_audit.summary}"
                await push_notice(audit_line, kind="quality")
                # 🔥 同上：审计摘要进历史（含问题数量与维度），供用户指代时绑定
                store.append({"role": "assistant", "content": audit_line})
        except Exception as e:
            logger.debug(f"最终审计失败: {e}")

    # 🔥 轮次收尾：答案落事件流，再落 turn/end —— 顺序有意义。
    # 1) 审计必须排在前面：它自己是一次 LLM 调用，那笔 token 属于本轮真实花费。
    #    写在它后面会让面板上显示的成本低于作者实际掏的钱，而"账对不对"是这块
    #    面板唯一的价值来源。
    # 2) assistant/message 排在 turn/end 前面：投影里 `turn/end` 是闭合事件，
    #    闭合之后再冒出一条本轮的消息，时间线上就是"轮次结束了 agent 又说话了"。
    # 3) `_owns_ctx` 的清理也移到这里：以前它排在审计之前，独立调用（子运行 /
    #    测试直调）的审计 notice 因此无处可去 —— 提示只出流不落盘，正是 P12。
    _record_assistant_answer(event_log, session_id, answer_text, model)
    if event_log:
        event_log.record_turn_end(status=turn_status, final_output=final_output)

    if _owns_ctx:
        # 独立调用自建上下文 → 手动清理；RunContext 模式由 __aexit__ 统一清理
        set_current_event_log(None)
        set_current_guard(None)

    # 🔥 净化对话历史（工具轮中间消息 → 摘要替代，避免污染下一轮上下文）
    from app.langgraph_agent.message_compactor import estimate_tokens as _est_tokens
    this_turn_msgs = store.get_all()[msg_count_before:]
    new_history = _build_conversation_history(
        conversation_history, user_input, this_turn_msgs,
        tool_calls_log=tool_calls_log,
    )

    # 🔥 历史压缩阈值：对齐模型上下文窗口的 50%（而非固定 5000 token）。
    # 只有历史真正逼近上下文上限时才蒸馏为摘要，短对话的消息链完整透传，
    # 保证「LLM 知道发生了什么」。
    # 🔥 V4 全系 1M 上下文：移除 128K 残留上限，阈值随窗口放宽（与 compactor 一致）。
    try:
        from app.core.llm_config import llm_config
        MAX_HISTORY_TOKENS = int(llm_config.get_context_length(model) * 0.5)
    except Exception:
        MAX_HISTORY_TOKENS = 32_000  # 兜底（128K 窗口的 25%）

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
            response = await llm.chat(
                msgs,
                # 🔥 关思考：本次调用是"独立两条消息 + flash + 150 字摘要"，
                # 与 deepseek-harness 的 compaction 不同——后者复用主对话
                # system+tools+历史前缀（所以保留 thinking=enabled 吃缓存红利），
                # 而我们这里前缀完全不同、无缓存可复用，思考只会与摘要抢预算。
                # 200 的预算在 thinking 默认 enabled 下会被 reasoning_content 吃满
                # → content 空 → 走 except 返回 ""，历史静默丢失（正是本仓反复出现的故障型）。
                # temperature=0.3 对齐仓内抽取类任务（关思考后它会真正生效）。
                temperature=0.3,
                thinking={"type": "disabled"},
                max_tokens=400,
            )
            result = clean_response(response.content) if hasattr(response, 'content') else ""
            return result.strip()[:300] if result else ""
        except Exception as e:
            logger.warning(f"L2 历史压缩失败: {e}")
            return ""

    # 检查是否需要压缩
    history_tokens = sum(_est_tokens(e.get("content", "")) for e in new_history) + len(new_history) * 4
    session_summary = ""

    if history_tokens > MAX_HISTORY_TOKENS and len(new_history) > 4:
        # 🔥 保留最后一段完整消息链：从最后一个非 tool 消息起保留，
        # 确保 tool 消息必有配对的 assistant(tool_calls)，避免压缩截断产生
        # 孤儿 tool 消息导致 DeepSeek API 400（官方要求 tool 轮次消息链完整）。
        keep_from = len(new_history)
        for i in range(len(new_history) - 1, -1, -1):
            if new_history[i].get("role") != "tool":
                keep_from = i
                break
        old_entries = new_history[:keep_from]
        new_history = new_history[keep_from:]

        # 异步压缩（不阻塞返回）
        session_summary = await _compress_history_to_summary(old_entries)
        if session_summary:
            # 将会话摘要前置到 history 头部
            new_history.insert(0, {
                "role": "user",
                "content": f"[之前的对话摘要] {session_summary}"
            })
        else:
            # 🔥 压缩失败 → 保留原始历史（不丢失上下文）
            new_history = old_entries + new_history

    logger.info(
        f"📊 conversation_history: {len(new_history)} 条, "
        f"~{sum(_est_tokens(e.get('content','')) for e in new_history)} tokens, "
        f"摘要: {'✓' if session_summary else '✗'}"
    )

    return update_core(
        state,
        final_output=final_output,
        # 🔥 图状态与事件流同源：此前这里硬编码 completed，被截断/被安全网切断的
        # turn 在 core.status 上同样显示成功。权威的那一份是事件流里 turn/end 的
        # status（投影与恢复都读它）；这里同步写，是为了不让图状态留一个"永远成功"
        # 的字段骗下一个读代码的人。
        status=turn_status,
        current_phase="completed",
        progress_percent=100,
        conversation_history=new_history,
    )



