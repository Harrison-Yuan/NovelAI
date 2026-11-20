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


# ─── 虚构 tool_call 提取（DeepSeek 有时在 content 中角色扮演工具调用）───

_FAKE_TC_PATTERN = re.compile(
    r'<\s*invoke\s+name\s*=\s*"([^"]*)"\s*>\s*'
    r'(.*?)'
    r'<\s*/\s*invoke\s*>',
    re.DOTALL,
)

_PARAM_PATTERN = re.compile(
    r'<\s*parameter\s+name\s*=\s*"([^"]*)"\s+string\s*=\s*"(?:true|false)"\s*>'
    r'([^<]*)'
    r'<\s*/\s*parameter\s*>',
    re.DOTALL,
)


def extract_fake_tool_calls(content: str) -> list:
    """从 content 文本中提取虚构的 <tool_calls> XML，转为结构化列表
    
    DeepSeek 有时不用标准 function calling，而是把工具调用作为 XML 文本写入 content。
    此函数提取这些虚构调用，转换为标准 ToolCall 格式。
    
    Args:
        content: LLM 返回的原始 content（含可能的虚构 tool_call XML）
        
    Returns:
        [{"id": "fake_N", "name": "glob", "arguments": {"pattern": "..."}}, ...]
        如果没有虚构调用，返回空列表
    """
    calls = []
    for idx, match in enumerate(_FAKE_TC_PATTERN.finditer(content)):
        name = match.group(1)
        params_block = match.group(2)
        args = {}
        for param in _PARAM_PATTERN.finditer(params_block):
            args[param.group(1)] = param.group(2).strip()
        calls.append({
            "id": f"fake_{idx}",
            "name": name,
            "arguments": args,
        })
    return calls
