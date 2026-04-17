"""智能上下文加载器

解决 Supervisor 决策时的上下文问题：
1. 分层加载：L0(核心规则) + L1(领域知识) + L2(项目上下文) + L3(会话上下文)
2. 按需加载：根据任务类型智能选择需要的层次
3. Token 预算：控制总 token 在 8000 以内
4. 缓存优化：核心规则和领域知识缓存 5 分钟
"""

from typing import Dict, Optional
from pathlib import Path
from app.langgraph_agent.state import AgentState
from app.langgraph_agent.context_cache import get_context_cache
from app.core.logging_config import get_logger
from app.core.log_utils import truncate_string

logger = get_logger(__name__)


# ==================== Token 精确估算（修复 2：中文兼容）====================

def estimate_tokens(text: str) -> int:
    """精确估算文本的 token 数

    优先使用 tiktoken（DeepSeek 使用 cl100k_base 分词），
    降级到字符类型混合估算（中文每字 ≈ 1 token，英文每 4 字符 ≈ 1 token）。
    注意：旧的 len(text) // 4 对中文会严重低估（低估 2-4 倍）。
    """
    try:
        import tiktoken
        enc = tiktoken.get_encoding("cl100k_base")
        return len(enc.encode(text))
    except Exception:
        # 降级：按字符类型混合估算
        cn_chars = sum(1 for c in text if '\u4e00' <= c <= '\u9fff')
        en_chars = len(text) - cn_chars
        return cn_chars + en_chars // 4  # 中文 1字=1token，英文 4字=1token


# Token 预算配置
MAX_TOTAL_TOKENS = 8000
TOKEN_BUDGET = {
    "L0_core": 2000,        # 核心规则
    "L1_domain": 1000,      # 领域知识
    "L2_project": 800,      # 项目上下文
    "L3_session": 500,      # 会话上下文
    "scratchpads": 2500,    # Scratchpad 数据
    "results": 1200,        # 结果历史
}


# Scenario → 任务类型映射（单一数据源，与 scenario_config.py 的 Scenario 枚举一致）
_SCENARIO_TO_TASK: Dict[str, str] = {
    "rewrite":            "creation",
    "continuation":       "creation",
    "new_novel":          "creation",
    "inspiration":        "creation",
    "outline_design":     "outline",
    "entity_query":       "query",
    "relation_query":     "query",
    "plot_query":         "query",
    "polish":             "polish",
    "consistency_check":  "query",
    "general":            "general",
}


def detect_task_type(user_input: str, state: AgentState) -> str:
    """检测任务类型（升级版：优先使用 Supervisor 的 LLM 级别 scenario 分类）

    策略优先级：
    1. runtime.scenario（Supervisor LLM 已分类，最准确）
    2. 关键字匹配降级（仅在 scenario 为空时使用，处理歧义词）

    Returns:
        "creation" | "query" | "polish" | "outline" | "general"
    """
    # 优先：使用 Supervisor 已识别的 scenario（LLM 级别准确性）
    runtime = state.get("runtime", {})
    scenario = runtime.get("scenario")
    if scenario and scenario in _SCENARIO_TO_TASK:
        task_type = _SCENARIO_TO_TASK[scenario]
        logger.debug(f"📊 任务类型 (via scenario={scenario}): {task_type}")
        return task_type

    # 降级：关键字匹配（改进歧义词处理，"写" 必须是明确动词）
    text = user_input.lower()
    if any(kw in text for kw in ["续写", "创作", "扩写", "生成"]):
        task_type = "creation"
    elif "写" in text and not any(neg in text for neg in ["写得", "写的", "写了什么", "写了哪"]):
        task_type = "creation"
    elif any(kw in text for kw in ["查询", "查找", "搜索", "谁是", "什么是", "告诉我"]):
        task_type = "query"
    elif any(kw in text for kw in ["润色", "优化", "改写"]):
        task_type = "polish"
    elif "修改" in text and any(kw in text for kw in ["风格", "文字", "语气", "措辞"]):
        task_type = "polish"
    elif any(kw in text for kw in ["大纲", "结构", "规划", "章节设计"]):
        task_type = "outline"
    else:
        task_type = "general"

    logger.debug(f"📊 任务类型 (via keyword fallback): {task_type}")
    return task_type


