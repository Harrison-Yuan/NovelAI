"""
Token 参数统一配置（唯一数据源：app.core.llm_config）

Agent 主循环用到的输出预算统一从此处获取，禁止在节点里硬编码数字。
模型切换只需改 llm_config 一处。

历史上这里还挂着 Supervisor / Ghostwriter / Architect / Polisher / LoreKeeper
各子图的 max_tokens 与迭代上限。那套多子图架构已被单核 Agent 取代
（见 nodes/agent_node.py 模块 docstring），对应的全部函数与常量因零调用方而删除。
"""

from app.core.llm_config import llm_config


def get_worker_model() -> str:
    """Agent 模型：跟用户选定的默认模型走（没选过时是内置的 V4 Flash）。

    完整对话历史让 LLM 自主判断任务，不做意图路由——这条立场没变；
    变的是"用哪个模型"，它现在由设置页那一次选择决定。
    """
    return llm_config.get_worker_model()


def get_model_max_output() -> int:
    """当前默认模型的最大输出 token 数"""
    return llm_config.get_max_output_tokens()


# 🔥 Agent 单轮输出预算给到"够宽"，而不是"常态小档 + 撞顶抬档"。
# 依据：DeepSeek 官方计费按模型**实际生成**的 token 数计，max_tokens 只是上限声明，
# 不预扣、不排队、不影响并发配额——压小它省不了一分钱，只会让思考与正文一起被截
# （finish_reason=length），而思考与正文共享这同份额度。
# 64K ≈ 3.2 万中文字正文（V4 中文约 1 字 ≈ 2 token，实测），远超单章 2000-4000 字
# 的需求，同时给上下文留足余量：compactor 在窗口 50%（500K）触发，
# 500K + 64K = 564K，距 1M 上限仍有 436K 安全垫。
# 与 deepseek-harness 的 DEFAULT_MAX_TOKENS（256_000，adapter.ts:141）同一路线：
# 预算宽到不构成约束，于是截断只剩"如实上报"一件事，不需要恢复策略。
AGENT_MAX_OUTPUT_TOKENS = 64_000


def get_agent_max_output_tokens() -> int:
    """Agent 主循环单轮 max_tokens（思考 + 正文 + 工具调用共享这一份额度）"""
    return min(AGENT_MAX_OUTPUT_TOKENS, get_model_max_output())
