"""
IDEEditor Subagent Prompts

本子图为纯 Python 逻辑，不调用 LLM，
此文件预留给未来扩展（如 diff 计算、patch 生成等需要 LLM 的高级操作）。
"""

# 预留：未来如需 LLM 做 diff/patch 计划时使用的 prompt 模板
PLAN_EDIT_SYSTEM_PROMPT = """
你是一个 IDE 编辑操作专家。你的职责是根据提供的内容和目标章节，
生成精确的文件操作计划。你不创作内容，只执行文件操作。
"""

PLAN_EDIT_USER_TEMPLATE = """
目标章节: {chapter_id}
操作类型: {action}
内容长度: {word_count} 字

请生成操作计划。
"""