async def load_hierarchical_context(state: AgentState) -> Dict[str, str]:
    """分层加载上下文
    
    Returns:
        {
            "L0_core": "核心规则",
            "L1_domain": "领域知识",
            "L2_project": "项目上下文",
            "L3_session": "会话上下文"
        }
    """
    core = state["core"]
    user_input = core.get("user_input", "")
    work_id = core.get("work_id")
    
    # 检测任务类型
    task_type = detect_task_type(user_input, state)
    logger.info(f"📊 任务类型: {task_type}")
    
    context = {}
    
    # L0: 核心规则（总是加载，使用缓存）
    context["L0_core"] = _load_core_rules()
    
    # L1: 领域知识（根据任务类型，使用缓存）
    if task_type in ["creation", "outline"]:
        context["L1_domain"] = _load_domain_knowledge("writing")
    elif task_type == "query":
        context["L1_domain"] = _load_domain_knowledge("analysis")
    else:
        context["L1_domain"] = ""
    
    # L2: 项目上下文（如果有 work_id，轻量级）
    if work_id:
        context["L2_project"] = await _load_project_context_light(state)
    else:
        context["L2_project"] = ""
    
    # L3: 会话上下文（压缩的决策历史）
    context["L3_session"] = _load_session_context_compressed(state)
    
    # 🔥 Token 预算控制（使用精确 estimate_tokens，修复中文低估问题）
    total_tokens = sum(estimate_tokens(v) for v in context.values())
    if total_tokens > MAX_TOTAL_TOKENS:
        logger.warning(f"⚠️ 分层上下文超出预算: {total_tokens} > {MAX_TOTAL_TOKENS} tokens，进行修剪")
        context = _prune_hierarchical_context(context, MAX_TOTAL_TOKENS)

    logger.info(
        f"📊 分层上下文加载完成: "
        f"L0={estimate_tokens(context['L0_core'])}t, "
        f"L1={estimate_tokens(context.get('L1_domain',''))}t, "
        f"L2={estimate_tokens(context.get('L2_project',''))}t, "
        f"L3={estimate_tokens(context.get('L3_session',''))}t"
    )
    
    return context


def _load_core_rules() -> str:
    """加载核心规则（memory-bank/core，使用缓存）"""
    cache = get_context_cache()
    cache_key = "core_rules"
    
    # 尝试从缓存获取
    cached = cache.get(cache_key, ttl=300)  # 5 分钟
    if cached:
        return cached
    
    # 直接从 memory-bank 加载
    try:
        backend_root = Path(__file__).parent.parent.parent
        memory_bank_dir = backend_root / 'memory-bank' / 'core'
        
        core_docs = [
            '@agent-rules.md',
            '@architecture.md',
            '@data-sources.md',
            '@task-planning.md',
        ]
        
        parts = []
        for doc_name in core_docs:
            doc_path = memory_bank_dir / doc_name
            if doc_path.exists():
                with open(doc_path, 'r', encoding='utf-8') as f:
                    content = f.read()
                    parts.append(f"## {doc_name}\n\n{content}")
        
        rules = "\n\n".join(parts)
        
        # 缓存
        cache.set(cache_key, rules, ttl=300)
        logger.info(f"📦 核心规则已加载并缓存: {len(rules)} 字符")
        
        return rules
    except Exception as e:
        logger.error(f"❌ 加载核心规则失败: {e}")
        return ""


def _load_domain_knowledge(domain: str) -> str:
    """加载领域知识（memory-bank/domains，使用缓存）
    
    Args:
        domain: "writing" | "analysis" | "characters"
    """
    cache = get_context_cache()
    cache_key = f"domain_{domain}"
    
    # 尝试从缓存获取
    cached = cache.get(cache_key, ttl=300)  # 5 分钟
    if cached:
        return cached
    
    # 直接从 memory-bank 加载
    try:
        backend_root = Path(__file__).parent.parent.parent
        domain_dir = backend_root / 'memory-bank' / 'domains' / domain
        
        if not domain_dir.exists():
            logger.debug(f"领域目录不存在: {domain_dir}")
            return ""
        
        parts = []
        for doc_path in domain_dir.glob('*.md'):
            with open(doc_path, 'r', encoding='utf-8') as f:
                content = f.read()
                parts.append(f"## {doc_path.name}\n\n{content}")
        
        knowledge = "\n\n".join(parts)
        
        # 缓存
        cache.set(cache_key, knowledge, ttl=300)
        logger.info(f"📦 领域知识已加载并缓存: {domain}, {len(knowledge)} 字符")
        
        return knowledge
    except Exception as e:
        logger.error(f"❌ 加载领域知识失败: {e}")
        return ""


