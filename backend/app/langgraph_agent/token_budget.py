"""
Token 参数统一配置（唯一数据源：app.core.llm_config）

所有子图的 max_tokens / context budget 统一从此处获取，
禁止硬编码数字。模型切换只需改 settings.py 一处。
"""

from app.core.llm_config import llm_config, LLMModel

# ==================== 模型分层 ====================
# 单核 Agent 统一使用 Flash 模型（V4 Flash），完整对话历史让 LLM 自主判断任务。

def get_worker_model() -> str:
    """Worker 层模型：V4 Flash（吞吐量优先）"""
    return llm_config.WORKER_MODEL


# ==================== 模型能力 ====================

def get_model_context() -> int:
    """当前默认模型的上下文窗口"""
    return llm_config.get_context_length()


def get_model_max_output() -> int:
    """当前默认模型的最大输出 token 数"""
    return llm_config.get_max_output_tokens()


def get_supervisor_budget() -> int:
    """Supervisor 上下文预算（context 的 50%，上限 128K）"""
    return llm_config.get_supervisor_context_budget()


# ==================== 中文字数 → token 换算 ====================
# DeepSeek V4 中文 token 比约 1 中文 ≈ 2.0 tokens（实测）
CN_CHAR_TO_TOKEN_RATIO = 2.0


def cn_words_to_tokens(word_count: int) -> int:
    """中文字数 → token 数估算"""
    return int(word_count * CN_CHAR_TO_TOKEN_RATIO)


# ==================== Agent 主循环 ====================

# 🔥 Agent 单轮输出预算给到"够宽"，而不是"常态小档 + 撞顶抬档"。
# 依据：DeepSeek 官方计费按模型**实际生成**的 token 数计，max_tokens 只是上限声明，
# 不预扣、不排队、不影响并发配额——压小它省不了一分钱，只会让思考与正文一起被截
# （finish_reason=length），而思考与正文共享这同份额度。
# 64K ≈ 3.2 万中文字正文，远超单章 2000-4000 字的需求，同时给上下文留足余量：
# compactor 在窗口 50%（500K）触发，500K + 64K = 564K，距 1M 上限仍有 436K 安全垫。
# 与 deepseek-harness 的 DEFAULT_MAX_TOKENS（256_000，adapter.ts:141）同一路线：
# 预算宽到不构成约束，于是截断只剩"如实上报"一件事，不需要恢复策略。
AGENT_MAX_OUTPUT_TOKENS = 64_000


def get_agent_max_output_tokens() -> int:
    """Agent 主循环单轮 max_tokens（思考 + 正文 + 工具调用共享这一份额度）"""
    return min(AGENT_MAX_OUTPUT_TOKENS, get_model_max_output())


# ==================== 子图 max_tokens ====================

def ghostwriter_draft_max_tokens(target_word_count: int, is_outline: bool = False) -> int:
    """
    Ghostwriter draft 节点 max_tokens。
    正文按 target_word_count × 2.0，不超过模型上限。
    细纲固定 1000。
    """
    if is_outline:
        return 1000
    return min(cn_words_to_tokens(target_word_count), get_model_max_output())


def ghostwriter_refine_max_tokens(target_word_count: int, needs_expansion: bool = False) -> int:
    """Ghostwriter refine 节点 max_tokens。扩写用全模型输出，不扩写固定 6000。"""
    if needs_expansion:
        return min(cn_words_to_tokens(target_word_count), get_model_max_output())
    return min(6000, get_model_max_output())


def ghostwriter_critic_max_tokens() -> int:
    """Critic 审稿 max_tokens（只输出 JSON 评分，2K 足够）"""
    return 2000


def lorekeeper_plan_max_tokens() -> int:
    """LoreKeeper plan 节点 max_tokens"""
    return 2048


def lorekeeper_observe_max_tokens() -> int:
    """LoreKeeper observe 节点 max_tokens"""
    return 200


def architect_analyze_max_tokens() -> int:
    """Architect analyze 节点 max_tokens"""
    return 1500


def architect_design_max_tokens() -> int:
    """Architect design 节点 max_tokens"""
    return min(4000, get_model_max_output())


def polisher_analyze_max_tokens() -> int:
    """Polisher analyze_style 节点 max_tokens"""
    return 2000


def polisher_rewrite_max_tokens() -> int:
    """Polisher rewrite 节点 max_tokens"""
    return min(6000, get_model_max_output())


def supervisor_compressed_result_max_tokens() -> int:
    """Supervisor 压缩 subagent_results 的 max_tokens"""
    return 1200


def supervisor_decision_max_tokens() -> int:
    """Supervisor 路由决策 max_tokens（1500，给 JSON+reasoning 足够空间）"""
    return 1500


# ==================== 其他服务 ====================

def memory_consolidation_max_tokens() -> int:
    """Agent 记忆合并 max_tokens"""
    return 2000


def llm_answer_max_tokens() -> int:
    """LLM 问答工具 max_tokens"""
    return 2000


def context_compressor_max_tokens() -> int:
    """上下文压缩器 max_tokens"""
    return 600


# ==================== 迭代次数 ====================

GHOSTWRITER_MAX_ITERATIONS = 3       # draft→critic⇄refine 最大轮数
LOREKEEPER_MAX_ITERATIONS = 3       # plan→execute→observe 最大轮数
SUPERVISOR_MAX_ITERATIONS = 10      # Supervisor 全局最大轮数


# ==================== Ghostwriter 字数阈值 ====================

GHOSTWRITER_WORDCOUNT_MIN_RATIO = 0.5   # 字数完成率低于此值标记严重不足
GHOSTWRITER_WORDCOUNT_EXPAND_RATIO = 0.8  # 字数完成率低于此值触发扩写
GHOSTWRITER_WORDCOUNT_TARGET_TOLERANCE = 0.3  # 字数偏差超过此值警告
