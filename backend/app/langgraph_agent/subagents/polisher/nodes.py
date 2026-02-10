"""
Polisher 子图节点 - Linear Chain

增强版节点：
- analyze_style_node: 程序化统计（高频词/句式分布） + LLM 分析
- rewrite_node: 分段润色 + 保留对话风格
- safety_check_node: 程序化检查（字数/关键词） + LLM 补充检查
"""

import re
import json
from typing import Dict, Any
from collections import Counter

from app.langgraph_agent.subagents.states import PolisherState
from app.langgraph_agent.subagents.polisher.prompts import (
    STYLE_ANALYSIS_PROMPT, REWRITE_PROMPT, SAFETY_CHECK_PROMPT
)
from app.langgraph_agent.sse_helper import push_internal_thought
from app.llm.factory import get_llm_provider
from app.llm.base import Message
from app.core.logging_config import get_logger

logger = get_logger(__name__)


# ==================== 程序化文本分析工具 ====================

def _count_word_frequency(text: str, min_count: int = 3) -> list:
    """统计高频词（出现 >= min_count 次的词语）"""
    # 提取 2-4 字词语（简单的中文分词）
    words = re.findall(r'[\u4e00-\u9fff]{2,4}', text)
    counter = Counter(words)
    return [
        {"word": word, "count": count}
        for word, count in counter.most_common(20)
        if count >= min_count
    ]


def _analyze_sentence_structure(text: str) -> Dict[str, Any]:
    """分析句式结构"""
    # 按句号/感叹号/问号分句
    sentences = re.split(r'[。！？]', text)
    sentences = [s.strip() for s in sentences if s.strip()]

    if not sentences:
        return {"total": 0, "avg_length": 0, "short_ratio": 0, "long_ratio": 0}

    lengths = [len(s) for s in sentences]
    total = len(sentences)
    avg_length = sum(lengths) / total

    short_count = sum(1 for l in lengths if l < 15)
    long_count = sum(1 for l in lengths if l > 60)

    return {
        "total": total,
        "avg_length": round(avg_length, 1),
        "short_ratio": round(short_count / total, 2),
        "long_ratio": round(long_count / total, 2),
        "shortest": min(lengths) if lengths else 0,
        "longest": max(lengths) if lengths else 0
    }


def _extract_character_names(text: str) -> list:
    """提取可能的人名（用于安全检查中的关键词保留验证）"""
    # 匹配常见中文人名模式（2-3个字，前面是对话引号或段首）
    # 这是一个简单的启发式方法
    names = set()
    # 匹配引号前的人名
    dialogue_names = re.findall(r'([\u4e00-\u9fff]{2,4})(?:说|道|笑道|冷声道|喊道|问道|叹道)', text)
    names.update(dialogue_names)
    return list(names)


# ==================== 子图节点 ====================

async def analyze_style_node(state: PolisherState) -> Dict[str, Any]:
    """
    风格分析节点

    增强：
    1. 程序化统计：高频词、句式分布
    2. LLM 分析：语病检测、文风识别
    3. 从 novel_context 读取目标文风
    4. 输出结构化风格报告
    """
    original_text = state.get("original_text", "")
    instruction = state.get("instruction", "")
    novel_context = state.get("novel_context", {})

    if not original_text:
        logger.warning("⚠️ Polisher [analyze]: 没有待润色文本")
        return {"style_analysis": "无待润色文本", "final_result": ""}

    logger.info(f"🔍 Polisher [analyze]: 分析 {len(original_text)} 字文本...")
    await push_internal_thought("polisher", "analyzing", f"正在分析文本风格（{len(original_text)} 字）...")

    # 1. 程序化统计
    high_freq_words = _count_word_frequency(original_text)
    sentence_stats = _analyze_sentence_structure(original_text)

    programmatic_report = f"""### 程序化统计
- 总字数: {len(original_text)}
- 句子数量: {sentence_stats['total']}
- 平均句长: {sentence_stats['avg_length']} 字
- 短句占比: {sentence_stats['short_ratio']:.0%}（<15字）
- 长句占比: {sentence_stats['long_ratio']:.0%}（>60字）
- 最长句: {sentence_stats['longest']} 字
"""

    if high_freq_words:
        programmatic_report += "\n### 高频词（≥3次）\n"
        for item in high_freq_words[:10]:
            programmatic_report += f"- 「{item['word']}」出现 {item['count']} 次\n"

    # 2. LLM 分析
    model = novel_context.get("model", "deepseek") if isinstance(novel_context, dict) else "deepseek"
    llm = get_llm_provider(model)

    target_style = ""
    if isinstance(novel_context, dict):
        writing_style = novel_context.get("writing_style", "")
        if writing_style:
            target_style = f"\n## 目标文风参考\n{writing_style}\n"

    analysis_prompt = STYLE_ANALYSIS_PROMPT.format(
        text=original_text[:5000],
        target_style=target_style
    )

    messages = [
        Message(role="system", content="你是专业的文学编辑。"),
        Message(role="user", content=analysis_prompt)
    ]

    try:
        response = await llm.chat(messages, temperature=0.2, max_tokens=2000)
        llm_analysis = response.content.strip()

        # 合并程序化 + LLM 分析
        full_analysis = f"{programmatic_report}\n### LLM 分析\n{llm_analysis}"

        logger.info(f"✅ Polisher [analyze] 完成")
        await push_internal_thought("polisher", "analysis_done", f"风格分析完成，发现 {len(high_freq_words)} 个高频词")
        return {"style_analysis": full_analysis}
    except Exception as e:
        logger.error(f"❌ Polisher [analyze] LLM 分析失败: {e}")
        return {"style_analysis": programmatic_report}


