"""
LLM 响应统一净化层

所有 LLM 调用的 response.content 在返回给业务层之前都应经过清洗。
集中处理模型可能输出的元文本污染：
- 虚构的 <tool_calls> XML（模型在文字内容中角色扮演工具调用）
- 推理标签 (<thinking> / <|begin_of_thought|>)
- 无意义的开头应答词 ("ok," "好的，")
"""

import re

# ─── 净化规则 ───

_CLEANUP_PATTERNS = [
    # 1. 虚构的 tool_call 块（与 deepseek.py 的清理一致）
    (re.compile(r'<tool_calls>.*?</tool_calls>', re.DOTALL), ''),
    (re.compile(r'<\s*invoke\s+name\s*=\s*"[^"]*"\s*>.*?<\s*/\s*invoke\s*>', re.DOTALL), ''),
    (re.compile(r'<\s*parameter\s+name\s*=\s*"[^"]*"\s+string\s*=\s*"(?:true|false)"\s*>[^<]*<\s*/\s*parameter\s*>', re.DOTALL), ''),
    # 2. 推理思考标签
    (re.compile(r'<\|begin_of_thought\|>.*?<\|end_of_thought\|>', re.DOTALL), ''),
    (re.compile(r'<thinking>.*?</thinking>', re.DOTALL), ''),
    (re.compile(r'思考过程：?\s*', re.DOTALL), ''),
    # 3. 无意义开头
    (re.compile(r'^(ok|好的|收到|明白了)[,.]?\s*', re.IGNORECASE | re.MULTILINE), ''),
]


def clean(content: str) -> str:
    """净化 LLM 响应的 text content
    
    移除模型可能输出的元文本污染，返回干净的文本内容。
    所有 LLM 调用点应统一通过此函数清洗 response.content。
    
    Args:
        content: LLM 返回的原始 text content
        
    Returns:
        净化后的文本
    """
    if not content or not content.strip():
        return content
    
    for pattern, replacement in _CLEANUP_PATTERNS:
        content = pattern.sub(replacement, content)
    
    return content.strip()