async def _load_project_context_light(state: AgentState) -> str:
    """加载项目上下文（轻量级，只加载关键信息）"""
    core = state["core"]
    work_id = core.get("work_id")
    
    if not work_id:
        return ""
    
    try:
        from app.services.summary.novel_context_service import NovelContextService
        from app.services.project.project_context import project_context
        
        project_path = project_context.get_project_path()
        if not project_path:
            return ""
        
        ctx_service = NovelContextService(Path(project_path))
        
        # 只加载文风（最轻量）
        style = ctx_service.get_style()
        if not style:
            return ""
        
        lines = ["## 📚 项目信息"]
        if style.get("pov"):
            lines.append(f"- 视角: {style['pov']}")
        if style.get("perspective"):
            lines.append(f"- 人称: {style['perspective']}")
        if style.get("tone"):
            lines.append(f"- 基调: {style['tone']}")
        if style.get("pace"):
            lines.append(f"- 节奏: {style['pace']}")
        
        result = "\n".join(lines)
        logger.info(f"📦 项目上下文已加载: {len(result)} 字符")
        
        return result
    except Exception as e:
        logger.warning(f"⚠️ 加载项目上下文失败: {e}")
        return ""


def _load_session_context_compressed(state: AgentState) -> str:
    """加载会话上下文（压缩版，只保留最近 3 个决策）"""
    core = state["core"]
    supervisor_history = core.get("supervisor_history", [])
    
    if not supervisor_history:
        return ""
    
    # 只取最近 3 个
    recent = supervisor_history[-3:]
    lines = ["## 📜 决策历史"]
    
    for i, decision in enumerate(recent, 1):
        worker = decision.get("worker", "Unknown")
        reasoning = decision.get("reasoning", "")
        # 截断 reasoning
        reasoning_short = truncate_string(reasoning, 50)
        lines.append(f"{i}. {worker}: {reasoning_short}")
    
    return "\n".join(lines)


def _prune_hierarchical_context(context: Dict[str, str], max_tokens: int) -> Dict[str, str]:
    """修剪分层上下文到指定 token 数

    优先级: L0(核心规则) > L2(项目上下文) > L1(领域知识) > L3(会话上下文)
    使用 estimate_tokens 进行精确 token 计数。
    """
    max_chars = max_tokens * 2  # 保守字符估算，中文 2 字 ≈ 2 token（估算用于截断）
    
    # 优先级排序
    priority = ["L0_core", "L2_project", "L1_domain", "L3_session"]
    
    result = {}
    current_chars = 0
    
    for key in priority:
        if key not in context or not context[key]:
            continue
        
        content = context[key]
        content_tokens = estimate_tokens(content)

        if current_chars + content_tokens <= max_tokens:
            # 完整保留
            result[key] = content
            current_chars += content_tokens
        else:
            # 部分保留（按字符截断，中文2字≈2token）
            remaining_tokens = max_tokens - current_chars
            remaining_chars = remaining_tokens * 2
            if remaining_chars > 500:  # 至少保留 500 字符
                result[key] = content[:remaining_chars] + "\n...(已截断)"
                logger.warning(f"⚠️ {key} 被截断: {content_tokens} → {remaining_tokens} tokens")
                break
            else:
                # 空间不足，跳过
                logger.warning(f"⚠️ {key} 被跳过（空间不足）")
                break

    before_tokens = sum(estimate_tokens(v) for v in context.values())
    after_tokens = sum(estimate_tokens(v) for v in result.values())
    logger.info(f"🔪 上下文修剪完成: {before_tokens} → {after_tokens} tokens")
    
    return result


