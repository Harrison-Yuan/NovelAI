"""
Ghostwriter 辅助函数
"""

import json
import re
from typing import Dict, Any, Optional
from app.core.logging_config import get_logger

logger = get_logger(__name__)


def extract_critic_score(content: str) -> Dict[str, Any]:
    """
    从 Critic 输出中提取结构化评分

    尝试顺序：
    1. 直接 JSON 解析
    2. 提取 ```json ``` 代码块
    3. 正则提取 overall 评分（降级）
    """
    # 尝试 1: 直接 JSON
    try:
        result = json.loads(content.strip())
        if isinstance(result, dict) and "overall" in result:
            return _normalize_score(result)
    except json.JSONDecodeError:
        pass

    # 尝试 2: 提取 JSON 代码块
    json_match = re.search(r'```json\s*(.*?)\s*```', content, re.DOTALL)
    if json_match:
        try:
            result = json.loads(json_match.group(1))
            if isinstance(result, dict) and "overall" in result:
                return _normalize_score(result)
        except json.JSONDecodeError:
            pass

    # 尝试 3: 宽泛 JSON 对象提取
    brace_match = re.search(r'\{[^{}]*"overall"[^{}]*\}', content, re.DOTALL)
    if brace_match:
        try:
            result = json.loads(brace_match.group(0))
            return _normalize_score(result)
        except json.JSONDecodeError:
            pass

    # 降级: 正则提取分数
    score_patterns = [
        r'overall["\s:]*(\d+)',
        r'综合[评分]*["\s:：]*(\d+)',
        r'(?:总分|评分)["\s:：]*(\d+)',
        r'(\d+)\s*/\s*100',
    ]
    for pattern in score_patterns:
        match = re.search(pattern, content, re.IGNORECASE)
        if match:
            score = int(match.group(1))
            if 0 <= score <= 100:
                logger.warning(f"⚠️ 降级评分提取: overall={score}")
                return {
                    "outline_coverage": score,
                    "logic_consistency": score,
                    "character_fidelity": score,
                    "pacing": score,
                    "hook_density": score,
                    "setting_consistency": score,
                    "overall": score,
                    "issues": [content[:200]],
                    "strengths": []
                }

    # 兜底
    logger.error("❌ 无法提取 Critic 评分，使用默认值 70")
    return {
        "outline_coverage": 70,
        "logic_consistency": 70,
        "character_fidelity": 70,
        "pacing": 70,
        "hook_density": 70,
        "setting_consistency": 70,
        "overall": 70,
        "issues": ["评分提取失败，原始内容：" + content[:200]],
        "strengths": []
    }


def _normalize_score(result: Dict[str, Any]) -> Dict[str, Any]:
    """确保评分数据格式正确"""
    defaults = {
        "outline_coverage": 70,
        "logic_consistency": 70,
        "character_fidelity": 70,
        "pacing": 70,
        "hook_density": 70,
        "setting_consistency": 85,  # 无设定参考时默认 85
        "overall": 70,
        "issues": [],
        "strengths": []
    }
    for key, default in defaults.items():
        if key not in result:
            result[key] = default
        if isinstance(result[key], str) and key != "issues" and key != "strengths":
            try:
                result[key] = int(result[key])
            except ValueError:
                result[key] = default

    # 确保 overall 在合理范围
    result["overall"] = max(0, min(100, int(result.get("overall", 70))))
    return result


def format_issues_for_refine(issues: list) -> str:
    """将 issues 列表格式化为修改指令"""
    if not issues:
        return "暂无具体问题。"
    return "\n".join(f"{i+1}. {issue}" for i, issue in enumerate(issues))


def format_strengths_for_refine(strengths: list) -> str:
    """将 strengths 列表格式化为保留说明"""
    if not strengths:
        return "暂无特别标注的优点，请保持整体风格。"
    return "\n".join(f"✅ {s}" for s in strengths)