async def rewrite_node(state: PolisherState) -> Dict[str, Any]:
    """
    润色节点

    增强：
    1. 在 prompt 中注入风格分析结果
    2. 对话段落特殊处理：保留角色说话风格
    3. 保留原文的段落结构
    """
    original_text = state.get("original_text", "")
    style_analysis = state.get("style_analysis", "")
    instruction = state.get("instruction", "")
    novel_context = state.get("novel_context", {})

    logger.info(f"✨ Polisher [rewrite]: 正在润色 {len(original_text)} 字...")
    await push_internal_thought("polisher", "rewriting", "正在进行文本润色...")

    model = novel_context.get("model", "deepseek") if isinstance(novel_context, dict) else "deepseek"
    llm = get_llm_provider(model)

    rewrite_prompt = REWRITE_PROMPT.format(
        style_analysis=style_analysis[:2000],
        instruction=instruction,
        original_text=original_text[:8000]
    )

    messages = [
        Message(role="system", content=rewrite_prompt),
        Message(role="user", content="请输出润色后的完整文本。")
    ]

    try:
        response = await llm.chat(messages, temperature=0.5, max_tokens=6000)
        polished = response.content.strip()

        logger.info(f"✅ Polisher [rewrite] 完成，{len(polished)} 字（原 {len(original_text)}）")
        await push_internal_thought("polisher", "rewrite_done", f"润色完成，{len(polished)} 字")
        return {"polished_text": polished}
    except Exception as e:
        logger.error(f"❌ Polisher [rewrite] 失败: {e}")
        return {"polished_text": original_text}  # 失败时返回原文


async def safety_check_node(state: PolisherState) -> Dict[str, Any]:
    """
    安全检查节点

    增强：
    1. 程序化检查：字数对比（±20% 红线）
    2. 程序化检查：关键人名是否缺失
    3. LLM 检查：逻辑完整性
    4. 不安全时回退到原文
    """
    original_text = state.get("original_text", "")
    polished_text = state.get("polished_text", "")
    novel_context = state.get("novel_context", {})

    logger.info(f"🔒 Polisher [safety]: 检查润色结果...")
    await push_internal_thought("polisher", "safety_checking", "正在进行安全检查...")

    # 1. 程序化检查
    programmatic_issues = []
    is_safe = True

    # 字数检查
    original_len = len(original_text)
    polished_len = len(polished_text)
    change_ratio = abs(polished_len - original_len) / max(original_len, 1)

    if change_ratio > 0.20:
        programmatic_issues.append(f"⚠️ 字数变化过大: {original_len} → {polished_len} ({change_ratio:.0%})")
        if change_ratio > 0.40:
            is_safe = False
            programmatic_issues.append("❌ 字数变化超过 40%，判定不安全")

    # 关键人名检查
    original_names = _extract_character_names(original_text)
    if original_names:
        missing_names = [name for name in original_names if name not in polished_text]
        if missing_names:
            programmatic_issues.append(f"⚠️ 以下人名在润色后缺失: {', '.join(missing_names)}")
            if len(missing_names) > len(original_names) * 0.3:
                is_safe = False

    programmatic_report = "\n".join(programmatic_issues) if programmatic_issues else "✅ 程序化检查通过"
    logger.info(f"   程序化检查: {programmatic_report}")

    # 2. LLM 安全检查（仅在程序化检查通过时执行，节省 token）
    if is_safe and len(polished_text) > 100:
        model = novel_context.get("model", "deepseek") if isinstance(novel_context, dict) else "deepseek"
        llm = get_llm_provider(model)

        safety_prompt = SAFETY_CHECK_PROMPT.format(
            original_text=original_text[:3000],
            polished_text=polished_text[:3000],
            programmatic_checks=programmatic_report
        )

        messages = [
            Message(role="system", content="你是一位严谨的审校编辑。"),
            Message(role="user", content=safety_prompt)
        ]

        try:
            response = await llm.chat(messages, temperature=0.1, max_tokens=300)
            answer = response.content.strip()
            if "不安全" in answer or "unsafe" in answer.lower():
                is_safe = False
                programmatic_issues.append(f"LLM 判定不安全: {answer[:100]}")
        except Exception as e:
            logger.error(f"⚠️ LLM 安全检查失败: {e}（将使用程序化检查结果）")

    # 3. 输出
    safety_report = "\n".join(programmatic_issues) if programmatic_issues else "✅ 所有检查通过"

    if is_safe:
        logger.info(f"✅ Polisher [safety] 通过")
        await push_internal_thought("polisher", "result", f"安全检查通过，润色完成 ({polished_len} 字)")
        return {
            "safety_check": safety_report,
            "is_safe": True,
            "final_result": polished_text
        }
    else:
        logger.warning(f"⚠️ Polisher [safety] 未通过，回退原文")
        await push_internal_thought("polisher", "safety_failed", f"安全检查未通过，回退原文: {safety_report[:100]}")
        return {
            "safety_check": safety_report,
            "is_safe": False,
            "final_result": original_text  # 回退原文
        }