def select_relevant_scratchpads(state: AgentState, task_type: str) -> str:
    """智能选择相关的 scratchpad（按需加载）
    
    根据任务类型只加载需要的 scratchpad，避免浪费 token
    """
    core = state["core"]
    
    # 🔥 任务类型到 scratchpad 的映射
    TASK_SCRATCHPAD_MAP = {
        "creation": ["lore", "architect", "outline", "draft"],  # 创作需要设定+大纲+细纲+草稿
        "query": ["lore"],  # 查询只需要 lore
        "polish": ["draft", "polisher"],  # 润色需要草稿+润色稿
        "outline": ["lore", "architect"],  # 大纲需要设定+架构
        "general": ["lore", "draft"]  # 通用：设定+草稿
    }
    
    needed = TASK_SCRATCHPAD_MAP.get(task_type, ["lore"])
    
    scratchpad_items = []
    
    # 只加载需要的 scratchpad
    if "lore" in needed:
        lore = core.get("lore_scratchpad", "")
        if lore:
            # 🔥 动态预览长度（根据内容重要性）
            preview_len = 200 if len(lore) > 1000 else 100
            preview = truncate_string(lore, preview_len)
            scratchpad_items.append(
                f"**LoreKeeper 资料** ({len(lore)} 字):\n{preview}"
            )
    
    if "architect" in needed:
        architect = core.get("architect_scratchpad", "")
        if architect:
            preview = truncate_string(architect, 150)
            scratchpad_items.append(
                f"**Architect 大纲** ({len(architect)} 字):\n{preview}"
            )
    
    if "outline" in needed:
        outline = core.get("outline_scratchpad", "")
        outline_approved = core.get("outline_approved", False)
        if outline:
            status = "✅ 已通过校验" if outline_approved else "⚠️ 待校验"
            preview = truncate_string(outline, 150)
            scratchpad_items.append(
                f"**章节细纲** {status} ({len(outline)} 字):\n{preview}"
            )
    
    if "draft" in needed:
        draft = core.get("draft_scratchpad", "")
        if draft:
            preview = truncate_string(draft, 150)
            scratchpad_items.append(
                f"**Ghostwriter 草稿** ({len(draft)} 字):\n{preview}"
            )
    
    if "polisher" in needed:
        polisher = core.get("polisher_scratchpad", "")
        if polisher:
            preview = truncate_string(polisher, 150)
            scratchpad_items.append(
                f"**Polisher 润色稿** ({len(polisher)} 字):\n{preview}"
            )
    
    if not scratchpad_items:
        return "## 📦 当前资料\n（暂无）"
    
    result = "## 📦 当前资料\n" + "\n\n".join(scratchpad_items)
    
    logger.info(f"📦 Scratchpad 选择: {task_type} → {needed}, {len(result)} 字符")
    
    return result


def build_results_section_compressed(state: AgentState, max_tokens: int = 1200) -> str:
    """构建结果历史（动态压缩）
    
    🔥 [Harness] 参考 Claurst apply_tool_result_budget 机制：
    对旧的 subagent_results.output 字段做原地截断，防止多轮后
    Supervisor prompt 因累积的 Worker 输出而持续膨胀。
    
    策略：最近 1 条结果完整保留（供 Supervisor 决策）；
          更早的结果仅保留摘要 summary，output 截断为 200 字符。
    """
    subagent_results = state["core"].get("subagent_results", [])

    if not subagent_results:
        return ""

    MAX_RESULT_OUTPUT_CHARS = 200   # 旧结果 output 截断阈值
    max_chars = max_tokens * 4
    current_chars = 0
    results_to_show = []
    total = len(subagent_results)

    # 从最新的开始（reversed），最近 1 条完整展示，其余截断 output
    for idx, result in enumerate(reversed(subagent_results)):
        worker = result.get("worker", "Unknown")
        success = result.get("success", False)
        summary = str(result.get("summary", ""))
        output = str(result.get("output", ""))
        is_latest = (idx == 0)  # 最新一条

        if is_latest:
            # 最新结果：完整展示 summary，output 截断到 400 字符
            display_output = output[:400] + "…" if len(output) > 400 else output
            detail = truncate_string(summary, 80)
            if display_output:
                detail += f"\n   output: {display_output}"
        else:
            # 旧结果：只展示 summary，output 超限替换为占位符
            detail = truncate_string(summary, 60)
            if len(output) > MAX_RESULT_OUTPUT_CHARS:
                detail += f"\n   output: {output[:MAX_RESULT_OUTPUT_CHARS]}…[已截断 {len(output)} 字符]"

        result_str = f"[{worker}] {'✅' if success else '❌'} {detail}"
        result_chars = len(result_str)

        if current_chars + result_chars > max_chars:
            break

        results_to_show.insert(0, result_str)
        current_chars += result_chars

    if not results_to_show:
        return ""

    result = "\n## 已完成的工作\n" + "\n".join(
        f"{i}. {r}" for i, r in enumerate(results_to_show, 1)
    )

    logger.info(
        f"📊 结果历史: 显示 {len(results_to_show)}/{total} 个"
        f"（最新1条完整，其余 output 截断至 {MAX_RESULT_OUTPUT_CHARS} 字符）"
    )

    return result



# ==================== 工具按 Scenario 延迟注入（参考 ClaudeCode 延迟加载策略）====================

# Scenario → 最相关工具的优先级列表（Top-5）
_SCENARIO_TOOL_PRIORITY: Dict[str, list] = {
    "worldbuilding": ["world_settings", "character_states", "novel_outline", "plot_events", "active_conflicts"],
    "character":     ["character_states", "world_settings", "active_conflicts", "plot_events", "prev_chapters_l1"],
    "outline":       ["novel_outline", "prev_chapters_l1", "character_states", "plot_events", "world_settings"],
    "expand":        ["latest_chapter_tail", "prev_chapters_l1", "character_states", "active_conflicts", "novel_outline"],
    "unblock":       ["latest_chapter_tail", "character_states", "active_conflicts", "novel_outline", "plot_events"],
    "knowledge":     ["world_settings", "character_states", "plot_events", "novel_outline", "prev_chapters_l1"],
    "debug":         ["plot_events", "character_states", "world_settings", "prev_chapters_l1", "novel_outline"],
    "polish":        ["latest_chapter_tail", "character_states", "world_settings", "prev_chapters_l1", "current_chapter_l1"],
    "proofread":     ["current_chapter_l1", "latest_chapter_tail", "prev_chapters_l1", "character_states", "world_settings"],
    "companion":     [],
    "reader":        ["latest_chapter_tail", "prev_chapters_l1", "character_states", "novel_outline", "plot_events"],
    "marketing":     ["novel_outline", "character_states", "latest_chapter_tail", "world_settings", "plot_events"],
}

_DEFAULT_TOOLS = ["latest_chapter_tail", "character_states", "novel_outline", "prev_chapters_l1", "world_settings"]


def get_top_tools_for_scenario(
    scenario: Optional[str],
    all_tools: dict,
    top_k: int = 5
) -> dict:
    """根据当前 scenario 返回最相关的工具子集（延迟加载）

    参考 ClaudeCode 的 lazy tool loading：初始只暴露最相关工具，减少 Supervisor prompt token。
    NovelAI 适配：15+ context_needs 工具按 scenario 只展示 Top-5。

    Args:
        scenario: 当前场景类型（12个之一），None 时使用默认工具集
        all_tools: 完整工具字典 {tool_key: tool_config}（来自 CONTEXT_NEED_TOOL_MAP）
        top_k: 每个 scenario 展示的工具数量

    Returns:
        筛选后的工具子集字典
    """
    if not all_tools:
        return {}

    priority_keys = _SCENARIO_TOOL_PRIORITY.get(scenario or "", _DEFAULT_TOOLS)

    if not priority_keys:
        logger.debug(f"🔧 scenario={scenario}: 无需上下文工具")
        return {}

    result = {}
    for key in priority_keys[:top_k]:
        if key in all_tools:
            result[key] = all_tools[key]

    # 不足 3 个时从全量补充
    if len(result) < min(3, len(all_tools)):
        for key, val in all_tools.items():
            if key not in result:
                result[key] = val
            if len(result) >= top_k:
                break

    logger.debug(
        f"🔧 工具延迟注入: scenario={scenario}, "
        f"展示 {len(result)}/{len(all_tools)} 个工具"
    )
    return result
